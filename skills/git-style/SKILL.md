---
name: git-style
description: Choose how to isolate and land Git changes.
---

Keep first-parent history readable as a changelog. A small fix can stand alone. Isolate risky or concurrent work on a branch and test there when possible.

Follow the project's review and branch rules. For an authorized local merge, use `--no-ff` unless asked otherwise. Include visual evidence for UI changes and leave subjective interaction checks to the reviewer.
