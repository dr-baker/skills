import React from "react"
import { createRoot } from "react-dom/client"
import { CartesianGrid, Line, LineChart, ReferenceLine, XAxis, YAxis } from "recharts"
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "./ui/chart"
import { ReportChoices } from "./ui/report-choices"
import { installAgent, makeReport } from "./agent"

const tickets = { Standard: [2, 4, 4, 8, 12, 36, null], Expedited: [1, 2, 3, 4, 16] }
const targets = [4, 8, 24]
const series = { percent: { label: "Resolved (%)", color: "var(--series-2)" } }
const source = "Illustrative ticket log"

function describe({ queue, target }) {
  const waits = tickets[queue].filter((value) => value !== null)
  const closed = waits.length
  const within = waits.filter((hours) => hours <= target).length
  const times = [...new Set([0, ...waits])].sort((a, b) => a - b)
  const curve = times.map((hours) => {
    const cumulative = waits.filter((value) => value <= hours).length
    return { hours, cumulative, percent: closed ? (100 * cumulative) / closed : null }
  })
  return {
    options: { selectQueue: Object.keys(tickets), setTarget: targets },
    curve,
    source,
    unit: "hours",
    readings: {
      within,
      closed,
      pending: tickets[queue].length - closed,
      percent: closed ? (100 * within) / closed : null,
    },
  }
}

const Report = makeReport({
  name: "resolution-times",
  label: "Ticket resolution times",
  initial: { queue: "Standard", target: 8 },
  actions: {
    selectQueue: (state, queue) => ({ ...state, queue }),
    setTarget: (state, target) => ({ ...state, target }),
  },
  describe,
})

function Resolution({ snapshot, actions }) {
  const { selection, readings, curve, options } = snapshot
  return (
    <>
      <header>
        <h1>Resolution times</h1>
        <label>
          Ticket queue{" "}
          <select value={selection.queue} onChange={(event) => actions.selectQueue(event.target.value)}>
            {options.selectQueue.map((queue) => (
              <option key={queue}>{queue}</option>
            ))}
          </select>
        </label>
      </header>
      <section className="finding" aria-label="Time to resolution">
        <p className="finding-value">
          {readings.within} of {readings.closed}
        </p>
        <p>
          closed within {selection.target} hours in the {selection.queue} queue.
        </p>
        <ReportChoices label="Time target" value={selection.target} options={options.setTarget}
          format={(hours) => hours + " h"} onChange={actions.setTarget} />
      </section>
      <section aria-label="Cumulative share of resolved tickets">
        <h2>Cumulative share of resolved tickets</h2>
        <p className="muted">Resolution time in hours · {readings.pending} pending excluded</p>
        {readings.closed > 0 && (
          <ChartContainer config={series} className="plot">
            <LineChart accessibilityLayer data={curve} margin={{ top: 12, right: 20, bottom: 4, left: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis
                type="number"
                dataKey="hours"
                domain={[0, Math.max(curve.at(-1).hours, selection.target)]}
                tickFormatter={(v) => v + " h"}
              />
              <YAxis width={43} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={(v) => v + "%"} />
              <ReferenceLine x={selection.target} stroke="var(--axis)" strokeDasharray="4 3" />
              <ChartTooltip
                content={
                  <ChartTooltipContent
                    labelFormatter={(_, points) => points[0].payload.hours === 1 ? "1 hour" : points[0].payload.hours + " hours"}
                    formatter={(v) => Math.round(v) + "% resolved"}
                  />
                }
              />
              <Line
                dataKey="percent"
                type="stepAfter"
                stroke="var(--color-percent)"
                strokeWidth={2.5}
                dot={{ r: 3 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ChartContainer>
        )}
        <details>
          <summary>Exact cumulative counts</summary>
          <table aria-label="Resolution counts">
            <thead>
              <tr>
                <th scope="col">Within hours</th>
                <th scope="col">Resolved tickets</th>
              </tr>
            </thead>
            <tbody>
              {curve.map((point) => (
                <tr key={point.hours}>
                  <th scope="row">{point.hours}</th>
                  <td>{point.cumulative}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </section>
      <footer>{snapshot.source}. The denominator includes only tickets with a recorded resolution time.</footer>
    </>
  )
}

installAgent()
createRoot(document.getElementById("root")).render(
  <Report>{(snapshot, actions) => <Resolution snapshot={snapshot} actions={actions} />}</Report>,
)
