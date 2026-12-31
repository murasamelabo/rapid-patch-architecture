"""Cases that an earlier version of the checks let through."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conformance_check.checks.bicep_check import check_bicep  # noqa: E402
from conformance_check.checks.policy_check import check_policies  # noqa: E402
from conformance_check.checks.workflow_check import check_workflows  # noqa: E402
from conformance_check.manifest import load_manifest  # noqa: E402
from conformance_check.models import Severity, Status  # noqa: E402

MANIFEST = "version: 1\nworkload:\n  name: a\n  profile: standard\nfeatures:\n  has_ui: false\ncomponents: []\nwaivers:\n  - id: B-4\n    reason: r\n    lost_effect: l\n    alternative: a\n"


class MissedCases(unittest.TestCase):
    def found(self, findings) -> dict[str, set[Status]]:
        out: dict[str, set[Status]] = {}
        for f in findings:
            out.setdefault(f.rule_id, set()).add(f.status)
        return out

    def workflow(self, run: str):
        with tempfile.TemporaryDirectory() as d:
            wf = Path(d) / ".github/workflows/deploy.yml"
            wf.parent.mkdir(parents=True)
            wf.write_text(f"name: deploy\non: push\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    steps:\n      - run: {run}\n", encoding="utf-8")
            return self.found(check_workflows(Path(d), None))

    def test_password_login_is_found_whatever_the_secret_is_called(self) -> None:
        r = self.workflow("az login --service-principal -u ${{ secrets.A }} -p ${{ secrets.B }} --tenant t")
        self.assertIn(Status.FAIL, r["CI-02"])
        self.assertIn(Status.WARN, r["CI-03"])

    def test_secret_like_name_is_a_warning(self) -> None:
        self.assertEqual(self.workflow("./notify ${{ secrets.MAIL_PASSWORD }}")["CI-02"], {Status.WARN})

    def test_tag_in_deploy_command(self) -> None:
        self.assertEqual(self.workflow("az containerapp update -n a --image r.example/a:latest")["CI-06"], {Status.FAIL})
        self.assertEqual(self.workflow("az containerapp update -n a --image r.example/a@sha256:" + "a" * 64)["CI-06"], {Status.PASS})
        self.assertEqual(self.workflow('az containerapp update -n a --image "$IMAGE"')["CI-06"], {Status.PASS})

    def test_no_security_lane(self) -> None:
        self.assertEqual(self.workflow("echo hi")["CI-05"], {Status.WARN})

    def test_bicep_image_expression_needs_a_guard(self) -> None:
        template = ROOT.parents[1] / "skills/rapid-patch-iac/templates/azure-bicep/app/main.bicep"
        text = template.read_text(encoding="utf-8")
        for body, want in ((text, Status.PASS), ("\n".join(x for x in text.split("\n") if not x.startswith("var ")), Status.WARN)):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "main.bicep").write_text(body, encoding="utf-8")
                self.assertEqual(self.found(check_bicep(Path(d), None))["AZ-01"], {want})

    def test_waived_overlap_needs_an_approved_maintenance_time(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "rapid-patch.yaml").write_text(MANIFEST, encoding="utf-8")
            (root / "policy").mkdir()

            def result(text: str | None):
                if text:
                    (root / "policy/maintenance.yaml").write_text(text, encoding="utf-8")
                return {f.severity for f in check_policies(root, load_manifest(root / "rapid-patch.yaml")) if f.rule_id == "PL-08"}

            self.assertEqual(result(None), {Severity.ERROR})
            example = (ROOT.parents[1] / "policy/maintenance.yaml").read_text(encoding="utf-8")
            self.assertEqual(result(example), {Severity.WARN})
            self.assertEqual(result(example.replace('"<ROLE>"', '"館長"').replace('"<YYYY-MM-DD>"', f'"{date.today()}"')), {Severity.INFO})


if __name__ == "__main__":
    unittest.main()
