---
name: house-skills
description: Install, share, publish, or retire skills in the shared skills checkout.
---

Keep one source in `~/.agents/skills/<name>`. Link it from the clients that need it, such as `~/.codex/skills` and `~/.claude/skills`. Keep client internals in place. Never overwrite another copy.

The repository is public. Only publish requested folders through the allowlist in `.gitignore`. Keep private files and local history out of Git.

To retire a skill, remove its client links and move its source to `~/.agents/skills-archive/`. Check for callers first.
