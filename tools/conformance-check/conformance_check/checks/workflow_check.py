"""CI-01..CI-06: GitHub Actions security, SHA pinning, OIDC, digest, and environment separation checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..manifest import WorkloadManifest
from ..models import Finding, Severity, Status
from ..yaml_lite import YamlParseError, _strip_comment, load_yaml_file

SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$", re.IGNORECASE)
LONG_LIVED_SECRET_NAMES = (
    "AWS_SECRET_ACCESS_KEY",
    "AZURE_CREDENTIALS",
    "AZURE_CLIENT_SECRET",
    "ARM_CLIENT_SECRET",
    "GCP_SA_KEY",
    "GOOGLE_APPLICATION_CREDENTIALS_JSON",
    "ACR_PASSWORD",
    "DOCKER_PASSWORD",
    "REGISTRY_PASSWORD",
    "SERVICE_PRINCIPAL_SECRET",
    "DATABASE_PASSWORD",
)
SECRET_NAME_RE = re.compile(r"\b(" + "|".join(LONG_LIVED_SECRET_NAMES) + r")\b")
# 名前ではなく、使い方で見つける。パスワードや鍵でクラウドに入るコマンド
PASSWORD_LOGIN_RE = re.compile(
    r"\baz\s+login\b(?=[^\n]*\s--service-principal\b)(?=[^\n]*\s(?:-p|--password)[\s=])|"
    r"\baws\s+configure\s+set\s+aws_secret_access_key\b|"
    r"\bgcloud\s+auth\s+activate-service-account\b[^\n]*--key-file|"
    r"\bdocker\s+login\b[^\n]*\s(?:-p|--password)[\s=]"
)
SECRET_REF_RE = re.compile(r"\bsecrets\.([A-Za-z0-9_]*(?:PASSWORD|PASSWD|SECRET|ACCESS_KEY|PRIVATE_KEY|SA_KEY|CREDENTIALS)[A-Za-z0-9_]*)", re.IGNORECASE)
RUN_LOGIN_RE = re.compile(r"\baz\s+login\b|\bgcloud\s+auth\s+(?:login|activate-service-account)\b|\baws\s+sts\s+assume-role")
IMAGE_ARG_RE = re.compile(r"(?:--image[ \t=]+|\bimage=)([^\s\"']+|\"[^\"\n]*\"|'[^'\n]*')")
STATIC_CRED_RE = re.compile(
    r"(?:password|client_secret|access_key)\s*[:=]\s*(?:"
    r"['\"](?!\$\{\{)[^'\"]{8,}['\"]|"
    r"(?!['\"\$\{])[^\s#'\"]{8,}"
    r")",
    re.IGNORECASE,
)
CLOUD_LOGIN_RE = re.compile(
    r"(?:azure/login|aws-actions/configure-aws-credentials|google-github-actions/auth)",
    re.IGNORECASE,
)
IMAGE_PUSH_RE = re.compile(
    r"(?:docker/build-push-action|\bdocker\s+push\b|\baz\s+acr\s+build\b|\bbuildx\s+build\b[^\n]*--push)",
    re.IGNORECASE,
)
SIGN_RE = re.compile(
    r"\bcosign\s+(?:-\S+\s+(?:[^-\s]\S*\s+)?)*(?:sign|attest)(?:-blob)?(?:\s|$)|\bnotation\s+(?:-\S+\s+)*sign\b|"
    r"\baz\s+keyvault\s+key\s+sign\b|\baws\s+(?:kms\s+sign|signer\s+start-signing-job)\b|\bgcloud\s+kms\s+asymmetric-sign\b|"
    r"actions/attest(?:-build-provenance|-sbom)?@",
    re.IGNORECASE,
)
# sign 環境で動かしてはいけないもの。リポジトリの取得と、部品の導入や実行
CODE_RUN_RE = re.compile(
    r"\bgit\s+clone\b|\b(?:npm|pnpm|yarn)\s+(?:ci|install|i|test|run|exec|dlx)\b|\bnpx\s|\bpip3?\s+install\b|\bpytest\b|"
    r"\b(?:mvn|gradle|gradlew|make|bundle|composer)\s|\b(?:go|cargo|dotnet)\s+(?:build|test|run|install|restore)\b|\bdocker\s+(?:build|run)\b",
    re.IGNORECASE,
)
PROD_DEPLOY_RE = re.compile(
    r"(?:\bcontainerapp\s+(?:update|create|revision)\b|\becs\s+update-service\b|"
    r"\bgcloud\s+run\s+deploy\b|\bkubectl\s+apply\b|\baz\s+deployment\b|"
    r"\bterraform\s+apply\b|\bhelm\s+upgrade\b|\bdeploy-prod\b)",
    re.IGNORECASE,
)


def _discover_workflows(target_dir: Path, manifest: WorkloadManifest | None) -> list[Path]:
    explicit = manifest.resolve_path_list(target_dir, "workflows") if manifest else None
    if explicit is not None:
        return [p for p in explicit if p.is_file()]
    wf_dir = target_dir / ".github" / "workflows"
    if not wf_dir.is_dir():
        return []
    return sorted(p for p in wf_dir.iterdir() if p.is_file() and p.suffix in (".yml", ".yaml"))


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _env_name(job: dict[str, Any]) -> str | None:
    env = job.get("environment")
    if isinstance(env, str):
        return env.strip()
    if isinstance(env, dict) and isinstance(env.get("name"), str):
        return env["name"].strip()
    return None


def _split_shell_segments(line: str) -> list[str]:
    segments: list[str] = []
    cur: list[str] = []
    quote: str | None = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if quote is not None:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                cur.append(line[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            cur.append(ch)
            cur.append(line[i + 1])
            i += 2
            continue
        if line[i : i + 2] in ("&&", "||"):
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            i += 2
            continue
        if ch == "&" and (i == 0 or line[i - 1] not in (">", "<")) and (i + 1 >= n or line[i + 1] != ">"):
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            i += 1
            continue
        if ch in (";", "|"):
            seg = "".join(cur).strip()
            if seg:
                segments.append(seg)
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    seg = "".join(cur).strip()
    if seg:
        segments.append(seg)
    return segments


def _is_pure_echo(segment: str) -> bool:
    s = segment.strip()
    if not re.match(r"^echo(?:\s|$)", s):
        return False
    return "`" not in s and "$(" not in s


def _strip_run_comments_and_echo(run_script: str) -> str:
    lines: list[str] = []
    for raw in run_script.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if re.match(r"^echo(?:\s|$)", s):
            if not any(op in s for op in ("&&", "||", ";", "|", "`", "$(")) and not re.search(
                r"(?<![><])&(?!>)", s
            ):
                continue
            kept = [seg for seg in _split_shell_segments(s) if not _is_pure_echo(seg)]
            if kept:
                lines.append(" && ".join(kept))
            continue
        lines.append(raw)
    return "\n".join(lines)


def _iter_job_action_uses(job: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    job_uses = job.get("uses")
    if isinstance(job_uses, str):
        out.append(("job", job_uses.strip()))
    steps = job.get("steps")
    if isinstance(steps, list):
        for step in steps:
            if isinstance(step, dict) and isinstance(step.get("uses"), str):
                out.append(("step", step["uses"].strip()))
    return out


def _iter_job_executable_text(job: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    job_uses = job.get("uses")
    if isinstance(job_uses, str):
        out.append(("uses", job_uses))
    steps = job.get("steps")
    if not isinstance(steps, list):
        return out
    for step in steps:
        if not isinstance(step, dict):
            continue
        if isinstance(step.get("uses"), str):
            out.append(("uses", step["uses"]))
        if isinstance(step.get("run"), str):
            cleaned = _strip_run_comments_and_echo(step["run"])
            if cleaned:
                out.append(("run", cleaned))
    return out


def _iter_security_marker_text(jobs: dict[str, Any]) -> str:
    chunks: list[str] = []
    for job_obj in jobs.values():
        if not isinstance(job_obj, dict):
            continue
        steps = job_obj.get("steps")
        if not isinstance(steps, list):
            continue
        for step in steps:
            if not isinstance(step, dict):
                continue
            if isinstance(step.get("name"), str):
                chunks.append(step["name"])
            if isinstance(step.get("uses"), str):
                chunks.append(step["uses"])
            if isinstance(step.get("run"), str):
                for raw in step["run"].splitlines():
                    s = raw.strip()
                    if s and not s.startswith("#"):
                        chunks.append(s)
    return "\n".join(chunks).lower()


def _check_uses_ref(
    findings: list[Finding],
    rel: str,
    job_name: str,
    scope: str,
    uses: str,
) -> bool:
    if uses.startswith("./"):
        return False
    label = f"job '{job_name}'" if scope == "step" else f"reusable job '{job_name}'"
    if uses.startswith("docker://"):
        if not DIGEST_RE.search(uses):
            findings.append(
                Finding(
                    rule_id="CI-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"{label} の docker:// action が @sha256: で固定されていない: {uses}",
                    file=rel,
                    remediation="イメージダイジェスト（@sha256:<64 桁 hex>）で固定する",
                )
            )
            return True
        return False
    if "@" not in uses:
        findings.append(
            Finding(
                rule_id="CI-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message=f"{label} の外部 Action にコミット SHA が指定されていない: {uses}",
                file=rel,
                remediation="タグではなく 40 桁コミット SHA で固定する",
                ref="docs/adr/0051-separate-build-and-deploy-identities.md",
            )
        )
        return True
    ref_part = uses.rsplit("@", 1)[1].strip()
    if ref_part == "0" * 40:
        findings.append(
            Finding(
                rule_id="CI-01",
                status=Status.WARN,
                severity=Severity.WARN,
                message=f"{label} の外部 Action がプレースホルダー SHA（全 0）のままである: {uses}",
                file=rel,
                remediation="導入時に実際の 40 桁コミット SHA へ差し替える",
                ref="docs/adr/0051-separate-build-and-deploy-identities.md",
            )
        )
        return True
    if not SHA40_RE.match(ref_part):
        findings.append(
            Finding(
                rule_id="CI-01",
                status=Status.FAIL,
                severity=Severity.ERROR,
                message=f"{label} の外部 Action がタグまたは非 40 桁 SHA で指定されている: {uses}",
                file=rel,
                remediation="タグや短縮 SHA ではなく 40 桁フルコミット SHA で固定する",
                ref="docs/adr/0051-separate-build-and-deploy-identities.md",
            )
        )
        return True
    return False


def check_workflows(target_dir: Path, manifest: WorkloadManifest | None) -> list[Finding]:
    findings: list[Finding] = []
    workflows = _discover_workflows(target_dir, manifest)
    if not workflows:
        findings.append(
            Finding(
                rule_id="CI-01",
                status=Status.SKIP,
                severity=Severity.INFO,
                message=".github/workflows/ にワークフローが見つからないため、CI 検査をスキップした",
                ref="docs/adr/0051-separate-build-and-deploy-identities.md",
            )
        )
        return findings

    lanes = 0
    for wf in workflows:
        rel = _rel(wf, target_dir)
        raw_text = wf.read_text(encoding="utf-8")
        try:
            parsed = load_yaml_file(wf)
        except YamlParseError as exc:
            findings.append(
                Finding(
                    rule_id="CI-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message=f"ワークフロー YAML を解析できない: {exc}",
                    file=rel,
                )
            )
            continue
        if not isinstance(parsed, dict):
            findings.append(
                Finding(
                    rule_id="CI-01",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message="ワークフロー YAML のルートがマッピングではない",
                    file=rel,
                )
            )
            continue

        jobs = parsed.get("jobs") if isinstance(parsed.get("jobs"), dict) else {}
        top_perms = parsed.get("permissions")

        # CI-01: Pin external actions and reusable workflows to 40-char commit SHA
        ci01_issue = False
        for job_name, job_obj in jobs.items():
            if not isinstance(job_obj, dict):
                continue
            for scope, uses in _iter_job_action_uses(job_obj):
                if _check_uses_ref(findings, rel, str(job_name), scope, uses):
                    ci01_issue = True
        if not ci01_issue:
            findings.append(
                Finding(
                    rule_id="CI-01",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message="外部 Action の 40 桁コミット SHA 固定 OK",
                    file=rel,
                )
            )

        # CI-02: Long-lived secret references (quote-aware comment stripping)
        ci02_bad = False
        for line_no, line in enumerate(raw_text.splitlines(), start=1):
            code_part = _strip_comment(line).strip()
            if not code_part:
                continue
            if PASSWORD_LOGIN_RE.search(code_part):
                ci02_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-02",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="パスワードか鍵で、クラウドまたはレジストリにログインしている",
                        file=rel,
                        line=line_no,
                        remediation="OIDC による短命認証へ置き換え、いまの資格情報を取り消す（I-11）",
                        ref="docs/adr/0051-separate-build-and-deploy-identities.md",
                    )
                )
                continue
            m = SECRET_NAME_RE.search(code_part)
            if m:
                ci02_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-02",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"長期シークレットの可能性がある識別子を検出した: {m.group(1)}",
                        file=rel,
                        line=line_no,
                        remediation="OIDC による短命認証へ置き換える（I-11）",
                        ref="docs/adr/0051-separate-build-and-deploy-identities.md",
                    )
                )
            elif SECRET_REF_RE.search(code_part):
                ci02_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-02",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message=f"長期シークレットかもしれない名前を参照している: {SECRET_REF_RE.search(code_part).group(1)}",
                        file=rel,
                        line=line_no,
                        remediation="クラウドの認証に使っているなら、OIDC に替える（I-11）",
                    )
                )
            elif STATIC_CRED_RE.search(code_part):
                ci02_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-02",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message="認証情報のハードコードと思われる記述を検出した",
                        file=rel,
                        line=line_no,
                        remediation="長期シークレットを削除し、OIDC または短命資格情報を使う（I-11）",
                    )
                )
        if not ci02_bad:
            findings.append(
                Finding(
                    rule_id="CI-02",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message="長期シークレット参照の検出なし",
                    file=rel,
                )
            )

        # CI-03: Permissions and OIDC id-token: write
        ci03_issue = False
        if top_perms == "write-all":
            ci03_issue = True
            findings.append(
                Finding(
                    rule_id="CI-03",
                    status=Status.FAIL,
                    severity=Severity.ERROR,
                    message="ワークフロー全体で permissions: write-all が指定されている",
                    file=rel,
                    remediation="必要最小限の権限（例: contents: read, id-token: write）だけを明示する",
                )
            )
        for job_name, job_obj in jobs.items():
            if not isinstance(job_obj, dict):
                continue
            j_perms = job_obj.get("permissions")
            if j_perms == "write-all":
                ci03_issue = True
                findings.append(
                    Finding(
                        rule_id="CI-03",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' で permissions: write-all が指定されている",
                        file=rel,
                        remediation="必要最小限の権限だけを明示する",
                    )
                )
            eff_perms = j_perms if isinstance(j_perms, dict) else (top_perms if isinstance(top_perms, dict) else {})
            entries = _iter_job_executable_text(job_obj)
            uses_cloud = any((CLOUD_LOGIN_RE if kind == "uses" else RUN_LOGIN_RE).search(txt) for kind, txt in entries)
            env = _env_name(job_obj)
            if (uses_cloud or env in ("build", "sign", "prod-deploy", "infra")) and eff_perms.get("id-token") != "write":
                ci03_issue = True
                findings.append(
                    Finding(
                        rule_id="CI-03",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message=f"job '{job_name}' はクラウド認証/分離環境を使うが permissions.id-token: write が見当たらない",
                        file=rel,
                        remediation="OIDC 認証用に id-token: write をジョブ単位で明示する（I-11）",
                    )
                )
        if not ci03_issue:
            findings.append(
                Finding(
                    rule_id="CI-03",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message="permissions / OIDC 設定 OK",
                    file=rel,
                )
            )

        # CI-04: Environment separation between build, sign, and prod-deploy (ADR-0051, ADR-0066)
        ci04_bad = False
        for job_name, job_obj in jobs.items():
            if not isinstance(job_obj, dict):
                continue
            entries = _iter_job_executable_text(job_obj)
            pushes = any(IMAGE_PUSH_RE.search(txt) for _, txt in entries)
            deploys = any(PROD_DEPLOY_RE.search(txt) for _, txt in entries)
            env = _env_name(job_obj)
            if env != "sign" and any(SIGN_RE.search(txt) for _, txt in entries):
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' は、sign 環境の外で署名している（ADR-0066）",
                        file=rel,
                        remediation="署名は、ビルドの手順から触れられない environment: sign の別ジョブで行う",
                        ref="docs/adr/0066-check-fix-contents-and-isolate-signing.md",
                    )
                )
            if env == "sign" and (pushes or deploys or any((re.search(r"actions/checkout@", txt) if kind == "uses" else CODE_RUN_RE.search(txt)) for kind, txt in entries)):
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' は environment: sign だが、リポジトリの取得、部品の導入や実行、イメージの登録、本番の操作のどれかを含んでいる（ADR-0066）",
                        file=rel,
                        remediation="sign 環境では、成果物の出どころの確認と署名だけを行う",
                        ref="docs/adr/0066-check-fix-contents-and-isolate-signing.md",
                    )
                )
            if pushes and deploys:
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' にイメージビルド/プッシュと本番デプロイが混在している（ADR-0051）",
                        file=rel,
                        remediation="environment: build と environment: prod-deploy の別ジョブへ分離する",
                        ref="docs/adr/0051-separate-build-and-deploy-identities.md",
                    )
                )
            if deploys and not env:
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' は本番デプロイ操作を含むが environment が未指定である（ADR-0051）",
                        file=rel,
                        remediation="environment: prod-deploy（基盤変更なら infra）を明示する",
                    )
                )
            if env == "build" and deploys:
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' は environment: build だが本番デプロイ操作を含んでいる（ADR-0051）",
                        file=rel,
                        remediation="本番操作は environment: prod-deploy ジョブのみで行う",
                    )
                )
            if env == "prod-deploy" and pushes:
                ci04_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-04",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"job '{job_name}' は environment: prod-deploy だがレジストリへのイメージ登録を含んでいる（ADR-0051）",
                        file=rel,
                        remediation="レジストリ登録は environment: build ジョブのみで行う",
                    )
                )
        job_list = [j for j in jobs.values() if isinstance(j, dict)]
        texts = [txt for j in job_list for _, txt in _iter_job_executable_text(j)]
        if any(IMAGE_PUSH_RE.search(t) for t in texts) and any(PROD_DEPLOY_RE.search(t) for t in texts) and not any(_env_name(j) == "sign" for j in job_list):
            ci04_bad = True
            findings.append(
                Finding(
                    rule_id="CI-04",
                    status=Status.WARN,
                    severity=Severity.WARN,
                    message="登録から本番デプロイまでを行うのに、environment: sign のジョブが見当たらない（ADR-0066）",
                    file=rel,
                    remediation="署名を別の仕組みで行っているなら、ビルドの手順から触れられないことを確かめる。行っていないなら、sign 環境のジョブを足す",
                    ref="docs/adr/0066-check-fix-contents-and-isolate-signing.md",
                )
            )
        if not ci04_bad:
            findings.append(
                Finding(
                    rule_id="CI-04",
                    status=Status.PASS,
                    severity=Severity.INFO,
                    message="build / sign / prod-deploy の環境分離 OK",
                    file=rel,
                )
            )

        # CI-06: Digest pinning in deploy commands (I-06). Values from variables are left to the run-time guard
        ci06_bad = False
        for line_no, line in enumerate(raw_text.splitlines(), start=1):
            code_part = _strip_comment(line)
            if not PROD_DEPLOY_RE.search(code_part) and "--image" not in code_part:
                continue
            for m in IMAGE_ARG_RE.finditer(code_part):
                value = m.group(1).strip("\"'")
                if "$" in value.rsplit("/", 1)[-1] or DIGEST_RE.search(value):
                    continue
                ci06_bad = True
                findings.append(
                    Finding(
                        rule_id="CI-06",
                        status=Status.FAIL,
                        severity=Severity.ERROR,
                        message=f"デプロイするイメージに、ダイジェストがない: {value[:80]}",
                        file=rel,
                        line=line_no,
                        remediation="@sha256: のダイジェストで指定する（I-06）",
                        ref="docs/delivery.md#不変条件を強制する場所",
                    )
                )
        if not ci06_bad:
            findings.append(Finding(rule_id="CI-06", status=Status.PASS, severity=Severity.INFO, message="タグでのデプロイの検出なし", file=rel))

        # CI-05: Security lane guard checks (exclude pure comment lines)
        wf_name = str(parsed.get("name", ""))
        if any(tok in (wf.name + " " + wf_name).lower() for tok in ("security", "patch")):
            lanes += 1
            marker_text = _iter_security_marker_text(jobs)
            missing_markers: list[str] = []
            if not any(tok in marker_text for tok in ("@sha256:", "digest")):
                missing_markers.append("ダイジェスト検証（I-06）")
            if not any(tok in marker_text for tok in ("allowed", "diff", "差分")):
                missing_markers.append("許可差分検査（I-02）")
            if not any(tok in marker_text for tok in ("merge-base", "ancestor", "祖先")):
                missing_markers.append("祖先コミット検査（I-01/I-03）")
            if missing_markers:
                findings.append(
                    Finding(
                        rule_id="CI-05",
                        status=Status.WARN,
                        severity=Severity.WARN,
                        message=f"セキュリティレーンに次の検査記述が見当たらない: {', '.join(missing_markers)}",
                        file=rel,
                        remediation="不変条件 I-01・I-02・I-03・I-06 の検証ステップを明示する",
                        ref="docs/delivery.md#不変条件を強制する場所",
                    )
                )
            else:
                findings.append(
                    Finding(
                        rule_id="CI-05",
                        status=Status.PASS,
                        severity=Severity.INFO,
                        message="セキュリティレーンの必須検査マーカーを確認",
                        file=rel,
                    )
                )

    if not lanes:
        findings.append(
            Finding(
                rule_id="CI-05",
                status=Status.WARN,
                severity=Severity.WARN,
                message="セキュリティレーンのワークフローが見つからない。修正版を自動で適用できない",
                remediation="稼働中のコミットから再ビルドするワークフローを作り、名前に security か patch を含める",
                ref="docs/delivery.md",
            )
        )
    return findings
