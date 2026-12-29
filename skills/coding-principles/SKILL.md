---
name: coding-principles
description: Review code design, especially configuration, resource ownership, and checks across modules.
---

Express invariants in types or fast checks where practical. Explain constraints the code cannot show.

Keep tunable defaults together, validated and typed. Prefer compiled defaults for shipping builds. Keep logic in code.

Separate domain logic from the GUI. Starting a CLI or test should not allocate hardware. Let the loaded resource own teardown so closing an unused service does nothing.

Commit data worth keeping. Clear disposable outputs you created and bound persistent caches. Preserve unique work and evidence needed for review.
