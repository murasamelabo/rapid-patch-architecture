"""CT-01..CT-05: Container image, Dockerfile, lockfile, and base-image family checks."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status

DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}\b", re.IGNORECASE)
FROM_RE = re.compile(r"^FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+(\S+))?", re.IGNORECASE)
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
_INSTALL_CMD_SUBCMD = {
    "apt-get": "install",
    "apt": "install",
    "yum": "install",
    "dnf": "install",
    "microdnf": "install",
    "zypper": "install",
    "apk": "add",
}
_SEP_CHARS = set(";&|()")
_SHELL_CMDS = {"sh", "bash", "ash", "dash"}
_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_ENV_VALUE_OPTS = {"-u", "--unset", "-C", "--chdir"}
_SUDO_VALUE_OPTS = {"-u", "-g", "-C", "-p", "-r", "-t"}


def _has_pkg_manager_install(inst: str, _depth: int = 0) -> bool:
    """Detect package manager install/add commands in Dockerfile RUN instructions."""
    if _depth > 8:
        return False
    m = re.match(r"^RUN\s+", inst, re.IGNORECASE)
    if not m:
        return False
    body = inst[m.end() :].strip()
    # Skip leading BuildKit options such as --mount=..., --network=..., --security=...
    while body.startswith("--"):
        parts = body.split(None, 1)
        if len(parts) < 2:
            return False
        body = parts[1].strip()
    if not body:
        return False

    segments: list[list[str]] = []
    if body.startswith("["):
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list) and all(isinstance(x, str) for x in parsed):
            segments.append(parsed)
    if not segments:
        try:
            lexer = shlex.shlex(body, posix=True, punctuation_chars=";&|()")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            tokens = body.split()
        cur: list[str] = []
        for tok in tokens:
            if tok == "\n" or (tok and all(ch in _SEP_CHARS for ch in tok)):
                if cur:
                    segments.append(cur)
                    cur = []
            else:
                cur.append(tok)
        if cur:
            segments.append(cur)

    for seg in segments:
        idx = 0
        while idx < len(seg):
            tok = seg[idx]
            base = tok.rsplit("/", 1)[-1].lower()
            if _ENV_ASSIGN_RE.match(tok):
                idx += 1
                continue
            if base == "env":
                idx += 1
                while idx < len(seg) and seg[idx].startswith("-"):
                    opt = seg[idx]
                    if opt == "--":
                        idx += 1
                        break
                    if opt in ("-S", "--split-string") and idx + 1 < len(seg):
                        if _has_pkg_manager_install("RUN env " + seg[idx + 1], _depth + 1):
                            return True
                        idx += 2
                        continue
                    if opt.startswith("--split-string="):
                        if _has_pkg_manager_install("RUN env " + opt.split("=", 1)[1], _depth + 1):
                            return True
                        idx += 1
                        continue
                    if opt.startswith("-S") and len(opt) > 2:
                        if _has_pkg_manager_install("RUN env " + opt[2:], _depth + 1):
                            return True
                        idx += 1
                        continue
                    idx += 2 if opt in _ENV_VALUE_OPTS and idx + 1 < len(seg) else 1
                continue
            if base == "sudo":
                idx += 1
                while idx < len(seg) and seg[idx].startswith("-"):
                    opt = seg[idx]
                    if opt == "--":
                        idx += 1
                        break
                    idx += 2 if opt in _SUDO_VALUE_OPTS and idx + 1 < len(seg) else 1
                continue
            if base == "command":
                idx += 1
                while idx < len(seg) and seg[idx] in ("-p", "--"):
                    opt = seg[idx]
                    idx += 1
                    if opt == "--":
                        break
                continue
            break
        if idx >= len(seg):
            continue
        cmd = seg[idx].rsplit("/", 1)[-1].lower()
        args = seg[idx + 1 :]
        if cmd in _SHELL_CMDS:
            saw_c = False
            a_idx = 0
            while a_idx < len(args):
                arg = args[a_idx]
                if arg == "--":
                    a_idx += 1
                    break
                if arg.startswith("-") and len(arg) > 1:
                    if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", arg):
                        saw_c = True
                    if arg in ("-o", "+o") and a_idx + 1 < len(args):
                        a_idx += 2
                        continue
                    a_idx += 1
                    continue
                break
            if saw_c and a_idx < len(args):
                if _has_pkg_manager_install("RUN " + args[a_idx], _depth + 1):
                    return True
        subcmd = _INSTALL_CMD_SUBCMD.get(cmd)
        if subcmd and any(a.lower() == subcmd for a in args):
            return True
    return False


# Podman などで使われる Containerfile も、同じ書式である
CONTAINER_FILE_NAMES = ("Dockerfile", "Containerfile")


def _discover_dockerfiles(target_dir: Path, manifest: WorkloadManifest | None) -> list[Path]:
    explicit = manifest.resolve_path_list(target_dir, "dockerfiles") if manifest else None
    if explicit is not None:
        return [p for p in explicit if p.is_file()]
    found: list[Path] = []
    for path in sorted(target_dir.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(target_dir).parts):
            continue
        name = path.name
        if any(name == base or name.startswith(base + ".") or name.endswith("." + base) for base in CONTAINER_FILE_NAMES):
            found.append(path)
    return found


def _parse_dockerfile_instructions(text: str) -> list[tuple[int, str]]:
    lines = text.replace("\r\n", "\n").split("\n")
    instructions: list[tuple[int, str]] = []
    buf = ""
    start_line = 0
    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not buf:
            if not stripped or stripped.startswith("#"):
                continue
            start_line = idx
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            buf += stripped
            instructions.append((start_line, buf.strip()))
            buf = ""
    if buf.strip():
        instructions.append((start_line, buf.strip()))
    return instructions


def _runtime_lang_prefix(runtime_family: str) -> str:
    # Extract language name from the final path segment (e.g. gcr.io/distroless/nodejs22 -> nodejs).
    last_segment = runtime_family.strip().lower().split("/")[-1]
    return re.split(r"[:\-_\s0-9]", last_segment, maxsplit=1)[0]


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def check_containers(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    dockerfiles = _discover_dockerfiles(target_dir, manifest)
    if not dockerfiles:
        findings.append(
            Finding(
                rule_id="CT-01",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="Dockerfile も Containerfile も見つからないため、コンテナ検査（CT-01〜CT-04）をスキップした",
                ref="docs/admission-criteria.md#デプロイ基盤",
            )
        )
    else:
        for df in dockerfiles:
            rel = _rel(df, target_dir)
            text = df.read_text(encoding="utf-8")
            insts = _parse_dockerfile_instructions(text)
            stages: list[tuple[str | None, list[tuple[int, str]]]] = []
            stage_aliases: set[str] = set()
            ct01_bad = False

            for line_no, inst in insts:
                m = FROM_RE.match(inst)
                if m:
                    image, alias = m.group(1), m.group(2)
                    stages.append((alias.lower() if alias else None, [(line_no, inst)]))
                    if image.lower() != "scratch" and image.lower() not in stage_aliases:
                        if not DIGEST_RE.search(image):
                            ct01_bad = True
                            findings.append(
                                Finding(
                                    rule_id="CT-01",
                                    status=Status.FAIL,
                                    severity=Severity.ERROR,
                                    message=f"FROM のベースイメージが @sha256: ダイジェストで固定されていない: {image}",
                                    file=rel,
                                    line=line_no,
                                    remediation="ベースイメージに @sha256:<64 桁 hex> を付与する（I-06・A-4）",
                                    ref="docs/admission-criteria.md#デプロイ基盤",
                                )
                            )
                    if alias:
                        stage_aliases.add(alias.lower())
                elif stages:
                    stages[-1][1].append((line_no, inst))

            if not ct01_bad:
                findings.append(
                    Finding(
                        rule_id="CT-01",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message="すべての FROM が @sha256: ダイジェストで固定されている",
                        file=rel,
                    )
                )

            if not stages:
                continue
            final_stage = stages[-1][1]

            # CT-02: No package manager installs in final runtime stage
            ct02_bad = False
            for line_no, inst in final_stage:
                if inst.upper().startswith("RUN ") and _has_pkg_manager_install(inst):
                    ct02_bad = True
                    findings.append(
                        Finding(
                            rule_id="CT-02",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message="最終ステージでパッケージマネージャーによる追加導入を行っている（最小イメージ方針 A-4）",
                            file=rel,
                            line=line_no,
                            remediation="ビルドステージで依存導入を完結させ、最終ステージはシェル・パッケージマネージャーなしの最小ベースへ成果物のみコピーする",
                            ref="docs/admission-criteria.md#デプロイ基盤",
                        )
                    )
            if not ct02_bad:
                findings.append(
                    Finding(
                        rule_id="CT-02",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message="最終ステージでのパッケージ追加導入なし",
                        file=rel,
                    )
                )

            # CT-03: Non-root USER in final stage
            user_val: str | None = None
            user_line: int | None = None
            for line_no, inst in final_stage:
                if inst.upper().startswith("USER "):
                    user_val = inst[5:].strip().split(":")[0]
                    user_line = line_no
            if user_val is None or user_val.lower() in ("root", "0"):
                findings.append(
                    Finding(
                        rule_id="CT-03",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message="最終ステージで非 root の USER が指定されていない",
                        file=rel,
                        line=user_line,
                        remediation="非 root ユーザー（例: USER nonroot または UID 65532）を指定する",
                    )
                )
            else:
                findings.append(
                    Finding(
                        rule_id="CT-03",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message=f"最終ステージで非 root USER（{user_val}）を指定済み",
                        file=rel,
                    )
                )

            # CT-04: OCI revision label
            has_revision_label = any(
                inst.upper().startswith("LABEL ") and "org.opencontainers.image.revision" in inst
                for _, inst in final_stage
            )
            if not has_revision_label:
                findings.append(
                    Finding(
                        rule_id="CT-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="最終ステージに org.opencontainers.image.revision ラベルがない（I-01 逆引きに必須）",
                        file=rel,
                        remediation="ARG GIT_SHA と LABEL org.opencontainers.image.revision=$GIT_SHA を最終ステージに追加する",
                        ref="docs/admission-criteria.md#デプロイ基盤",
                    )
                )
            else:
                findings.append(
                    Finding(
                        rule_id="CT-04",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message="org.opencontainers.image.revision ラベルを確認",
                        file=rel,
                    )
                )

    # CT-05: Lockfiles and runtime family consistency
    lock_rules = [
        ("package.json", ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock")),
        ("pyproject.toml", ("uv.lock", "poetry.lock", "Pipfile.lock", "requirements.lock")),
        ("go.mod", ("go.sum",)),
        ("Cargo.toml", ("Cargo.lock",)),
    ]
    missing_locks = False
    checked_manifests = 0
    for path in sorted(target_dir.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(target_dir).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        for dep_file, valid_locks in lock_rules:
            if path.name == dep_file:
                checked_manifests += 1
                parent = path.parent
                if not any((parent / lk).exists() for lk in valid_locks):
                    missing_locks = True
                    findings.append(
                        Finding(
                            rule_id="CT-05",
                            status=Status.FAIL,
                            severity=Severity.ERROR,
                            message=f"{dep_file} に対応するロックファイル（{', '.join(valid_locks)}）がない（A-5）",
                            file=_rel(path, target_dir),
                            remediation="推移的な依存も含めてロックファイルを生成・コミットする",
                            ref="docs/admission-criteria.md#ビルドとテスト",
                        )
                    )
    if manifest:
        lang_families: dict[str, set[str]] = {}
        for comp in manifest.components:
            if comp.runtime_family:
                prefix = _runtime_lang_prefix(comp.runtime_family)
                if prefix:
                    lang_families.setdefault(prefix, set()).add(comp.runtime_family)
        for prefix, families in sorted(lang_families.items()):
            if len(families) > 1:
                findings.append(
                    Finding(
                        rule_id="CT-05",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message=f"同一言語（{prefix}）で複数のベース系列が混在している: {sorted(families)}",
                        file=manifest.source_path,
                        remediation="A-4 に従い言語ごとに 1 系列のベースイメージへ統一する",
                        ref="docs/admission-criteria.md#デプロイ基盤",
                    )
                )
    if checked_manifests > 0 and not missing_locks:
        findings.append(
            Finding(
                rule_id="CT-05",
                status=Status.PASS,
                severity=Severity.INFO,
                message=f"依存マニフェスト {checked_manifests} 件のロックファイルを確認",
            )
        )
    elif checked_manifests == 0 and not (manifest and any(c.runtime_family for c in manifest.components)):
        findings.append(
            Finding(
                rule_id="CT-05",
                status=Status.SKIP,
                severity=Severity.INFO,
                message="依存マニフェストが見つからないため、ロックファイル検査をスキップした",
            )
        )

    return findings
