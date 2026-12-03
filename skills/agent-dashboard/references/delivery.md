# Delivering a report

## Package

Edit the entry and title in `reports.json`. Run `npm run build -- index`. Give the reader `dist/index.html`. Keep the source and lockfile for data refreshes. The build compiles local Tailwind styles and bundles the selected React entry and its imports into the HTML. It prints the full gzipped size including data. A package present in the lockfile can contribute zero bytes to a given report. Use an ordinary static multi-file build when the host benefits from caching assets across many pages.

Keep fixed data local. The starter’s `src/csv.js` reads quoted fields and distinguishes blank, invalid, and measured zero. Decide whether to ship rows, a smaller set of columns, or summaries according to the comparisons and drilldowns the user needs. Editors change source and rebuild; viewers open the resulting file. Embed any fonts, images or other assets your new styles reference. For Apps Script a small doGet can serve the built HTML; for Claude Code Artifacts use its single-page export. Verify host-specific features in the actual host when required. [Apps Script](https://developers.google.com/apps-script/guides/html) · [Claude Code Artifact constraints](https://code.claude.com/docs/en/artifacts#page-constraints)

## Verify a decision, not a screenshot

Use a current Node LTS and npm. The browser checks use installed Google Chrome by default. Set `CHROME_BIN` for another locally installed Chromium executable.

The starter's `npm test` builds both examples and exercises their real pages in Chromium. Adapt the checks to the report being shipped. Place the output alone in a folder and open via file URL with networking off. Check a narrow viewport and a wide one. Inspect the page for clipping and the console for failures. For a live-data report, exercise its actual connected path as well.

| When the view contains… | Try this |
| --- | --- |
| Signed bars or differences | Supply values on either side of zero, zero and a missing observation. Inspect rendered geometry against the zero line. For one-sided slices also check that baseline and labels remain meaningful. Prefer the library rectangle; apply rounding only after testing both orientations. |
| Conditional text, ranges or denominators | Recalculate a published number directly from the input. Change scope and repeat. Check an empty result, partial period, or unknown denominator when plausible. Make missing and measured zero distinguishable. |
| Linked controls or plots | Use a pointer, then keyboard focus/activation. Check the committed filter, exact values, and headline together. Hover and leave to check the transient tooltip without accidentally changing the committed view. |
| An agent action | Discover it from a fresh SDK snapshot. Read, act, read again. Answer one data question using only the exposed interface. Check the answer against the source and verify the same transition through a visible control. |
| A table used to find extremes | Sort negative, zero, positive and missing cells. Confirm numeric order, the visible sort direction, and where missing values land. Filters should update counts and handle zero matches. |

The example test is specific on purpose. A new chart deserves checks for the behavior it actually promises. Record the input, action, and observed answer when reporting a pass.
