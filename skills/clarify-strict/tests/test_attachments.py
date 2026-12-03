import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from attachments import _is_valid_host, attachment_parser


class HostValidation(unittest.TestCase):
    def test_rejects_empty_punctuation_and_coordinating_conjunctions(self):
        text = "sign , % and OR but yet so for engineer 40 z-index"
        cases = [
            (0, 0, False),
            (5, 5, False),
            (5, 4, False),
            (-1, 2, False),
            (0, len(text) + 1, False),
            (4, 5, False),     # whitespace
            (5, 6, False),     # ","
            (7, 8, False),     # "%"
            (9, 12, False),    # "and"
            (13, 15, False),   # "OR"
            (16, 19, False),   # "but"
            (20, 23, False),   # "yet"
            (24, 26, False),   # "so"
            (27, 30, False),   # "for"
            (0, 4, True),      # "sign"
            (31, 39, True),    # "engineer"
            (40, 42, True),    # "40"
            (43, 50, True),    # "z-index"
        ]
        for start, end, expected in cases:
            with self.subTest(start=start, end=end, slice=text[max(0, start):max(0, end)]):
                self.assertEqual(_is_valid_host(text, start, end), expected)


class AttachmentAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls._ctx = attachment_parser()
            cls.parser = cls._ctx.__enter__()
        except OSError as error:
            cls._ctx = None
            cls.parser = None
            cls._skip_reason = f"Optional Link Grammar unavailable: {error}"

    @classmethod
    def tearDownClass(cls):
        if cls._ctx is not None:
            cls._ctx.__exit__(None, None, None)

    def setUp(self):
        if self.parser is None:
            self.skipTest(self._skip_reason)

    def _assert_relative_offsets(self, text, candidates):
        for cand in candidates:
            self.assertEqual(text[cand["start"]:cand["start"] + len(cand["prep"])], cand["prep"])
            self.assertLess(cand["start"], cand["end"])
            self.assertGreater(len(cand["targets"]), 1)
            for target in cand["targets"]:
                self.assertEqual(text[target["start"]:target["end"]], target["text"])
                self.assertTrue(_is_valid_host(text, target["start"], target["end"]))

    def test_telescope_classic_ambiguity(self):
        text = "I saw the engineer with the telescope."
        candidates, diagnostic = self.parser.analyze(text)
        self.assertIsNone(diagnostic)
        self._assert_relative_offsets(text, candidates)
        self.assertEqual(len(candidates), 1)
        cand = candidates[0]
        self.assertEqual(text[cand["start"]:cand["end"]], "with the telescope")
        self.assertEqual(cand["prep"], "with")
        self.assertEqual([t["text"] for t in cand["targets"]], ["saw", "engineer"])

    def test_averages_filters_punctuation_and_preserves_distinct_objects(self):
        s1 = (
            "Suppose 40 of 80 visitors from email sign up on the old page, "
            "compared with 12 of 20 on the new page."
        )
        c1, _ = self.parser.analyze(s1)
        self._assert_relative_offsets(s1, c1)
        by_quote = {s1[c["start"]:c["end"]]: [t["text"] for t in c["targets"]] for c in c1}
        self.assertEqual(by_quote["with 12"], ["sign", "compared"])
        self.assertIn("on the old page", by_quote)
        self.assertIn("on the old page, compared with 12 of 20 on the new page", by_quote)

        s3 = "Yet overall signups fall from 42% to 24%."
        c3, _ = self.parser.analyze(s3)
        self._assert_relative_offsets(s3, c3)
        by_quote_3 = {s3[c["start"]:c["end"]]: [t["text"] for t in c["targets"]] for c in c3}
        self.assertEqual(by_quote_3["to 24%"], ["signups", "fall"])

    def test_stacking_filters_conjunction_hosts_and_preserves_distinct_objects(self):
        sent = (
            "Consider a positioned sidebar with a z-index of 1 "
            "and a sibling positioned header with a z-index of 2."
        )
        candidates, _ = self.parser.analyze(sent)
        self._assert_relative_offsets(sent, candidates)
        by_quote = {sent[c["start"]:c["end"]]: [t["text"] for t in c["targets"]] for c in candidates}
        self.assertEqual(by_quote["with a z-index"], ["Consider", "sidebar", "header"])
        self.assertEqual(by_quote["of 2"], ["sidebar", "header", "z-index"])
        # Distinct object alternatives on the first "with" remain separate.
        self.assertIn("with a z-index of 1 and", by_quote)
        self.assertIn("with a z-index of 1 and a sibling positioned header", by_quote)

    def test_starlight_drops_conjunction_only_ambiguity_and_keeps_real_ones(self):
        sent = (
            "Both a bare rocky planet and one with a carbon dioxide atmosphere "
            "could fit that flat spectrum within the precision of the observation."
        )
        candidates, _ = self.parser.analyze(sent)
        self._assert_relative_offsets(sent, candidates)
        by_quote = {sent[c["start"]:c["end"]]: [t["text"] for t in c["targets"]] for c in candidates}
        self.assertNotIn("with a carbon dioxide atmosphere", by_quote)
        self.assertEqual(
            by_quote,
            {
                "within the precision": ["fit", "spectrum"],
                "of the observation": ["spectrum", "precision"],
            },
        )

    def test_no_ambiguity_controls(self):
        controls = [
            "The package arrived at noon.",
            "The cat slept on the mat.",
            "She ran fast, yet stopped at the gate.",
            "Neither the boy nor the girl with the hat spoke.",
        ]
        for text in controls:
            with self.subTest(text=text):
                candidates, _ = self.parser.analyze(text)
                self.assertEqual(candidates, [])


if __name__ == "__main__":
    unittest.main()
