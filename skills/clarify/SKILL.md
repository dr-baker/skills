---
name: clarify
description: Use by default when someone asks for a clearer rewrite of an English sentence, passage, or draft file.
---

# Clarify

Run `~/.agents/skills/clarify/scripts/review --prompt-only` once. Pipe pasted text to standard input or pass the draft path. Add `--audience` for a named reader. For a single sentence, scan only that sentence. Use surrounding text only when supplied as context.

The command returns the source, flags grouped by feature or evidence, and editing prompt. Rewrite in chat in one pass and return the revised prose. Edit anywhere, even where the scanner missed a problem. Reuse the flags for another version of the same text. Rescan when the text or scan settings change.

For a shell rewrite, omit `--prompt-only` so the configured Codex CLI edits the passage. With a saved full scan, pass `--scan-json scan.json` alongside the source.

The sibling [clarify-strict](../clarify-strict/SKILL.md) scanner uses six checks from [Clark, Martin and Mahowald's study of reading effort](https://arxiv.org/html/2610.29162v1). An optional seventh finds phrases with multiple possible attachments.
