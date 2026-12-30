---
name: agent-dashboard
description: Build or adapt interactive analytical dashboards with shadcn Charts, exact-value tables, and a UI SDK interface so people and agents can explore the same data. Use for dashboard authoring, standalone HTML export, and browser-based analytical verification.
---

Start with the reader's decision. Check units, grain, coverage and plausible comparisons. Choose the story, encoding, controls and layout for that reader. A single clear table can be the report.

From this skill directory run `python3 scripts/new-report.py NEW_DIRECTORY`. Copy in the dataset and run `npm ci` there. Replace the two independent examples' data, questions, titles and assertions. Keep only useful source. For an existing app, bring over only what it needs.

The starter uses shadcn's UI SDK base. Get interactive controls from its registry. Use shadcn Charts and the full Recharts API. Reuse its scale, geometry, responsive container and tooltip before drawing custom elements. Use semantic tables for lookup and TanStack Table for interactive row operations. See [Choosing a visual](references/charts.md) for chart families, alternatives and when another library is justified. See [Working patterns](references/patterns.md) for registry controls, saved styles and runnable components.

Expose shared report actions and readable state through the UI SDK. Keep charts, controls, tables and prose in sync for the same selection. Hover previews can stay transient. See [Agent operation](references/agent.md) for action design, discoverable values and agent review and analysis workflows.

Build the standalone report with `npm run build -- index`. Exercise the delivered file through human input and the SDK. Independently compute at least one answer from the source data and compare it with the report. See [Delivery and checks](references/delivery.md) for packaging, refreshes and tests to adapt.
