"""カナリアで外れたあとの動きと、攻撃コードの公開の扱い（ADR-0064、ADR-0065）の検査を試す。"""

import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from conformance_check.checks.policy_check import check_policies
from conformance_check.checks.manifest_check import check_manifest
from conformance_check.manifest import ComponentSpec, WaiverSpec, WorkloadManifest

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = WorkloadManifest(raw={}, source_path="", version=1, name="shop", cloud="azure", profile="minimal", components=[
    ComponentSpec(n, t, "public", "team", "internal") for n, t in (("order-api", "core"), ("payment-api", "core"), ("map-api", "aux"))])


def run(canary=(), triage=(), manifest=None, schedule=False):
    """共通の設定の一部を置き換えて検査し、(規則の番号, 状態, 文) の一覧を返す。"""
    with tempfile.TemporaryDirectory() as tmp:
        policy = Path(tmp) / "policy"
        policy.mkdir()
        for name, changes in (("canary-defaults.yaml", canary), ("triage.yaml", triage)):
            text = (ROOT / "policy" / name).read_text(encoding="utf-8")
            for old, new in changes:
                assert text.count(old) == 1, old
                text = text.replace(old, new)
            (policy / name).write_text(text, encoding="utf-8")
        if schedule:
            (policy / "maintenance.yaml").write_text((ROOT / "policy/maintenance.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        return [(f.rule_id, f.status.name, f.message) for f in check_policies(Path(tmp), manifest)]


def approval(on, days=365, by="service-owner"):
    text = f'    approvals:\n      order-api:\n        approved_by: "{by}"\n        approved_on: "{on}"\n        valid_days: {days}'
    return ("    approvals: {}", text)


def preapproval(name="order-api", **over):
    item = {"approved_by": '"service-owner"', "approved_on": f'"{date.today()}"', "valid_days": 365, "max_minutes": 30, **over}
    return ("    approvals: {}", f"    approvals:\n      {name}:\n" + "\n".join(f"        {k}: {v}" for k, v in item.items()))


def run_maintenance(*changes, manifest):
    """maintenance.yaml の一部を置き換えて、PL-08 の (状態, 文) を返す。"""
    with tempfile.TemporaryDirectory() as tmp:
        policy = Path(tmp) / "policy"
        policy.mkdir()
        text = (ROOT / "policy/maintenance.yaml").read_text(encoding="utf-8")
        for old, new in changes:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        (policy / "maintenance.yaml").write_text(text, encoding="utf-8")
        return [(f.status.name, f.message) for f in check_policies(Path(tmp), manifest) if f.rule_id == "PL-08"]


def pick(found, rule, status):
    return [m for r, s, m in found if (r, s) == (rule, status)]


class CanaryFailurePolicy(unittest.TestCase):
    def test_defaults_pass_but_ask_for_approval(self):
        found = run()
        self.assertEqual(pick(found, "PL-06", "FAIL") + pick(found, "PL-07", "FAIL"), [])
        self.assertEqual(len(pick(found, "PL-07", "WARN")), 1)
        self.assertIn("承認", pick(found, "PL-07", "WARN")[0])

    def test_written_approval_clears_the_warning(self):
        found = run([approval(date.today())])
        self.assertEqual(pick(found, "PL-07", "WARN") + pick(found, "PL-07", "FAIL"), [])

    def test_expired_or_unsigned_approval_warns(self):
        self.assertIn("期限", pick(run([approval(date.today() - timedelta(days=366))]), "PL-07", "WARN")[0])
        self.assertEqual(len(pick(run([approval(date.today(), by="<ROLE>")]), "PL-07", "WARN")), 1)

    def test_approval_cannot_last_longer_than_a_year(self):
        self.assertEqual(len(pick(run([approval(date.today(), days=800)]), "PL-07", "FAIL")), 1)

    def test_component_can_choose_maintenance_only_by_known_name(self):
        self.assertEqual(pick(run([("  components: {}", "  components:\n    order-api: maintenance")]), "PL-07", "FAIL"), [])
        self.assertEqual(len(pick(run([("  components: {}", "  components:\n    order-api: ask_someone")]), "PL-07", "FAIL")), 1)

    def test_each_core_needs_its_own_approval(self):
        found = pick(run([approval(date.today())], manifest=MANIFEST), "PL-07", "WARN")
        self.assertEqual(len(found), 1)
        self.assertIn("payment-api", found[0])
        self.assertNotIn("order-api", found[0])
        self.assertNotIn("map-api", found[0])

    def test_core_that_cannot_overlap_needs_no_approval(self):
        manifest = replace(MANIFEST, components=[replace(MANIFEST.components[0], versions_can_overlap=False)])
        self.assertEqual(pick(run(manifest=manifest), "PL-07", "WARN"), [])
        self.assertEqual(len(pick(run(manifest=manifest), "PL-08", "FAIL")), 1)
        self.assertTrue(any("B-4" in f.message and f.status.name == "FAIL" for f in check_manifest(manifest)))
        self.assertIn("使われない", pick(run([approval(date.today())], manifest=manifest), "PL-07", "WARN")[0])

    def test_stop_of_core_that_cannot_overlap_can_be_preapproved(self):
        manifest = replace(MANIFEST, components=[replace(MANIFEST.components[0], versions_can_overlap=False), MANIFEST.components[1]])
        fails = lambda *c: [m for s, m in run_maintenance(*c, manifest=manifest) if s == "FAIL"]
        warns = lambda *c: [m for s, m in run_maintenance(*c, manifest=manifest) if s == "WARN" and "preapproved" in m]
        self.assertEqual((fails(preapproval()), warns(preapproval())), ([], []))
        self.assertIn("使われない", warns(preapproval("payment-api"))[0])
        self.assertIn("承認者", warns(preapproval(approved_by='"<ROLE>"'))[0])
        self.assertEqual(len(fails(preapproval(valid_days=800))), 1)
        self.assertEqual(len(fails(preapproval(max_minutes=0))), 1)
        self.assertIn("キーにして", fails(("    approvals: {}", "    approvals: [order-api]"))[0])
        self.assertEqual(fails(("switch_together: []", "switch_together: [[order-api, payment-api]]")), [])
        for bad in ("[[order-api]]", "[[order-api, nobody]]", "[[order-api, order-api]]"):
            self.assertEqual(len(fails(("switch_together: []", f"switch_together: {bad}"))), 1)
        for change in (("only_when: [cisa-kev, cisa-ssvc-exploitation-active]", "only_when: [cisa-kev, cisa-ssvc-exploitation-poc]"), ("requires_tested_candidate: true", "requires_tested_candidate: false"),
                       ("on_verify_failure: stay_stopped_and_page", "on_verify_failure: resume_old_version"), ("human_approval_required: true", "human_approval_required: false")):
            with self.subTest(change=change):
                self.assertEqual(len(fails(change)), 1)

    def test_number_of_cores_stopped_at_once(self):
        def concurrency(status, new):
            return [m for m in pick(run([("    max_concurrent_stops: 1", new)]), "PL-07", status) if "max_concurrent_stops" in m]
        self.assertIn("1 を超えて", concurrency("WARN", "    max_concurrent_stops: 3")[0])
        self.assertEqual(len(concurrency("WARN", "    unused: 1")), 1)
        self.assertEqual(len(concurrency("FAIL", "    max_concurrent_stops: 0")), 1)
        self.assertTrue(any("キーにして" in m for m in pick(run([("    approvals: {}", "    approvals: [order-api]")]), "PL-07", "FAIL")))

    def test_exclusion_test_source_and_compromise_check(self):
        for change in (("approval: second_person", "approval: none"), ('packages: ["<TEST_PACKAGE>"]', 'packages: ["*"]'), ("on_signs: stay_stopped_and_page", "on_signs: resume")):
            with self.subTest(change=change):
                self.assertEqual(len(pick(run(triage=[change]), "PL-06", "FAIL")), 1)
        self.assertEqual(len(pick(run(triage=[("before_auto_resume: true", "before_auto_resume: false")]), "PL-06", "WARN")), 1)

    def test_fix_contents_need_another_approver(self):
        def problems(by, policy="second_person"):
            item = f'{{package: a, version: "1", reason: r, requested_by: x, approved_by: {by}, approved_on: "2026-12-31"}}'
            changes = [("fix_contents:\n  approvals: []", f"fix_contents:\n  approvals: [{item}]"), ("approval: second_person", f"approval: {policy}")]
            return pick(run(triage=changes), "PL-06", "FAIL")
        self.assertEqual(problems("y"), [])
        self.assertEqual(len(problems("x")), 1)
        self.assertEqual(problems("x", "preapproved_policy"), [])
        self.assertEqual(len(problems("''")), 1)
        self.assertEqual(len(pick(run([("    requires_tested_candidate: true", "    requires_tested_candidate: false")]), "PL-07", "FAIL")), 1)

    def test_unknown_component_name_warns(self):
        found = pick(run([("  components: {}", "  components:\n    oder-api: rollback")], manifest=MANIFEST), "PL-07", "WARN")
        self.assertEqual(sum("oder-api" in m for m in found), 1)

    def test_choosing_maintenance_needs_a_schedule(self):
        change = [("  default: rollback", "  default: maintenance")]
        self.assertEqual(len(pick(run(change), "PL-08", "FAIL")), 1)
        self.assertEqual(pick(run(change, schedule=True), "PL-08", "FAIL"), [])
        self.assertEqual([m for r, _, m in run() if r == "PL-08"], [])

    def test_watch_after_switch_is_expected(self):
        self.assertEqual(sum("見守り" in m for m in pick(run([("watch_after_switch:", "unused:")]), "PL-07", "WARN")), 1)

    def test_unsafe_values_fail(self):
        for change in (("action: maintenance", "action: rollback"), ("rerun_failed_combination: false", "rerun_failed_combination: true"),
                       ("excluded_max_days: 30", "excluded_max_days: 90"), ("without_approval: page_then_L1", "without_approval: maintenance"),
                       ("    max_minutes: 30", "    max_minutes: 0"), ("notice_minutes_before: 15", "notice_minutes_before: 0"), ("on_verify_failure: stay_stopped_and_page", "on_verify_failure: resume_old_version_and_page")):
            with self.subTest(change=change):
                self.assertEqual(len(pick(run([change]), "PL-07", "FAIL")), 1)

    def test_waived_items_are_not_asked_again(self):
        def waive(ident):
            return replace(MANIFEST, waivers=[WaiverSpec(ident, "r", "l", "a")])
        self.assertEqual(pick(run(manifest=waive("E-3")), "PL-07", "WARN"), [])
        self.assertIn("versions_can_overlap", pick(run(manifest=waive("B-4"), schedule=True), "PL-07", "WARN")[0])

    def test_future_approval_is_not_valid_yet(self):
        self.assertIn("今日より後", pick(run([approval(date.today() + timedelta(days=2))]), "PL-07", "WARN")[0])

    def test_empty_watch_and_long_stop_warn(self):
        self.assertEqual(sum("見守り" in m for m in pick(run([("watch_after_switch:\n  duration_seconds: 300", "watch_after_switch:\n  duration_seconds: 0")]), "PL-07", "WARN")), 1)
        self.assertEqual(sum("30 分を超えて" in m for m in pick(run([("    max_minutes: 30", "    max_minutes: 600")]), "PL-07", "WARN")), 1)

    def test_only_public_sources_can_trigger(self):
        for new, word in (("trigger: [exploit-db]", "exploit-db"), ("trigger: []", "自動の引き金")):
            with self.subTest(new):
                self.assertTrue(any(word in m for m in pick(run(triage=[("trigger: [cisa-ssvc-exploitation-poc]", new)]), "PL-06", "WARN")))

    def test_sns_cannot_trigger_as_exploit_code_source(self):
        self.assertEqual(len(pick(run(triage=[("trigger: [cisa-ssvc-exploitation-poc]", "trigger: [sns-posts]")]), "PL-06", "FAIL")), 1)

    def test_notify_only_source_cannot_trigger(self):
        self.assertEqual(len(pick(run(triage=[("trigger: [cisa-ssvc-exploitation-poc]", "trigger: [exploit-archives]")]), "PL-06", "FAIL")), 1)

    def test_leaving_out_exploit_code_needs_a_reason(self):
        self.assertEqual(len(pick(run(triage=[("include: true", "include: false")]), "PL-06", "WARN")), 1)
        self.assertEqual(pick(run(triage=[("include: true", 'include: false\n    reason: "閉じた網だけで使う"')]), "PL-06", "WARN"), [])


if __name__ == "__main__":
    unittest.main()
