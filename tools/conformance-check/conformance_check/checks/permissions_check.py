"""PM-01..PM-05: Single component permission and egress matrix checks (ADR-0050, ADR-0047)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status
from ..yaml_lite import YamlParseError, load_yaml_file

FORBIDDEN_DEFAULT_IDS = {"", "default", "shared", "compute-default", "service-default", "system"}
LONG_LIVED_MARKERS = ("access_key", "admin_key", "password", "client_secret", "sa_key", "shared_key")
WILDCARD_EGRESS = {"*", "0.0.0.0/0", "::/0", "any", "internet", "all"}
STATIC_WRITE_MARKERS = ("write", "put", "delete", "upload", "owner", "contributor", "admin", "all", "readwrite")
VALID_STATIC_PREFIXES = {"app-code", "runtime-status", "static-data"}


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        v = value.strip()
        return [] if v.lower() in ("", "none") else [v]
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            s = str(item).strip()
            if s and s.lower() != "none":
                out.append(s)
        return out
    return [str(value).strip()]


def _load_matrix_entries(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = data.get("components")
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    if isinstance(raw, list):
        out: dict[str, dict[str, Any]] = {}
        for item in raw:
            if isinstance(item, dict) and item.get("name"):
                out[str(item["name"])] = item
        return out
    return {}


def _parse_static_permission(perm: str) -> tuple[str | None, str]:
    """Parse '<prefix>:<action>' where prefix must strictly match VALID_STATIC_PREFIXES."""
    if ":" not in perm:
        return None, perm.lower().strip()
    prefix, action = perm.split(":", 1)
    norm_prefix = prefix.strip().lower()
    if norm_prefix in VALID_STATIC_PREFIXES:
        return norm_prefix, action.strip().lower()
    return None, action.strip().lower()


def check_permissions(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    matrix_path = (
        manifest.resolve_path(target_dir, "permissions_matrix", "policy/permissions.yaml")
        if manifest
        else target_dir / "policy/permissions.yaml"
    )
    rel = _rel(matrix_path, target_dir)

    if not matrix_path.is_file():
        findings.append(
            Finding(
                rule_id="PM-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="単一の権限・外向き通信許可表（policy/permissions.yaml）が見つからない（ADR-0050）",
                file=rel,
                remediation="skills/rapid-patch-workload/templates/permissions.yaml を参考に作成する",
                ref="docs/adr/0050-component-permission-and-egress-matrix.md",
            )
        )
        return findings

    try:
        data = load_yaml_file(matrix_path)
    except YamlParseError as exc:
        findings.append(
            Finding(rule_id="PM-01", status=Status.FAIL, severity=Severity.ERROR, message=f"permissions.yaml 解析失敗: {exc}", file=rel)
        )
        return findings

    if not isinstance(data, dict):
        findings.append(
            Finding(rule_id="PM-01", status=Status.FAIL, severity=Severity.ERROR, message="permissions.yaml のルートがマッピングではない", file=rel)
        )
        return findings

    entries = _load_matrix_entries(data)
    manifest_roles = {c.name: c.role for c in manifest.components if isinstance(c.role, str)} if manifest else {}

    # PM-01: Coverage of all manifest components and role consistency
    missing_comps: list[str] = []
    role_mismatches: list[str] = []
    if manifest:
        for name in manifest.component_names():
            if name not in entries:
                missing_comps.append(name)
            else:
                m_role = manifest_roles.get(name, "").strip()
                raw_e_role = entries[name].get("role")
                e_role = raw_e_role.strip() if isinstance(raw_e_role, str) else ""
                if m_role and e_role and m_role != e_role:
                    role_mismatches.append(
                        f"コンポーネント '{name}' の role が rapid-patch.yaml（{m_role!r}）と permissions.yaml（{e_role!r}）で一致しない"
                    )
    if missing_comps:
        findings.append(
            Finding(
                rule_id="PM-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message=f"permissions.yaml に未定義のコンポーネントがある: {missing_comps}",
                file=rel,
                remediation="全コンポーネントを単一の許可表に宣言する（ADR-0050）",
                ref="docs/adr/0050-component-permission-and-egress-matrix.md",
            )
        )
    if role_mismatches:
        for msg in role_mismatches:
            findings.append(
                Finding(
                    rule_id="PM-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=msg,
                    file=rel,
                    remediation="rapid-patch.yaml と permissions.yaml の role を一致させる（ADR-0050）",
                    ref="docs/adr/0050-component-permission-and-egress-matrix.md",
                )
            )
    if not missing_comps and not role_mismatches and not entries:
        findings.append(
            Finding(
                rule_id="PM-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message="permissions.yaml の components が空である",
                file=rel,
            )
        )
    elif not missing_comps and not role_mismatches and entries:
        findings.append(
            Finding(
                rule_id="PM-01",
                status=Status.PASS,
                severity=Severity.INFO,
                message=f"許可表のコンポーネント網羅 OK（{len(entries)} 件）",
                file=rel,
            )
        )

    # PM-02: Dedicated runtime identity (no sharing, no defaults)
    id_owners: dict[str, list[str]] = {}
    pm02_errors: list[str] = []
    for name, entry in entries.items():
        rid = str(entry.get("runtime_identity", "") or "").strip()
        if rid.lower() in FORBIDDEN_DEFAULT_IDS:
            pm02_errors.append(f"'{name}' の runtime_identity が未設定または既定・共有 ID である: {rid!r}")
        else:
            id_owners.setdefault(rid, []).append(name)
    for rid, owners in sorted(id_owners.items()):
        if len(owners) > 1:
            pm02_errors.append(f"runtime_identity '{rid}' が複数コンポーネントで共有されている: {owners}")
    if pm02_errors:
        for msg in pm02_errors:
            findings.append(
                Finding(
                    rule_id="PM-02",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=msg,
                    file=rel,
                    remediation="コンポーネントごとに専用の実行 ID を割り当てる（ADR-0050）",
                )
            )
    else:
        findings.append(
            Finding(rule_id="PM-02", status=Status.PASS, severity=Severity.INFO, message="コンポーネント別専用実行 ID OK", file=rel)
        )

    # PM-03: No long-lived secrets in permission matrix
    pm03_errors: list[str] = []
    for name, entry in entries.items():
        for field_name in ("secret_refs", "store_queue_permissions", "static_storage_permissions"):
            for item in _as_str_list(entry.get(field_name)):
                low = item.lower()
                if any(marker in low for marker in LONG_LIVED_MARKERS):
                    pm03_errors.append(f"'{name}' の {field_name} に長期シークレットの疑いがある記述がある: {item}")
    if pm03_errors:
        for msg in pm03_errors:
            findings.append(
                Finding(
                    rule_id="PM-03",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=msg,
                    file=rel,
                    remediation="長期シークレットではなく実行 ID ベースの短命資格情報を使う（I-11）",
                )
            )
    else:
        findings.append(
            Finding(rule_id="PM-03", status=Status.PASS, severity=Severity.INFO, message="許可表内の長期シークレット記述なし", file=rel)
        )

    # PM-04: No wildcard egress and strict sandbox isolation (D-2, D-3, ADR-0024)
    pm04_errors: list[str] = []
    for name, entry in entries.items():
        egress = _as_str_list(entry.get("egress"))
        for dest in egress:
            if dest.lower() in WILDCARD_EGRESS:
                pm04_errors.append(f"'{name}' の egress にワイルドカード宛先がある: {dest}")
        role = str(manifest_roles.get(name) or entry.get("role") or "").strip()
        if role == "sandbox" or "sandbox" in name.lower():
            if egress:
                pm04_errors.append(f"サンドボックス '{name}' に外向き通信先が許可されている: {egress}")
            for field_name in ("store_queue_permissions", "secret_refs", "static_storage_permissions"):
                vals = _as_str_list(entry.get(field_name))
                if vals:
                    pm04_errors.append(
                        f"サンドボックス '{name}' の {field_name} が空ではない: {vals}（ADR-0024）"
                    )
    if pm04_errors:
        for msg in pm04_errors:
            findings.append(
                Finding(
                    rule_id="PM-04",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=msg,
                    file=rel,
                    ref="docs/adr/0024-closed-egress-and-isolation.md",
                )
            )
    else:
        findings.append(
            Finding(rule_id="PM-04", status=Status.PASS, severity=Severity.INFO, message="外向き許可リストとサンドボックス隔離 OK", file=rel)
        )

    # PM-05: Strict static storage prefix isolation (ADR-0047)
    if manifest and not manifest.feature("uses_static_storage"):
        findings.append(
            Finding(
                rule_id="PM-05",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="uses_static_storage=false のため静的ストレージ権限検査をスキップした",
                file=rel,
            )
        )
    else:
        pm05_errors: list[str] = []
        exporter_found = False
        for name, entry in entries.items():
            # Use explicit role only (no name substring spoofing)
            role = str(manifest_roles.get(name) or entry.get("role") or "").strip()
            is_exporter = role == "static-exporter"
            if is_exporter:
                exporter_found = True
            perms = _as_str_list(entry.get("static_storage_permissions"))
            for p in perms:
                prefix, action = _parse_static_permission(p)
                if prefix is None:
                    pm05_errors.append(
                        f"'{name}' の static_storage_permissions は '<prefix>:<action>' 形式（app-code / runtime-status / static-data）である必要がある: {p}"
                    )
                    continue
                is_write = any(tok in action for tok in STATIC_WRITE_MARKERS)
                if is_write:
                    if not is_exporter:
                        pm05_errors.append(
                            f"static-exporter 以外のコンポーネント '{name}'（role={role or '未指定'}）に静的ストレージ書き込み権限がある: {p}（ADR-0047）"
                        )
                    elif prefix != "static-data":
                        pm05_errors.append(
                            f"静的書き出しジョブ '{name}' に static-data 以外の書き込み権限がある: {p}（ADR-0047）"
                        )
        if manifest and manifest.feature("uses_static_export") and not exporter_found:
            pm05_errors.append("uses_static_export=true だが role=static-exporter のコンポーネントが見当たらない")
        if pm05_errors:
            for msg in pm05_errors:
                findings.append(
                    Finding(
                        rule_id="PM-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=msg,
                        file=rel,
                        ref="docs/adr/0047-isolated-static-export-job.md",
                    )
                )
        else:
            findings.append(
                Finding(rule_id="PM-05", status=Status.PASS, severity=Severity.INFO, message="静的ストレージの用途別プレフィックス分離 OK", file=rel)
            )

    return findings
