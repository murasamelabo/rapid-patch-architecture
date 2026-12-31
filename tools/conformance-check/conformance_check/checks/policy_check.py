"""PL-01..PL-09: Validate degradation.yaml, triage.yaml, canary-defaults.yaml, maintenance.yaml, and update-schedule.yaml."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from ..manifest import ComponentSpec, WorkloadManifest
from ..models import Finding, Severity, Status
from ..yaml_lite import YamlParseError, load_yaml_file
from .schedule_check import check_schedule


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _contains_sns(value: Any) -> bool:
    if isinstance(value, str):
        low = value.lower()
        return any(tok in low for tok in ("sns", "twitter", "x.com", "social"))
    if isinstance(value, list):
        return any(_contains_sns(v) for v in value)
    if isinstance(value, dict):
        return any(_contains_sns(k) or _contains_sns(v) for k, v in value.items())
    return False


# 人への通知だけに使う情報源。自動の引き金にしない（ADR-0065）
_NOTIFY_ONLY_SOURCES = {"vulncheck-kev", "cve-reference-tag-exploit", "exploit-archives"}
# 自動の引き金に使える、公的機関の情報（ADR-0035、ADR-0065）
_PUBLIC_SOURCES = {"cisa-kev", "cisa-ssvc-exploitation-active", "cisa-ssvc-exploitation-poc"}
# 実際の悪用を示すもの。混在できないコアを、前もっての承認で止める根拠に使える（ADR-0069）
_EXPLOITED_SOURCES = {"cisa-kev", "cisa-ssvc-exploitation-active"}


def _whole(value: Any, low: int, high: int | None = None) -> bool:
    """範囲の中の整数か。真偽値は整数とみなさない。"""
    return isinstance(value, int) and not isinstance(value, bool) and value >= low and (high is None or value <= high)


def _approval_gap(item: dict[str, Any], today: date | None) -> str | None:
    """承認がないものとして扱う理由を返す。有効なら None。"""
    approver = str(item.get("approved_by") or "").strip()
    try:
        approved_on = date.fromisoformat(str(item.get("approved_on") or ""))
    except ValueError:
        approved_on = None
    if not approver or approver.startswith("<") or approved_on is None:
        return "承認者か承認日（YYYY-MM-DD）が書かれていない"
    now = today or date.today()
    if approved_on > now:
        return "承認日が、今日より後になっている"
    if now > approved_on + timedelta(days=item["valid_days"]):
        return "承認の期限が切れている"
    return None


def _check_approvals(approvals: dict[str, Any], where: str, today: date | None, ref: str) -> tuple[list[str], list[str]]:
    """コアを止める前もっての承認を調べ、誤りと注意を返す。"""
    errors: list[str] = []
    warnings: list[str] = []
    for name, item in approvals.items():
        item = item if isinstance(item, dict) else {}
        days = item.get("valid_days")
        if not _whole(days, 1, 365):
            errors.append(f"{where}.{name}.valid_days は 1〜365 の整数である必要がある（現在: {days!r}）")
        elif gap := _approval_gap(item, today):
            warnings.append(f"{where}.{name}：{gap}。承認がないものとして扱う（{ref}）")
    return errors, warnings


def _check_emergency(emergency: dict[str, Any], components: list[ComponentSpec]) -> tuple[list[str], list[str]]:
    """混在できないコアの緊急の停止（ADR-0062、ADR-0069）を調べ、誤りと注意を返す。"""
    if emergency.get("human_approval_required") is not True:
        return ["決めた時間の外でコアを止めるときは、人が承認する（emergency.human_approval_required: true。前もっての承認は emergency.preapproved に書く。ADR-0069）"], []
    plan = emergency.get("preapproved")
    if plan is None:
        return [], []
    if not isinstance(plan, dict):
        return ["emergency.preapproved の書き方が違う。キーと値の組で書く"], []
    if plan.get("approvals") is not None and not isinstance(plan["approvals"], dict):
        return ["emergency.preapproved.approvals は、コンポーネントの名前をキーにして書く。いまの書き方では、承認が使われない"], []
    errors: list[str] = []
    warnings: list[str] = []
    sources = plan.get("only_when")
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) and s in _EXPLOITED_SOURCES for s in sources):
        errors.append(f"emergency.preapproved.only_when は、実際の悪用を示す公的な情報（{'、'.join(sorted(_EXPLOITED_SOURCES))}）に限る（現在: {sources!r}）")
    for key in ("requires_tested_candidate", "requires_baseline_before_stop"):
        if plan.get(key) is not True:
            errors.append(f"emergency.preapproved.{key} は true である必要がある")
    if plan.get("on_verify_failure") != "stay_stopped_and_page":
        errors.append("emergency.preapproved.on_verify_failure は stay_stopped_and_page である必要がある（危険な旧版では自動で再開しない）")
    approvals = plan.get("approvals") if isinstance(plan.get("approvals"), dict) else {}
    more, notes = _check_approvals(approvals, "emergency.preapproved.approvals", None, "ADR-0069")
    for name, item in approvals.items():
        if not isinstance(item, dict) or not _whole(item.get("max_minutes"), 1):
            more.append(f"emergency.preapproved.approvals.{name}.max_minutes（止めてよい長さ、1 以上の整数）がない")
    fixed = {c.name for c in components if c.tier == "core" and not c.versions_can_overlap}
    if components:
        notes += [f"emergency.preapproved.approvals.{n} は使われない。新旧の版を同時に動かせないコアではない" for n in approvals if n not in fixed]
    return errors + more, warnings + notes


def _check_fix_contents(section: Any, exclusion: Any) -> list[str]:
    """中身の比較で止まった修正版の承認（ADR-0066）を調べる。書いていなければ、承認がないものとして扱う。"""
    if section is None:
        return []
    items = section.get("approvals", []) if isinstance(section, dict) else None
    if not isinstance(items, list) or any(not isinstance(i, dict) for i in items):
        return ["fix_contents.approvals は、部品と版の組を並べて書く（ADR-0066）"]
    errors: list[str] = []
    one_person = isinstance(exclusion, dict) and exclusion.get("approval") == "preapproved_policy"
    for i in items:
        name = f"{i.get('package')}@{i.get('version')}"
        if lacking := [k for k in ("package", "version", "reason", "requested_by", "approved_by", "approved_on") if not i.get(k)]:
            errors.append(f"fix_contents.approvals の {name} に、{'、'.join(lacking)} がない（ADR-0066）")
        elif i["requested_by"] == i["approved_by"] and not one_person:
            errors.append(f"fix_contents.approvals の {name} は、申請した人と承認した人が同じである。別の人が承認する（ADR-0066、ADR-0068）")
    return errors


def _check_concurrency(plan: dict[str, Any], where: str, warnings: list[str]) -> list[str]:
    """前もっての承認で、1 度に止めるコアの数（ADR-0069）。"""
    count = plan.get("max_concurrent_stops")
    if count is None:
        warnings.append(f"{where}.max_concurrent_stops（1 度に止めるコアの数）がない。1 と書く（E-3、推奨。ADR-0069）")
        return []
    if not _whole(count, 1):
        return [f"{where}.max_concurrent_stops は 1 以上の整数である必要がある（現在: {count!r}）"]
    if count > 1:
        warnings.append(f"{where}.max_concurrent_stops が 1 を超えている（現在: {count}）。この数で承認を得ているかを確かめる（ADR-0069）")
    return []


def _check_after_failure(plan: Any, components: list[ComponentSpec], today: date | None = None, waived: frozenset[str] = frozenset()) -> tuple[list[str], list[str]]:
    """カナリアで 2 回外れたあとの動き（ADR-0064）を調べ、誤りと注意を返す。waived は、見送りを記録した項目の番号。"""
    if not isinstance(plan, dict):
        return [], [] if "E-3" in waived else ["カナリアで 2 回外れたあとの動き（after_second_failure）が決まっていない（E-3、推奨）"]
    errors: list[str] = []
    warnings: list[str] = []
    per_component = plan.get("components") if isinstance(plan.get("components"), dict) else {}
    for name, value in [("default", plan.get("default")), *((f"components.{k}", v) for k, v in per_component.items())]:
        if value not in ("rollback", "maintenance"):
            errors.append(f"after_second_failure.{name} は rollback か maintenance である必要がある（現在: {value!r}）")
    if plan.get("rerun_failed_combination") is not False:
        errors.append("after_second_failure.rerun_failed_combination は false である必要がある")
    days = plan.get("excluded_max_days")
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 30:
        errors.append(f"after_second_failure.excluded_max_days は 1〜30 の整数である必要がある（現在: {days!r}）")
    exploited = plan.get("when_exploited") if isinstance(plan.get("when_exploited"), dict) else {}
    if exploited.get("action") != "maintenance":
        errors.append("after_second_failure.when_exploited.action は maintenance である必要がある")
    if exploited.get("on_verify_failure") != "stay_stopped_and_page":
        errors.append("after_second_failure.when_exploited.on_verify_failure は stay_stopped_and_page である必要がある（危険な旧版では自動で再開しない）")
    for key in ("requires_tested_candidate", "requires_baseline_before_stop"):
        if exploited.get(key) is not True:
            errors.append(f"after_second_failure.when_exploited.{key} は true である必要がある")
    if exploited.get("without_approval") != "page_then_L1":
        errors.append("after_second_failure.when_exploited.without_approval は page_then_L1 である必要がある（承認のないコアを自動で止めない）")
    if not _whole(exploited.get("max_minutes"), 1):
        errors.append(f"after_second_failure.when_exploited.max_minutes は 1 以上の整数である必要がある（現在: {exploited.get('max_minutes')!r}）")
    elif exploited["max_minutes"] > 30:
        warnings.append(f"after_second_failure.when_exploited.max_minutes が 30 分を超えている（現在: {exploited['max_minutes']}）。この長さで承認を得ているかを確かめる")
    if not _whole(exploited.get("notice_minutes_before"), 1):
        errors.append(f"after_second_failure.when_exploited.notice_minutes_before は 1 以上の整数である必要がある（現在: {exploited.get('notice_minutes_before')!r}）")
    errors += _check_concurrency(exploited, "after_second_failure.when_exploited", warnings)
    if exploited.get("approvals") is not None and not isinstance(exploited["approvals"], dict):
        errors.append("after_second_failure.when_exploited.approvals は、コンポーネントの名前をキーにして書く。いまの書き方では、承認が使われない")
    approvals = exploited.get("approvals") if isinstance(exploited.get("approvals"), dict) else {}
    if not components and not approvals and "E-3" not in waived:
        warnings.append("悪用が確認されたときにコアを止める承認が、まだ書かれていない。承認がなければ、人を呼んで判断を待つ（ADR-0064）")
    missing = [c.name for c in components if c.tier == "core" and c.versions_can_overlap and c.name not in approvals]
    if "B-4" in waived and missing and all(c.versions_can_overlap for c in components if c.tier == "core"):
        warnings.append("B-4 を見送っているのに、新旧の版を同時に動かせないコアがどれか書かれていない。rapid-patch.yaml の該当するコアに versions_can_overlap: false と書く")
    elif missing and "E-3" not in waived:
        warnings.append(f"悪用が確認されたときに止める承認が、{'、'.join(missing)} に書かれていない。承認がなければ、人を呼んで判断を待つ（ADR-0064）")
    for c in components:
        if not c.versions_can_overlap and c.name in approvals:
            warnings.append(f"after_second_failure.when_exploited.approvals.{c.name} は使われない。新旧の版を同時に動かせないコアの承認は、maintenance.yaml の emergency.preapproved.approvals に書く（ADR-0069）")
    if components:
        known = {c.name for c in components}
        for where, names in (("components", per_component), ("when_exploited.approvals", approvals)):
            for name in names:
                if name not in known:
                    warnings.append(f"after_second_failure.{where}.{name} は、rapid-patch.yaml にないコンポーネントである。名前が違うと、書いた内容は使われない")
    more, notes = _check_approvals(approvals, "after_second_failure.when_exploited.approvals", today, "ADR-0064")
    return errors + more, warnings + notes


def check_policies(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    deg_path = (
        manifest.resolve_path(target_dir, "degradation_policy", "policy/degradation.yaml")
        if manifest
        else target_dir / "policy/degradation.yaml"
    )
    tri_path = (
        manifest.resolve_path(target_dir, "triage_policy", "policy/triage.yaml")
        if manifest
        else target_dir / "policy/triage.yaml"
    )
    can_path = (
        manifest.resolve_path(target_dir, "canary_policy", "policy/canary-defaults.yaml")
        if manifest
        else target_dir / "policy/canary-defaults.yaml"
    )

    waived = frozenset(w.waiver_id for w in manifest.waivers) if manifest else frozenset()
    uses_schedule, why_schedule = "B-4" in waived, "B-4 を見送っているのに"
    if manifest and not uses_schedule and any(c.tier == "core" and not c.versions_can_overlap for c in manifest.components):
        uses_schedule, why_schedule = True, "新旧の版を同時に動かせないコアがあるのに"

    # degradation.yaml (PL-01..PL-05)
    if not deg_path.is_file():
        severity = Severity.ERROR if (manifest and manifest.profile in ("standard", "hardened")) else Severity.WARN
        findings.append(
            Finding(
                rule_id="PL-01",
                status=Status.FAIL if severity == Severity.ERROR else Status.WARN,
                severity=severity,
                message="policy/degradation.yaml が見つからない",
                file=_rel(deg_path, target_dir),
                remediation="skills/rapid-patch-workload/templates/degradation.yaml を参考に配置する",
                ref="docs/adr/0054-degradation-policy-and-l1-l3-triggers.md",
            )
        )
    else:
        rel = _rel(deg_path, target_dir)
        try:
            deg = load_yaml_file(deg_path)
        except YamlParseError as exc:
            findings.append(
                Finding(
                    rule_id="PL-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"degradation.yaml を解析できない: {exc}",
                    file=rel,
                )
            )
            deg = None

        if isinstance(deg, dict):
            levels = deg.get("levels") if isinstance(deg.get("levels"), dict) else {}
            l1 = levels.get("L1") if isinstance(levels.get("L1"), dict) else {}
            l2 = levels.get("L2") if isinstance(levels.get("L2"), dict) else {}
            l3 = levels.get("L3") if isinstance(levels.get("L3"), dict) else {}
            l4 = levels.get("L4") if isinstance(levels.get("L4"), dict) else {}
            esc = deg.get("escalation") if isinstance(deg.get("escalation"), dict) else {}
            nrf = esc.get("no_response_fallback") if isinstance(esc.get("no_response_fallback"), dict) else {}

            # PL-01: I-10 no SNS-only trigger and non-empty triggers
            pl01_errors: list[str] = []
            if l1.get("allow_sns_only") is not False:
                pl01_errors.append("levels.L1.allow_sns_only は false である必要がある（I-10）")
            triggers = l1.get("triggers")
            if not isinstance(triggers, list) or not any(isinstance(t, str) and t.strip() for t in triggers):
                pl01_errors.append("levels.L1.triggers に 1 件以上の確かな情報源・実測指標が必要である（I-10）")
            elif _contains_sns(triggers):
                pl01_errors.append("levels.L1.triggers に SNS 系の引き金が含まれている（I-10）")
            if pl01_errors:
                for msg in pl01_errors:
                    findings.append(
                        Finding(
                            rule_id="PL-01",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=msg,
                            file=rel,
                            ref="docs/adr/0054-degradation-policy-and-l1-l3-triggers.md",
                        )
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-01", status=Status.PASS, severity=Severity.INFO, message="SNS 単独発動禁止（I-10）OK", file=rel)
                )

            # PL-02: L4 and core auto-stop forbidden
            pl02_errors: list[str] = []
            if l4.get("auto_trigger") is not False:
                pl02_errors.append("levels.L4.auto_trigger は false である必要がある")
            if l2.get("core_auto_stop") is not False:
                pl02_errors.append("levels.L2.core_auto_stop は false である必要がある")
            if nrf.get("auto_l4") is not False:
                pl02_errors.append("escalation.no_response_fallback.auto_l4 は false である必要がある")
            if nrf.get("auto_stop_core") is not False:
                pl02_errors.append("escalation.no_response_fallback.auto_stop_core は false である必要がある")
            if pl02_errors:
                for msg in pl02_errors:
                    findings.append(
                        Finding(
                            rule_id="PL-02",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=msg,
                            file=rel,
                            ref="docs/adr/0053-oncall-escalation-and-fallback-governance.md",
                        )
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-02", status=Status.PASS, severity=Severity.INFO, message="L4 自動発動禁止・コア自動停止禁止 OK", file=rel)
                )

            # PL-03: L3-c forbidden in preapproved timeout list
            pl03_errors: list[str] = []
            if "oncall_timeout_preapproved_sublevels" in l3:
                preapproved = l3.get("oncall_timeout_preapproved_sublevels")
                if not isinstance(preapproved, list):
                    pl03_errors.append("levels.L3.oncall_timeout_preapproved_sublevels は配列である必要がある")
                elif any(str(x).strip().lower() == "l3-c" for x in preapproved):
                    pl03_errors.append("L3-c は不在時自動適用（oncall_timeout_preapproved_sublevels）に含めてはならない")
            sublevels = l3.get("sublevels") if isinstance(l3.get("sublevels"), dict) else {}
            if "L3-c" in sublevels:
                l3c = sublevels.get("L3-c")
                if not isinstance(l3c, dict) or l3c.get("requires_human_approval") is not True:
                    pl03_errors.append("levels.L3.sublevels.L3-c.requires_human_approval は true である必要がある")
            if manifest and manifest.feature("uses_l3_degradation"):
                for sl in ("L3-a", "L3-b", "L3-c"):
                    if sl not in sublevels or not isinstance(sublevels.get(sl), dict):
                        pl03_errors.append(f"uses_l3_degradation=true のため levels.L3.sublevels.{sl} の定義が必要である")
            if pl03_errors:
                for msg in pl03_errors:
                    findings.append(
                        Finding(
                            rule_id="PL-03",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=msg,
                            file=rel,
                            ref="docs/adr/0054-degradation-policy-and-l1-l3-triggers.md",
                        )
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-03", status=Status.PASS, severity=Severity.INFO, message="L3-c 自動適用禁止制約 OK", file=rel)
                )

            # PL-04: L1 auto-rollback guardrails
            ar = l1.get("auto_rollback") if isinstance(l1.get("auto_rollback"), dict) else {}
            pl04_errors: list[str] = []
            if ar.get("synthetic_must_not_bypass_waf") is not True:
                pl04_errors.append("levels.L1.auto_rollback.synthetic_must_not_bypass_waf は true である必要がある（I-08）")
            if ar.get("overall_403_429_spike_action") != "alert_only":
                pl04_errors.append("levels.L1.auto_rollback.overall_403_429_spike_action は 'alert_only' である必要がある")
            if pl04_errors:
                for msg in pl04_errors:
                    findings.append(
                        Finding(
                            rule_id="PL-04",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=msg,
                            file=rel,
                            ref="docs/adr/0054-degradation-policy-and-l1-l3-triggers.md",
                        )
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-04", status=Status.PASS, severity=Severity.INFO, message="L1 誤遮断自動解除ガードレール OK", file=rel)
                )

            # PL-05: Component coverage, attribute parity, and core auto_stop=false
            comps = deg.get("components") if isinstance(deg.get("components"), dict) else {}
            manifest_map = {c.name: c for c in manifest.components if c.name} if manifest else {}
            pl05_errors: list[str] = []
            for name, mcomp in manifest_map.items():
                if name not in comps:
                    pl05_errors.append(f"コンポーネント '{name}' が degradation.yaml に定義されていない")
                elif isinstance(comps[name], dict):
                    cdata = comps[name]
                    for attr in ("tier", "exposure", "owner"):
                        expected_val = getattr(mcomp, attr)
                        actual_val = cdata.get(attr)
                        if expected_val and actual_val and str(actual_val).strip() != expected_val:
                            pl05_errors.append(
                                f"コンポーネント '{name}' の {attr} が rapid-patch.yaml（{expected_val!r}）と一致しない（{actual_val!r}）"
                            )
            for cname, cdata in comps.items():
                if not isinstance(cdata, dict):
                    pl05_errors.append(f"components.{cname} がマッピングではない")
                    continue
                if cdata.get("tier") == "core" and cdata.get("auto_stop") is not False:
                    pl05_errors.append(f"core コンポーネント '{cname}' の auto_stop は false である必要がある")
                for req in ("tier", "exposure", "reason", "fallback", "owner"):
                    if not cdata.get(req):
                        pl05_errors.append(f"components.{cname}.{req} が未設定である")
            if pl05_errors:
                for msg in pl05_errors:
                    findings.append(
                        Finding(
                            rule_id="PL-05",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=msg,
                            file=rel,
                            ref="docs/admission-criteria.md#オペレーション",
                        )
                    )
            else:
                findings.append(
                    Finding(
                        rule_id="PL-05",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message=f"degradation.yaml のコンポーネント {len(comps)} 件の網羅・制約 OK",
                        file=rel,
                    )
                )

    # triage.yaml (PL-06)
    if not tri_path.is_file():
        findings.append(
            Finding(
                rule_id="PL-06",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="triage.yaml が見つからないため PL-06 をスキップした",
                file=_rel(tri_path, target_dir),
            )
        )
    else:
        rel = _rel(tri_path, target_dir)
        try:
            tri = load_yaml_file(tri_path)
        except YamlParseError as exc:
            findings.append(
                Finding(rule_id="PL-06", status=Status.FAIL, severity=Severity.ERROR, message=f"triage.yaml 解析失敗: {exc}", file=rel)
            )
            tri = None
        if isinstance(tri, dict):
            pl06_errors: list[str] = []
            exploited = tri.get("exploited") if isinstance(tri.get("exploited"), dict) else {}
            exp_trigger = exploited.get("trigger")
            if not isinstance(exp_trigger, list) or not any(isinstance(t, str) and t.strip() for t in exp_trigger):
                pl06_errors.append("exploited.trigger に 1 件以上の確かな情報源が必要である（I-10）")
            elif _contains_sns(exp_trigger):
                pl06_errors.append("exploited.trigger に SNS 系の情報源が含まれている（I-10）")
            code = exploited.get("exploit_code") if isinstance(exploited.get("exploit_code"), dict) else {}
            if _contains_sns(code.get("trigger")):
                pl06_errors.append("exploited.exploit_code.trigger に SNS 系の情報源が含まれている（I-10）")
            used = [t for v in (exp_trigger, code.get("trigger")) for t in (v if isinstance(v, list) else [v]) if isinstance(t, str)]
            listed = exploited.get("notify_only")
            notify_only = _NOTIFY_ONLY_SOURCES | {t for t in (listed if isinstance(listed, list) else []) if isinstance(t, str)}
            for source in sorted(set(used) & notify_only):
                pl06_errors.append(f"{source} は人への通知だけに使う情報源なので、自動の引き金にできない（ADR-0065）")
            for source in sorted(t for t in set(used) - notify_only - _PUBLIC_SOURCES if not _contains_sns(t)):
                findings.append(
                    Finding(rule_id="PL-06", status=Status.WARN, severity=Severity.WARN, message=f"{source} は、このツールが知っている公的機関の情報ではない。自動の引き金にできるのは、公的機関の情報だけである（ADR-0035、ADR-0065）", file=rel, ref="docs/adr/0065-exploit-code-counts-as-exploited.md")
                )
            if code.get("include") is True and not any(isinstance(t, str) and t.strip() for t in (code.get("trigger") if isinstance(code.get("trigger"), list) else [code.get("trigger")])):
                findings.append(
                    Finding(rule_id="PL-06", status=Status.WARN, severity=Severity.WARN, message="攻撃コードの公開を含めると書いてあるのに、自動の引き金（exploited.exploit_code.trigger）がない。人が入力したときしか動かない", file=rel, ref="docs/adr/0065-exploit-code-counts-as-exploited.md")
                )
            if code.get("include") is not True and not str(code.get("reason") or "").strip():
                findings.append(
                    Finding(
                        rule_id="PL-06",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message="攻撃コードの公開を「悪用が確認されている」に含めていない（E-2、推奨）。含めない場合は exploited.exploit_code.reason に理由を書く",
                        file=rel,
                        ref="docs/adr/0065-exploit-code-counts-as-exploited.md",
                    )
                )
            pl06_errors += _check_fix_contents(tri.get("fix_contents"), tri.get("exclusion"))
            excl = tri.get("exclusion") if isinstance(tri.get("exclusion"), dict) else {}
            max_days = excl.get("max_days")
            if isinstance(max_days, bool) or not isinstance(max_days, (int, float)) or not (1 <= max_days <= 30):
                pl06_errors.append(f"exclusion.max_days は 1〜30 の数値である必要がある（現在: {max_days!r}）")
            if excl.get("approval") not in ("second_person", "preapproved_policy"):
                pl06_errors.append("exclusion.approval は second_person（別の人の承認）か、担当者が 1 人の組織では preapproved_policy（前もって合意した方針）である必要がある（ADR-0068）")
            test = tri.get("test_source")
            if isinstance(test, dict):
                names = test.get("packages")
                if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() and "*" not in n for n in names):
                    pl06_errors.append("test_source.packages には、試験用の部品の名前を 1 つずつ書く。* は使わない（ADR-0067）")
            signs = tri.get("compromise_check") if isinstance(tri.get("compromise_check"), dict) else {}
            if signs.get("before_auto_resume") is not True:
                findings.append(
                    Finding(rule_id="PL-06", status=Status.WARN, severity=Severity.WARN, message="侵害の兆候を調べてから再開する設定（compromise_check.before_auto_resume: true）がない。緊急とみなす条件がそろって停止したものを自動で再開する場合は必須である", file=rel, ref="docs/adr/0067-separate-feed-import-and-check-for-compromise.md")
                )
            else:
                for key in ("on_signs", "on_unreadable"):
                    if signs.get(key) != "stay_stopped_and_page":
                        pl06_errors.append(f"compromise_check.{key} は stay_stopped_and_page である必要がある（ADR-0067）")
            if pl06_errors:
                for msg in pl06_errors:
                    findings.append(
                        Finding(rule_id="PL-06", status=Status.FAIL, severity=Severity.ERROR, message=msg, file=rel, ref="docs/ledger.md")
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-06", status=Status.PASS, severity=Severity.INFO, message="triage.yaml 制約 OK", file=rel)
                )

    # canary-defaults.yaml (PL-07)
    if not can_path.is_file():
        findings.append(
            Finding(
                rule_id="PL-07",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="canary-defaults.yaml が見つからないため PL-07 をスキップした",
                file=_rel(can_path, target_dir),
            )
        )
    else:
        rel = _rel(can_path, target_dir)
        try:
            can = load_yaml_file(can_path)
        except YamlParseError as exc:
            findings.append(
                Finding(rule_id="PL-07", status=Status.FAIL, severity=Severity.ERROR, message=f"canary-defaults.yaml 解析失敗: {exc}", file=rel)
            )
            can = None
        if isinstance(can, dict):
            pl07_errors: list[str] = []
            steps = can.get("steps")
            if (
                not isinstance(steps, list)
                or not steps
                or not all(isinstance(s, int) and not isinstance(s, bool) and 1 <= s <= 100 for s in steps)
                or steps != sorted(set(steps))
                or steps[-1] != 100
            ):
                pl07_errors.append(f"steps は 1〜100 の厳密増加整数列で末尾が 100 である必要がある（現在: {steps!r}）")
            if can.get("on_insufficient_requests") != "rollback":
                pl07_errors.append("on_insufficient_requests は 'rollback' である必要がある")
            if can.get("on_missing_metrics") != "rollback":
                pl07_errors.append("on_missing_metrics は 'rollback' である必要がある")
            watch = can.get("watch_after_switch")
            if not isinstance(watch, dict) or not _whole(watch.get("duration_seconds"), 1):
                findings.append(
                    Finding(rule_id="PL-07", status=Status.WARN, severity=Severity.WARN, message="100% に切り替えたあとの見守り（watch_after_switch）か、その長さ（duration_seconds、1 以上の整数）が決まっていない（ADR-0064）", file=rel, ref="docs/adr/0064-canary-failure-policy.md")
                )
            plan = can.get("after_second_failure")
            if isinstance(plan, dict) and not uses_schedule:
                chosen = plan.get("components") if isinstance(plan.get("components"), dict) else {}
                if "maintenance" in (plan.get("default"), *chosen.values()):
                    uses_schedule, why_schedule = True, "カナリアで外れた修正版を、メンテナンス時間に適用すると決めているのに"
            errors, warnings = _check_after_failure(plan, manifest.components if manifest else [], waived=waived)
            pl07_errors.extend(errors)
            for msg in warnings:
                findings.append(
                    Finding(rule_id="PL-07", status=Status.WARN, severity=Severity.WARN, message=msg, file=rel, ref="docs/adr/0064-canary-failure-policy.md")
                )
            if pl07_errors:
                for msg in pl07_errors:
                    findings.append(
                        Finding(rule_id="PL-07", status=Status.FAIL, severity=Severity.ERROR, message=msg, file=rel, ref="docs/delivery.md")
                    )
            else:
                findings.append(
                    Finding(rule_id="PL-07", status=Status.PASS, severity=Severity.INFO, message="canary-defaults.yaml 制約 OK", file=rel)
                )

    # maintenance.yaml (PL-08): 新旧の版を同時に動かせないコアがあるときと、カナリアで外れた修正版をメンテナンス時間に適用するときに要る
    if uses_schedule:
        path = manifest.resolve_path(target_dir, "maintenance", "policy/maintenance.yaml") if manifest else target_dir / "policy/maintenance.yaml"
        problems: list[tuple[Severity, str]] = []
        rel = _rel(path, target_dir)
        try:
            data = load_yaml_file(path) if path.is_file() else None
        except YamlParseError as exc:
            data, problems = {}, [(Severity.ERROR, f"maintenance.yaml 解析失敗: {exc}")]
        if data is None:
            problems.append((Severity.ERROR, f"{why_schedule}、メンテナンス時間の設定（policy/maintenance.yaml）がない"))
        elif not problems:
            schedule, approval, emergency = (data.get(k) if isinstance(data.get(k), dict) else {} for k in ("schedule", "approval", "emergency"))
            if not _whole(schedule.get("max_minutes"), 1):
                problems.append((Severity.ERROR, "停止の長さの上限（schedule.max_minutes、1 以上の整数）がない"))
            elif schedule["max_minutes"] > 30:
                problems.append((Severity.WARN, f"停止の長さの上限（schedule.max_minutes）が 30 分を超えている（現在: {schedule['max_minutes']}）。この長さで承認を得ているかを確かめる"))
            if emergency:
                errors, warnings = _check_emergency(emergency, manifest.components if manifest else [])
                problems += [*((Severity.ERROR, m) for m in errors), *((Severity.WARN, m) for m in warnings)]
            groups = data.get("switch_together")
            if groups is not None:
                members = [n for g in groups if isinstance(g, list) for n in g] if isinstance(groups, list) else []
                known = {c.name for c in manifest.components} if manifest else set(map(str, members))
                if not isinstance(groups, list) or any(not isinstance(g, list) or len(g) < 2 for g in groups):
                    problems.append((Severity.ERROR, "switch_together には、一緒に切り替えるコンポーネントを 2 つ以上ずつ並べる。例: [[legacy-app, legacy-worker]]"))
                elif len(set(map(str, members))) != len(members) or set(map(str, members)) - known:
                    problems.append((Severity.ERROR, "switch_together に、重複した名前か、rapid-patch.yaml にない名前がある"))
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(schedule.get("starts_at", ""))):
                problems.append((Severity.WARN, "開始の時刻（schedule.starts_at）が決まっていない"))
            if not _whole(approval.get("valid_days"), 1, 365):
                problems.append((Severity.ERROR, f"停止の承認の期限（approval.valid_days）は 1〜365 の整数である必要がある（現在: {approval.get('valid_days')!r}）"))
            elif gap := _approval_gap(approval, None):
                problems.append((Severity.WARN, f"停止の{gap}。承認がなければ停止を始めない"))
        for severity, msg in problems:
            findings.append(Finding(rule_id="PL-08", status=Status.FAIL if severity == Severity.ERROR else Status.WARN, severity=severity, message=msg, file=rel, remediation="停止の時刻と長さに承認を得てから、maintenance.yaml に書く", ref="docs/scheduled-maintenance.md"))
        if not problems:
            findings.append(Finding(rule_id="PL-08", status=Status.PASS, severity=Severity.INFO, message="メンテナンス時間の設定 OK", file=rel))

    # update-schedule.yaml (PL-09): 修正版をいつ適用するか
    path = manifest.resolve_path(target_dir, "update_schedule", "policy/update-schedule.yaml") if manifest else target_dir / "policy/update-schedule.yaml"
    rel, ref = _rel(path, target_dir), "docs/planned-updates.md"
    if not path.is_file():
        findings.append(Finding(rule_id="PL-09", status=Status.WARN, severity=Severity.WARN, message="修正版をいつ適用するかの基準（policy/update-schedule.yaml）がない。至急は待たず、そのほかは 24 時間以内で決める（ADR-0070）", file=rel, ref=ref))
        return findings
    try:
        errors, warnings = check_schedule(load_yaml_file(path))
    except YamlParseError as exc:
        errors, warnings = [f"update-schedule.yaml 解析失敗: {exc}"], []
    findings += [Finding(rule_id="PL-09", status=Status.FAIL, severity=Severity.ERROR, message=m, file=rel, ref=ref) for m in errors]
    findings += [Finding(rule_id="PL-09", status=Status.WARN, severity=Severity.WARN, message=m, file=rel, ref=ref) for m in warnings]
    if not errors and not warnings:
        findings.append(Finding(rule_id="PL-09", status=Status.PASS, severity=Severity.INFO, message="update-schedule.yaml 制約 OK", file=rel))

    return findings
