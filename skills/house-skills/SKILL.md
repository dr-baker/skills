---
name: house-skills
description: Manage Daniel's canonical git-tracked skills home and symlinks. Use when adding, installing, editing, moving, or retiring skills or deciding where a skill belongs.
---

# House skills

Keep one canonical copy in `~/.agents/skills/<name>/`. Edit there or through a symlink. Copies in harness directories drift apart.

## Layout

- `~/.agents` is the checkout of `https://github.com/dr-baker/skills`. The public repo tracks only skill folders allowed by `~/.agents/.gitignore`. Keep unpublished skills local and ignored in the same home. Never force-add them.
- `~/.claude/skills/` and `~/.codex/skills/` contain symlinks to the home. Only harness internals may be real directories:
  - Claude: `create-agent`, `subagents`
  - Codex: `codex-primary-runtime`, `usage-codex`, `model-subagents`. Never move `model-subagents/runs/`. Live runner logs use absolute paths.
- Keep pi's links in `~/Developer/pi Config/skills/` for discovery.
- Preserve the original Git metadata locally. Read it with `git --git-dir="$HOME/.agents/.local-history/pre-public-2026-10-02/git" log`.

## Procedures

Create `~/.agents/skills/<name>/SKILL.md` and link its folder into each harness that needs it:

```bash
ln -s ../../.agents/skills/<name> ~/.claude/skills/<name>
ln -s ../../.agents/skills/<name> ~/.codex/skills/<name>
```

Scripts inside skills must reference their own files via `~/.agents/skills/<name>/...`.

When retiring, move the canonical directory to `~/.agents/skills-archive/` and remove harness symlinks. Delete only on request.

Add a folder to the public allowlist only when Daniel requests publication. Commit public skill changes in `~/.agents` with `$commit-style`, then push that repo when publication is authorized.
