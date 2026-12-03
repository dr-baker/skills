---
name: agent-dashboard
description: Build or adapt interactive analytical dashboards with shadcn Charts, exact-value tables, and a UI SDK interface so people and agents can explore the same data. Use for dashboard authoring, standalone HTML export, and browser-based analytical verification.
---

Start with the decision a reader needs to make. Inspect the units, grain, coverage, and plausible comparisons in the data. Choose the story, visual encoding, controls, and page organization for this reader. One clear table can be the entire report.

**Start a report.** From this skill directory run `python3 scripts/new-report.py NEW_DIRECTORY`, then copy in your dataset and run `npm ci` there. For an existing app, bring over only the parts it needs. The starter contains two independent examples. Replace the example data, questions, titles and assertions. Keep the source that earns its place.

**Build on the stack.** The starter uses shadcn’s UI SDK base. Add interactive controls from that registry and use shadcn Charts with the full Recharts API. Reuse its scale, geometry, responsive container, and tooltip before drawing your own. Use semantic tables for lookup and TanStack Table for interactive row operations. For chart families, alternatives, and when another library earns its import, read [Choosing a visual](references/charts.md). For adding registry controls, saved styles and runnable components, read [Working patterns](references/patterns.md).

**Make the visible view operable.** Use the UI SDK for shared report actions and readable state. A chart, control, table, and sentence that describe one selection must agree. Hover previews can stay transient. For action design, discoverable values, and an agent's review and analysis workflows, read [Agent operation](references/agent.md).

**Ship and exercise it.** Run `npm run build -- index` for the standalone report. Check the delivered file with a person’s input path and the SDK, including one actual analytical answer independently computed from the source. For packaging, refreshes, and tests to adapt to this report, read [Delivery and checks](references/delivery.md).
