---
name: clarify-strict
description: Audit English prose for six features associated with reading effort. Use when the user wants the evidence, a decision for every sentence, and a verified rewrite for the intended audience.
---

# Clarify strict

From this skill’s directory, run `scripts/review --prompt-only --audience "intended reader" draft.md`. It returns the passage, numbered sentences, evidence, response format, and [editorial rubric](rubric.md). Act as the editor in chat. Read every sentence, including headings and sentences the scanner did not flag. Try another formulation if a reader has to work out who acted, when a condition applies, or what a phrase modifies.

Record each distinct problem once. Give the reason and classify it as a clarity edit, a copyedit, or a question for the author. For a clear sentence, leave the issue list empty. Give editorial additions E IDs.

Save the decisions in the [judgment format](scripts/judgments.schema.json). Run `scripts/review --decisions decisions.json draft.md` to check them and assemble the rewrite. Reread each revised sentence in its paragraph. Present the decisions and the rewrite. Make the full flag list available separately. Use `--format json` for exact spans in the source and rewrite. Use `--scan-json scan.json` to reuse saved evidence. Edit the original file only on request.

## Command line

```sh
~/.agents/skills/clarify-strict/scripts/review --scan draft.md
~/.agents/skills/clarify-strict/scripts/review --audience "new maintainers" draft.md
```

The first command reports local findings. Each span starts at a zero-based Unicode character offset and ends just before the second offset. The second command sends the passage and each sentence’s cues to the configured Codex CLI for review. All modes accept a file or standard input. Use `--prompt-only` to take the request to another editor.

On first use, uv installs the dependencies and builds local caches for the ONNX-quantized `en_core_web_trf` encoder and SQLite reference index (about 480 MiB total on Apple silicon, with no PyTorch runtime). Subsequent scans execute the cached Python environment directly. For the optional prepositional phrase check, install the system Link Grammar library and its English dictionary (`brew install link-grammar` on macOS). The inventory reports whether this check ran and which search limits it reached. Use `--no-attachments` to skip it.

See the [design review, flowchart and measured trade-offs](references/review.md) for the detection methods and their limits.

## What the flags support

| Feature | Evidence | What the editor decides |
|---|---|---|
| Unusual word combinations | Look up short word sequences in a published English reference sample. Each flag gives the corpus observation. | Is the phrase unfamiliar to this audience, or the exact term they expect? |
| Long dependencies | A pinned spaCy parse supplies the two linked words. Count intervening words, excluding punctuation. The default flag starts at six, adjustable with `--gap`. | Will a reader lose track of the subject, object, or modifier? |
| Reduced object relatives | Detect a noun followed by a relative clause with an explicit subject, no overt marker, and a candidate object gap. | Would restoring “that” or reordering the clause make the first reading easier? |
| Stacked nouns | Collect a parsed compound with at least three nouns, including established names. | Does the reader know how the nouns relate? |
| Nouns used as verbs | Check the parsed verb against lexical evidence. Read for coinages and contextual senses the dictionary can miss. | Does the verb name the action precisely? |
| Inanimate subjects with typically animate verbs | Check subject–verb pairs against lexical evidence for the noun and verb. | Is the agent or action hard to recover? |
| Competing attachments (extension) | For sentences with a parsed preposition, Link Grammar compares attachments across bounded complete parses of the same phrase. | Do the readings imply different things here? Can surrounding prose settle which one the author means? |

The paper found unusual word combinations and inanimate subjects with typically animate verbs more often in all nine models than in human writing. Most models also showed longer dependencies, more noun stacks, and more reduced object relatives in conversation. Denominal verbs stood out against translated paraphrases. The authors measured linguistic features associated with processing effort. They did not test whether readers understood individual sentences. [Paper and methods](https://arxiv.org/html/2610.29162v1)

This tool adapts the measures for editing individual passages. The CPU parser uses the same English transformer model as the paper. The authors used genre-matched reference data and corpus-level measures of length and perplexity. Python documentation provides a second source of word pairs. Run `python3 scripts/web_pairs.py` once to add the pinned web bigram lookup. Attested pairs and pairs containing a word missing from the general reference move into the background. Every raw match and its reason remains available through `--scan` and the verified inventory. Overlapping phrase cues are grouped in the editor’s packet. Parse errors, specialist vocabulary, and novel usages limit recall. A local scan lists every match to its rules. An editorial pass can add missed candidates and explain false positives. [spaCy model](https://spacy.io/models/en#en_core_web_trf) · [Link Grammar](https://github.com/opencog/link-grammar)
