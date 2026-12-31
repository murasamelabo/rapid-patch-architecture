"""Tests for container_check (CT-01..CT-05) and workflow_check (CI-01..CI-05)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.checks.container_check import check_containers  # noqa: E402
from conformance_check.checks.workflow_check import check_workflows  # noqa: E402
from conformance_check.manifest import load_manifest  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402

GOOD_DIGEST = "sha256:" + "a" * 64
GOOD_SHA = "1" * 40


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestContainerAndWorkflowChecks(unittest.TestCase):
    def test_valid_dockerfile_and_distroless_runtime_families(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: svc
  cloud: azure
  profile: minimal
components:
  - name: node-svc
    tier: core
    exposure: public
    owner: team
    data_class: public
    runtime_family: gcr.io/distroless/nodejs22
  - name: py-svc
    tier: aux
    exposure: public
    owner: team
    data_class: public
    runtime_family: gcr.io/distroless/python3
""",
            )
            _write(
                root / "Dockerfile",
                f"""
FROM node:22-slim@{GOOD_DIGEST} AS builder
RUN apt-get update && apt-get install -y curl
COPY package.json package-lock.json ./
RUN npm ci

FROM gcr.io/distroless/nodejs22-debian12@{GOOD_DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
COPY --from=builder /app /app
USER 65532
""",
            )
            _write(root / "package.json", "{}")
            _write(root / "package-lock.json", "{}")
            findings = check_containers(root, load_manifest(mp))
            bad = [f for f in findings if f.status in (Status.FAIL, Status.WARN)]
            self.assertEqual(bad, [], msg=str(bad))

    def test_containerfile_is_checked_like_dockerfile(self) -> None:
        """名前が Containerfile でも、黙って飛ばさずに検査する。"""
        for name in ("Containerfile", "Containerfile.prod", "web.Containerfile"):
            with self.subTest(name), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                _write(root / "apps" / name, "FROM debian:12\nUSER root\n")
                findings = [f for f in check_containers(root, None) if f.status == Status.FAIL]
                self.assertTrue(any(f.rule_id == "CT-01" for f in findings), msg=str(findings))
                self.assertFalse(any(f.status == Status.SKIP and f.rule_id == "CT-01" for f in check_containers(root, None)))

    def test_bad_dockerfile_apk_options_and_missing_lockfile(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: svc
  cloud: azure
  profile: minimal
components:
  - name: a
    tier: core
    exposure: public
    owner: team
    data_class: public
    runtime_family: node-20-slim
  - name: b
    tier: aux
    exposure: public
    owner: team
    data_class: public
    runtime_family: node-22-alpine
""",
            )
            _write(
                root / "Dockerfile",
                """
FROM alpine:3.20
RUN apk --no-cache add curl
USER root
""",
            )
            _write(root / "package.json", "{}")
            findings = check_containers(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            warn_ids = {f.rule_id for f in findings if f.status == Status.WARN}
            self.assertTrue({"CT-01", "CT-02", "CT-04", "CT-05"}.issubset(failed_ids))
            self.assertTrue({"CT-03", "CT-05"}.issubset(warn_ids))

    def test_signing_must_run_in_its_own_environment(self) -> None:
        def ci04(env: str, *steps: str) -> list[Status]:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                body = "\n".join(f"      - {s}" for s in steps)
                _write(root / ".github" / "workflows" / "lane.yml", f"""
name: lane
on:
  workflow_dispatch:
jobs:
  one:
    runs-on: ubuntu-latest
    environment: {env}
    permissions:
      id-token: write
    steps:
{body}
""")
                return [f.status for f in check_workflows(root, None) if f.rule_id == "CI-04"]

        sign = 'run: cosign sign --yes "$IMAGE_DIGEST"'
        self.assertEqual(ci04("sign", sign), [Status.PASS])
        self.assertEqual(ci04("build", sign), [Status.FAIL])
        self.assertEqual(ci04("build", f"uses: actions/attest-build-provenance@{GOOD_SHA}"), [Status.FAIL])
        self.assertEqual(ci04("sign", f"uses: actions/checkout@{GOOD_SHA}", sign), [Status.FAIL])
        self.assertEqual(ci04("prod-deploy", 'run: cosign verify "$IMAGE_DIGEST"'), [Status.PASS])
        for command in ("cosign sign-blob a", "cosign attest-blob a", "cosign -d sign a", "az keyvault key sign --name k"):
            self.assertEqual(ci04("build", f"run: {command}"), [Status.FAIL], command)
        for command in ("npm ci && npm test", "git clone https://example.com/a"):
            self.assertEqual(ci04("sign", f"run: {command}", sign), [Status.FAIL], command)

    def test_valid_separated_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / ".github" / "workflows" / "security-lane.yml",
                f"""
name: security-lane
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  build:
    runs-on: ubuntu-latest
    environment: build
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - uses: docker/build-push-action@{GOOD_SHA}
  sign:
    needs: build
    runs-on: ubuntu-latest
    environment: sign
    permissions:
      id-token: write
    steps:
      - run: cosign sign --yes "$IMAGE_DIGEST"
  prod-deploy:
    needs: [build, sign]
    runs-on: ubuntu-latest
    environment: prod-deploy
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - run: |
          echo "verify @sha256: digest"
          echo "check allowed diff"
          git merge-base --is-ancestor "$RUNNING_SHA" "$PATCH_COMMIT"
          az containerapp update --name app --image "reg/app@sha256:{'b'*64}"
""",
            )
            findings = check_workflows(root, None)
            bad = [f for f in findings if f.status in (Status.FAIL, Status.WARN)]
            self.assertEqual(bad, [], msg=str(bad))

    def test_bad_workflow_catches_reusable_uses_quoted_hash_and_comment_only_ci05(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / ".github" / "workflows" / "security-patch.yml",
                """
name: security patch
on: push
permissions: write-all
jobs:
  reusable:
    uses: org/repo/.github/workflows/deploy.yml@v1
  no-env-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000
      - env:
          client_secret: "supersecret # not a comment"
        run: |
          # allowed diff merge-base @sha256: digest
          az deployment group create --template-file main.bicep
""",
            )
            findings = check_workflows(root, None)
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL and f.severity == Severity.ERROR}
            warn_ids = {f.rule_id for f in findings if f.status == Status.WARN}
            self.assertTrue({"CI-01", "CI-02", "CI-03", "CI-04"}.issubset(failed_ids))
            self.assertTrue({"CI-01", "CI-05"}.issubset(warn_ids))

    def test_security_lane_template_has_no_direct_expr_in_run(self) -> None:
        # Regression test for P1-01/P1-02/P1-06
        tpl = (TOOL_ROOT.parents[1] / "skills/rapid-patch-workload/templates/github-actions-security-lane.yml").read_text(encoding="utf-8")
        self.assertIn("concurrency:", tpl)
        self.assertIn('git merge-base --is-ancestor "$RUNNING_COMMIT" "$PATCH_COMMIT"', tpl)
        self.assertIn("Save patch commit to protected ref", tpl)
        # Ensure no ${{ ... }} appears inside run: blocks
        from conformance_check.yaml_lite import load_yaml  # noqa: E402
        wf = load_yaml(tpl)
        for job_obj in wf["jobs"].values():
            for step in job_obj.get("steps", []):
                if "run" in step:
                    self.assertNotIn("${{", step["run"], msg=f"Unsafe expr in run: {step}")

    def test_dockerfile_pkg_manager_options_and_echo_false_positive_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "Dockerfile",
                f"""
FROM gcr.io/distroless/static-debian12@{GOOD_DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
RUN apt-get -o Acquire::Check-Valid-Until=false install -y curl
RUN apk --root /mnt add curl
RUN echo "apt-get install curl"
USER 65532
""",
            )
            findings = check_containers(root, None)
            ct02_fails = [f for f in findings if f.rule_id == "CT-02" and f.status == Status.FAIL]
            self.assertEqual(len(ct02_fails), 2, msg=str(ct02_fails))

    def test_workflow_chained_echo_deploy_requires_environment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / ".github" / "workflows" / "deploy.yml",
                f"""
name: deploy
on: workflow_dispatch
permissions:
  contents: read
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - run: echo "deploying" && az containerapp update --name app --image x
""",
            )
            findings = check_workflows(root, None)
            ci04_fails = [f for f in findings if f.rule_id == "CI-04" and f.status == Status.FAIL]
            self.assertTrue(ci04_fails, msg=str(findings))

    def test_low1_single_amp_subshell_and_low3_shell_forms(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Low-3: sh -ec, subshell parens, env -u, BuildKit --mount, JSON exec form; benign echo excluded
            _write(
                root / "Dockerfile",
                f"""
FROM gcr.io/distroless/static-debian12@{GOOD_DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
RUN sh -ec "apt-get install curl"
RUN (apt-get install curl)
RUN echo "ok" && (apk add curl)
RUN env -u FOO DEBIAN_FRONTEND=noninteractive apt-get install -y curl
RUN --mount=type=cache,target=/tmp apt-get install -y curl
RUN ["/bin/sh", "-c", "apk add curl"]
RUN echo "(apt-get install curl)"
USER 65532
""",
            )
            c_findings = check_containers(root, None)
            ct02_fails = [f for f in c_findings if f.rule_id == "CT-02" and f.status == Status.FAIL]
            self.assertEqual(len(ct02_fails), 6, msg=str(ct02_fails))

            # Low-1: single & background deploy and command-substitution echo require prod-deploy environment
            _write(
                root / ".github" / "workflows" / "amp.yml",
                f"""
name: amp
on: workflow_dispatch
permissions:
  contents: read
jobs:
  bg:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - run: echo "deploying" & az containerapp update --name app --image x
  sub:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - run: echo "$(az containerapp update --name app)"
  benign:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{GOOD_SHA}
      - run: echo "hello" 2>&1
""",
            )
            w_findings = check_workflows(root, None)
            ci04_msgs = [f.message for f in w_findings if f.rule_id == "CI-04" and f.status == Status.FAIL]
            self.assertTrue(any("bg" in m for m in ci04_msgs), msg=str(ci04_msgs))
            self.assertTrue(any("sub" in m for m in ci04_msgs), msg=str(ci04_msgs))
            self.assertFalse(any("benign" in m for m in ci04_msgs), msg=str(ci04_msgs))

    def test_medium1_container_compound_seps_env_s_and_shell_end_of_opts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "Dockerfile",
                f"""
FROM gcr.io/distroless/static-debian12@{GOOD_DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
RUN ((apt-get install curl))
RUN echo ok&(apt-get install curl)
RUN echo "ok" & apt-get install curl
RUN env -S "apk add curl"
RUN env -S"apk add curl"
RUN env -S "-v apk add curl"
RUN env -S "-u FOO apt-get install -y curl"
RUN env -S "-v echo apk add curl"
RUN env --split-string="apt-get install curl"
RUN sh -ec -- "apt-get install curl"
RUN sh -ce -x "apt-get install curl"
RUN sh script.sh -c "apt-get install curl"
USER 65532
""",
            )
            c_findings = check_containers(root, None)
            ct02_fails = [f for f in c_findings if f.rule_id == "CT-02" and f.status == Status.FAIL]
            self.assertEqual(len(ct02_fails), 10, msg=str(ct02_fails))


if __name__ == "__main__":
    unittest.main()
