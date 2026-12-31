"""修正版をいつ適用するかの基準（ADR-0070）の検査を試す。"""

import tempfile
import unittest
from pathlib import Path

from conformance_check.checks.policy_check import check_policies

TEXT = (Path(__file__).resolve().parents[3] / "policy/update-schedule.yaml").read_text(encoding="utf-8")


def run(*changes, text=TEXT):
    """設定の一部を置き換えて、PL-09 の (状態, 文) を返す。text が None なら、ファイルを置かない。"""
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "policy").mkdir()
        if text is not None:
            (Path(tmp) / "policy/update-schedule.yaml").write_text(text, encoding="utf-8")
        return [(f.status.name, f.message) for f in check_policies(Path(tmp), None) if f.rule_id == "PL-09"]


class UpdateSchedule(unittest.TestCase):
    def only(self, status, word, *changes):
        found = run(*changes)
        self.assertEqual([s for s, _ in found], [status], found)
        self.assertIn(word, found[0][1])

    def test_shared_file_passes(self):
        self.only("PASS", "OK")

    def test_missing_file_warns(self):
        self.assertEqual([s for s, _ in run(text=None)], ["WARN"])

    def test_empty_file_fails(self):
        self.assertEqual([s for s, _ in run(text="")], ["FAIL"])

    def test_urgent_never_waits(self):
        self.only("FAIL", "urgent.wait_hours", ("urgent:\n  wait_hours: 0", "urgent:\n  wait_hours: 1"))

    def test_urgent_conditions_are_common(self):
        self.only("FAIL", "automatable_and_total_impact", ("automatable_and_total_impact: true", "automatable_and_total_impact: false"))

    def test_no_wait_beyond_24_hours(self):
        self.only("FAIL", "max_wait_hours", ("max_wait_hours: 24", "max_wait_hours: 48"))
        self.only("FAIL", "otherwise_wait_hours", ("otherwise_wait_hours: 24", "otherwise_wait_hours: 48"))
        self.only("FAIL", "wait_hours", ("wait_hours: 12", "wait_hours: 30"))

    def test_rule_cannot_exceed_a_shorter_limit(self):
        self.only("FAIL", "3 番目", ("max_wait_hours: 24", "max_wait_hours: 6"), ("otherwise_wait_hours: 24", "otherwise_wait_hours: 6"))

    def test_rule_may_be_zero(self):
        self.only("PASS", "OK", ("wait_hours: 3", "wait_hours: 0"))

    def test_score_alone_fails(self):
        self.only("FAIL", "CVSS", ("{ data_class: confidential, cvss_min: 7.0 }", "{ cvss_min: 9.0 }"))

    def test_unknown_condition_fails(self):
        self.only("FAIL", "exposed", ("{ handles_user_input: true }", "{ exposed: true }"))

    def test_unreviewed_source_fails(self):
        self.only("FAIL", "nvd", ("accept: [github-reviewed,", "accept: [nvd,"))

    def test_unknown_source_warns(self):
        self.only("WARN", "vendor-x", ("accept: [github-reviewed,", "accept: [vendor-x,"))

    def test_no_workload_rules_warns(self):
        head, rest = TEXT.split("workload_rules:\n")
        found = run(text=head + "workload_rules: []\n# どれにも" + rest.split("# どれにも")[1])
        self.assertEqual([s for s, _ in found], ["WARN"], found)

    def test_manual_limits(self):
        self.only("FAIL", "postpone", ("postpone_by_one_person_max_hours: 72", "postpone_by_one_person_max_hours: 200"))
        self.only("FAIL", "cancel_when_urgent", ("cancel_when_urgent: true", "cancel_when_urgent: false"))

    def test_mistyped_value_fails(self):
        self.only("FAIL", "attack_vector", ("attack_vector: network", "attack_vector: netwrok"))

    def test_page_time_is_required(self):
        self.only("FAIL", "page_if_urgent", ("  page_if_urgent_and_unreviewed_minutes: 60\n", ""))

    def test_missing_recommended_sections_warn(self):
        self.only("WARN", "malicious", ("  sources: [openssf-malicious-packages]", "  sources: []"))
        found = run(text=TEXT.split("manual:\n")[0] + "malicious_versions:" + TEXT.split("malicious_versions:")[1])
        self.assertEqual([s for s, _ in found], ["WARN"], found)


if __name__ == "__main__":
    unittest.main()
