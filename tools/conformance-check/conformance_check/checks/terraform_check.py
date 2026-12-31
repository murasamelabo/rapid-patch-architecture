"""TF-01..TF-06: Static Terraform checks for Azure, AWS and Google Cloud (no cloud access, no HCL library)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status

SKIP_DIRS = {".git", ".terraform", "node_modules", "__pycache__", ".venv", "venv"}
TAGS = ("service", "component", "tier", "exposure", "data-class", "owner")
BLOCK_RE = re.compile(r'^[ \t]*(resource|variable|locals)\b(?:[ \t]+"([^"]+)")?(?:[ \t]+"([^"]+)")?[ \t]*\{', re.M)
# コンテナを動かすもの。イメージ、タグ、実行 ID を調べる
WORKLOADS = {
    "azurerm_container_app": "tags", "azurerm_container_app_job": "tags", "aws_ecs_task_definition": "tags", "aws_ecs_service": "tags",
    "google_cloud_run_v2_service": "labels", "google_cloud_run_v2_job": "labels", "google_cloud_run_v2_worker_pool": "labels",
}
SECRET_RE = re.compile(r'(?i)(AccountKey=|SharedAccessKey=|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:password|secret_key|access_key|client_secret)\s*=\s*"[^"$]{4,}")')
KEY_RESOURCES = {"aws_iam_access_key", "google_service_account_key", "azuread_application_password", "azuread_service_principal_password"}


@dataclass
class Block:
    kind: str
    type: str
    name: str
    body: str
    file: str
    line: int


def _strip_comments(text: str) -> str:
    """Blank out comments, keep strings and line numbers."""
    out, i, quoted = [], 0, False
    while i < len(text):
        c = text[i]
        if quoted:
            if c == "\\":
                out.append(text[i:i + 2])
                i += 2
                continue
            quoted = c not in '"\n'
            out.append(c)
        elif c == '"':
            quoted = True
            out.append(c)
        elif c == "#" or text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = len(text) if j < 0 else j + 2
            out.append("\n" * text.count("\n", i, j))
            i = j
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _end(text: str, start: int) -> int:
    """Index just past the brace that closes the one before start."""
    depth, i, quoted = 1, start, False
    while i < len(text) and depth:
        c = text[i]
        if c == "\\" and quoted:
            i += 1
        elif c == '"':
            quoted = not quoted
        elif not quoted:
            depth += (c == "{") - (c == "}")
        i += 1
    return i


def blocks(root: Path) -> list[Block]:
    out = []
    for path in sorted(root.rglob("*.tf")):
        if SKIP_DIRS & set(path.relative_to(root).parts):
            continue
        text = _strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        for m in BLOCK_RE.finditer(text):
            out.append(Block(m[1], m[2] or "", m[3] or "", text[m.end():_end(text, m.end()) - 1], str(path.relative_to(root)), text.count("\n", 0, m.start(1)) + 1))
    return out


def _setting(body: str, name: str) -> str | None:
    m = re.search(rf"^[ \t]*{name}[ \t]*=[ \t]*(.+?)[ \t]*$", body, re.M)
    return m[1] if m else None


def check_terraform(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    found = blocks(target_dir)
    resources = [b for b in found if b.kind == "resource"]
    if not resources:
        return [Finding(rule_id="TF-01", status=Status.SKIP, severity=Severity.INFO, message="Terraform のリソースが見つからない")]
    out: list[Finding] = []
    counts = {f"TF-0{i}": 0 for i in range(1, 7)}

    def add(rule: str, severity: Severity, message: str, b: Block, fix: str) -> None:
        counts[rule] += 1
        out.append(Finding(rule_id=rule, status=Status.FAIL if severity == Severity.ERROR else Status.WARN, severity=severity, message=message, file=b.file, line=b.line, remediation=fix))

    guarded = {b.type for b in found if b.kind == "variable" and "validation" in b.body and "sha256" in b.body}
    shared = {m[1]: m[2] for b in found if b.kind == "locals" for m in re.finditer(r"^[ \t]*(\w+)[ \t]*=[ \t]*\{(.*?)^[ \t]*\}", b.body, re.M | re.S)}
    workloads = [b for b in resources if b.type in WORKLOADS]
    for b in workloads:
        label = f"{b.type}.{b.name}"
        # TF-01: ダイジェスト（I-06）
        for m in re.finditer(r'\bimage"?[ \t]*[=:][ \t]*([^\n]+)', b.body):
            value = m[1].strip().rstrip(",")
            variables = re.findall(r"\bvar\.(\w+)", value)
            if re.search(r"@sha256:[0-9a-f]{64}", value) or (variables and set(variables) <= guarded):
                continue
            if variables or "local." in value:
                add("TF-01", Severity.WARN, f"{label} のイメージが、ダイジェストかを確かめられない: {value[:60]}", b, "変数の validation で @sha256: を必須にする（I-06）")
            else:
                add("TF-01", Severity.ERROR, f"{label} のイメージに、ダイジェストがない: {value[:60]}", b, "@sha256: のダイジェストで指定する（I-06）")
        # TF-02: 台帳タグ（I-07）
        name = WORKLOADS[b.type]
        m = re.search(rf"^[ \t]*{name}[ \t]*=[ \t]*(\{{.*?^[ \t]*\}}|[^\n]+)", b.body, re.M | re.S)
        text = (m[1] if m else "") + "".join(shared.get(x, "") for x in re.findall(r"local\.(\w+)", m[1] if m else ""))
        missing = [t for t in TAGS if not re.search(rf'["\s{{]{t}"?\s*[=:]', text)]
        if missing:
            add("TF-02", Severity.ERROR if not m or m[1].startswith("{") else Severity.WARN, f"{label} の台帳タグが足りないか、確かめられない: {', '.join(missing)}", b, "6 つのタグ（ラベル）をすべて付ける（I-07）")
    for b in resources:
        label = f"{b.type}.{b.name}"
        # TF-03: WAF を迂回する経路（I-08）
        if b.type == "azurerm_container_app_environment":
            value = _setting(b.body, "public_network_access")
            if value != '"Disabled"':
                add("TF-03", Severity.WARN if value is None else Severity.ERROR, f"{label} の公開アクセスが閉じていない", b, 'public_network_access = "Disabled" にし、エッジから閉じた接続でつなぐ（I-08）')
        if b.type == "google_cloud_run_v2_service":
            value = _setting(b.body, "ingress")
            if value not in ('"INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"', '"INGRESS_TRAFFIC_INTERNAL_ONLY"'):
                add("TF-03", Severity.ERROR if value in (None, '"INGRESS_TRAFFIC_ALL"') else Severity.WARN, f"{label} に、外部から直接届く", b, "ingress を、内部と負荷分散からだけに絞る（I-08）")
        if b.type == "aws_ecs_service" and _setting(b.body, "assign_public_ip") == "true":
            add("TF-03", Severity.ERROR, f"{label} に、公開の IP アドレスが付く", b, "assign_public_ip = false にする（I-08）")
        # TF-04: レジストリ（ADR-0049）
        if b.type == "azurerm_container_registry":
            for key in ("admin_enabled", "anonymous_pull_enabled"):
                if _setting(b.body, key) != "false":
                    add("TF-04", Severity.ERROR if _setting(b.body, key) == "true" else Severity.WARN, f"{label} の {key} を、false と明示していない", b, f"{key} = false と書く（ADR-0049）")
        if b.type == "aws_ecr_repository" and _setting(b.body, "image_tag_mutability") != '"IMMUTABLE"':
            add("TF-04", Severity.WARN, f"{label} のタグを、あとから書き換えられる", b, 'image_tag_mutability = "IMMUTABLE" にする')
        # TF-05: 長期のシークレット（I-11）
        if b.type in KEY_RESOURCES:
            add("TF-05", Severity.ERROR, f"{label} は、長期のシークレットを作る", b, "実行 ID か OIDC を使う（I-11）")
        elif SECRET_RE.search(b.body):
            add("TF-05", Severity.ERROR, f"{label} に、シークレットの値が書かれている疑いがある", b, "値を消し、実行 ID か、保管サービスへの参照に替える（I-11）")
    # TF-06: 実行 ID の共有（ADR-0050）
    fields = {"azurerm_container_app": r"identity_ids", "aws_ecs_task_definition": r"task_role_arn", "google_cloud_run_v2_service": r"service_account"}
    owners: dict[str, list[Block]] = {}
    for b in workloads:
        if b.type in fields:
            value = _setting(b.body, fields[b.type])
            if value is None:
                add("TF-06", Severity.ERROR, f"{b.type}.{b.name} に、専用の実行 ID がない", b, "コンポーネントごとに実行 ID を割り当てる（ADR-0050）")
            elif "each.key" not in value:
                owners.setdefault(value, []).append(b)
    for value, users in owners.items():
        if len(users) > 1 or re.search(r"^[ \t]*(for_each|count)\b", users[0].body, re.M):
            add("TF-06", Severity.ERROR, f"実行 ID {value[:60]} を、複数のコンポーネントで使っている", users[0], "コンポーネントごとに実行 ID を分ける（ADR-0050）")
    names = {"TF-01": "イメージのダイジェスト指定", "TF-02": "台帳タグ", "TF-03": "WAF を迂回する経路", "TF-04": "レジストリの設定", "TF-05": "長期のシークレット", "TF-06": "コンポーネントごとの実行 ID"}
    out += [Finding(rule_id=r, status=Status.PASS, severity=Severity.INFO, message=f"Terraform：{names[r]} OK") for r, n in counts.items() if n == 0 and (workloads or r not in ("TF-01", "TF-02", "TF-06"))]
    return out
