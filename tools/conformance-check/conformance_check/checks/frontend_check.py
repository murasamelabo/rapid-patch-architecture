"""FE-01..FE-03: Frontend supply-chain, token storage, and CSP checks (only when has_ui=true)."""

from __future__ import annotations

import re
from pathlib import Path

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
SCAN_EXTS = {".html", ".htm", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".conf", ".bicep", ".tf"}
HTML_EXTS = {".html", ".htm", ".jsx", ".tsx"}

SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>", re.IGNORECASE | re.DOTALL)
SRC_ATTR_RE = re.compile(
    r"""\bsrc\s*=\s*(?:["']((?:https?:)?//[^"']+)["']|((?:https?:)?//[^\s>]+))""",
    re.IGNORECASE,
)
INTEGRITY_ATTR_RE = re.compile(
    r"""\bintegrity\s*=\s*(?:["']sha(?:256|384|512)-[^"']+["']|sha(?:256|384|512)-[^\s>]+)""",
    re.IGNORECASE,
)
TOKEN_WORD = r"(?:token|jwt|auth|session|access|refresh|id_token|bearer)"
STORAGE_CALL_RE = re.compile(
    rf"\b(?:localStorage|sessionStorage)\.(?:setItem|getItem)\s*\(\s*[^)]*{TOKEN_WORD}",
    re.IGNORECASE | re.DOTALL,
)
STORAGE_PROP_RE = re.compile(
    rf"\b(?:localStorage|sessionStorage)\s*\.\s*[A-Za-z0-9_$]*{TOKEN_WORD}[A-Za-z0-9_$]*\s*=",
    re.IGNORECASE,
)
STORAGE_BRACKET_RE = re.compile(
    rf"\b(?:localStorage|sessionStorage)\s*\[\s*['\"][^'\"]*{TOKEN_WORD}[^'\"]*['\"]\s*\]",
    re.IGNORECASE,
)
COOKIE_TOKEN_RE = re.compile(
    rf"\bdocument\.cookie\s*=\s*[^;\n]*{TOKEN_WORD}",
    re.IGNORECASE,
)
CSP_RE = re.compile(
    r"""(?:add_header\s+)?Content-Security-Policy['"]?\s*(?:[:=,]\s*|\s+)(?:"([^"\n]+)"|'([^'\n]+)'|([^\n;]+))""",
    re.IGNORECASE,
)
META_CSP_TAG_RE = re.compile(
    r"""<meta\b[^>]*http-equiv\s*=\s*["']Content-Security-Policy["'][^>]*>""",
    re.IGNORECASE | re.DOTALL,
)
META_CONTENT_RE = re.compile(r"""\bcontent\s*=\s*(?:"([^"]+)"|'([^']+)')""", re.IGNORECASE)
DEFAULT_SRC_RE = re.compile(r"\bdefault-src\s+([^;]+)", re.IGNORECASE)
SCRIPT_DIRECTIVE_RE = re.compile(r"\b(script-src|script-src-elem|script-src-attr)\s+([^;]+)", re.IGNORECASE)


def _discover_frontend_files(target_dir: Path, manifest: WorkloadManifest | None) -> list[Path]:
    explicit = manifest.resolve_path_list(target_dir, "frontend_dirs") if manifest else None
    roots = (
        [p for p in explicit if p.exists()]
        if explicit is not None
        else [target_dir / d for d in ("frontend", "web", "ui", "src", "public", "static") if (target_dir / d).exists()]
    )
    return _collect_files(roots, target_dir)


def _collect_files(roots: list[Path], target_dir: Path) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if root.is_file() and root.suffix.lower() in SCAN_EXTS:
            if root not in seen:
                files.append(root)
                seen.add(root)
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in SCAN_EXTS:
                continue
            rel_parts = p.relative_to(target_dir).parts if target_dir in p.parents else p.parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            if p not in seen:
                files.append(p)
                seen.add(p)
    return files


def _strip_js_line_comments(text: str) -> str:
    out_lines: list[str] = []
    for line in text.splitlines():
        if line.strip().startswith("//"):
            out_lines.append("")
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def check_frontend(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    if manifest is None or not manifest.feature("has_ui"):
        for rid in ("FE-01", "FE-02", "FE-03"):
            findings.append(
                Finding(
                    rule_id=rid,
                    status=Status.SKIP,
                    severity=Severity.INFO,
                    message="has_ui=false のため画面側検査をスキップした",
                    ref="docs/frontend.md",
                )
            )
        return findings

    files = _discover_frontend_files(target_dir, manifest)
    if not files:
        findings.append(
            Finding(
                rule_id="FE-01",
                status=Status.WARN,
                severity=Severity.WARN,
                message="画面のファイルが見つからず、外部スクリプト、トークンの保存場所、CSP を調べていない（FE-01〜FE-03）",
                remediation="画面のコードがあるなら、paths.frontend_dirs に置き場所を書く。設計の段階なら、作ってから調べる",
                ref="docs/frontend.md",
            )
        )
        return findings

    # FE-01: External CDN scripts without SRI (including protocol-relative // and unquoted src=)
    fe01_bad = False
    for p in files:
        if p.suffix.lower() not in HTML_EXTS:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in SCRIPT_TAG_RE.finditer(text):
            tag = m.group(0)
            src_m = SRC_ATTR_RE.search(tag)
            if not src_m:
                continue
            url = src_m.group(1) or src_m.group(2) or ""
            line_no = text.count("\n", 0, m.start()) + 1
            if url.lower().startswith("http://") or url.startswith("//") or not INTEGRITY_ATTR_RE.search(tag):
                fe01_bad = True
                findings.append(
                    Finding(
                        rule_id="FE-01",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"外部スクリプトを自己ホストまたは SRI なし（または HTTP / スキーム省略）で読み込んでいる: {url}",
                        file=_rel(p, target_dir),
                        line=line_no,
                        remediation="スクリプトを自己ホストするか、承認済み例外として HTTPS + integrity 属性を付ける（ADR-0043）",
                        ref="docs/adr/0043-frontend-minimal-deps-and-browser-egress-control.md",
                    )
                )
    if not fe01_bad:
        findings.append(
            Finding(rule_id="FE-01", status=Status.PASS, severity=Severity.INFO, message="外部 CDN スクリプト禁止・SRI 検査 OK")
        )

    # FE-02: Token storage in Web Storage / document.cookie (only when has_browser_signin=true)
    if not manifest.feature("has_browser_signin"):
        findings.append(
            Finding(
                rule_id="FE-02",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="has_browser_signin=false のため認証トークン保管検査をスキップした",
                ref="docs/adr/0048-auth-token-handler-httponly-cookie.md",
            )
        )
    else:
        fe02_bad = False
        for p in files:
            if p.suffix.lower() not in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".htm"}:
                continue
            cleaned = _strip_js_line_comments(p.read_text(encoding="utf-8", errors="replace"))
            for pat in (STORAGE_CALL_RE, STORAGE_PROP_RE, STORAGE_BRACKET_RE, COOKIE_TOKEN_RE):
                for m in pat.finditer(cleaned):
                    fe02_bad = True
                    line_no = cleaned.count("\n", 0, m.start()) + 1
                    findings.append(
                        Finding(
                            rule_id="FE-02",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message="認証トークンやセッション情報を Web Storage または document.cookie に扱っている",
                            file=_rel(p, target_dir),
                            line=line_no,
                            remediation="サーバー側認証プロキシと HttpOnly Cookie（__Host- / __Secure-）を使用する（ADR-0048・ADR-0056）",
                            ref="docs/adr/0056-cookie-prefixes-host-session-and-secure-refresh.md",
                        )
                    )
        if not fe02_bad:
            findings.append(
                Finding(rule_id="FE-02", status=Status.PASS, severity=Severity.INFO, message="ブラウザー側トークン保管禁止 OK")
            )

    # FE-03: CSP inspection across frontend files, repo root configs, templates/, and infra/
    csp_found = False
    fe03_bad = False
    extra_roots = [target_dir / d for d in ("templates", "infra") if (target_dir / d).exists()]
    csp_candidates = list(files)
    seen_csp = set(csp_candidates)
    for extra in list(sorted(target_dir.glob("*"))) + _collect_files(extra_roots, target_dir):
        if extra.is_file() and extra.suffix.lower() in SCAN_EXTS and extra not in seen_csp:
            csp_candidates.append(extra)
            seen_csp.add(extra)

    for p in csp_candidates:
        text = p.read_text(encoding="utf-8", errors="replace")
        csp_matches: list[tuple[int, str]] = []
        meta_spans: list[tuple[int, int]] = []
        for mm in META_CSP_TAG_RE.finditer(text):
            cm = META_CONTENT_RE.search(mm.group(0))
            if cm:
                csp_matches.append((text.count("\n", 0, mm.start()) + 1, cm.group(1) or cm.group(2) or ""))
                meta_spans.append((mm.start(), mm.end()))
        for m in CSP_RE.finditer(text):
            if any(s <= m.start() < e for s, e in meta_spans):
                continue
            val = m.group(1) or m.group(2) or m.group(3) or ""
            csp_matches.append((text.count("\n", 0, m.start()) + 1, val.strip()))
        for line_no, csp_val in csp_matches:
            csp_found = True
            low = csp_val.lower()
            if "unsafe-eval" in low:
                fe03_bad = True
                findings.append(
                    Finding(
                        rule_id="FE-03",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="CSP に unsafe-eval が含まれている",
                        file=_rel(p, target_dir),
                        line=line_no,
                        remediation="unsafe-eval を削除し、厳格な CSP を設定する（D-2・ADR-0043）",
                    )
                )
            def_m = DEFAULT_SRC_RE.search(low)
            script_dirs = list(SCRIPT_DIRECTIVE_RE.finditer(low))
            has_inline_in_script = False
            for sm in script_dirs:
                if "unsafe-inline" in sm.group(2):
                    has_inline_in_script = True
                    fe03_bad = True
                    findings.append(
                        Finding(
                            rule_id="FE-03",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"CSP の {sm.group(1)} に unsafe-inline が含まれている",
                            file=_rel(p, target_dir),
                            line=line_no,
                            remediation="インラインスクリプトを排し、外部ファイル化または nonce/hash 方式へ変更する",
                        )
                    )
            if not has_inline_in_script and def_m and "unsafe-inline" in def_m.group(1):
                fe03_bad = True
                findings.append(
                    Finding(
                        rule_id="FE-03",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="CSP の default-src に unsafe-inline が含まれている",
                        file=_rel(p, target_dir),
                        line=line_no,
                        remediation="インラインスクリプトを排し、default-src 'none' を基準にする",
                    )
                )
            if not def_m or "'none'" not in def_m.group(1):
                findings.append(
                    Finding(
                        rule_id="FE-03",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message="CSP が default-src 'none' 基準になっていない",
                        file=_rel(p, target_dir),
                        line=line_no,
                        remediation="default-src 'none' を基準に最小限の送信元を許可する（ADR-0043）",
                    )
                )
    if not csp_found:
        findings.append(
            Finding(
                rule_id="FE-03",
                status=Status.WARN,
                severity=Severity.WARN,
                message="静的ファイルから Content-Security-Policy の定義が見つからない（エッジ設定や層 2 プローブで確認する）",
                ref="docs/admission-criteria.md#実行基盤",
            )
        )
    elif not fe03_bad:
        findings.append(
            Finding(rule_id="FE-03", status=Status.PASS, severity=Severity.INFO, message="CSP の危険ディレクティブなし")
        )

    return findings
