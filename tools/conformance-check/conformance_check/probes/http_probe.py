"""PR-01..PR-06: Layer 2 runtime HTTP probes (no auto-redirect, multi-header, strict checks)."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status

MAX_AGE_RE = re.compile(r"\b(?:s-maxage|max-age)\s*=\s*(\d+)", re.IGNORECASE)
SCRIPT_DIRECTIVE_RE = re.compile(r"\b(script-src|script-src-elem|script-src-attr)\s+([^;]+)", re.IGNORECASE)
DEFAULT_SRC_RE = re.compile(r"\bdefault-src\s+([^;]+)", re.IGNORECASE)


@dataclass
class HttpResponse:
    status: int
    headers_multi: dict[str, list[str]] = field(default_factory=dict)
    set_cookies: list[str] = field(default_factory=list)
    body: str = ""
    elapsed_seconds: float = 0.0

    def get_header_all(self, name: str) -> list[str]:
        return self.headers_multi.get(name.lower(), [])


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler())


def _headers_to_multi(msg_headers: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if msg_headers is None:
        return out
    for k in set(msg_headers.keys()):
        out[k.lower()] = list(msg_headers.get_all(k) or [])
    return out


def _validate_http_url(url: str) -> None:
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"unsupported URL scheme (only http/https allowed): {url}")


def _do_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 5.0,
) -> HttpResponse:
    _validate_http_url(url)
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    start = time.monotonic()
    try:
        with _NO_REDIRECT_OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            elapsed = time.monotonic() - start
            return HttpResponse(
                status=resp.status,
                headers_multi=_headers_to_multi(resp.headers),
                set_cookies=list(resp.headers.get_all("Set-Cookie") or []),
                body=raw,
                elapsed_seconds=elapsed,
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        elapsed = time.monotonic() - start
        return HttpResponse(
            status=exc.code,
            headers_multi=_headers_to_multi(exc.headers),
            set_cookies=list(exc.headers.get_all("Set-Cookie") or []) if exc.headers else [],
            body=raw,
            elapsed_seconds=elapsed,
        )


def _check_cache_control(cc_headers: list[str], limit: int = 10) -> str | None:
    if not cc_headers:
        return "Cache-Control ヘッダーが欠落している"
    combined = ", ".join(cc_headers)
    max_ages = [int(v) for v in MAX_AGE_RE.findall(combined)]
    if max_ages:
        worst = max(max_ages)
        if worst > limit:
            return f"Cache-Control の max-age / s-maxage が {limit} 秒を超えている: {combined!r}"
        return None
    low = combined.lower()
    if "no-store" in low or "no-cache" in low:
        return None
    return f"Cache-Control に max-age / s-maxage（{limit} 秒以下）または no-store / no-cache がない: {combined!r}"


def _check_csp_headers(csp_headers: list[str]) -> list[str]:
    if not csp_headers:
        return ["Content-Security-Policy ヘッダーが欠落している"]
    errors: list[str] = []
    for csp in csp_headers:
        low = csp.lower()
        def_m = DEFAULT_SRC_RE.search(low)
        if not def_m or "'none'" not in def_m.group(1):
            errors.append(f"CSP に default-src 'none' が含まれていない: {csp!r}")
        if "unsafe-eval" in low:
            errors.append("CSP に unsafe-eval が含まれている")
        script_dirs = list(SCRIPT_DIRECTIVE_RE.finditer(low))
        for sm in script_dirs:
            if "unsafe-inline" in sm.group(2):
                errors.append(f"CSP {sm.group(1)} に unsafe-inline が含まれている")
        if def_m and "unsafe-inline" in def_m.group(1):
            errors.append("CSP default-src に unsafe-inline が含まれている")
    return errors


def _validate_cookie(cookie: str) -> tuple[str, list[str], list[str]]:
    parts = [p.strip() for p in cookie.split(";") if p.strip()]
    name_val = parts[0] if parts else ""
    name = name_val.split("=", 1)[0].strip() if "=" in name_val else name_val.strip()
    flag_tokens: set[str] = set()
    kv_attrs: dict[str, str] = {}
    for attr in parts[1:]:
        if "=" in attr:
            k, v = attr.split("=", 1)
            kv_attrs[k.strip().lower()] = v.strip()
        else:
            flag_tokens.add(attr.lower())
    errors: list[str] = []
    warnings: list[str] = []
    is_host = name.startswith("__Host-")
    is_secure = name.startswith("__Secure-")
    if not (is_host or is_secure):
        errors.append("__Host- または __Secure- 接頭辞（ADR-0056）")
    if "httponly" not in flag_tokens or "httponly" in kv_attrs:
        errors.append("HttpOnly（値なしフラグ）")
    if "secure" not in flag_tokens or "secure" in kv_attrs:
        errors.append("Secure（値なしフラグ）")
    samesite_val = kv_attrs.get("samesite", "").lower()
    if samesite_val not in ("lax", "strict"):
        errors.append("SameSite=Lax|Strict")
    if "domain" in kv_attrs or "domain" in flag_tokens:
        errors.append("Domain 属性なし（ホスト限定、ADR-0056）")
    if is_host:
        if kv_attrs.get("path") != "/":
            errors.append(
                f"__Host- Cookie は Path=/ が必須（現在: {kv_attrs.get('path')!r}、ADR-0056）"
            )
    elif is_secure:
        if name == "__Secure-refresh":
            if samesite_val != "strict":
                errors.append("__Secure-refresh は SameSite=Strict が必須（ADR-0048・ADR-0056）")
            if kv_attrs.get("path") != "/auth/refresh":
                errors.append(
                    f"__Secure-refresh は Path=/auth/refresh が必須（現在: {kv_attrs.get('path')!r}、ADR-0056）"
                )
        elif kv_attrs.get("path") in (None, "", "/"):
            warnings.append(
                "__Secure- Cookie に Path 限定がない。Path=/ でよい場合は __Host- 接頭辞を使う（ADR-0056）"
            )
    return name, errors, warnings


def run_probes(config: dict[str, Any], manifest: WorkloadManifest | None = None) -> list[Finding]:
    findings: list[Finding] = []
    timeout = float(config.get("timeout_seconds", 5.0))
    has_ui = manifest.feature("has_ui") if manifest else bool(config.get("ui_entry_url"))
    has_browser_signin = manifest.feature("has_browser_signin") if manifest else bool(config.get("auth_probe"))

    # PR-01: Health checks (B-5)
    health_urls = config.get("health_urls") or []
    health_max_s = float(config.get("health_max_seconds", 2.0))
    if not health_urls:
        findings.append(Finding(rule_id="PR-01", status=Status.SKIP, severity=Severity.INFO, message="health_urls 未指定のため PR-01 をスキップした"))
    else:
        for url in health_urls:
            try:
                res = _do_request(str(url), timeout=timeout)
                if res.status == 200 and res.elapsed_seconds <= health_max_s:
                    findings.append(
                        Finding(
                            rule_id="PR-01",
                            status=Status.PASS,
                            severity=Severity.INFO,
                            message=f"ヘルスチェック OK: {url} (HTTP 200, {res.elapsed_seconds:.3f}s)",
                        )
                    )
                else:
                    findings.append(
                        Finding(
                            rule_id="PR-01",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"ヘルスチェック失敗: {url} (HTTP {res.status}, {res.elapsed_seconds:.3f}s, 上限 {health_max_s}s)",
                            ref="docs/admission-criteria.md#実行時の要件",
                        )
                    )
            except Exception as exc:
                findings.append(
                    Finding(rule_id="PR-01", status=Status.FAIL, severity=Severity.ERROR, message=f"ヘルスチェック接続失敗: {url} ({exc})")
                )

    # PR-02: Direct origin access blocked (I-08)
    direct_urls = config.get("direct_origin_urls") or []
    if not direct_urls:
        findings.append(Finding(rule_id="PR-02", status=Status.SKIP, severity=Severity.INFO, message="direct_origin_urls 未指定のため PR-02 をスキップした"))
    else:
        for url in direct_urls:
            try:
                res = _do_request(str(url), timeout=timeout)
                if 200 <= res.status < 300:
                    findings.append(
                        Finding(
                            rule_id="PR-02",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"WAF を迂回した直接アクセスが成功した: {url} (HTTP {res.status})（I-08）",
                            remediation="アプリへの直接公開経路を閉じ、エッジ（WAF）経由のみを許可する",
                            ref="docs/delivery.md#不変条件を強制する場所",
                        )
                    )
                else:
                    findings.append(
                        Finding(
                            rule_id="PR-02",
                            status=Status.PASS,
                            severity=Severity.INFO,
                            message=f"直接アクセス拒否を確認: {url} (HTTP {res.status})",
                        )
                    )
            except Exception as exc:
                findings.append(
                    Finding(
                        rule_id="PR-02",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message=f"直接アクセス到達不可を確認: {url} ({type(exc).__name__})",
                    )
                )

    # PR-03: UI CSP and short Cache-Control including s-maxage (only when has_ui=true)
    ui_url = config.get("ui_entry_url")
    status_url = config.get("status_file_url")
    if not has_ui:
        findings.append(Finding(rule_id="PR-03", status=Status.SKIP, severity=Severity.INFO, message="has_ui=false のため PR-03 をスキップした"))
    elif not ui_url and not status_url:
        findings.append(Finding(rule_id="PR-03", status=Status.SKIP, severity=Severity.INFO, message="ui_entry_url / status_file_url 未指定のため PR-03 をスキップした"))
    else:
        if ui_url:
            try:
                res = _do_request(str(ui_url), timeout=timeout)
                errs: list[str] = []
                if not (200 <= res.status < 300):
                    errs.append(f"HTTP 2xx でない応答を受信した（HTTP {res.status}）")
                errs.extend(_check_csp_headers(res.get_header_all("content-security-policy")))
                cc_err = _check_cache_control(res.get_header_all("cache-control"), limit=10)
                if cc_err:
                    errs.append(cc_err)
                if errs:
                    for e in errs:
                        findings.append(
                            Finding(rule_id="PR-03", status=Status.FAIL, severity=Severity.ERROR, message=f"{ui_url}: {e}", ref="docs/frontend.md")
                        )
                else:
                    findings.append(
                        Finding(rule_id="PR-03", status=Status.PASS, severity=Severity.INFO, message=f"UI CSP / Cache-Control OK: {ui_url}")
                    )
            except Exception as exc:
                findings.append(Finding(rule_id="PR-03", status=Status.FAIL, severity=Severity.ERROR, message=f"UI 検証接続失敗: {ui_url} ({exc})"))
        if status_url:
            try:
                res = _do_request(str(status_url), timeout=timeout)
                cc_err = _check_cache_control(res.get_header_all("cache-control"), limit=10)
                if not (200 <= res.status < 300):
                    findings.append(
                        Finding(rule_id="PR-03", status=Status.FAIL, severity=Severity.ERROR, message=f"{status_url}: 稼働状態ファイルが HTTP 2xx ではない (HTTP {res.status})")
                    )
                elif cc_err:
                    findings.append(
                        Finding(
                            rule_id="PR-03",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{status_url}: {cc_err}",
                            ref="docs/stop-and-resume.md#ページの骨組みの動作",
                        )
                    )
                else:
                    findings.append(
                        Finding(rule_id="PR-03", status=Status.PASS, severity=Severity.INFO, message=f"稼働状態ファイル Cache-Control OK: {status_url}")
                    )
            except Exception as exc:
                findings.append(Finding(rule_id="PR-03", status=Status.FAIL, severity=Severity.ERROR, message=f"稼働状態検証接続失敗: {status_url} ({exc})"))

    # PR-04: Auth proxy CSRF (bad Origin AND missing Origin) & strict Cookie attributes
    auth_probe = config.get("auth_probe")
    if not has_browser_signin:
        findings.append(Finding(rule_id="PR-04", status=Status.SKIP, severity=Severity.INFO, message="has_browser_signin=false のため PR-04 をスキップした"))
    elif not isinstance(auth_probe, dict) or not auth_probe.get("url"):
        findings.append(Finding(rule_id="PR-04", status=Status.SKIP, severity=Severity.INFO, message="auth_probe 未指定のため PR-04 をスキップした"))
    else:
        auth_url = str(auth_probe["url"])
        bad_origin = str(auth_probe.get("bad_origin", "https://attacker.invalid"))
        expected_reject = {int(s) for s in (auth_probe.get("expected_reject_statuses") or [401, 403])}
        try:
            res_bad = _do_request(
                auth_url,
                method="POST",
                headers={"Origin": bad_origin, "Content-Type": "application/json"},
                body=b"{}",
                timeout=timeout,
            )
            if res_bad.status in expected_reject:
                findings.append(
                    Finding(
                        rule_id="PR-04",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message=f"不正 Origin の POST 拒否を確認: {auth_url} (HTTP {res_bad.status})",
                    )
                )
            else:
                findings.append(
                    Finding(
                        rule_id="PR-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"不正 Origin の POST が期待ステータス {sorted(expected_reject)} で拒否されなかった: {auth_url} (HTTP {res_bad.status})（ADR-0048）",
                        ref="docs/adr/0048-auth-token-handler-httponly-cookie.md",
                    )
                )
            res_missing = _do_request(
                auth_url,
                method="POST",
                headers={"Content-Type": "application/json"},
                body=b"{}",
                timeout=timeout,
            )
            if res_missing.status in expected_reject:
                findings.append(
                    Finding(
                        rule_id="PR-04",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message=f"Origin 欠落の POST 拒否を確認: {auth_url} (HTTP {res_missing.status})",
                    )
                )
            else:
                findings.append(
                    Finding(
                        rule_id="PR-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"Origin 欠落の POST が期待ステータス {sorted(expected_reject)} で拒否されなかった: {auth_url} (HTTP {res_missing.status})（ADR-0048）",
                        ref="docs/adr/0048-auth-token-handler-httponly-cookie.md",
                    )
                )
        except Exception as exc:
            findings.append(Finding(rule_id="PR-04", status=Status.FAIL, severity=Severity.ERROR, message=f"認証プローブ接続失敗: {auth_url} ({exc})"))

        cookie_url = auth_probe.get("cookie_check_url")
        if cookie_url:
            cookie_url_s = str(cookie_url)
            try:
                cres = _do_request(cookie_url_s, timeout=timeout)
                if not cres.set_cookies:
                    findings.append(
                        Finding(rule_id="PR-04", status=Status.WARN, severity=Severity.WARN, message=f"Set-Cookie が返らなかった: {cookie_url_s}")
                    )
                else:
                    cookie_bad = False
                    cookie_warn = False
                    for cookie in cres.set_cookies:
                        name, missing, warnings = _validate_cookie(cookie)
                        if missing:
                            cookie_bad = True
                            findings.append(
                                Finding(
                                    rule_id="PR-04",
                                    status=Status.FAIL,
                                    severity=Severity.ERROR,
                                    message=f"Cookie '{name}' に必須属性が不足している、または禁止属性がある: {missing}（ADR-0048・ADR-0056）",
                                    ref="docs/adr/0056-cookie-prefixes-host-session-and-secure-refresh.md",
                                )
                            )
                        if warnings:
                            cookie_warn = True
                            for wmsg in warnings:
                                findings.append(
                                    Finding(
                                        rule_id="PR-04",
                                        status=Status.WARN,
                                        severity=Severity.WARN,
                                        message=f"Cookie '{name}': {wmsg}",
                                        ref="docs/adr/0056-cookie-prefixes-host-session-and-secure-refresh.md",
                                    )
                                )
                    if not cookie_bad and not cookie_warn:
                        findings.append(
                            Finding(rule_id="PR-04", status=Status.PASS, severity=Severity.INFO, message=f"Cookie 属性 OK: {cookie_url_s}")
                        )
            except Exception as exc:
                findings.append(
                    Finding(rule_id="PR-04", status=Status.FAIL, severity=Severity.ERROR, message=f"Cookie 検証接続失敗: {cookie_url_s} ({exc})")
                )

    # PR-05: Idempotency check (B-3)
    idem = config.get("idempotency_probe")
    if not isinstance(idem, dict) or not idem.get("url"):
        findings.append(Finding(rule_id="PR-05", status=Status.SKIP, severity=Severity.INFO, message="idempotency_probe 未指定のため PR-05 をスキップした"))
    else:
        url = str(idem["url"])
        key_header = str(idem.get("key_header", "Idempotency-Key"))
        key_value = str(idem.get("key_value", "conformance-probe-0001"))
        payload = json.dumps(idem.get("body", {"probe": True})).encode("utf-8")
        compare_field = idem.get("compare_json_field")
        try:
            hdrs = {key_header: key_value, "Content-Type": "application/json"}
            r1 = _do_request(url, method="POST", headers=hdrs, body=payload, timeout=timeout)
            r2 = _do_request(url, method="POST", headers=hdrs, body=payload, timeout=timeout)
            if not (200 <= r1.status < 300) or not (200 <= r2.status < 300):
                findings.append(
                    Finding(
                        rule_id="PR-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"べき等性プローブの応答が HTTP 2xx ではない: {r1.status}, {r2.status}（B-3）",
                    )
                )
            elif r1.status != r2.status:
                findings.append(
                    Finding(
                        rule_id="PR-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"同一識別子の 2 回送信でステータスが一致しない: {r1.status} != {r2.status}（B-3）",
                    )
                )
            elif compare_field:
                j1 = json.loads(r1.body)
                j2 = json.loads(r2.body)
                if (
                    not isinstance(j1, dict)
                    or not isinstance(j2, dict)
                    or compare_field not in j1
                    or compare_field not in j2
                ):
                    findings.append(
                        Finding(
                            rule_id="PR-05",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"比較項目 '{compare_field}' が JSON 応答に含まれていない（B-3）",
                        )
                    )
                elif j1[compare_field] != j2[compare_field]:
                    findings.append(
                        Finding(
                            rule_id="PR-05",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"同一識別子の 2 回送信で項目 '{compare_field}' が一致しない（B-3）",
                        )
                    )
                else:
                    findings.append(Finding(rule_id="PR-05", status=Status.PASS, severity=Severity.INFO, message=f"べき等性 OK: {url}"))
            elif r1.body != r2.body:
                findings.append(
                    Finding(
                        rule_id="PR-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"同一識別子の 2 回送信で応答ボディが一致しない（B-3）: {url}",
                    )
                )
            else:
                findings.append(Finding(rule_id="PR-05", status=Status.PASS, severity=Severity.INFO, message=f"べき等性 OK: {url}"))
        except Exception as exc:
            findings.append(Finding(rule_id="PR-05", status=Status.FAIL, severity=Severity.ERROR, message=f"べき等性プローブ失敗: {url} ({exc})"))

    # PR-06: Fallback response timing & content (D-6, B-9)
    fallbacks = config.get("fallback_probes") or []
    if not fallbacks:
        findings.append(Finding(rule_id="PR-06", status=Status.SKIP, severity=Severity.INFO, message="fallback_probes 未指定のため PR-06 をスキップした"))
    else:
        for entry in fallbacks:
            if not isinstance(entry, dict) or not entry.get("url"):
                continue
            url = str(entry["url"])
            expected_status = int(entry.get("expected_status", 200))
            max_s = float(entry.get("max_seconds", 2.0))
            contains = entry.get("contains")
            try:
                res = _do_request(url, timeout=timeout)
                ok = res.status == expected_status and res.elapsed_seconds <= max_s
                if contains is not None:
                    ok = ok and str(contains) in res.body
                if ok:
                    findings.append(
                        Finding(
                            rule_id="PR-06",
                            status=Status.PASS,
                            severity=Severity.INFO,
                            message=f"代替応答 OK: {url} (HTTP {res.status}, {res.elapsed_seconds:.3f}s)",
                        )
                    )
                else:
                    findings.append(
                        Finding(
                            rule_id="PR-06",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=(
                                f"代替応答が期待不一致: {url} (HTTP {res.status}, 期待 {expected_status}, "
                                f"{res.elapsed_seconds:.3f}s / 上限 {max_s}s)"
                            ),
                            ref="docs/stop-and-resume.md",
                        )
                    )
            except Exception as exc:
                findings.append(Finding(rule_id="PR-06", status=Status.FAIL, severity=Severity.ERROR, message=f"代替応答プローブ失敗: {url} ({exc})"))

    return findings
