---
name: clarify-simple
description: Use by default when someone asks for a clearer rewrite of an English sentence, passage, or draft file.
---

# Simple clarity rewrite

Run `~/.agents/skills/clarify-simple/scripts/review --prompt-only` once. Send pasted text on standard input or pass the path to a draft file. Add `--audience` if the user names a reader. If the request covers one sentence, scan just that sentence. Use surrounding text only if the user supplied it as context.

The command returns the source, the flags grouped by feature or evidence, and the editing prompt. Rewrite the passage directly in chat in one pass. Return the revised prose. If the user wants another version of the same text, reuse the flags. Scan again if the text or scan settings change.

To get the rewrite from a shell, omit `--prompt-only`. The configured Codex CLI edits the passage. If you already have a full scan, supply `--scan-json scan.json` alongside the source.

This skill uses the scanner in the sibling [clarity-review skill](../clarity-review/SKILL.md). Six checks come from Clark, Martin, and Mahowald’s study of reading effort. An optional seventh check finds phrases that could modify more than one word. The editor can revise any part of the passage, including wording the scanner missed. [Source paper](https://arxiv.org/html/2610.29162v1)
