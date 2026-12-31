"""Tests for permissions_check (PM-01..PM-05) and frontend_check (FE-01..FE-03)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.checks.frontend_check import check_frontend  # noqa: E402
from conformance_check.checks.permissions_check import check_permissions  # noqa: E402
from conformance_check.manifest import load_manifest  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestPermissionsAndFrontendChecks(unittest.TestCase):
    def test_valid_permissions_with_sandbox_and_static_exporter_role(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: portal
  cloud: azure
  profile: hardened
features:
  has_ui: true
  uses_static_storage: true
  uses_static_export: true
  parses_user_files: true
components:
  - name: core-api
    tier: core
    exposure: public
    owner: core-team
    data_class: confidential
    role: api
  - name: file-sandbox
    tier: aux
    exposure: internal
    owner: media-team
    data_class: confidential
    role: sandbox
  - name: content-publisher
    tier: aux
    exposure: internal
    owner: plat-team
    data_class: public
    role: static-exporter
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
    store_queue_permissions: ["core-queue:send"]
    static_storage_permissions: []
    secret_refs: []
    egress: ["core-queue", "monitor"]
  file-sandbox:
    tier: aux
    exposure: internal
    role: sandbox
    runtime_identity: id-file-sandbox
    inbound: ["worker-internal"]
    store_queue_permissions: []
    static_storage_permissions: []
    secret_refs: []
    egress: []
  content-publisher:
    tier: aux
    exposure: internal
    role: static-exporter
    runtime_identity: id-content-publisher
    inbound: ["schedule"]
    store_queue_permissions: ["read-model:read"]
    static_storage_permissions: ["static-data:write"]
    secret_refs: []
    egress: ["read-model", "static-storage", "monitor"]
""",
            )
            findings = check_permissions(root, load_manifest(mp))
            errors = [f for f in findings if f.status == Status.FAIL and f.severity == Severity.ERROR]
            self.assertEqual(errors, [], msg=str(errors))

    def test_permissions_catches_spoofing_sandbox_secrets_and_prefix_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: portal
  cloud: azure
  profile: standard
features:
  uses_static_storage: true
  uses_static_export: true
  parses_user_files: true
components:
  - name: static-exporter-api
    tier: aux
    exposure: public
    owner: core-team
    data_class: public
    role: api
  - name: other-job
    tier: aux
    exposure: internal
    owner: plat-team
    data_class: public
    role: job
  - name: real-exporter
    tier: aux
    exposure: internal
    owner: plat-team
    data_class: public
    role: static-exporter
  - name: file-sandbox
    tier: aux
    exposure: internal
    owner: media-team
    data_class: public
    role: sandbox
  - name: missing-comp
    tier: aux
    exposure: internal
    owner: plat-team
    data_class: public
    role: worker
""",
            )
            _write(
                root / "policy" / "permissions.yaml",
                """
version: 1
components:
  static-exporter-api:
    tier: aux
    exposure: public
    role: api
    runtime_identity: shared-id
    static_storage_permissions: ["static-data:write"]
    secret_refs: ["db_password"]
    egress: ["0.0.0.0/0"]
  other-job:
    tier: aux
    exposure: internal
    role: job
    runtime_identity: id-job
    static_storage_permissions: ["app-code:write"]
    secret_refs: []
    egress: []
  real-exporter:
    tier: aux
    exposure: internal
    role: static-exporter
    runtime_identity: id-exp
    static_storage_permissions: ["bucket/app-code:write"]
    secret_refs: []
    egress: []
  file-sandbox:
    tier: aux
    exposure: internal
    role: sandbox
    runtime_identity: shared-id
    store_queue_permissions: ["postgres:read"]
    secret_refs: ["api-token"]
    egress: []
""",
            )
            findings = check_permissions(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            self.assertEqual(failed_ids, {"PM-01", "PM-02", "PM-03", "PM-04", "PM-05"})
            pm05_msgs = " ".join(f.message for f in findings if f.rule_id == "PM-05")
            self.assertIn("static-exporter-api", pm05_msgs)
            self.assertIn("other-job", pm05_msgs)
            self.assertIn("bucket/app-code:write", pm05_msgs)

    def test_frontend_skipped_when_no_ui(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: api-only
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
            findings = check_frontend(root, load_manifest(mp))
            self.assertEqual([f.status for f in findings], [Status.SKIP, Status.SKIP, Status.SKIP])

    def test_frontend_valid_nginx_add_header_and_edge_case_violations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: web
  cloud: azure
  profile: standard
features:
  has_ui: true
  has_browser_signin: true
components:
  - name: web-api
    tier: core
    exposure: public
    owner: team
    data_class: public
""",
            )
            _write(root / "frontend" / "index.html", '<script src="/assets/app.js"></script>\n')
            _write(root / "frontend" / "app.js", "console.log('clean');\n")
            _write(root / "infra" / "nginx.conf", 'add_header Content-Security-Policy "default-src \'none\'; script-src \'self\'";\n')
            ok_findings = check_frontend(root, load_manifest(mp))
            bad_ok = [f for f in ok_findings if f.status in (Status.FAIL, Status.WARN)]
            self.assertEqual(bad_ok, [], msg=str(bad_ok))

            # Edge-case violations: protocol-relative, unquoted src, property/bracket storage, script-src-elem
            _write(
                root / "frontend" / "index.html",
                """
<script src="//cdn.example.com/lib.js"></script>
<script src=https://cdn.example.com/lib2.js></script>
""",
            )
            _write(
                root / "frontend" / "app.js",
                "localStorage.access_token = 'abc';\nsessionStorage['jwt'] = 'xyz';\n",
            )
            _write(
                root / "infra" / "nginx.conf",
                'add_header Content-Security-Policy "default-src \'none\'; script-src-elem \'unsafe-inline\'";\n',
            )
            bad_findings = check_frontend(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in bad_findings if f.status == Status.FAIL}
            self.assertEqual(failed_ids, {"FE-01", "FE-02", "FE-03"})
            self.assertEqual(sum(1 for f in bad_findings if f.rule_id == "FE-01" and f.status == Status.FAIL), 2)
            self.assertEqual(sum(1 for f in bad_findings if f.rule_id == "FE-02" and f.status == Status.FAIL), 2)

    def test_permissions_role_mismatch_cannot_bypass_sandbox_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: portal
  cloud: azure
  profile: standard
features:
  uses_static_storage: false
components:
  - name: doc-parser
    tier: aux
    exposure: internal
    owner: media-team
    data_class: confidential
    role: sandbox
""",
            )
            _write(
                root / "policy" / "permissions.yaml",
                """
version: 1
components:
  doc-parser:
    tier: aux
    exposure: internal
    role: api
    runtime_identity: id-doc-parser
    store_queue_permissions: []
    static_storage_permissions: []
    secret_refs: []
    egress: ["monitor"]
""",
            )
            findings = check_permissions(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            self.assertTrue({"PM-01", "PM-04"}.issubset(failed_ids), msg=str(findings))
            self.assertFalse(any(f.rule_id == "PM-01" and f.status == Status.PASS for f in findings), msg=str(findings))
            self.assertTrue(any("一致しない" in f.message for f in findings if f.rule_id == "PM-01"))
            self.assertTrue(any("外向き通信先" in f.message for f in findings if f.rule_id == "PM-04"))


if __name__ == "__main__":
    unittest.main()
