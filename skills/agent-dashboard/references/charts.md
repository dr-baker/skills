# Choosing a visual

Start with what the reader will compare. These families recur across dashboard guidance. They are a vocabulary to choose from; there is no required chart mix, sequence, or layout. Two readers of the same data might need different views.

| What matters to the reader | Plausible choices | Detail that changes the choice |
| --- | --- | --- |
| Exact values, units, exceptions | Table, annotated number, short ranked list | Put units and comparison period where the reader sees the value. A single exception may need one sentence. |
| Order and magnitude | Sorted bars, dots, small multiples | Bars encode length from zero. Dots suit close values where a narrower, explicitly labeled scale helps. |
| Change through time | Line, step, slope, columns, small multiples | Sparse endpoints and continuous trends answer different questions. Preserve calendar gaps and uneven intervals when they affect the reading. |
| Distance from a target or reference | Diverging bars, bullet with target tick, paired dots, reference band | Choose a meaningful origin. Separate difference in percentage points from relative percent change. A historical interval conveys variation around a mean. |
| Distribution or uncertainty | Histogram, empirical cumulative curve, dot strip, box plot, quantile band | Show the sample size and define the interval. Bins or quantiles can hide individual observations in small groups. |
| Relationship between measures | Scatter, faceted scatter, binned density | Preserve the paired observations. Overplotting can call for binning or transparency. |
| Composition, flows, or stages | Stacked or normalized bars, area, a few labeled slices, waterfall, stage table | Define the whole. Distinguish changing share from changing volume. Ordered stages only imply conversion if the denominator supports it. |
| Patterns across two dimensions or locations | Heatmap, small multiples, map, ranked table | A cohort heatmap needs comparable age and coverage. A map earns its space when location matters; use a meaningful denominator for regional comparisons. |

A chart can combine these ideas or go beyond them. Put the strongest comparison within easy reach, give it room, and use disclosure for methods and detailed records. Prefer a real control or exact values alongside a hover-only discovery. Pick colors by meaning and keep them consistent across views. Show units, reference, and missing coverage where they change the answer.

## Library choices

- **shadcn + Recharts is the default.** The shadcn gallery supplies area, bar, line, pie, radar, radial, and tooltip examples. Its chart component accepts Recharts children directly. Reach for scatter, reference bands, composed charts, brushes, native stacks, custom ticks or marks on the library's scales whenever useful. An example gallery is a starting point. [Gallery](https://ui.shadcn.com/charts) · [Chart component](https://ui.shadcn.com/docs/components/chart) · [Recharts examples](https://recharts.github.io/en-US/examples/)
- **TanStack Table** owns row models, sorting, filtering, grouping, and pagination; shadcn or semantic HTML owns the presentation. Keep numeric sort keys separate from formatted strings. [shadcn data table](https://ui.shadcn.com/docs/components/data-table) · [TanStack Table v8](https://tanstack.com/table/v8/docs/introduction)
- **TanStack Charts** is a separate package, `@tanstack/charts`. Consider it when headless mark definitions, renderer choice, or selective imports serve the project. Its React adapter and its tooltip are a different integration from shadcn's Recharts container. Test the actual alternative before switching. [Installation and adapters](https://tanstack.com/charts/latest/docs/installation)
- **Observable Plot** is useful for faceting, binning, distributions, and layered statistical marks. Use another specialist engine when it saves substantial custom geometry. Carry over labels, formatting, state, and accessible exact values. Compare the final artifact sizes when introducing a second engine. [Marks](https://observablehq.com/plot/features/marks) · [Binning](https://observablehq.com/plot/transforms/bin)

The UK Government Analysis Function gives practical guidance on selection, axes, baselines, alternatives and testing. The Financial Times Visual Vocabulary groups visual forms by the relationships they reveal. These informed the families above; they do not establish a frequency ranking of dashboard charts. [Analysis Function](https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-charts/) · [Financial Times Visual Vocabulary](https://github.com/Financial-Times/chart-doctor/tree/main/visual-vocabulary)
