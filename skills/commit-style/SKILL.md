---
name: commit-style
description: Review a diff, split independent changes into separate commits, and write commit messages with a changelog-style feature name followed by clear technical details. Use when asked to commit changes, split a diff into multiple commits, or write messages in Daniel's style.
---

Before staging, tell the user how you'll group the diff. Usually split work that can be reverted independently, even within one file. Keep required tests and supporting changes with their behavior. Separate unrelated cleanup, logging, experiments and refactors. Stage and commit each group separately.

Start with a short changelog outcome. Usually use lowercase except for proper names, without a prefix. Avoid vague 'updates' or 'misc' subjects. Unless the change explains itself, add a few bullets covering concrete behavior, rationale, constraints, tests or follow-ups. Give each bullet one idea.

```text
reliable Codex text-field detection

- prefer system-wide direct focus before bounded fallback traversal
- reject stale or ambiguous targets and cover the behavior with resolver tests
```
