import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from review_cli import changed_span, render, verify_review
from review_model import editorial_packet
from scan import prose_ranges, scan


class ClarityReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (
            "Zoë wrote:\r\n\r\nEmail the invoice. Email the invoice.\r\n\r\n"
            "The key the clerk the agency hired misplaced may open unit 4.\r\n\r\n"
            "First line\u2028second.\r\n\r\nThe data retention policy expires May 4.\r\n\r\n"
            "‘Email the invoice.’\r\n\r\n`is_file()` swallows the error.\r\n\r\n"
            "```\r\nEmail the invoice.\r\n```\r\n\r\nI saw the engineer with the telescope.\r\n"
            "\r\nThe team that wrote `SELECT` for our new reporting system approved the change.\r\n"
        )
        cls.scan = scan(cls.text)

    def flags(self, kind):
        return [f for f in self.scan["flags"] if f["feature"] == kind]

    def review(self, changes=(), additions=()):
        used = {i for change in changes for i in change["ids"]}
        ids = [f["id"] for f in self.scan["flags"]] + [f"E{i+1}" for i in range(len(additions))]
        keep = [i for i in ids if i not in used]
        judgments = list(changes)
        if keep:
            judgments.append(
                {"ids": keep, "decision": "Keep", "before": "", "after": "", "reason": "Clear in context."}
            )
        return {"additions": list(additions), "judgments": judgments}

    def revise(self, id_, before, after):
        return {"ids": [id_], "decision": "Revise", "reason": "Clarifies the action.",
                "before": before, "after": after}

    def test_sentence_reviews_cover_unflagged_prose_and_count_reader_problems(self):
        text = "When ready, go. Wait."
        raw = {"passage": text, "sentences": [[0, 15], [15, 16], [16, 21]], "flags": [
            {"id": "F1", "feature": "phrase", "start": 0, "end": 10, "quote": "When ready",
             "evidence": "Observed elsewhere.", "priority": "background"},
            {"id": "F2", "feature": "distance", "start": 5, "end": 14, "quote": "ready, go",
             "evidence": "A parser link."},
        ]}
        packet = editorial_packet(raw)
        self.assertEqual([c["id"] for c in packet["sentences"]], ["S1", "S2"])
        self.assertEqual(packet["sentences"][0]["background_count"], 1)
        self.assertEqual(packet["sentences"][1]["cues"], [])
        reviews = [{"id": "S1", "reason": "The timing is clear.", "issues": []},
                   {"id": "S2", "reason": "Names the requested action.", "issues": []}]
        additions = [{"feature": "wording", "quote": "Wait", "occurrence": 1, "evidence": "A copyedit."}]
        issue = {"ids": ["E1"], "kind": "copyedit", "reason": "Use the requested spelling.",
                 "before": "Wait", "after": "Pause"}
        reviews[1]["issues"].append(issue)
        verified = verify_review(raw, {"additions": additions, "sentences": reviews})
        self.assertEqual(verified["rewrite"], "When ready, go. Pause.")
        self.assertEqual(verified["sentence_reviews"][0]["background_ids"], ["F1"])
        self.assertEqual(verified["summary"]["primary_flags"], 1)
        self.assertEqual(verified["summary"]["sentences_reviewed"], 2)
        self.assertEqual(verified["summary"]["copyedits"], 1)
        self.assertEqual(verified["summary"]["clarity_edits"], 0)
        for invalid in (reviews[:1], reviews + [reviews[0]], [{**reviews[0], "issues": [issue]}, reviews[1]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                verify_review(raw, {"additions": additions, "sentences": invalid})

    def test_editor_can_act_on_a_background_pair_using_its_quote(self):
        raw = {"passage": "Cold error.", "sentences": [[0, 11]],
               "flags": [{"id": "F1", "feature": "phrase", "start": 0, "end": 10,
                          "quote": "Cold error", "priority": "background", "evidence": "Seen elsewhere."}]}
        review = {"additions": [{"feature": "phrase", "quote": "Cold error", "occurrence": 1,
                                 "evidence": "May obscure the type of failure."}],
                  "sentences": [{"id": "S1", "reason": "Identify the failure.", "issues": [
                      {"ids": ["E1"], "kind": "clarity", "reason": "Specify when it failed.",
                       "before": "Cold error", "after": "Startup failure"}]}]}
        result = verify_review(raw, review)
        self.assertEqual(result["edits"][0]["ids"], ["F1"])
        self.assertEqual(result["summary"]["editorial_flags"], 0)
        self.assertEqual(result["summary"]["clarity_edits"], 1)

    def test_one_edit_around_intact_quotations(self):
        src = 'Take “x” before “y” today.'
        raw = {"passage": src, "sentences": [[0, len(src)]], "flags": [],
               "protected": [[5, 8], [16, 19]]}
        def response(after):
            return {"additions": [{"feature": "wording", "quote": src, "occurrence": 1, "evidence": "Order."}],
                    "sentences": [{"id": "S1", "reason": "Show the order.", "issues": [
                        {"ids": ["E1"], "kind": "clarity", "reason": "Put timing first.",
                         "before": src, "after": after}]}]}
        after = 'Today take “x” first and “y” second.'
        ok = verify_review(raw, response(after))
        self.assertEqual(ok["rewrite"], after)
        self.assertEqual(len(ok["edits"]), 1)
        for invalid in (after.replace("“x”", "“z”"), 'Today take “y” before “x”.',
                        after.replace("“x”", "“x” or “x”")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "overlaps quotation"):
                verify_review(raw, response(invalid))

    def test_all_families_and_source_offsets(self):
        self.assertTrue(all(self.flags(k) for k in ("phrase", "distance", "relative", "compound", "denominal", "animacy")))
        self.assertTrue(all(self.text[f["start"]:f["end"]] == f["quote"] for f in self.scan["flags"]))
        self.assertEqual([f["quote"] for f in self.flags("relative")],
                         ["key the clerk the agency hired misplaced", "clerk the agency hired"])
        self.assertIn("data retention policy", [f["quote"] for f in self.flags("compound")])
        self.assertIn("`is_file()` swallows", [f["quote"] for f in self.flags("animacy")])
        self.assertEqual(sum(f["quote"] == "Email" for f in self.flags("denominal")), 3)

    def test_prose_dependency_across_inline_code(self):
        link = next(f for f in self.flags("distance") if f["quote"].startswith("team that wrote"))
        self.assertIn("8 intervening words", link["evidence"])

    def test_attachments(self):
        if self.scan["method"]["link_grammar"].startswith("unavailable"):
            self.skipTest("Optional Link Grammar unavailable")
        telescope = next(f for f in self.flags("attachment") if f["quote"] == "with the telescope")
        self.assertEqual([h["word"] for h in telescope["evidence"]["possible_hosts"]], ["saw", "engineer"])
        self.assertEqual(self.text[telescope["start"]:telescope["end"]], "with the telescope")

    def test_embedded_wh_question_vs_reduced_relative(self):
        wh_scan = scan("The pattern can reveal which gases the light passed through.", use_links=False)
        rel_scan = scan("The gases the light passed through absorb heat.", use_links=False)
        self.assertEqual([f for f in wh_scan["flags"] if f["feature"] == "relative"], [])
        self.assertEqual(
            [f["quote"] for f in rel_scan["flags"] if f["feature"] == "relative"],
            ["gases the light passed through"],
        )

    def test_protected_quotation_with_plural_possessive(self):
        for sample in (
            "‘The birds’ wings flutter slowly.’",
            "'The birds' wings flutter slowly.'",
        ):
            with self.subTest(sample=sample):
                _, _, protected = prose_ranges(sample)
                self.assertIn((0, len(sample)), protected)

    def test_markdown_reference_links_and_nested_paren_urls(self):
        text = (
            "Read [the guide][release notes] and [spec](https://example.com/a_(b_(c))).\n\n"
            "[release notes]: https://example.com/notes\n"
        )
        _, code, _ = prose_ranges(text)
        protected_slices = [text[a:b] for a, b in code]
        self.assertIn("[release notes]", protected_slices)
        self.assertIn("(https://example.com/a_(b_(c)))", protected_slices)
        # Visible link prose remains unprotected.
        guide_start = text.index("the guide")
        guide_end = guide_start + len("the guide")
        self.assertFalse(any(a < guide_end and guide_start < b for a, b in code))

    def test_scientific_and_ordered_numeric_literal_preservation(self):
        base = {
            "passage": "Tolerance shifts from 1e-3 to 5 in step 2.",
            "flags": [
                {"id": "F1", "feature": "phrase", "start": 0, "end": 16, "line": 1, "quote": "Tolerance shifts", "evidence": "e"}
            ],
            "code": [],
            "protected": [],
            "sentences": [[0, 42]],
            "method": {},
            "attachment_limits": [],
        }
        # Scientific sign change must fail.
        with self.assertRaisesRegex(ValueError, "numeric literal"):
            verify_review(
                base,
                {
                    "additions": [],
                    "judgments": [
                        {
                            "ids": ["F1"],
                            "decision": "Revise",
                            "reason": "Change",
                            "before": "Tolerance shifts from 1e-3",
                            "after": "Tolerance moves from 1e+3",
                        }
                    ],
                },
            )
        # Reordering numbers must fail.
        with self.assertRaisesRegex(ValueError, "numeric literal"):
            verify_review(
                base,
                {
                    "additions": [],
                    "judgments": [
                        {
                            "ids": ["F1"],
                            "decision": "Revise",
                            "reason": "Reorder",
                            "before": "Tolerance shifts from 1e-3 to 5",
                            "after": "Tolerance moves from 5 to 1e-3",
                        }
                    ],
                },
            )

    def test_token_boundary_changed_span_trimming(self):
        # Inserting "that " before "the" must not produce mid-word "at th".
        self.assertEqual(
            changed_span(10, "handoff the team", "handoff that the team"),
            (18, 18, "that "),
        )
        # Adjacent protected identifier stays excluded while replaced verb aligns on whole word.
        self.assertEqual(
            changed_span(0, "`is_file()` swallows", "`is_file()` hides"),
            (12, 20, "hides"),
        )
        # Pure deletion trims whole unchanged trailing word.
        self.assertEqual(
            changed_span(0, "Very clear", "clear"),
            (0, 5, ""),
        )
        # Pluralization highlights the full changed word.
        self.assertEqual(
            changed_span(4, "the file", "the files"),
            (8, 12, "files"),
        )

    def test_effective_edit_must_touch_cited_finding_or_boundary(self):
        base = {
            "passage": "The data retention policy enforces strict rules.",
            "flags": [
                {
                    "id": "F1",
                    "feature": "compound",
                    "start": 4,
                    "end": 25,
                    "line": 1,
                    "quote": "data retention policy",
                    "evidence": "Parsed noun group.",
                }
            ],
            "code": [],
            "protected": [],
            "sentences": [[0, 48]],
            "method": {},
            "attachment_limits": [],
        }
        # Unrelated change far from cited finding via unchanged prefix must fail.
        with self.assertRaisesRegex(ValueError, "does not touch any cited finding"):
            verify_review(
                base,
                {
                    "additions": [],
                    "judgments": [
                        {
                            "ids": ["F1"],
                            "decision": "Revise",
                            "reason": "Sneaky edit",
                            "before": "data retention policy enforces strict",
                            "after": "data retention policy enforces lax",
                        }
                    ],
                },
            )
        # Gloss insertion right at the boundary is valid and mapped into the flag's rewrite span.
        verified = verify_review(
            base,
            {
                "additions": [],
                "judgments": [
                    {
                        "ids": ["F1"],
                        "decision": "Revise",
                        "reason": "Define term on first use.",
                        "before": "data retention policy",
                        "after": "data retention policy (how long data stays)",
                    }
                ],
            },
        )
        f1 = verified["flags"][0]
        self.assertEqual(
            verified["rewrite"][f1["rewrite_start"]:f1["rewrite_end"]],
            "data retention policy (how long data stays)",
        )

    def test_reject_incompatible_overlapping_before_after_cards(self):
        base = {
            "passage": "The data retention policy expires soon.",
            "flags": [
                {"id": "F1", "feature": "compound", "start": 4, "end": 25, "line": 1, "quote": "data retention policy", "evidence": "e"},
                {"id": "F2", "feature": "phrase", "start": 26, "end": 33, "line": 1, "quote": "expires", "evidence": "e"},
            ],
            "code": [],
            "protected": [],
            "sentences": [[0, 39]],
            "method": {},
            "attachment_limits": [],
        }
        with self.assertRaisesRegex(ValueError, "modifies context quoted by another edit"):
            verify_review(
                base,
                {
                    "additions": [],
                    "judgments": [
                        {
                            "ids": ["F1"],
                            "decision": "Revise",
                            "reason": "Simplify",
                            "before": "The data retention policy expires",
                            "after": "The retention policy expires",
                        },
                        {
                            "ids": ["F2"],
                            "decision": "Revise",
                            "reason": "Clarify verb",
                            "before": "The data retention policy expires",
                            "after": "The data retention policy ends",
                        },
                    ],
                },
            )

    def test_editing_only_second_of_two_identical_phrases(self):
        emails = [f for f in self.flags("denominal") if f["quote"] == "Email"]
        change = self.revise(emails[1]["id"], "Email", "Send")
        output = render(self.scan, self.review([change]))
        self.assertTrue(output.endswith(self.text.replace("Email the invoice. Email", "Email the invoice. Send", 1)))

    def test_protected_source_and_sentence_boundaries(self):
        emails = [f for f in self.flags("denominal") if f["quote"] == "Email"]
        for change in [
            self.revise(emails[2]["id"], "Email", "Send"),
            self.revise(emails[0]["id"], "Email the invoice. Email the invoice.", "Send the invoice."),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                render(self.scan, self.review([change]))

    def test_required_id_and_faithful_keep(self):
        self.assertTrue(render(self.scan, self.review()).endswith(self.text))
        judgments = self.review()
        judgments["judgments"][0]["ids"].pop()
        with self.assertRaisesRegex(ValueError, "Missing decisions"):
            render(self.scan, judgments)

    def test_editorial_addition_with_repeated_substring(self):
        addition = {"feature": "animacy", "quote": "the invoice", "occurrence": 2,
                    "evidence": "Fixture for repeated source spans."}
        review = self.review([self.revise("E1", "the invoice", "the receipt")], [addition])
        self.assertTrue(render(self.scan, review).endswith(
            self.text.replace("Email the invoice. Email the invoice.", "Email the invoice. Email the receipt.", 1)))

    def test_editorial_additions_support_all_seven_features_including_qualitative_phrase_and_attachment(self):
        additions = [
            {
                "feature": "phrase",
                "quote": "unit 4",
                "occurrence": 1,
                "evidence": "Editorial observation: readers outside the facility may not know what unit 4 refers to.",
            },
            {
                "feature": "distance",
                "quote": "The key the clerk the agency hired misplaced may open",
                "occurrence": 1,
                "evidence": "Editorial observation: subject 'key' is separated from 'may open' by two nested clauses.",
            },
            {
                "feature": "attachment",
                "quote": "expires May 4",
                "occurrence": 1,
                "evidence": "Editorial reading: could mean expiration at the start or end of May 4 (not Link Grammar evidence).",
            },
        ]
        clarify = {
            "ids": ["E3"],
            "decision": "Clarify",
            "reason": "Specify whether expiration happens at the start or end of May 4.",
            "before": "",
            "after": "",
        }
        verified = verify_review(self.scan, self.review([clarify], additions))
        by_id = {f["id"]: f for f in verified["flags"]}
        self.assertEqual(by_id["E1"]["origin"], "editorial")
        self.assertEqual(by_id["E1"]["evidence_kind"], "editorial_qualitative")
        self.assertEqual(by_id["E2"]["feature"], "distance")
        self.assertEqual(by_id["E3"]["feature"], "attachment")
        self.assertEqual(by_id["E3"]["decision"], "Clarify")
        self.assertEqual(by_id["E3"]["evidence_kind"], "editorial_qualitative")
        # Clarify on editorial attachment protects its span against edits.
        conflicting = self.revise(
            self.flags("compound")[0]["id"],
            "data retention policy expires May 4",
            "policy for retaining data ends May 4",
        )
        with self.assertRaisesRegex(ValueError, "unresolved reading"):
            verify_review(
                self.scan,
                self.review([clarify, conflicting], additions),
            )
        markdown = render(self.scan, self.review([clarify], additions))
        self.assertIn("E3 · line", markdown)
        self.assertIn("editorial candidate", markdown)

    def test_verify_review_distinct_flagged_repetitions_and_cli_scan_json_stdin(self):
        emails = [f for f in self.flags("denominal") if f["quote"] == "Email"]
        rel = self.flags("relative")[0]
        changes = [
            self.revise(emails[1]["id"], "Email", "Send"),
            self.revise(rel["id"], "The key the clerk", "The key that the clerk"),
        ]
        verified = verify_review(self.scan, self.review(changes))
        self.assertEqual(verified["summary"]["decisions"]["Revise"], 2)
        self.assertEqual(len(verified["edits"]), 2)
        for edit in verified["edits"]:
            self.assertEqual(
                verified["rewrite"][edit["rewrite_start"]:edit["rewrite_end"]],
                edit["replacement"],
            )
        # Only the 3 distinct flagged Email spans are counted (code-fenced Email is excluded).
        email_flags = [f for f in verified["flags"] if f["quote"] == "Email"]
        self.assertEqual([f["quote_occurrence_index"] for f in email_flags], [1, 2, 3])
        self.assertTrue(all(f["quote_occurrences"] == 3 for f in email_flags))

        # Two rules on one identical span do NOT count as a repeated quote.
        single_span_two_rules = {
            "passage": "The data retention policy expires.",
            "flags": [
                {"id": "F1", "feature": "compound", "start": 4, "end": 25, "line": 1, "quote": "data retention policy", "evidence": "a"},
                {"id": "F2", "feature": "phrase", "start": 4, "end": 25, "line": 1, "quote": "data retention policy", "evidence": "b"},
            ],
            "code": [],
            "protected": [],
            "sentences": [[0, 34]],
            "method": {},
            "attachment_limits": [],
        }
        v_single = verify_review(
            single_span_two_rules,
            {"additions": [], "judgments": [{"ids": ["F1", "F2"], "decision": "Keep", "reason": "Clear.", "before": "", "after": ""}]},
        )
        self.assertEqual(v_single["summary"]["repeated_quote_groups"], 0)
        self.assertEqual([f["quote_occurrences"] for f in v_single["flags"]], [1, 1])

        # CLI --scan-json verifies piped stdin when nonempty, allows empty stdin, and emits JSON.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            scan_file = tmp_path / "scan.json"
            dec_file = tmp_path / "decisions.json"
            scan_file.write_text(json.dumps(self.scan), encoding="utf-8")
            dec_file.write_text(json.dumps(self.review(changes)), encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS_DIR / "review_cli.py"),
                "--scan-json",
                str(scan_file),
                "--decisions",
                str(dec_file),
                "--format",
                "json",
            ]
            # Empty stdin succeeds.
            empty_proc = subprocess.run(cmd, input=b"", capture_output=True, check=True)
            self.assertEqual(json.loads(empty_proc.stdout.decode("utf-8"))["rewrite"], verified["rewrite"])
            # Matching piped stdin succeeds.
            match_proc = subprocess.run(cmd, input=self.text.encode("utf-8"), capture_output=True, check=True)
            self.assertEqual(json.loads(match_proc.stdout.decode("utf-8"))["rewrite"], verified["rewrite"])
            # Mismatched piped stdin fails loudly.
            mismatch_proc = subprocess.run(cmd, input=b"wrong source text", capture_output=True)
            self.assertNotEqual(mismatch_proc.returncode, 0)
            self.assertIn(b"does not match --scan-json", mismatch_proc.stderr)


if __name__ == "__main__":
    unittest.main()
