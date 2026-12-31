"""PL-09: 修正版をいつ適用するかの基準（update-schedule.yaml、ADR-0070）を調べる。"""

from __future__ import annotations

from typing import Any

_REVIEWED = {"github-reviewed", "go-vulndb-reviewed", "rustsec"}
_NOTIFY_ONLY = {"github-unreviewed", "go-vulndb-unreviewed", "pypa-advisory-db", "cve-record", "nvd"}
_URGENT_REASONS = ("exploited", "automatable_and_total_impact")
_CONDITIONS = {"exposure", "data_class", "handles_user_input", "attack_vector", "privileges_required", "user_interaction", "cvss_min"}
_LIMIT_HOURS = 24
# 値の決まっている条件。打ち間違えると、その基準が一度も使われない
_VALUES = {
    "exposure": {"public", "internal"},
    "handles_user_input": {True, False},
    "attack_vector": {"network", "adjacent", "local", "physical"},
    "privileges_required": {"none", "low", "high"},
    "user_interaction": {"none", "required", "passive", "active"},
}


def _number(value: Any, low: float, high: float) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and low <= value <= high


def _section(data: dict[str, Any], key: str) -> dict[str, Any]:
    return data[key] if isinstance(data.get(key), dict) else {}


def check_schedule(data: Any) -> tuple[list[str], list[str]]:
    """（誤り, 注意）の文を返す。"""
    if not isinstance(data, dict):
        return ["update-schedule.yaml の中身がない"], []
    errors: list[str] = []
    warnings: list[str] = []

    accept = _section(data, "advisory").get("accept")
    if not isinstance(accept, list) or not accept:
        errors.append("advisory.accept に、取り込んでよい勧告の掲載元が 1 件もない")
    else:
        listed = _section(data, "advisory").get("notify_only")
        notify_only = _NOTIFY_ONLY | set(map(str, listed if isinstance(listed, list) else []))
        for name in map(str, accept):
            if name in notify_only:
                errors.append(f"{name} は、公開者とは別の人の審査を経たといえないので、advisory.accept に入れられない")
            elif name not in _REVIEWED:
                warnings.append(f"{name} は、このツールが知っている掲載元ではない。公開者とは別の人が審査しているかを確かめる")

    if not _number(_section(data, "advisory").get("page_if_urgent_and_unreviewed_minutes"), 1, 60):
        errors.append("advisory.page_if_urgent_and_unreviewed_minutes は 1〜60 の数値である必要がある。至急なのに審査された勧告が出ないときに、人を呼ぶ")
    if not _section(data, "malicious_versions").get("sources"):
        warnings.append("悪意のある版の一覧（malicious_versions.sources）がない（C-1、推奨）")

    urgent = _section(data, "urgent")
    if isinstance(urgent.get("wait_hours"), bool) or urgent.get("wait_hours") != 0:
        errors.append(f"urgent.wait_hours は 0 である必要がある。至急は待たない（現在: {urgent.get('wait_hours')!r}）")
    reasons = _section(urgent, "any_of")
    for key in _URGENT_REASONS:
        if reasons.get(key) is not True:
            errors.append(f"urgent.any_of.{key} は true である必要がある。至急の条件は、すべてのワークロードに共通である")

    limit = data.get("max_wait_hours")
    if not _number(limit, 0, _LIMIT_HOURS):
        errors.append(f"max_wait_hours は 0〜{_LIMIT_HOURS} の数値である必要がある（現在: {limit!r}）")
        limit = _LIMIT_HOURS
    if not _number(data.get("otherwise_wait_hours"), 0, limit):
        errors.append(f"otherwise_wait_hours は 0〜{limit}（max_wait_hours）の数値である必要がある（現在: {data.get('otherwise_wait_hours')!r}）")

    rules = data.get("workload_rules")
    if rules is not None and (not isinstance(rules, list) or any(not isinstance(r, dict) for r in rules)):
        errors.append("workload_rules には、条件（when）と待つ時間（wait_hours）の組を並べる")
    elif not rules:
        warnings.append("ワークロードごとの基準（workload_rules）がない。至急でない修正版は、すべて otherwise_wait_hours だけ待つ")
    else:
        for i, rule in enumerate(rules, 1):
            name = f"workload_rules の {i} 番目（{rule.get('name') or '名前なし'}）"
            when = _section(rule, "when")
            if not when:
                errors.append(f"{name}に、条件（when）がない")
            elif unknown := sorted(set(map(str, when)) - _CONDITIONS):
                errors.append(f"{name}に、知らない条件がある: {'、'.join(unknown)}")
            elif set(when) == {"cvss_min"}:
                errors.append(f"{name}は、CVSS の点数だけで決めている。公開範囲や扱うデータなど、ワークロードの事情と組み合わせる")
            for key, allowed in _VALUES.items():
                if key in when and (isinstance(when[key], (list, dict)) or when[key] not in allowed):
                    errors.append(f"{name}の {key} に、使えない値がある（現在: {when[key]!r}）")
            if "cvss_min" in when and not _number(when["cvss_min"], 0, 10):
                errors.append(f"{name}の cvss_min は 0〜10 の数値である必要がある（現在: {when['cvss_min']!r}）")
            if not _number(rule.get("wait_hours"), 0, limit):
                errors.append(f"{name}の wait_hours は 0〜{limit}（max_wait_hours）の数値である必要がある（現在: {rule.get('wait_hours')!r}）")

    manual = _section(data, "manual")
    if not manual:
        warnings.append("適用予定の一覧から人が変えるときの決まり（manual）がない（C-1、推奨）")
    for key, low, high in (("notify_before_days", 1, 30), ("postpone_by_one_person_max_hours", 0, 72), ("max_days", 1, 30), ("confirm_skip_within_hours", 0, 24)):
        if manual and not _number(manual.get(key), low, high):
            errors.append(f"manual.{key} は {low}〜{high} の数値である必要がある（現在: {manual.get(key)!r}）")
    if manual and manual.get("cancel_when_urgent") is not True:
        errors.append("manual.cancel_when_urgent は true である必要がある。至急に変わったら、延期と見送りを取り消す")
    return errors, warnings
