"""python3 -m unittest discover -s tools/design-kit/tests"""
import copy
import pathlib
import subprocess
import sys
import tempfile
import unittest
import xml.dom.minidom

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402
import kit  # noqa: E402

EXAMPLE = kit.load_yaml_file(HERE / "examples/reservation-site.yaml")


def change(**paths):
    a = copy.deepcopy(EXAMPLE)
    for path, v in paths.items():
        group, key = path.split("__")
        a[group][key] = v
    return a


class Questions(unittest.TestCase):
    def test_required_first_and_nothing_left(self):
        first = kit.questions({})
        self.assertTrue(first[0]["required"])
        self.assertEqual([q["id"] for q in kit.questions(EXAMPLE) if q.get("required")], [])

    def test_problems(self):
        self.assertEqual(kit.problems(EXAMPLE), [])
        for bad, word in ((change(system__cloud="oracle"), "選べない"), (change(usage__has_ui="yes"), "true か false"), ({}, "答えがない")):
            self.assertIn(word, "\n".join(kit.problems(bad)))
        no_core = copy.deepcopy(EXAMPLE)
        no_core["components"] = [{**c, "stop_impact": "others_work"} for c in no_core["components"]]
        self.assertIn("コアになるもの", "\n".join(kit.problems(no_core)))


class Decisions(unittest.TestCase):
    def names(self, plan):
        return {g["id"] for g in plan.gaps}

    def test_how_updates_are_applied(self):
        p = kit.Plan(EXAMPLE)
        way = {c["name"]: (c["normal"], c["emergency"]) for c in p.components}
        self.assertIn("メンテナンス時間", way["booking-api"][0])
        self.assertIn("承認", way["booking-api"][1])
        self.assertEqual(way["floor-map"], ("短いカナリア", "止めて直す"))
        self.assertEqual(way["auth-proxy"], ("標準のカナリア", "短いカナリア"))

    def test_unknown_overlap_is_treated_as_no_and_reported(self):
        a = copy.deepcopy(EXAMPLE)
        a["components"][0]["overlap"] = "unknown"
        p = kit.Plan(a)
        self.assertIn("B-4", self.names(p))
        self.assertTrue(any("「動かせない」として組み立てた" in x for x in p.open_items()))

    def test_everything_can_be_unknown(self):
        a = copy.deepcopy(EXAMPLE)
        for q in kit.BANK["questions"]:
            if q["type"] not in ("name", "components"):
                group, key = q["id"].split(".")
                a.setdefault(group, {})[key] = "unknown"
        a["components"][0].update(stop_impact="unknown", exposure="unknown")
        self.assertEqual(kit.problems(a), [])
        p = kit.Plan(a)
        self.assertEqual((p.components[0]["tier"], p.components[0]["exposure"]), ("core", "public"))
        items = "\n".join(p.open_items())
        self.assertIn("ここだけ止まったときの影響", items)
        self.assertNotRegex(items, "True|False|unknown|答える")

    def test_reasons_change_replicas_and_preparation(self):
        a = change(usage__quiet_hour="unknown")
        a["components"][0]["overlap_reasons"] = ["session", "startup_migration"]
        p = kit.Plan(a)
        self.assertEqual(p.components[0]["replicas"], 1)
        self.assertIn("起動から切り離す", kit.proposal(p))
        self.assertIn('starts_at: "<HH:MM>"', kit.maintenance(p))
        a["components"][0]["overlap"] = "yes"
        self.assertIn("理由が書かれている", "\n".join(kit.problems(a)))

    def test_first_use_and_deciding_questions(self):
        r = subprocess.run([sys.executable, "-B", str(HERE / "kit.py"), "questions", "/nonexistent/answers.yaml"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("構成を左右するもの 0 問", r.stdout)
        self.assertEqual([q["id"] for q in kit.questions(EXAMPLE) if q.get("decides") and "booking-api" in q["id"]], [])

    def test_one_app_that_will_be_split(self):
        a = change(usage__ui_rendering="server", usage__busy_times="発売日の 10 時", usage__quiet_hour="夜中", system__runs_in_containers="unknown")
        a["components"][1]["already_split"] = False
        text = kit.proposal(kit.Plan(a))
        for word in ("floor-map を、ほかと別々に動かせる形に分ける", "動かせなければ、この案は成り立たない", "候補は「夜中」", "台数を増やせない", "成功しても失敗しても、翌営業日まで", "公式の告知を受け取る人", "IaC は Bicep"):
            self.assertIn(word, text)
        a["components"] = a["components"][:1]
        self.assertIn('inbound: ["edge:/*"]', kit.permissions(kit.Plan(a)))

    def test_signin_in_app_does_not_add_a_proxy(self):
        self.assertNotIn("auth-proxy", [c["name"] for c in kit.Plan(change(usage__signin_by="app")).components])

    def test_gaps_disappear_when_conditions_are_met(self):
        a = change(tests__automated="yes", data__immediate_consistency="few")
        a["components"][0].update(overlap="yes", overlap_reasons=[])
        self.assertEqual(self.names(kit.Plan(a)), set())

    def test_profiles_and_added_parts(self):
        self.assertEqual(kit.Plan(change(data__sensitivity="regulated")).profile, "hardened")
        one = change(usage__parses_user_files=False, usage__has_signin=False)
        one["components"] = one["components"][:1]
        p = kit.Plan(one)
        self.assertEqual((p.profile, p.added), ("minimal", []))


class Output(unittest.TestCase):
    def test_every_shape_passes_the_conformance_check(self):
        one = change(usage__parses_user_files=False, usage__has_signin=False)
        one["components"] = one["components"][:1]
        for name, a in (("example", EXAMPLE), ("one", one), ("regulated", change(data__sensitivity="regulated", system__cloud="undecided"))):
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                kit.write(kit.Plan(a), d)
                xml.dom.minidom.parse(str(pathlib.Path(d) / "architecture.svg"))
                r = subprocess.run([sys.executable, "-B", str(kit.ROOT / "tools/conformance-check/check.py"), "static", d], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout[:1500])

    def test_core_stop_approval_follows_the_answer(self):
        for answer, slots in (("yes", 1), ("no", 0), ("unknown", 0)):
            with self.subTest(answer):
                p = kit.Plan(change(org__core_stop_when_exploited=answer))
                self.assertEqual(p.stoppable, ["auth-proxy"])  # booking-api は新旧の版を同時に動かせないので、含めない
                self.assertEqual(kit.canary(p).count("\n      auth-proxy:\n"), slots)
                self.assertEqual(p.fixed, ["booking-api"])  # 承認は maintenance.yaml に書く（ADR-0069）
                self.assertEqual(kit.maintenance(p).count("\n      booking-api:\n"), slots)
                self.assertEqual(any("前もって取らない" in x for x in p.open_items()), answer == "no")
                self.assertEqual(any("コアを止めてよいか" in x for x in p.open_items()), answer == "unknown")

    def test_no_stop_question_without_a_core_it_applies_to(self):
        a = change(usage__has_signin=False, org__core_stop_when_exploited="unknown")
        p = kit.Plan(a)
        self.assertEqual(p.stoppable, [])
        self.assertTrue(any("コアを止めてよいか" in x for x in p.open_items()))  # 混在できないコアが残っている
        for c in a["components"]:
            c["stop_impact"] = "others_work"
        p = kit.Plan(a)
        self.assertEqual((p.stoppable, p.fixed), ([], []))
        self.assertFalse(any("コアを止めてよいか" in x for x in p.open_items()))

    def test_clock(self):
        self.assertEqual([kit.clock(x) for x in ("3:00", "23:59", "29:00", "夜")], ["03:00", "23:59", None, None])

    def test_rebuild_keeps_what_people_decided(self):
        with tempfile.TemporaryDirectory() as d:
            p, f = kit.Plan(EXAMPLE), pathlib.Path(d) / "policy/canary-defaults.yaml"
            kit.write(p, d)
            self.assertIn("policy/canary-defaults.yaml", kit.write(p, d))  # 空の欄だけなら作り直す
            signed = f.read_text(encoding="utf-8").replace('auth-proxy:\n        approved_by: "<ROLE>"', 'auth-proxy:\n        approved_by: "service-owner"')
            f.write_text(signed, encoding="utf-8")
            self.assertIn("policy/canary-defaults.new.yaml", kit.write(p, d))
            self.assertEqual(f.read_text(encoding="utf-8"), signed)

    def test_says_the_architecture_is_still_a_draft(self):
        self.assertIn("構想と検討の段階", kit.proposal(kit.Plan(EXAMPLE)))

    def test_no_measured_claims(self):
        text = kit.proposal(kit.Plan(EXAMPLE))
        self.assertIn("どれも試算であり、測っていない", text)
        self.assertIn("確かめていないこと", text)


class Review(unittest.TestCase):
    def test_empty_and_vague_answers_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            kit.write(kit.Plan(EXAMPLE), d)
            out = pathlib.Path(d) / "review.md"
            self.assertEqual(evaluate.start(d, None, out), 0)
            with self.assertRaises(SystemExit):
                evaluate.start(d, None, out)
            self.assertEqual(evaluate.finish(out), 1)
            text = out.read_text(encoding="utf-8")
            self.assertIn("| I-11 |", text)
            vague = text.replace(" |  |  |", " | 満たす | 問題なし |").replace("（ここに書く）", "書いた")
            out.write_text(vague, encoding="utf-8")
            self.assertEqual(evaluate.finish(out), 1)
            out.write_text(vague.replace("| 問題なし |", "| policy/permissions.yaml の 5 行目で確かめた |"), encoding="utf-8")
            self.assertEqual(evaluate.finish(out), 0)
            done = out.read_text(encoding="utf-8")
            out.write_text("\n".join(x for x in done.split("\n") if not x.startswith("| MC-01")), encoding="utf-8")
            self.assertEqual(evaluate.finish(out), 1)


if __name__ == "__main__":
    unittest.main()
