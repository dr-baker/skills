---
name: sql-style
description: Write or review compact analytical SQL, including Snowflake reports.
---

Prefer lowercase keywords, snake_case aliases and dimensions before metrics. Give each CTE a clear grain. Use the engine's idioms where they simplify the calculation.

For shared reports, name units, time boundaries and tie rules. Check join cardinality before combining aggregates. Preserve intended unmatched rows. Derive weighted rates from totals and distinguish zero from missing data.

Check boundary cases and totals. Use a query profile to support speed claims.
