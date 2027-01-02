import json
import unittest
from pathlib import Path
from saltzer.preview import preview


class PreviewTest(unittest.TestCase):
    def test_routing(self):
        sample = json.loads((Path(__file__).resolve().parents[1] / "examples/policies.json").read_text())
        a, b, c, d = preview(sample)
        self.assertEqual(a["required_role"], "reviewer")
        self.assertEqual(b["required_role"], "supervisor")
        self.assertTrue(c["blocked"])
        self.assertEqual(d["proposed_state"], "held")
        sample["cases"][0]["cents"] = True
        with self.assertRaises(ValueError):
            preview(sample)
