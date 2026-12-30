---
name: agents-md-charter
description: How Daniel likes AGENTS.md files written — a slim project charter, not documentation. Use when creating or editing an AGENTS.md or CLAUDE.md for any project.
---

# Project charter

Keep AGENTS.md to roughly one page. Help new agents understand the project and find their way. Leave implementation details to types and tests. Use these sections in order.

1. **What we're after**. In a paragraph or two, explain the goal, why the project exists and the few concepts driving the work.
2. **Where to go**. Point to source modules and the README, one line per directory or document. Omit internals.
3. **Ground rules**. List only the few invariants that must never be violated. Leave out style guidance.
4. **Vocabulary**. Define shared terms in one line each. Homemade acronyms are welcome, such as FFD for fat-finger detection.

Keep CLAUDE.md to one or two lines pointing to AGENTS.md. Never duplicate the charter. When goals change, replace the goal paragraph. Git keeps the history.
