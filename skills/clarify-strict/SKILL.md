---
name: clarify-strict
description: Audit prose sentence by sentence with scanner evidence and verified edits.
---

From this directory, run `scripts/review --prompt-only draft.md` for the numbered text, evidence and [rubric](rubric.md). Use `--audience` if known. Review even unflagged sentences. Judge each flag in context.

Record each issue once in the [decision format](scripts/judgments.schema.json), leaving clear sentences with empty issue lists. Run `scripts/review --decisions decisions.json draft.md` to validate and assemble the rewrite. Check meaning against the original. Edit files only on request.

First use installs dependencies and builds local caches. See [scanner options and limits](references/scanner.md).
