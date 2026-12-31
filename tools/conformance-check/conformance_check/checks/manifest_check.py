"""MF-01..MF-04: Validate rapid-patch.yaml manifest schema, tags, features, and waivers."""

from __future__ import annotations

import re

from ..manifest import (
    FEATURE_KEYS,
    VALID_CLOUDS,
    VALID_EXPOSURES,
    VALID_PROFILES,
    VALID_ROLES,
    VALID_TIERS,
    WorkloadManifest,
)
from ..models import Finding, Severity, Status

TAG_VALUE_RE = re.compile(r"^[a-z0-9_-]{1,63}$")


def check_manifest(manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    if manifest is None:
        findings.append(
            Finding(
                rule_id="MF-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="rapid-patch.yaml が見つからないため、プロファイルと特性フラグを検証できない",
                remediation="skills/rapid-patch-workload/templates/rapid-patch.yaml を参考に作成する",
                ref="docs/adr/0055-adoption-levels-and-profiles.md",
            )
        )
        return findings

    src = manifest.source_path
    schema_errors: list[str] = []

    if type(manifest.version) is not int or manifest.version != 1:
        schema_errors.append(f"version は整数 1 である必要がある（現在: {manifest.version!r}）")
    if not manifest.name or not TAG_VALUE_RE.match(manifest.name):
        schema_errors.append(
            f"workload.name は英小文字・数字・'-'・'_' の 63 文字以内である必要がある（現在: {manifest.name!r}）"
        )
    if manifest.profile not in VALID_PROFILES:
        schema_errors.append(
            f"workload.profile は {VALID_PROFILES} のいずれかである必要がある（現在: {manifest.profile!r}）"
        )
    if manifest.cloud not in VALID_CLOUDS:
        schema_errors.append(
            f"workload.cloud は {VALID_CLOUDS} のいずれかである必要がある（現在: {manifest.cloud!r}）"
        )

    raw_components = manifest.raw.get("components")
    if not isinstance(raw_components, list) or (not manifest.components and not manifest.invalid_components):
        schema_errors.append("components に 1 つ以上のコンポーネント定義が必要である")
    else:
        for idx, bad_item in manifest.invalid_components:
            schema_errors.append(f"components[{idx}] がマッピングではない: {bad_item!r}")
        seen_names: set[str] = set()
        for idx, comp in enumerate(manifest.components, start=1):
            label = comp.name or f"components[{idx}]"
            if not comp.name or not TAG_VALUE_RE.match(comp.name):
                schema_errors.append(f"{label}: name が台帳タグ形式（^[a-z0-9_-]{{1,63}}$）を満たさない")
            elif comp.name in seen_names:
                schema_errors.append(f"{label}: component name が重複している")
            seen_names.add(comp.name)

            if comp.tier not in VALID_TIERS:
                schema_errors.append(f"{label}: tier は {VALID_TIERS} のいずれかである必要がある（現在: {comp.tier!r}）")
            if comp.exposure not in VALID_EXPOSURES:
                schema_errors.append(
                    f"{label}: exposure は {VALID_EXPOSURES} のいずれかである必要がある（現在: {comp.exposure!r}）"
                )
            if not comp.owner or not TAG_VALUE_RE.match(comp.owner):
                schema_errors.append(f"{label}: owner が台帳タグ形式（^[a-z0-9_-]{{1,63}}$）を満たさない")
            if not comp.data_class or not TAG_VALUE_RE.match(comp.data_class):
                schema_errors.append(
                    f"{label}: data_class が台帳タグ形式（^[a-z0-9_-]{{1,63}}$）を満たさない"
                )
            if comp.role_provided and (not isinstance(comp.role, str) or comp.role not in VALID_ROLES):
                schema_errors.append(f"{label}: role は {VALID_ROLES} のいずれかである必要がある（現在: {comp.role!r}）")

        for item in raw_components if isinstance(raw_components, list) else []:
            if isinstance(item, dict) and "versions_can_overlap" in item and not isinstance(item["versions_can_overlap"], bool):
                schema_errors.append(f"{item.get('name')}: versions_can_overlap は true か false である必要がある（現在: {item['versions_can_overlap']!r}。yes と no は文字列として読む）")

    if schema_errors:
        for err in schema_errors:
            findings.append(
                Finding(
                    rule_id="MF-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=err,
                    file=src,
                    remediation="rapid-patch.yaml のスキーマと台帳タグ形式（I-07）を修正する",
                    ref="docs/admission-criteria.md#台帳タグ",
                )
            )
    else:
        findings.append(
            Finding(
                rule_id="MF-01",
                status=Status.PASS,
                severity=Severity.INFO,
                message=f"マニフェスト基本項目・台帳タグ形式 OK（profile={manifest.profile}, components={len(manifest.components)}）",
                file=src,
                ref="docs/adr/0055-adoption-levels-and-profiles.md",
            )
        )

    # MF-02: Feature flag consistency
    flag_issues = False
    raw_features = manifest.raw.get("features")
    if isinstance(raw_features, dict):
        unknown_keys = [k for k in raw_features if k not in FEATURE_KEYS]
        non_bool_keys = [k for k, v in raw_features.items() if k in FEATURE_KEYS and not isinstance(v, bool)]
        for k in unknown_keys:
            flag_issues = True
            findings.append(
                Finding(
                    rule_id="MF-02",
                    status=Status.WARN,
                    severity=Severity.WARN,
                    message=f"未知の特性フラグ features.{k} が指定されている",
                    file=src,
                    remediation=f"有効なキーは {FEATURE_KEYS} である",
                )
            )
        for k in non_bool_keys:
            flag_issues = True
            findings.append(
                Finding(
                    rule_id="MF-02",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"features.{k} は真偽値（true / false）である必要がある",
                    file=src,
                )
            )
    elif raw_features is not None:
        flag_issues = True
        findings.append(
            Finding(
                rule_id="MF-02",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="features はマッピングである必要がある",
                file=src,
            )
        )

    if manifest.feature("uses_static_export") and not manifest.feature("uses_static_storage"):
        flag_issues = True
        findings.append(
            Finding(
                rule_id="MF-02",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="uses_static_export が true の場合は uses_static_storage も true である必要がある",
                file=src,
                ref="docs/adr/0047-isolated-static-export-job.md",
            )
        )
    if manifest.feature("has_browser_signin") and not manifest.feature("has_ui"):
        flag_issues = True
        findings.append(
            Finding(
                rule_id="MF-02",
                status=Status.WARN,
                severity=Severity.WARN,
                message="has_browser_signin が true だが has_ui が false である（意図した構成か確認する）",
                file=src,
                ref="docs/adr/0048-auth-token-handler-httponly-cookie.md",
            )
        )
    if manifest.feature("parses_user_files") and not any(c.role == "sandbox" for c in manifest.components):
        flag_issues = True
        findings.append(
            Finding(
                rule_id="MF-02",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="parses_user_files が true だが role=sandbox のコンポーネントが定義されていない（D-3）",
                file=src,
                remediation="利用者ファイル解析専用の隔離コンポーネント（role: sandbox）を定義する",
                ref="docs/adr/0024-closed-egress-and-isolation.md",
            )
        )
    if not flag_issues:
        findings.append(
            Finding(
                rule_id="MF-02",
                status=Status.PASS,
                severity=Severity.INFO,
                message="特性フラグの整合性 OK",
                file=src,
            )
        )

    # MF-03: Waivers completeness
    alone = [c.name for c in manifest.components if c.tier == "core" and not c.versions_can_overlap]
    if alone and not any(w.waiver_id == "B-4" for w in manifest.waivers):
        findings.append(
            Finding(
                rule_id="MF-03",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message=f"{'、'.join(alone)} は新旧の版を同時に動かせないと書いてあるのに、B-4 の見送りの記録がない",
                file=src,
                remediation="waivers に B-4 を足し、メンテナンス時間での自動適用で代えることを記録する",
                ref="docs/scheduled-maintenance.md",
            )
        )
    raw_waivers = manifest.raw.get("waivers")
    if raw_waivers is not None and not isinstance(raw_waivers, list):
        findings.append(
            Finding(
                rule_id="MF-03",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="waivers は配列（リスト）である必要がある",
                file=src,
            )
        )
    elif manifest.waivers or manifest.invalid_waivers:
        bad_waiver = False
        for idx, bad_item in manifest.invalid_waivers:
            bad_waiver = True
            findings.append(
                Finding(
                    rule_id="MF-03",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"waivers[{idx}] がマッピングではない: {bad_item!r}",
                    file=src,
                )
            )
        for idx, w in enumerate(manifest.waivers, start=1):
            missing = [
                field_name
                for field_name, val in (
                    ("id", w.waiver_id),
                    ("reason", w.reason),
                    ("lost_effect", w.lost_effect),
                    ("alternative", w.alternative),
                )
                if not val
            ]
            if missing:
                bad_waiver = True
                findings.append(
                    Finding(
                        rule_id="MF-03",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"waivers[{idx}] に必須項目 {missing} が不足している",
                        file=src,
                        remediation="見送り理由・失う効果・代替策をすべて非空文字列で記録する",
                        ref="docs/adr/0055-adoption-levels-and-profiles.md",
                    )
                )
        if not bad_waiver:
            findings.append(
                Finding(
                    rule_id="MF-03",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message=f"waivers {len(manifest.waivers)} 件の記載項目 OK",
                    file=src,
                )
            )
    else:
        findings.append(
            Finding(
                rule_id="MF-03",
                status=Status.PASS,
                severity=Severity.INFO,
                message="waivers なし（見送り項目なし）",
                file=src,
            )
        )

    # MF-04: Profile expectations
    if manifest.profile in ("standard", "hardened") and manifest.components:
        has_aux = any(c.tier == "aux" for c in manifest.components)
        waived_split = any(
            any(tok in (w.waiver_id + " " + w.reason).lower() for tok in ("component-split", "page-split", "a-2", "adr-0030", "補助"))
            for w in manifest.waivers
        )
        if not has_aux and not waived_split:
            findings.append(
                Finding(
                    rule_id="MF-04",
                    status=Status.WARN,
                    severity=Severity.WARN,
                    message=f"profile={manifest.profile} だが aux（補助）コンポーネントがなく、見送り記録も見当たらない",
                    file=src,
                    remediation="補助コンポーネントを分割するか、waivers に見送り理由・失う効果・代替策を記録する",
                    ref="README.md#要件レベルとプロファイル",
                )
            )
        else:
            findings.append(
                Finding(
                    rule_id="MF-04",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message=f"profile={manifest.profile} とコンポーネント構成の整合 OK",
                    file=src,
                )
            )
    else:
        findings.append(
            Finding(
                rule_id="MF-04",
                status=Status.PASS,
                severity=Severity.INFO,
                message=f"profile={manifest.profile or 'unknown'} の構成チェック OK",
                file=src,
            )
        )

    return findings
