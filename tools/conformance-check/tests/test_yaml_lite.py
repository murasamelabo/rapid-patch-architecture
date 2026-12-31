"""Tests for yaml_lite parser, including Ruby YAML parity and P2-13 edge cases."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOL_ROOT.parents[1]
sys.path.insert(0, str(TOOL_ROOT))

from conformance_check.yaml_lite import YamlParseError, load_yaml, parse_yaml_lite  # noqa: E402


class TestYamlLite(unittest.TestCase):
    def test_scalars_and_yaml12_booleans(self) -> None:
        doc = """
        on: push
        off_str: off
        yes_str: yes
        no_str: no
        t: true
        f: false
        n1: null
        n2: ~
        n3:
        i: 42
        neg: -7
        fl: 1.25
        url: https://example.com/a:b
        quoted_hash: "hello # world"
        single_quote: 'it''s fine'
        escaped: "a\\nb\\"c"
        """
        data = load_yaml(doc)
        self.assertEqual(data["on"], "push")
        self.assertEqual(data["off_str"], "off")
        self.assertEqual(data["yes_str"], "yes")
        self.assertEqual(data["no_str"], "no")
        self.assertIs(data["t"], True)
        self.assertIs(data["f"], False)
        self.assertIsNone(data["n1"])
        self.assertIsNone(data["n2"])
        self.assertIsNone(data["n3"])
        self.assertEqual(data["i"], 42)
        self.assertEqual(data["neg"], -7)
        self.assertEqual(data["fl"], 1.25)
        self.assertEqual(data["url"], "https://example.com/a:b")
        self.assertEqual(data["quoted_hash"], "hello # world")
        self.assertEqual(data["single_quote"], "it's fine")
        self.assertEqual(data["escaped"], 'a\nb"c')

    def test_nested_flow_and_sequence_mappings(self) -> None:
        doc = """
        steps: [5, 25, 50, 100]
        empty_list: []
        empty_map: {}
        flow_map: {a: 1, b: [true, "x,y"]}
        items:
          - level: 1
            role: "primary"
          - level: 2
            role: "secondary"
            note: null
        same_indent_seq:
        - one
        - two
        """
        data = parse_yaml_lite(doc)
        self.assertEqual(data["steps"], [5, 25, 50, 100])
        self.assertEqual(data["empty_list"], [])
        self.assertEqual(data["empty_map"], {})
        self.assertEqual(data["flow_map"], {"a": 1, "b": [True, "x,y"]})
        self.assertEqual(
            data["items"],
            [
                {"level": 1, "role": "primary"},
                {"level": 2, "role": "secondary", "note": None},
            ],
        )
        self.assertEqual(data["same_indent_seq"], ["one", "two"])

    def test_block_scalars_including_tabs(self) -> None:
        doc = "lit: |\n  line1\n  \techo tab\nlit_strip: |-\n  a\n  b\nfolded: >\n  hello\n  world\n\n  para2\n"
        data = parse_yaml_lite(doc)
        self.assertEqual(data["lit"], "line1\n\techo tab\n")
        self.assertEqual(data["lit_strip"], "a\nb")
        self.assertEqual(data["folded"], "hello world\npara2\n")

        top_tab = "run: |\n\techo hi\n"
        self.assertEqual(parse_yaml_lite(top_tab)["run"], "\techo hi\n")

    def test_errors_on_tab_indent_unclosed_and_trailing_quote_text(self) -> None:
        with self.assertRaises(YamlParseError):
            parse_yaml_lite("a:\n\tb: 1\n")
        with self.assertRaises(YamlParseError):
            parse_yaml_lite('a: "unclosed\n')
        with self.assertRaises(YamlParseError):
            parse_yaml_lite('a: "x" "y"\n')
        with self.assertRaises(YamlParseError):
            parse_yaml_lite("a: 'x' 'y'\n")

    def test_matches_ruby_yaml_on_repo_policies(self) -> None:
        policy_files = [
            REPO_ROOT / "policy" / "degradation.yaml",
            REPO_ROOT / "policy" / "triage.yaml",
            REPO_ROOT / "policy" / "canary-defaults.yaml",
        ]
        ruby = shutil.which("ruby")
        for pf in policy_files:
            parsed = parse_yaml_lite(pf.read_text(encoding="utf-8"), source=str(pf))
            self.assertIsInstance(parsed, dict)
            if ruby:
                proc = subprocess.run(
                    [ruby, "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.load_file(ARGV[0]))", str(pf)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                expected = json.loads(proc.stdout)
                self.assertEqual(parsed, expected, msg=f"Mismatch on {pf}")


if __name__ == "__main__":
    unittest.main()
