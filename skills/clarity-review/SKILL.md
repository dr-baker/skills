---
name: clarity-review
description: Scan English prose for six features associated with reading effort. Use for a clarity audit, audience-specific edit, or faithful proposed rewrite, including when wording should stay or the author needs to resolve ambiguity.
---

# Clarity review

Run `scripts/review --prompt-only --audience "intended reader" draft.md` for the complete passage, numbered sentences, evidence, response format and [editorial rubric](rubric.md). In chat, act as the editor. Review every sentence, including headings and sentences with no cues. Try a faithful alternative when the reader has to recover an actor, condition or attachment. Give one reason for each distinct problem and label it a clarity edit, copyedit or question for the author. An empty issue list records a sentence that reads clearly. Use E IDs for editorial additions.

Save the response in the [judgment format](scripts/judgments.schema.json) and run `scripts/review --decisions decisions.json draft.md` to validate it and assemble the rewrite. Read each entire revised sentence in its paragraph before returning it. Present the decisions and proposed rewrite with the complete flag inventory available separately. Use `--format json` for exact source and rewrite spans, or `--scan-json scan.json` to reuse saved evidence. Edit the original file only on request.

## Command line

```sh
~/.agents/skills/clarity-review/scripts/review --scan draft.md
~/.agents/skills/clarity-review/scripts/review --audience "new maintainers" draft.md
```

The first command emits local evidence with zero-based, end-exclusive Unicode character offsets. The second sends the passage and sentence-grouped cues to the configured Codex CLI for an editorial review. File and stdin work in all modes. Use `--prompt-only` to take the request to another editor. Dependencies install on first use through uv. The Python environment takes about 1.2 GiB on Apple silicon. Scans then run locally. Optional prepositional phrase checks use the system Link Grammar library and English dictionary (`brew install link-grammar` on macOS). Their availability and search limits appear in the inventory. Use `--no-attachments` to skip them.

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
