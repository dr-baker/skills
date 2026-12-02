---
name: clarify-simple
description: Default for requests to rewrite English text for clarity. Use for a pasted sentence, a passage, or a draft file.
---

# Simple clarity rewrite

Run `~/.agents/skills/clarify-simple/scripts/review --prompt-only` once. Pass pasted text on stdin or append the path to a draft. Use `--audience` when the user specifies a reader. For a sentence-only request, scan that sentence. Use surrounding text to interpret it only when supplied for that purpose.

Use the returned source, grouped flags, and rewrite instructions to edit directly in this chat. Rewrite the whole requested passage in one pass and return the revised prose. For another take on the same source and scan settings, reuse the flags already in context. Rescan when the text changes.

From a standalone shell, omit `--prompt-only` to have the configured Codex CLI write the revision. To reuse an existing full scan, pass `--scan-json scan.json` with the source.

The scanner comes from the sibling [clarity-review skill](../clarity-review/SKILL.md). Its six main checks adapt the features studied by Clark, Martin, and Mahowald. A separate optional check looks for phrases that could modify more than one word. The editor can also improve wording that triggered no flag. [Source paper](https://arxiv.org/html/2610.29162v1)
