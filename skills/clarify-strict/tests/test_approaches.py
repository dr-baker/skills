import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from review_cli import review_request


class Approaches(unittest.TestCase):
    def setUp(self):
        self.scan = {"passage": "Cold error.", "sentences": [[0, 11]], "flags": [
            {"id": "F1", "start": 0, "end": 10, "feature": "phrase", "quote": "Cold error",
             "priority": "background", "priority_reason": "attested", "evidence": "Seen elsewhere."}]}

    def test_original_skill_sends_only_the_audience_and_passage(self):
        original = SCRIPTS.parents[1] / "clarify-llm-driven"
        text = "Email the invoice. Email the invoice."
        res = subprocess.run([str(original / "scripts" / "review"), "--prompt-only", "--audience", "Office staff"],
                             input=text, text=True, capture_output=True, check=True)
        rubric, packet = res.stdout.rsplit("\n", 2)[:2]
        self.assertEqual(rubric.rstrip(), (original / "rubric.md").read_text().rstrip())
        self.assertEqual(json.loads(packet), {"audience": "Office staff", "passage": text})

    def test_per_flag_judgments_keep_individual_records(self):
        _, payload, schema = review_request(self.scan, "Readers", "flags")
        packet = json.loads(payload)
        self.assertEqual(packet["audience"], "Readers")
        self.assertEqual(packet["passage"], self.scan["passage"])
        self.assertEqual(packet["flags"], [{k: v for k, v in self.scan["flags"][0].items()
                                            if k not in ("priority", "priority_reason")}])
        self.assertIn("judgments", json.loads(schema.read_text())["required"])

    def test_rewrite_groups_repeated_pairs_and_keeps_distinct_readings(self):
        from reference import UNSEEN_PAIR
        from review_model import FEATURES

        source = "Cold error. Cold error with ice."
        reason = "Attested in Python documentation."
        pair = {**self.scan["flags"][0], "evidence": UNSEEN_PAIR + " Individual counts: …", "priority_reason": reason}
        hosts = {"possible_hosts": [{"word": "Cold", "start": 12}, {"word": "error", "start": 17}]}
        legacy = {"feature": "phrase", "start": 12, "quote": "Cold error", "evidence": UNSEEN_PAIR}
        trigram = {"feature": "phrase", "start": 12, "quote": "Cold error with", "evidence": "Surprisal 14.2 bits."}
        attachment = {"feature": "attachment", "start": 23, "quote": "with ice", "evidence": hosts}
        flags = [pair, {**pair, "start": 12}, legacy, trigram, attachment]
        _, payload, schema = review_request({"passage": source, "flags": flags}, "Readers", "free")
        self.assertIsNone(schema)
        self.assertEqual(json.loads(payload), {
            "audience": "Readers", "passage": source, "flags": {
                f"{UNSEEN_PAIR} {reason}": [[0, "Cold error"], [12, "Cold error"]],
                FEATURES["phrase"]: [[12, "Cold error", UNSEEN_PAIR], [12, "Cold error with", trigram["evidence"]]],
                FEATURES["attachment"]: [[23, "with ice", hosts]],
            },
        })
        _, payload, _ = review_request({"passage": source, "flags": []}, None, "free")
        self.assertEqual(json.loads(payload), {"audience": None, "passage": source, "flags": {}})

    def test_free_cli_outputs_unstructured_prose_and_flag_review_requires_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            scan = folder / "scan.json"
            scan.write_text(json.dumps(self.scan))
            editor = folder / "codex"
            editor.write_text("#!/usr/bin/env python3\nimport pathlib, sys\n"
                              "assert '--output-schema' not in sys.argv\n"
                              "assert 'Cold error' in sys.stdin.read()\n"
                              "pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text('A new sentence. Another one.')\n")
            editor.chmod(0o755)
            cli = [sys.executable, str(SCRIPTS / "review_cli.py"), "--scan-json", str(scan)]
            res = subprocess.run(cli + ["--approach", "free"], input="", text=True, capture_output=True,
                                 env={**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"]}, check=True)
            self.assertEqual(res.stdout, "A new sentence. Another one.")
            decisions = folder / "decisions.json"
            args = cli + ["--approach", "flags", "--decisions", str(decisions)]
            decisions.write_text('{"additions":[],"judgments":[]}')
            self.assertNotEqual(subprocess.run(args, input="", text=True, capture_output=True).returncode, 0)
            decisions.write_text(json.dumps({"additions": [], "judgments": [
                {"ids": ["F1"], "decision": "Keep", "reason": "Readers know the term.", "before": "", "after": ""}]}))
            res = subprocess.run(args, input="", text=True, capture_output=True, check=True)
            self.assertIn("F1 · **Keep**", res.stdout)
            self.assertTrue(res.stdout.endswith("Cold error."))
