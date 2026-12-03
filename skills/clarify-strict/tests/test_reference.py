import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from parser_runtime import load_parser
from reference import Reference


class LexicalEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = load_parser()
        cls.reference = Reference()

    @classmethod
    def tearDownClass(cls):
        cls.reference.close()

    def flags(self, text, kind):
        return [(text[start:end], evidence) for sentence in self.parser(text).sents
                for feature, start, end, evidence in self.reference.scan(sentence) if feature == kind]

    def test_unseen_general_pair_with_technical_attestation(self):
        evidence = dict(self.flags("The function returns a coroutine object.", "phrase"))
        self.assertIn("15 time", evidence["coroutine object"])
        self.assertIn("absent", evidence["coroutine object"])

    def test_attestation_and_zero_opportunity_change_only_pair_priority(self):
        self.assertIn("Python documentation", self.reference.pair_background(["coroutine", "object"]))
        self.assertIn("absent", self.reference.pair_background(["a", "wuglet"]))
        self.assertFalse(self.reference.pair_background(["a", "new", "wuglet"]))

    def test_no_pair_across_sentence_or_punctuation(self):
        pairs = self.flags("The wuglet. Wuglet, newword.", "phrase")
        self.assertEqual([text for text, _ in pairs], ["The wuglet"])

    def test_sense_and_part_of_speech_candidates(self):
        text = "I saw the engineer. We sawed the wood. We emailed the report. We spreadsheet the orders."
        self.assertEqual([span for span, _ in self.flags(text, "denominal")], ["sawed", "emailed", "spreadsheet"])

    def test_subject_senses_and_function_identifier(self):
        text = "The server rejects it. The engineer rejects it. `is_file()` swallows that."
        findings = self.flags(text, "animacy")
        self.assertEqual([span for span, _ in findings], ["server rejects", "`is_file()` swallows"])
        self.assertIn("both", findings[0][1])


if __name__ == "__main__":
    unittest.main()
