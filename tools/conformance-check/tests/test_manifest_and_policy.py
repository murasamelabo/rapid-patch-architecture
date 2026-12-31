"""Tests for manifest_check (MF-01..MF-04), policy_check (PL-01..PL-07), and manual_checks."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOL_ROOT.parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.checks.manifest_check import check_manifest  # noqa: E402
from conformance_check.checks.policy_check import check_policies  # noqa: E402
from conformance_check.manifest import load_manifest  # noqa: E402
from conformance_check.manual_checks import generate_manual_checks  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class TestManifestAndPolicyChecks(unittest.TestCase):
    def test_valid_api_only_minimal_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mp = _write(
                Path(td) / "rapid-patch.yaml",
                """
version: 1
workload:
  name: billing-api
  cloud: azure
  profile: minimal
features:
  has_ui: false
  has_browser_signin: false
components:
  - name: api-core
    tier: core
    exposure: public
    owner: billing-team
    data_class: confidential
    role: api
""",
            )
            manifest = load_manifest(mp)
            findings = check_manifest(manifest)
            errors = [f for f in findings if f.status == Status.FAIL and f.severity == Severity.ERROR]
            self.assertEqual(errors, [])
            manual_ids = {m.item_id for m in generate_manual_checks(manifest)}
            self.assertTrue({"MC-01", "MC-16", "MC-17", "MC-20", "MC-21", "MC-22"}.issubset(manual_ids))
            self.assertNotIn("MC-08", manual_ids)

    def test_hardened_without_private_registry_excludes_mc15(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mp = _write(
                Path(td) / "rapid-patch.yaml",
                """
version: 1
workload:
  name: hardened-api
  cloud: azure
  profile: hardened
features:
  uses_private_registry: false
components:
  - name: api-core
    tier: core
    exposure: public
    owner: team
    data_class: confidential
    role: api
""",
            )
            manual_ids = {m.item_id for m in generate_manual_checks(load_manifest(mp))}
            self.assertNotIn("MC-15", manual_ids)
            self.assertIn("MC-19", manual_ids)
            self.assertIn("MC-18", manual_ids)

    def test_manifest_catches_bool_version_non_bool_flag_bad_role_and_non_dict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mp = _write(
                Path(td) / "rapid-patch.yaml",
                """
version: true
workload:
  name: BadName
  cloud: unknown
  profile: standard
features:
  has_ui: "true"
  uses_static_export: true
  uses_static_storage: false
  parses_user_files: true
components:
  - "not-a-dict"
  - name: api-core
    tier: core
    exposure: public
    owner: TeamA
    data_class: internal
    role: ""
waivers:
  - "bad-waiver"
  - id: w1
    reason: ""
    lost_effect: none
    alternative: ""
""",
            )
            findings = check_manifest(load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            self.assertTrue({"MF-01", "MF-02", "MF-03"}.issubset(failed_ids))
            # MF-02 must NOT simultaneously emit PASS when non_bool_keys failed
            mf02_statuses = {f.status for f in findings if f.rule_id == "MF-02"}
            self.assertNotIn(Status.PASS, mf02_statuses)
            warn_ids = {f.rule_id for f in findings if f.status == Status.WARN}
            self.assertIn("MF-04", warn_ids)

    def test_repo_policies_pass_pl_rules(self) -> None:
        findings = check_policies(REPO_ROOT, None)
        errors = [f for f in findings if f.status == Status.FAIL and f.severity == Severity.ERROR]
        self.assertEqual(errors, [], msg=str(errors))

    def test_policy_violations_including_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mp = _write(
                root / "rapid-patch.yaml",
                """
version: 1
workload:
  name: sample
  cloud: azure
  profile: standard
features:
  uses_l3_degradation: true
components:
  - name: core-api
    tier: core
    exposure: public
    owner: app-team
    data_class: public
    role: api
  - name: missing-aux
    tier: aux
    exposure: public
    owner: app-team
    data_class: public
    role: api
""",
            )
            _write(
                root / "policy" / "degradation.yaml",
                """
version: 1
components:
  core-api:
    tier: aux
    exposure: internal
    reason: core
    auto_stop: true
    fallback: unavailable
    owner: other-team
levels:
  L1:
    allow_sns_only: false
    triggers: []
    auto_rollback:
      synthetic_must_not_bypass_waf: false
      overall_403_429_spike_action: "rollback"
  L2:
    core_auto_stop: true
  L3:
    oncall_timeout_preapproved_sublevels: ["l3-c"]
    sublevels:
      L3-c: null
  L4:
    auto_trigger: true
escalation:
  no_response_fallback:
    auto_l4: true
    auto_stop_core: true
""",
            )
            _write(
                root / "policy" / "triage.yaml",
                """
version: 1
exploited:
  trigger: []
exclusion:
  max_days: true
""",
            )
            _write(
                root / "policy" / "canary-defaults.yaml",
                """
version: 1
steps: [50, 25]
on_insufficient_requests: proceed
on_missing_metrics: ignore
""",
            )
            findings = check_policies(root, load_manifest(mp))
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            self.assertEqual(failed_ids, {"PL-01", "PL-02", "PL-03", "PL-04", "PL-05", "PL-06", "PL-07"})
            # Attribute mismatch between rapid-patch.yaml and degradation.yaml must be reported
            pl05_msgs = " ".join(f.message for f in findings if f.rule_id == "PL-05")
            self.assertIn("tier", pl05_msgs)
            self.assertIn("owner", pl05_msgs)

    def test_manual_check_refs_exist_in_repo_docs(self) -> None:
        # Regression check for P1-04 broken anchors covering all MC-01..MC-26
        with tempfile.TemporaryDirectory() as td:
            mp = _write(
                Path(td) / "rapid-patch.yaml",
                """
version: 1
workload:
  name: full-workload
  cloud: azure
  profile: hardened
features:
  has_ui: true
  has_browser_signin: true
  uses_async_writes: true
  uses_read_models: true
  uses_static_storage: true
  uses_static_export: true
  parses_user_files: true
  uses_l3_degradation: true
  uses_private_registry: true
components:
  - name: core-api
    tier: core
    exposure: public
    owner: core-team
    data_class: confidential
    role: api
""",
            )
            full_checks = generate_manual_checks(load_manifest(mp))
            full_ids = {item.item_id for item in full_checks}
            expected_ids = {f"MC-{i:02d}" for i in range(1, 28)}
            self.assertEqual(full_ids, expected_ids)
            for checks in (generate_manual_checks(None), full_checks):
                for item in checks:
                    if not item.ref or "#" not in item.ref:
                        continue
                    rel_file, anchor = item.ref.split("#", 1)
                    doc_path = REPO_ROOT / rel_file
                    self.assertTrue(doc_path.is_file(), msg=f"Missing ref doc: {item.ref}")
                    headings = []
                    for line in doc_path.read_text(encoding="utf-8").splitlines():
                        if line.startswith("#"):
                            title = line.lstrip("#").strip().lower()
                            slug = "".join(ch for ch in title if ch.isalnum() or ch in (" ", "-", "_"))
                            slug = slug.replace(" ", "-")
                            headings.append(slug)
                    self.assertIn(anchor.lower(), headings, msg=f"Broken anchor {item.ref} (available: {headings})")

    def test_policy_rejects_null_trigger_entries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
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
levels:
  L1:
    allow_sns_only: false
    triggers: [null]
    auto_rollback:
      synthetic_must_not_bypass_waf: true
      overall_403_429_spike_action: alert_only
  L2:
    core_auto_stop: false
  L3:
    oncall_timeout_preapproved_sublevels: []
  L4:
    auto_trigger: false
escalation:
  no_response_fallback:
    auto_l4: false
    auto_stop_core: false
""",
            )
            _write(
                root / "policy" / "triage.yaml",
                """
version: 1
exploited:
  trigger: [null]
exclusion:
  max_days: 7
""",
            )
            findings = check_policies(root, None)
            failed_ids = {f.rule_id for f in findings if f.status == Status.FAIL}
            self.assertTrue({"PL-01", "PL-06"}.issubset(failed_ids), msg=str(findings))


if __name__ == "__main__":
    unittest.main()
