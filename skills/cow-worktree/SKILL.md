---
name: cow-worktree
description: Create an isolated copy-on-write Git worktree under agent_features/.worktrees on macOS with APFS.
---

From the source repository, run the installed helper:

```sh
~/.agents/skills/cow-worktree/scripts/create-cow-worktree --branch <branch> --worktree agent_features/.worktrees/<slug>
```

The default requires cloning support and starts at committed HEAD. Local edits stay in the source checkout. Work in the new directory.

When retiring a checkout, preserve branches, unique files including ignored ones, uncommitted work, and anything in use.
