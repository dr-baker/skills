import React from "react"
import { createRoot } from "react-dom/client"
import { createTable, getCoreRowModel, getSortedRowModel } from "@tanstack/react-table"
import { Bar, BarChart, CartesianGrid, ReferenceLine, XAxis, YAxis } from "recharts"
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "./ui/chart"
import { ReportChoices } from "./ui/report-choices"
import { installAgent, makeReport } from "./agent"

import { readCsv } from "./csv"
import rosterCsv from "./staffing.csv"

const roster = readCsv(rosterCsv, { required: ["period", "team"], numbers: ["planned", "staffed"] })
const periods = [...new Set(roster.map((row) => row.period))]
const sortModes = ["team-asc", "team-desc", "gap-asc", "gap-desc"]
const columns = [
  { accessorKey: "team", sortingFn: "text" },
  { id: "gap", accessorFn: (row) => row.gap ?? undefined, sortingFn: "basic", sortUndefined: "last" },
]
const chartConfig = { gap: { label: "Staffed minus planned (h)", color: "var(--series-1)" } }
const hours = (value) => (value == null ? "Unreported" : `${value > 0 ? "+" : ""}${value} h`)

function readingsFor({ period, sort }) {
  const data = roster.filter((row) => row.period === period).map(({team, planned, staffed}) => ({
    team,
    planned,
    staffed,
    gap: staffed === null || planned === null ? null : staffed - planned,
  }))
  const [id, direction] = sort.split("-")
  const table = createTable({
    data,
    columns,
    getRowId: (row) => row.team,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })
  table.setOptions((options) => ({
    ...options,
    state: { ...table.initialState, sorting: [{ id, desc: direction === "desc" }] },
  }))
  const readings = table.getSortedRowModel().rows.map((row) => row.original)
  return {
    readings,
    chartRows: data,
    unit: "hours",
    source: "Illustrative weekly roster",
    coverage: { reported: data.filter((row) => row.gap !== null).length, total: data.length },
    options: { selectPeriod: periods, sortRows: sortModes },
  }
}

const Report = makeReport({
  name: "staffing-coverage",
  label: "Staffing coverage",
  initial: { period: periods[0] ?? null, sort: "team-asc" },
  actions: {
    selectPeriod: (state, period) => ({ ...state, period }),
    sortRows: (state, sort) => ({ ...state, sort }),
  },
  describe: readingsFor,
})

function SortHeader({ field, label, sort, sortRows }) {
  const active = sort.startsWith(field + "-")
  const desc = sort.endsWith("-desc")
  const next = active ? (desc ? "asc" : "desc") : field === "gap" ? "desc" : "asc"
  return (
    <th scope="col" aria-sort={active ? (desc ? "descending" : "ascending") : undefined}>
      <button onClick={() => sortRows(field + "-" + next)}>
        {label}
        <span aria-hidden="true">{active ? (desc ? " ↓" : " ↑") : " ↕"}</span>
      </button>
    </th>
  )
}

function Coverage({ snapshot, actions }) {
  const { selection, coverage, chartRows, readings, source, options } = snapshot
  if (!options.selectPeriod.length) return <><h1>Staffing coverage</h1><p>No staffing records are available.</p></>
  const onPlan = chartRows.filter((row) => row.gap === 0).map((row) => row.team)
  const missing = chartRows.filter((row) => row.gap === null).map((row) => row.team)
  return (
    <>
      <header>
        <h1>Staffing coverage</h1>
        <ReportChoices label="Coverage period" value={selection.period}
          options={options.selectPeriod} onChange={actions.selectPeriod} />
      </header>
      <section aria-label="Staffed hours minus planned hours">
        <h2>Staffed hours minus planned hours</h2>
        <p className="muted">
          {selection.period} · {coverage.reported} of {coverage.total} teams reported
        </p>
        <ChartContainer className="plot" config={chartConfig}>
          <BarChart accessibilityLayer data={chartRows} margin={{ top: 12, right: 12, bottom: 3, left: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="team" interval={0} tickLine={false} />
            <YAxis width={39} tickFormatter={(v) => v + " h"} tickLine={false} axisLine={false} />
            <ReferenceLine y={0} stroke="var(--axis)" />
            <ChartTooltip content={<ChartTooltipContent />} cursor={{ fill: "var(--muted)" }} />
            <Bar dataKey="gap" fill="var(--color-gap)" maxBarSize={48} isAnimationActive={false} />
          </BarChart>
        </ChartContainer>
        {(onPlan.length > 0 || missing.length > 0) && (
          <p className="muted">
            {onPlan.length > 0 && `On plan: ${onPlan.join(", ")}. `}
            {missing.length > 0 && `Unreported: ${missing.join(", ")}.`}
          </p>
        )}
      </section>
      <section aria-label="Team hours">
        <h2>Team hours</h2>
        <table aria-label="Team hours">
          <thead>
            <tr>
              <SortHeader field="team" label="Team" sort={selection.sort} sortRows={actions.sortRows} />
              <th scope="col">Planned</th>
              <th scope="col">Staffed</th>
              <SortHeader field="gap" label="Gap" sort={selection.sort} sortRows={actions.sortRows} />
            </tr>
          </thead>
          <tbody>
            {readings.map((row) => (
              <tr key={row.team}>
                <th scope="row">{row.team}</th>
                <td>{row.planned === null ? "Unreported" : row.planned + " h"}</td>
                <td>{row.staffed === null ? "Unreported" : row.staffed + " h"}</td>
                <td>{hours(row.gap)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <footer>
        {source}. Each team’s gap uses its reported staffed hours and planned hours for the same week.
      </footer>
    </>
  )
}

installAgent()
createRoot(document.getElementById("root")).render(
  <Report>{(snapshot, actions) => <Coverage snapshot={snapshot} actions={actions} />}</Report>,
)
