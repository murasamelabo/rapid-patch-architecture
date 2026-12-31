"""AZ-01..AZ-08: Static Azure Bicep checks with comment- and interpolation-safe lexing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status

REQUIRED_TAGS = ("service", "component", "tier", "exposure", "data-class", "owner")
TAG_VALUE_RE = re.compile(r"^[a-z0-9_-]{1,63}$")
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}\b", re.IGNORECASE)
TAGGED_TYPES = {
    "microsoft.app/containerapps",
    "microsoft.app/jobs",
    "microsoft.app/managedenvironments",
    "microsoft.containerregistry/registries",
    "microsoft.storage/storageaccounts",
    "microsoft.dbforpostgresql/flexibleservers",
    "microsoft.servicebus/namespaces",
    "microsoft.documentdb/databaseaccounts",
}
RESOURCE_DECL_RE = re.compile(
    r"\bresource\s+([A-Za-z_][A-Za-z0-9_]*)\s+'([^'@]+)@[^']+'\s*=",
)
VAR_OBJECT_RE = re.compile(r"\bvar\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{")
DIGEST_GUARD_RE = re.compile(r"\b(?:split|contains|indexOf|lastIndexOf)\s*\([^\n]*'@sha256:")
IMAGE_EXPR_RE = re.compile(r"\bimage\s*:\s*([A-Za-z_][^\n,}]*)")
IMAGE_LITERAL_RE = re.compile(r"\bimage\s*:\s*'([^']+)'")
IMAGE_TAG_SUFFIX_RE = re.compile(r":[^/@\s'\"]+$")
SUBJECT_LITERAL_RE = re.compile(r"\bsubject\s*:\s*'([^']+)'")
LIST_KEYS_RE = re.compile(r"\blistKeys\s*\(")
CONN_SECRET_RE = re.compile(r"(?:AccountKey=|Password=(?!\$\{)|SharedAccessKey=)", re.IGNORECASE)
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


@dataclass
class BicepResource:
    symbolic_name: str
    resource_type: str
    start_line: int
    code_body: str
    masked_body: str
    file_rel: str


def _lex_bicep(text: str) -> tuple[str, str]:
    """Return (code_no_comments, structural_masked) with identical lengths and newlines.

    - code_no_comments: comments replaced with spaces, string literals preserved.
    - structural_masked: comments and string interiors replaced with spaces while tracking
      nested `${ ... }` interpolations so inner quotes cannot invert masking.
    """
    code_out: list[str] = []
    mask_out: list[str] = []
    n = len(text)
    i = 0
    in_string = False
    interp_depths: list[int] = []

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_string:
            if ch == "\\" and i + 1 < n:
                pair = text[i : i + 2]
                code_out.append(pair)
                mask_out.append("  " if "\n" not in pair else " \n")
                i += 2
                continue
            if ch == "$" and nxt == "{":
                interp_depths.append(1)
                in_string = False
                code_out.append("${")
                mask_out.append("${")
                i += 2
                continue
            if ch == "'":
                in_string = False
                code_out.append("'")
                mask_out.append("'")
                i += 1
                continue
            code_out.append(ch)
            mask_out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        # Code mode (top-level or inside ${...})
        if ch == "/" and nxt == "/":
            code_out.append("  ")
            mask_out.append("  ")
            i += 2
            while i < n and text[i] != "\n":
                code_out.append(" ")
                mask_out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            code_out.append("  ")
            mask_out.append("  ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    code_out.append("  ")
                    mask_out.append("  ")
                    i += 2
                    break
                rep = "\n" if text[i] == "\n" else " "
                code_out.append(rep)
                mask_out.append(rep)
                i += 1
            continue
        if text[i : i + 3] == "'''":
            code_out.append("'''")
            mask_out.append("   ")
            i += 3
            while i < n:
                if text[i : i + 3] == "'''":
                    code_out.append("'''")
                    mask_out.append("   ")
                    i += 3
                    break
                code_out.append(text[i])
                mask_out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        if ch == "'":
            in_string = True
            code_out.append("'")
            mask_out.append("'")
            i += 1
            continue
        if interp_depths:
            if ch == "{":
                interp_depths[-1] += 1
            elif ch == "}":
                interp_depths[-1] -= 1
                if interp_depths[-1] == 0:
                    interp_depths.pop()
                    in_string = True
        code_out.append(ch)
        mask_out.append(ch)
        i += 1

    return "".join(code_out), "".join(mask_out)


def _extract_balanced(text: str, open_idx: int, open_ch: str, close_ch: str) -> int | None:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return None


def _skip_ws(text: str, pos: int) -> int:
    n = len(text)
    while pos < n and text[pos].isspace():
        pos += 1
    return pos


def _find_resource_body_open(masked: str, pos: int) -> int | None:
    """Resolve the opening '{' of a Bicep resource body after '='."""
    n = len(masked)
    pos = _skip_ws(masked, pos)
    if pos >= n:
        return None
    if masked[pos] == "{":
        return pos
    m_if = re.match(r"if\s*\(", masked[pos:])
    if m_if:
        paren_idx = pos + m_if.end() - 1
        close_paren = _extract_balanced(masked, paren_idx, "(", ")")
        if close_paren is None:
            return None
        after_if = _skip_ws(masked, close_paren + 1)
        if after_if < n and masked[after_if] == "{":
            return after_if
        return None
    if masked[pos] == "[":
        close_sq = _extract_balanced(masked, pos, "[", "]")
        if close_sq is None:
            return None
        inner_pos = _skip_ws(masked, pos + 1)
        if not re.match(r"for\b", masked[inner_pos:close_sq]):
            return None
        # Find the top-level ':' ending the for header inside [...]
        d_paren = 0
        d_sq = 0
        d_brace = 0
        colon_idx: int | None = None
        for idx in range(inner_pos, close_sq):
            ch = masked[idx]
            if ch == "(":
                d_paren += 1
            elif ch == ")":
                d_paren -= 1
            elif ch == "[":
                d_sq += 1
            elif ch == "]":
                d_sq -= 1
            elif ch == "{":
                d_brace += 1
            elif ch == "}":
                d_brace -= 1
            elif ch == ":" and d_paren == 0 and d_sq == 0 and d_brace == 0:
                colon_idx = idx
                break
        if colon_idx is None:
            return None
        after_colon = _skip_ws(masked, colon_idx + 1)
        m_loop_if = re.match(r"if\s*\(", masked[after_colon:close_sq])
        if m_loop_if:
            paren_idx = after_colon + m_loop_if.end() - 1
            close_paren = _extract_balanced(masked, paren_idx, "(", ")")
            if close_paren is None or close_paren >= close_sq:
                return None
            after_colon = _skip_ws(masked, close_paren + 1)
        if after_colon < close_sq and masked[after_colon] == "{":
            return after_colon
    return None


def _parse_resources(text: str, file_rel: str) -> tuple[list[BicepResource], dict[str, str], str, str]:
    code_no_comments, masked = _lex_bicep(text)
    resources: list[BicepResource] = []
    for m in RESOURCE_DECL_RE.finditer(code_no_comments):
        if masked[m.start() : m.start() + 8] != "resource":
            continue
        open_idx = _find_resource_body_open(masked, m.end())
        if open_idx is None or masked[open_idx] != "{":
            continue
        close_idx = _extract_balanced(masked, open_idx, "{", "}")
        if close_idx is None:
            continue
        start_line = code_no_comments.count("\n", 0, m.start()) + 1
        resources.append(
            BicepResource(
                symbolic_name=m.group(1),
                resource_type=m.group(2),
                start_line=start_line,
                code_body=code_no_comments[open_idx : close_idx + 1],
                masked_body=masked[open_idx : close_idx + 1],
                file_rel=file_rel,
            )
        )

    var_objects: dict[str, str] = {}
    for m in VAR_OBJECT_RE.finditer(masked):
        open_idx = m.end() - 1
        close_idx = _extract_balanced(masked, open_idx, "{", "}")
        if close_idx is not None:
            var_objects[m.group(1)] = code_no_comments[open_idx : close_idx + 1]
    return resources, var_objects, code_no_comments, masked


def _extract_named_block(code_body: str, masked_body: str, field_name: str) -> tuple[str, str] | None:
    pat = re.compile(rf"\b{re.escape(field_name)}\s*:\s*\{{")
    m = pat.search(masked_body)
    if not m:
        return None
    open_idx = m.end() - 1
    close_idx = _extract_balanced(masked_body, open_idx, "{", "}")
    if close_idx is None:
        return None
    return code_body[open_idx : close_idx + 1], masked_body[open_idx : close_idx + 1]


def _extract_tags_entries(
    code_body: str,
    masked_body: str,
    var_objects: dict[str, str],
) -> tuple[dict[str, str], bool, bool]:
    """Return (tag_map, found_tags_property, has_unknown_reference)."""
    inline = _extract_named_block(code_body, masked_body, "tags")
    if inline is not None:
        return _parse_tag_kv(inline[0]), True, False

    m_union = re.search(r"\btags\s*:\s*union\s*\(", masked_body)
    if m_union:
        open_paren = m_union.end() - 1
        close_paren = _extract_balanced(masked_body, open_paren, "(", ")")
        if close_paren is None:
            return {}, True, True
        args_code = code_body[open_paren + 1 : close_paren]
        args_mask = masked_body[open_paren + 1 : close_paren]
        merged: dict[str, str] = {}
        has_unknown = False
        # Split top-level comma-separated arguments respecting nested () and {}
        start = 0
        d_paren = 0
        d_brace = 0
        parts: list[tuple[str, str]] = []
        for idx, ch in enumerate(args_mask):
            if ch == "(":
                d_paren += 1
            elif ch == ")":
                d_paren -= 1
            elif ch == "{":
                d_brace += 1
            elif ch == "}":
                d_brace -= 1
            elif ch == "," and d_paren == 0 and d_brace == 0:
                parts.append((args_code[start:idx].strip(), args_mask[start:idx].strip()))
                start = idx + 1
        parts.append((args_code[start:].strip(), args_mask[start:].strip()))
        for p_code, p_mask in parts:
            if not p_code:
                continue
            if p_mask.startswith("{") and p_mask.endswith("}"):
                merged.update(_parse_tag_kv(p_code))
            elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", p_code) and p_code in var_objects:
                merged.update(_parse_tag_kv(var_objects[p_code]))
            else:
                has_unknown = True
        return merged, True, has_unknown

    m_var = re.search(r"\btags\s*:\s*([A-Za-z_][A-Za-z0-9_]*)", masked_body)
    if m_var:
        vname = m_var.group(1)
        if vname in var_objects:
            return _parse_tag_kv(var_objects[vname]), True, False
        return {}, True, True
    return {}, False, False


def _split_tag_entries(inner: str) -> list[str]:
    entries: list[str] = []
    cur: list[str] = []
    in_string = False
    interp_depths: list[int] = []
    d_paren = 0
    d_sq = 0
    d_brace = 0
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        nxt = inner[i + 1] if i + 1 < n else ""
        if in_string:
            if ch == "\\" and i + 1 < n:
                cur.append(inner[i : i + 2])
                i += 2
                continue
            if ch == "$" and nxt == "{":
                interp_depths.append(1)
                in_string = False
                cur.append("${")
                i += 2
                continue
            if ch == "'":
                in_string = False
            cur.append(ch)
            i += 1
            continue
        if ch == "'":
            in_string = True
            cur.append(ch)
            i += 1
            continue
        if interp_depths:
            if ch == "{":
                interp_depths[-1] += 1
            elif ch == "}":
                interp_depths[-1] -= 1
                if interp_depths[-1] == 0:
                    interp_depths.pop()
                    in_string = True
            cur.append(ch)
            i += 1
            continue
        if ch == "(":
            d_paren += 1
        elif ch == ")":
            d_paren -= 1
        elif ch == "[":
            d_sq += 1
        elif ch == "]":
            d_sq -= 1
        elif ch == "{":
            d_brace += 1
        elif ch == "}":
            d_brace -= 1
        elif ch in ("\n", ",") and d_paren == 0 and d_sq == 0 and d_brace == 0:
            seg = "".join(cur).strip()
            if seg:
                entries.append(seg)
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    seg = "".join(cur).strip()
    if seg:
        entries.append(seg)
    return entries


def _parse_tag_kv(block_text: str) -> dict[str, str]:
    text = block_text.strip()
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1]
    result: dict[str, str] = {}
    for entry in _split_tag_entries(text):
        s = entry.strip().rstrip(",").strip()
        m = re.match(r"^(?:'([^']+)'|([A-Za-z_][A-Za-z0-9_-]*))\s*:\s*(.+)$", s)
        if not m:
            continue
        key = m.group(1) or m.group(2)
        val = m.group(3).strip()
        result[key] = val
    return result


def _discover_bicep_files(target_dir: Path, manifest: WorkloadManifest | None) -> list[Path]:
    bicep_root = manifest.resolve_path(target_dir, "bicep_dir", "templates/azure") if manifest else target_dir / "templates/azure"
    roots = [bicep_root] if bicep_root.exists() else [target_dir]
    found: list[Path] = []
    for root in roots:
        if root.is_file() and root.suffix == ".bicep":
            found.append(root)
            continue
        for p in sorted(root.rglob("*.bicep")):
            if not p.is_file():
                continue
            rel_parts = p.relative_to(target_dir).parts if target_dir in p.parents else p.parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            found.append(p)
    return found


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def check_bicep(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    files = _discover_bicep_files(target_dir, manifest)
    if not files:
        findings.append(
            Finding(
                rule_id="AZ-01",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="Azure Bicep ファイルが見つからないため、AZ-01〜AZ-08 をスキップした",
                ref="docs/cloud-mapping.md",
            )
        )
        return findings

    identity_usage: dict[str, list[tuple[str, str, int]]] = {}
    az01_bad = az02_bad = az03_bad = az04_bad = az05_bad = az06_bad = az07_warn = az08_bad = False
    storage_seen = False
    static_storage_used = manifest.feature("uses_static_storage") if manifest else True
    private_registry_used = manifest.feature("uses_private_registry") if manifest else False

    for bf in files:
        rel = _rel(bf, target_dir)
        text = bf.read_text(encoding="utf-8")
        resources, var_objects, code_no_comments, masked = _parse_resources(text, rel)

        # AZ-05 raw secret checks against comment-stripped code
        for idx, (code_line, mask_line) in enumerate(
            zip(code_no_comments.splitlines(), masked.splitlines()), start=1
        ):
            if LIST_KEYS_RE.search(mask_line):
                az05_bad = True
                findings.append(
                    Finding(
                        rule_id="AZ-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="Bicep 内で listKeys() を使用している（長期シークレット禁止 I-11）",
                        file=rel,
                        line=idx,
                        remediation="UserAssigned マネージド ID と RBAC 割り当てへ置き換える",
                        ref="docs/adr/0050-component-permission-and-egress-matrix.md",
                    )
                )
            if CONN_SECRET_RE.search(code_line):
                az05_bad = True
                findings.append(
                    Finding(
                        rule_id="AZ-05",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="Bicep 内に接続文字列キー/パスワードの直書き疑いがある（I-11）",
                        file=rel,
                        line=idx,
                        remediation="マネージド ID 認証へ置き換える",
                    )
                )

        # AZ-07: platform/infra Bicep should not own traffic weights (segment-based check)
        rel_parts = [p.lower() for p in Path(rel).parts]
        if ("platform" in rel_parts or "infra" in rel_parts) and "app" not in rel_parts:
            for idx, mask_line in enumerate(masked.splitlines(), start=1):
                if re.search(r"\b(?:traffic\s*:|trafficWeight\b)", mask_line):
                    az07_warn = True
                    findings.append(
                        Finding(
                            rule_id="AZ-07",
                            status=Status.WARN,
                            severity=Severity.WARN,
                            message="基盤 Bicep にトラフィック配分（traffic / trafficWeight）が含まれている（ADR-0017）",
                            file=rel,
                            line=idx,
                            remediation="配分は配信制御が管理し、基盤 Bicep では上書きしない",
                            ref="docs/adr/0017-traffic-weights-owned-by-delivery.md",
                        )
                    )

        for res in resources:
            rtype = res.resource_type.lower()

            # AZ-01: Container image digest pinning (I-06) using comment-stripped code_body
            if rtype in ("microsoft.app/containerapps", "microsoft.app/jobs"):
                for m in IMAGE_EXPR_RE.finditer(res.code_body):
                    # 式で渡す場合は、同じファイルに @sha256: を確かめる処理があるかを見る
                    if DIGEST_GUARD_RE.search(code_no_comments):
                        continue
                    az01_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-01",
                            status=Status.WARN,
                            severity=Severity.WARN,
                            message=f"{res.symbolic_name}: イメージがダイジェストかを確かめる処理がない: {m.group(1).strip()[:60]}",
                            file=rel,
                            line=res.start_line + res.code_body.count("\n", 0, m.start()),
                            remediation="@sha256: を含まない指定を、テンプレートの中で失敗させる（I-06）",
                        )
                    )
                for m in IMAGE_LITERAL_RE.finditer(res.code_body):
                    img_val = m.group(1)
                    line_no = res.start_line + res.code_body.count("\n", 0, m.start())
                    if DIGEST_RE.search(img_val):
                        continue
                    if "${" in img_val:
                        tail = img_val.split("}")[-1]
                        if IMAGE_TAG_SUFFIX_RE.search(tail):
                            az01_bad = True
                            findings.append(
                                Finding(
                                    rule_id="AZ-01",
                                    status=Status.FAIL,
                                    severity=Severity.ERROR,
                                    message=f"{res.symbolic_name}: イメージ指定に @sha256: がなく固定タグが使われている: {img_val}",
                                    file=rel,
                                    line=line_no,
                                    remediation="@sha256:<64 桁 hex> 付きのダイジェスト指定にする（I-06）",
                                    ref="docs/delivery.md#不変条件を強制する場所",
                                )
                            )
                        else:
                            findings.append(
                                Finding(
                                    rule_id="AZ-01",
                                    status=Status.WARN,
                                    severity=Severity.WARN,
                                    message=f"{res.symbolic_name}: イメージ指定に変数補間が含まれ @sha256: を静的に確認できない: {img_val}",
                                    file=rel,
                                    line=line_no,
                                    remediation="呼び出し元で @sha256:<64 桁 hex> を必ず渡す",
                                )
                            )
                    else:
                        az01_bad = True
                        findings.append(
                            Finding(
                                rule_id="AZ-01",
                                status=Status.FAIL,
                                severity=Severity.ERROR,
                                message=f"{res.symbolic_name}: イメージ指定に @sha256: がない: {img_val}",
                                file=rel,
                                line=line_no,
                                remediation="@sha256:<64 桁 hex> 付きのダイジェスト指定にする（I-06）",
                                ref="docs/delivery.md#不変条件を強制する場所",
                            )
                        )

            # AZ-02: Required ledger tags (I-07)
            if rtype in TAGGED_TYPES:
                tags, has_tags_prop, has_unknown = _extract_tags_entries(res.code_body, res.masked_body, var_objects)
                if not has_tags_prop:
                    az02_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-02",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name} ({res.resource_type}): tags が未設定である（I-07）",
                            file=rel,
                            line=res.start_line,
                            remediation=f"必須 6 タグ {list(REQUIRED_TAGS)} を付与する",
                            ref="docs/admission-criteria.md#台帳タグ",
                        )
                    )
                else:
                    missing = [t for t in REQUIRED_TAGS if t not in tags]
                    if missing and has_unknown:
                        findings.append(
                            Finding(
                                rule_id="AZ-02",
                                status=Status.WARN,
                                severity=Severity.WARN,
                                message=f"{res.symbolic_name}: tags に外部パラメーター参照が含まれるため静的に全 6 キーを確認できない",
                                file=rel,
                                line=res.start_line,
                                remediation="呼び出し元で必須 6 タグを必ず渡す",
                            )
                        )
                    elif missing:
                        az02_bad = True
                        findings.append(
                            Finding(
                                rule_id="AZ-02",
                                status=Status.FAIL,
                                severity=Severity.ERROR,
                                message=f"{res.symbolic_name}: 必須台帳タグが不足している: {missing}（I-07）",
                                file=rel,
                                line=res.start_line,
                                remediation="不足しているタグを追加する",
                                ref="docs/admission-criteria.md#台帳タグ",
                            )
                        )
                    for tk, tv in tags.items():
                        if tk in REQUIRED_TAGS and tv.startswith("'") and tv.endswith("'") and "${" not in tv:
                            lit = tv[1:-1]
                            if not TAG_VALUE_RE.match(lit):
                                az02_bad = True
                                findings.append(
                                    Finding(
                                        rule_id="AZ-02",
                                        status=Status.FAIL,
                                        severity=Severity.ERROR,
                                        message=f"{res.symbolic_name}: タグ {tk} の値 {lit!r} が制約（^[a-z0-9_-]{{1,63}}$）に違反している",
                                        file=rel,
                                        line=res.start_line,
                                    )
                                )

            # AZ-03: Prevent WAF bypass (I-08)
            if rtype == "microsoft.app/containerapps":
                ingress = _extract_named_block(res.code_body, res.masked_body, "ingress")
                if ingress and re.search(r"\bexternal\s*:\s*true\b", ingress[1]):
                    ing_code, ing_mask = ingress
                    m_ip = re.search(r"\bipSecurityRestrictions\s*:\s*", ing_mask)
                    if not m_ip:
                        az03_bad = True
                        findings.append(
                            Finding(
                                rule_id="AZ-03",
                                status=Status.FAIL,
                                severity=Severity.ERROR,
                                message=f"{res.symbolic_name}: ingress.external が true だが ipSecurityRestrictions が未設定である（I-08）",
                                file=rel,
                                line=res.start_line,
                                remediation="external: false にするか、エッジ送信元のみを許可する ipSecurityRestrictions を設定する",
                                ref="docs/delivery.md#不変条件を強制する場所",
                            )
                        )
                    else:
                        rest_mask = ing_mask[m_ip.end() :]
                        if rest_mask.startswith("["):
                            open_sq = m_ip.end()
                            close_sq = _extract_balanced(ing_mask, open_sq, "[", "]")
                            if close_sq is None:
                                az03_bad = True
                            else:
                                arr_code = ing_code[open_sq + 1 : close_sq]
                                arr_mask = ing_mask[open_sq + 1 : close_sq]
                                if not arr_code.strip():
                                    az03_bad = True
                                    findings.append(
                                        Finding(
                                            rule_id="AZ-03",
                                            status=Status.FAIL,
                                            severity=Severity.ERROR,
                                            message=f"{res.symbolic_name}: ipSecurityRestrictions が空である（I-08）",
                                            file=rel,
                                            line=res.start_line,
                                        )
                                    )
                                else:
                                    elem_objects: list[tuple[str, str]] = []
                                    idx = 0
                                    while idx < len(arr_mask):
                                        if arr_mask[idx] == "{":
                                            end_obj = _extract_balanced(arr_mask, idx, "{", "}")
                                            if end_obj is None:
                                                break
                                            elem_objects.append(
                                                (arr_code[idx : end_obj + 1], arr_mask[idx : end_obj + 1])
                                            )
                                            idx = end_obj + 1
                                        else:
                                            idx += 1
                                    if not elem_objects:
                                        findings.append(
                                            Finding(
                                                rule_id="AZ-03",
                                                status=Status.WARN,
                                                severity=Severity.WARN,
                                                message=f"{res.symbolic_name}: ipSecurityRestrictions の要素が変数/式参照のため静的に検証できない",
                                                file=rel,
                                                line=res.start_line,
                                            )
                                        )
                                    else:
                                        for obj_code, obj_mask in elem_objects:
                                            has_deny = any(
                                                re.match(r"'Deny'", obj_code[am.end() :], re.IGNORECASE)
                                                for am in re.finditer(r"(?:^|[\s,{])action\s*:\s*", obj_mask)
                                            )
                                            if re.search(r"'(?:0\.0\.0\.0/0|::/0)'", obj_code) and not has_deny:
                                                az03_bad = True
                                                findings.append(
                                                    Finding(
                                                        rule_id="AZ-03",
                                                        status=Status.FAIL,
                                                        severity=Severity.ERROR,
                                                        message=f"{res.symbolic_name}: ipSecurityRestrictions に全開放（0.0.0.0/0 または ::/0）の非 Deny ルールが含まれている（I-08）",
                                                        file=rel,
                                                        line=res.start_line,
                                                    )
                                                )
                        else:
                            findings.append(
                                Finding(
                                    rule_id="AZ-03",
                                    status=Status.WARN,
                                    severity=Severity.WARN,
                                    message=f"{res.symbolic_name}: ipSecurityRestrictions が変数/パラメーター参照のため静的に検証できない",
                                    file=rel,
                                    line=res.start_line,
                                )
                            )
            if rtype == "microsoft.app/managedenvironments":
                if re.search(r"\bpublicNetworkAccess\s*:\s*'Enabled'", res.code_body, re.IGNORECASE):
                    az03_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-03",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: Container Apps 環境の publicNetworkAccess が 'Enabled' である（I-08）",
                            file=rel,
                            line=res.start_line,
                            remediation="publicNetworkAccess を 'Disabled' にする",
                        )
                    )
                elif not re.search(r"\bpublicNetworkAccess\s*:", res.masked_body):
                    findings.append(
                        Finding(
                            rule_id="AZ-03",
                            status=Status.WARN,
                            severity=Severity.WARN,
                            message=f"{res.symbolic_name}: managedEnvironments の publicNetworkAccess が明示されていない",
                            file=rel,
                            line=res.start_line,
                            remediation="publicNetworkAccess: 'Disabled' を明示する",
                        )
                    )

            # AZ-04: Registry security (ADR-0049)
            if rtype == "microsoft.containerregistry/registries":
                if re.search(r"\badminUserEnabled\s*:\s*true\b", res.masked_body):
                    az04_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-04",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: ACR の adminUserEnabled が true である（ADR-0049・I-11）",
                            file=rel,
                            line=res.start_line,
                            remediation="adminUserEnabled: false にする",
                            ref="docs/adr/0049-container-registry-access-and-private-runners.md",
                        )
                    )
                elif not re.search(r"\badminUserEnabled\s*:", res.masked_body):
                    findings.append(
                        Finding(
                            rule_id="AZ-04",
                            status=Status.WARN,
                            severity=Severity.WARN,
                            message=f"{res.symbolic_name}: ACR の adminUserEnabled が明示されていない",
                            file=rel,
                            line=res.start_line,
                            remediation="adminUserEnabled: false を明示する",
                        )
                    )
                if re.search(r"\banonymousPullEnabled\s*:\s*true\b", res.masked_body):
                    az04_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-04",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: ACR の anonymousPullEnabled が true である（ADR-0049）",
                            file=rel,
                            line=res.start_line,
                            remediation="anonymousPullEnabled: false にする",
                        )
                    )
                elif not re.search(r"\banonymousPullEnabled\s*:", res.masked_body):
                    findings.append(
                        Finding(
                            rule_id="AZ-04",
                            status=Status.WARN,
                            severity=Severity.WARN,
                            message=f"{res.symbolic_name}: ACR の anonymousPullEnabled が明示されていない",
                            file=rel,
                            line=res.start_line,
                            remediation="anonymousPullEnabled: false を明示する",
                        )
                    )
                if private_registry_used and not re.search(r"\bpublicNetworkAccess\s*:\s*'Disabled'", res.code_body, re.IGNORECASE):
                    az04_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-04",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: uses_private_registry=true だが publicNetworkAccess が 'Disabled' でない（ADR-0049）",
                            file=rel,
                            line=res.start_line,
                            remediation="publicNetworkAccess: 'Disabled' と閉域実行環境を組で設定する",
                        )
                    )

            # AZ-05: Dedicated UserAssigned identity (ADR-0050) using comment-stripped id_code
            if rtype in ("microsoft.app/containerapps", "microsoft.app/jobs"):
                ident = _extract_named_block(res.code_body, res.masked_body, "identity")
                if not ident:
                    az05_bad = True
                    findings.append(
                        Finding(
                            rule_id="AZ-05",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: identity ブロックが未設定である（ADR-0050）",
                            file=rel,
                            line=res.start_line,
                            remediation="コンポーネント専用の UserAssigned マネージド ID を割り当てる",
                        )
                    )
                else:
                    id_code, id_mask = ident
                    if not re.search(r"\btype\s*:\s*'UserAssigned'", id_code):
                        az05_bad = True
                        findings.append(
                            Finding(
                                rule_id="AZ-05",
                                status=Status.FAIL,
                                severity=Severity.ERROR,
                                message=f"{res.symbolic_name}: identity.type が 'UserAssigned' でない（ADR-0050）",
                                file=rel,
                                line=res.start_line,
                                remediation="既定/SystemAssigned ではなく専用の UserAssigned ID を使う",
                            )
                        )
                    else:
                        ua = _extract_named_block(id_code, id_mask, "userAssignedIdentities")
                        if ua:
                            for line in ua[0].splitlines():
                                s = line.strip()
                                m_key = re.match(r"^([^:{}]+?)\s*:\s*\{", s)
                                if m_key:
                                    id_key = m_key.group(1).strip()
                                    identity_usage.setdefault(id_key, []).append((res.symbolic_name, rel, res.start_line))

            # AZ-06: Static storage lockdown (ADR-0047)
            if static_storage_used and rtype == "microsoft.storage/storageaccounts":
                storage_seen = True
                for prop in ("allowBlobPublicAccess", "allowSharedKeyAccess"):
                    if re.search(rf"\b{prop}\s*:\s*true\b", res.masked_body):
                        az06_bad = True
                        findings.append(
                            Finding(
                                rule_id="AZ-06",
                                status=Status.FAIL,
                                severity=Severity.ERROR,
                                message=f"{res.symbolic_name}: {prop} が true である（ADR-0047）",
                                file=rel,
                                line=res.start_line,
                                remediation=f"{prop}: false を明示する",
                                ref="docs/adr/0047-isolated-static-export-job.md",
                            )
                        )
                    elif not re.search(rf"\b{prop}\s*:", res.masked_body):
                        findings.append(
                            Finding(
                                rule_id="AZ-06",
                                status=Status.WARN,
                                severity=Severity.WARN,
                                message=f"{res.symbolic_name}: {prop} が明示されていない",
                                file=rel,
                                line=res.start_line,
                                remediation=f"{prop}: false を明示する",
                            )
                        )

            # AZ-08: OIDC federated identity credential wildcard prohibition (ADR-0051)
            if rtype == "microsoft.managedidentity/userassignedidentities/federatedidentitycredentials":
                m_subj = SUBJECT_LITERAL_RE.search(res.code_body)
                if m_subj and "*" in m_subj.group(1):
                    az08_bad = True
                    line_no = res.start_line + res.code_body.count("\n", 0, m_subj.start())
                    findings.append(
                        Finding(
                            rule_id="AZ-08",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{res.symbolic_name}: federatedIdentityCredentials の subject にワイルドカード '*' がある: {m_subj.group(1)}",
                            file=rel,
                            line=line_no,
                            remediation="所有者 ID / リポジトリ ID と environment クレームで厳密一致させる（ADR-0051）",
                            ref="docs/adr/0051-separate-build-and-deploy-identities.md",
                        )
                    )

    for id_key, usages in sorted(identity_usage.items()):
        if len(usages) > 1:
            az05_bad = True
            names = [u[0] for u in usages]
            findings.append(
                Finding(
                    rule_id="AZ-05",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"UserAssigned ID ({id_key}) が複数コンポーネント間で共有されている: {names}（ADR-0050）",
                    file=usages[0][1],
                    line=usages[0][2],
                    remediation="コンポーネントごとに別々の UserAssigned マネージド ID を割り当てる",
                )
            )

    if not az01_bad:
        findings.append(Finding(rule_id="AZ-01", status=Status.PASS, severity=Severity.INFO, message="Bicep イメージダイジェスト指定 OK"))
    if not az02_bad:
        findings.append(Finding(rule_id="AZ-02", status=Status.PASS, severity=Severity.INFO, message="Bicep 台帳 6 タグ検査 OK"))
    if not az03_bad:
        findings.append(Finding(rule_id="AZ-03", status=Status.PASS, severity=Severity.INFO, message="Bicep WAF 迂回防止検査 OK"))
    if not az04_bad:
        findings.append(Finding(rule_id="AZ-04", status=Status.PASS, severity=Severity.INFO, message="Bicep レジストリ設定検査 OK"))
    if not az05_bad:
        findings.append(Finding(rule_id="AZ-05", status=Status.PASS, severity=Severity.INFO, message="Bicep 専用 ID・長期シークレット禁止 OK"))
    if static_storage_used:
        if not storage_seen:
            findings.append(Finding(rule_id="AZ-06", status=Status.SKIP, severity=Severity.INFO, message="静的ストレージの定義が Bicep にないため、調べていない"))
        elif not az06_bad:
            findings.append(Finding(rule_id="AZ-06", status=Status.PASS, severity=Severity.INFO, message="Bicep 静的ストレージ設定検査 OK"))
    else:
        findings.append(Finding(rule_id="AZ-06", status=Status.SKIP, severity=Severity.INFO, message="uses_static_storage=false のため AZ-06 をスキップした"))
    if not az07_warn:
        findings.append(Finding(rule_id="AZ-07", status=Status.PASS, severity=Severity.INFO, message="基盤 Bicep の配分上書き混入なし"))
    if not az08_bad:
        findings.append(Finding(rule_id="AZ-08", status=Status.PASS, severity=Severity.INFO, message="OIDC 信頼条件ワイルドカード禁止 OK"))

    return findings
