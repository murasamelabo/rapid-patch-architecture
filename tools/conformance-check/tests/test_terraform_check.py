"""Tests for terraform_check (TF-01..TF-06)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conformance_check.checks.terraform_check import check_terraform  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402

TAGS = 'service = "a"\n    component = "a"\n    tier = "core"\n    exposure = "public"\n    "data-class" = "internal"\n    owner = "t"\n'
GOOD = f"""
# image = "x:latest" はコメントなので見ない
resource "google_cloud_run_v2_service" "a" {{
  ingress = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  labels = {{
    {TAGS}  }}
  template {{
    service_account = google_service_account.a.email
    containers {{
      image = "r/a@sha256:{'a' * 64}"
    }}
  }}
}}
"""


class TerraformCheck(unittest.TestCase):
    def run_on(self, text: str):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "main.tf").write_text(text, encoding="utf-8")
            return check_terraform(Path(d), None)

    def failed(self, text: str) -> set[str]:
        return {f.rule_id for f in self.run_on(text) if f.severity == Severity.ERROR}

    def test_good(self) -> None:
        self.assertEqual({f.status for f in self.run_on(GOOD)}, {Status.PASS})

    def test_each_rule_catches_its_case(self) -> None:
        for rule, old, new in (
            ("TF-01", "@sha256:" + "a" * 64, ":latest"),
            ("TF-02", '    owner = "t"\n', ""),
            ("TF-03", "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER", "INGRESS_TRAFFIC_ALL"),
            ("TF-06", "    service_account = google_service_account.a.email\n", ""),
        ):
            with self.subTest(rule):
                self.assertIn(old, GOOD)
                self.assertEqual(self.failed(GOOD.replace(old, new)), {rule})

    def test_registry_and_keys(self) -> None:
        self.assertEqual(self.failed('resource "azurerm_container_registry" "r" {\n  admin_enabled = true\n  anonymous_pull_enabled = false\n}\n'), {"TF-04"})
        self.assertEqual(self.failed('resource "google_service_account_key" "k" {\n}\n'), {"TF-05"})
        self.assertEqual(self.failed('resource "x" "k" {\n  password = "hunter22"\n}\n'), {"TF-05"})

    def test_shared_identity(self) -> None:
        self.assertEqual(self.failed(GOOD + GOOD.replace('_service" "a"', '_service" "b"')), {"TF-06"})

    def test_template_passes(self) -> None:
        template = ROOT.parents[1] / "skills/rapid-patch-iac/templates/azure-terraform"
        self.assertEqual([f.message for f in check_terraform(template, None) if f.status != Status.PASS], [])


if __name__ == "__main__":
    unittest.main()
