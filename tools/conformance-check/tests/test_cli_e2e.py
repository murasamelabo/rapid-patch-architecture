"""End-to-end CLI tests for check.py static and probe commands."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
CHECK_PY = TOOL_ROOT / "check.py"
DIGEST = "sha256:" + "d" * 64
SHA40 = "2" * 40


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class _SimpleHealthHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


class TestCliE2E(unittest.TestCase):
    def test_api_only_minimal_passes_and_excludes_ui_manual_checks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: api-svc
  cloud: aws
  profile: minimal
features:
  has_ui: false
  has_browser_signin: false
components:
  - name: core-api
    tier: core
    exposure: public
    owner: core-team
    data_class: public
    role: api
""",
            )
            _write(
                root / "Dockerfile",
                f"""
FROM gcr.io/distroless/static-debian12@{DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
USER 65532
""",
            )
            _write(
                root / "policy" / "permissions.yaml",
                """
version: 1
components:
  core-api:
    tier: core
    exposure: public
    role: api
    runtime_identity: id-core-api
    inbound: ["edge:/api/*"]
    store_queue_permissions: []
    static_storage_permissions: []
    secret_refs: []
    egress: ["monitor"]
""",
            )
            _write(
                root / "policy" / "degradation.yaml",
                """
version: 1
components:
  core-api:
    tier: core
    exposure: public
    reason: main api
    auto_stop: false
    fallback: unavailable
    owner: core-team
levels:
  L1:
    allow_sns_only: false
    triggers: ["official_exploited_list"]
    auto_rollback:
      synthetic_must_not_bypass_waf: true
      overall_403_429_spike_action: alert_only
  L2:
    core_auto_stop: false
  L3:
    oncall_timeout_preapproved_sublevels: []
    sublevels:
      L3-c:
        requires_human_approval: true
  L4:
    auto_trigger: false
escalation:
  no_response_fallback:
    auto_l4: false
    auto_stop_core: false
""",
            )
            out_json = root / "report.json"
            proc = subprocess.run(
                [sys.executable, str(CHECK_PY), "static", str(root), "--format", "json", "--output", str(out_json)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + out_json.read_text(encoding="utf-8"))
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["summary"]["error"], 0)
            manual_ids = {m["item_id"] for m in data["manual_checks"]}
            self.assertNotIn("MC-08", manual_ids)
            self.assertNotIn("MC-09", manual_ids)
            self.assertTrue({"MC-16", "MC-17"}.issubset(manual_ids))

    def test_standard_ui_with_bicep_passes_markdown_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: web-app
  cloud: azure
  profile: standard
features:
  has_ui: true
  has_browser_signin: false
  uses_static_storage: true
components:
  - name: core-api
    tier: core
    exposure: public
    owner: core-team
    data_class: public
    role: api
  - name: aux-api
    tier: aux
    exposure: public
    owner: aux-team
    data_class: public
    role: api
""",
            )
            _write(
                root / "Dockerfile",
                f"""
FROM gcr.io/distroless/nodejs22-debian12@{DIGEST}
ARG GIT_SHA
LABEL org.opencontainers.image.revision=$GIT_SHA
USER 65532
""",
            )
            _write(
                root / ".github" / "workflows" / "security-lane.yml",
                f"""
name: security-lane
on: workflow_dispatch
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
      - uses: actions/checkout@{SHA40}
      - run: echo build
  prod-deploy:
    needs: build
    runs-on: ubuntu-latest
    environment: prod-deploy
    permissions:
      contents: read
      id-token: write
    steps:
      - run: echo "verify @sha256: digest allowed diff merge-base"
""",
            )
            _write(
                root / "frontend" / "index.html",
                '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'self\'">',
            )
            _write(
                root / "policy" / "permissions.yaml",
                """
version: 1
components:
  core-api:
    tier: core
    exposure: public
    role: api
    runtime_identity: id-core-api
    static_storage_permissions: []
    secret_refs: []
    egress: ["monitor"]
  aux-api:
    tier: aux
    exposure: public
    role: api
    runtime_identity: id-aux-api
    static_storage_permissions: []
    secret_refs: []
    egress: ["monitor"]
""",
            )
            _write(
                root / "policy" / "degradation.yaml",
                """
version: 1
components:
  core-api:
    tier: core
    exposure: public
    reason: core
    auto_stop: false
    fallback: unavailable
    owner: core-team
  aux-api:
    tier: aux
    exposure: public
    reason: aux
    auto_stop: true
    fallback: cached
    owner: aux-team
levels:
  L1:
    allow_sns_only: false
    triggers: ["official_exploited_list"]
    auto_rollback:
      synthetic_must_not_bypass_waf: true
      overall_403_429_spike_action: alert_only
  L2:
    core_auto_stop: false
  L3:
    oncall_timeout_preapproved_sublevels: []
    sublevels:
      L3-c:
        requires_human_approval: true
  L4:
    auto_trigger: false
escalation:
  no_response_fallback:
    auto_l4: false
    auto_stop_core: false
""",
            )
            _write(root / "policy" / "update-schedule.yaml", (CHECK_PY.parents[2] / "policy/update-schedule.yaml").read_text(encoding="utf-8"))
            _write(
                root / "templates" / "azure" / "app" / "main.bicep",
                f"""
var commonTags = {{
  service: 'web-app'
  component: 'core-api'
  tier: 'core'
  exposure: 'public'
  'data-class': 'public'
  owner: 'core-team'
}}
resource coreApp 'Microsoft.App/containerApps@2024-03-01' = {{
  name: 'core-api'
  tags: commonTags
  identity: {{
    type: 'UserAssigned'
    userAssignedIdentities: {{
      'id-core': {{}}
    }}
  }}
  properties: {{
    template: {{
      containers: [
        {{
          name: 'core-api'
          image: 'acr.azurecr.io/core@{DIGEST}'
        }}
      ]
    }}
  }}
}}
""",
            )
            proc = subprocess.run(
                [sys.executable, str(CHECK_PY), "static", str(root), "--format", "markdown", "--strict-warnings"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("# 準拠検証レポート", proc.stdout)
            self.assertIn("MC-08", proc.stdout)

    def test_strict_warnings_and_exit_code_2_errors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Explicit missing --manifest returns exit code 2 on both static and probe
            p_static_missing = subprocess.run(
                [sys.executable, str(CHECK_PY), "static", str(root), "--manifest", "nope.yaml"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_static_missing.returncode, 2)

            p_probe_missing = subprocess.run(
                [sys.executable, str(CHECK_PY), "probe", "--config", str(root / "missing.yaml")],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_probe_missing.returncode, 2)

            valid_cfg = _write(root / "valid_probe.yaml", "health_urls: []\n")
            p_probe_missing_manifest = subprocess.run(
                [
                    sys.executable,
                    str(CHECK_PY),
                    "probe",
                    "--config",
                    str(valid_cfg),
                    "--manifest",
                    "missing.yaml",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_probe_missing_manifest.returncode, 2)

            bad_yaml = _write(root / "bad.yaml", "a: \"unclosed\n")
            p_bad_yaml = subprocess.run(
                [sys.executable, str(CHECK_PY), "probe", "--config", str(bad_yaml)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_bad_yaml.returncode, 2)

    def test_probe_subcommand_and_manifest_relative_to_config(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _SimpleHealthHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                _write(
                    root / "rapid-patch.yaml",
                    """
version: 1
workload:
  name: probe-app
  cloud: azure
  profile: minimal
features:
  has_ui: false
components:
  - name: api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
                )
                cfg = _write(
                    root / "probe.yaml",
                    f"health_urls:\n  - http://127.0.0.1:{port}/health\n",
                )
                proc = subprocess.run(
                    [sys.executable, str(CHECK_PY), "probe", "--config", str(cfg), "--manifest", "rapid-patch.yaml", "--format", "json"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
                data = json.loads(proc.stdout)
                self.assertEqual(data["mode"], "probe")
                self.assertEqual(data["summary"]["error"], 0)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_violations_return_exit_code_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            proc = subprocess.run(
                [sys.executable, str(CHECK_PY), "static", str(root), "--format", "json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            data = json.loads(proc.stdout)
            self.assertGreater(data["summary"]["error"], 0)


if __name__ == "__main__":
    unittest.main()
