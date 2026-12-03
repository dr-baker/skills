# A report a person or an agent can operate

Import `makeReport` and `installAgent` from the starter’s `src/agent.jsx`. Call `installAgent()` once at the browser entry point. It puts the real UI SDK agent on `window.agent`. A browser automation tool can access it by evaluating JavaScript in the dashboard’s frame. This works offline. An agent limited to the accessibility tree uses the visible controls and table.

## Operate a shadcn control

The examples register a shadcn radio group with the bridge automatically. Find its label in `snapshot()`, discover the offered items, and send its advertised action. For the ticket example the control is “Time target” and the action is `setValue`. Pick an item's advertised value, then read the report's updated numerator and denominator. Use the report action directly when several controls change together. Test a keyboard change in the other direction and check the control's checked state and report readings.

## Give the report a public interface

Create the report once, at module scope. Use names that identify what a person can do in this report. One action can update several related controls together.

```jsx
const Report = makeReport({
  name: "staffing",
  label: "Staffing by shift",
  initial: { shift: shifts[0] },
  actions: {
    chooseShift: (selection, shift) => ({ ...selection, shift }),
  },
  describe(selection) {
    return {
      options: { chooseShift: shifts },
      readings: summarizeShift(selection.shift),
      unit: "hours",
    }
  },
})
```

Render `<Report>{(snapshot, actions) => …}</Report>`. A labeled control calls `actions.chooseShift(value)`; a chart selection can call the same function. Build the headline, chart and exact-value table from that snapshot. Keep pointer hover local. Store fields such as active filters, sorting or drill-down when they determine which records the reader sees. Use immutable, deterministic transitions. For a choice, give its action an array of allowed string or number values in `options`. For a continuous range, search or multi-argument action, validate the inputs inside the transition and describe their units and bounds in the public state. Invalid actions throw before any state changes.

Return all public field names at initialization, with an empty list or null for unavailable results. Keep the shape stable across selections. The SDK supplies `component`, `label`, `actions` and `ref`; reserve those keys. Give each report a distinct label. Expose enough exact values, units, scope and coverage to reproduce the visible conclusion. For a large table, expose its visible page, total, current ordering, and the same search or pagination actions a person can use. Keep hidden source records and private fields out of the snapshot. Embedded HTML itself is readable by its recipient.

## Review the experience

Read the agent snapshot in the report’s frame. Discover the component’s current ref, actions and allowed inputs. Run one action, read again, then inspect the visible result. Here is the shift example:

```js
const agent = window.agent
const before = agent.snapshot().find(entry => entry.label === "Staffing by shift")
const shift = before.options.chooseShift.find(choice => choice !== before.selection.shift)
const result = await agent.act({
  steps: [{ ref: before.ref, action: "chooseShift", args: [shift] }],
})
if (!result.ok) throw Error(result.error?.message || "Shift selection failed")
const after = agent.snapshot().find(entry => entry.ref === before.ref)
```

Verify that the visible shift and exact readings match `after`. Use pointer or keyboard to go back, then check the SDK agrees. For a mode change that remounts the component, discover its new ref. A successful SDK call alone does not test the hit target, tooltip, keyboard focus, clipped labels, or table layout.

## Answer a question

Read the available dimensions and metric definition, set the requested slice, and check the resulting population and exact values. To answer “Which shift is furthest over plan?”, compare the same measure and period across shifts. Cite the two numbers, unit, scope and coverage in the answer. Treat a missing observation as unknown. Restore the starting filters when the user asked only for an answer, unless they asked to see the result on screen. Use ordinary browser controls for an operation the SDK does not advertise. If neither path can reveal a required measure, state what is missing.

The starter uses a page-local bridge. To integrate a host that accepts tools, use the SDK’s tool schemas and limit actions to the intended report and scope. Read the installed version’s permission and transport guidance before registering external tools. Publishing the file by itself does not connect an external model. [Component agent keys](https://ui-sdk.dev/docs/agents/connect-an-agent/your-components) · [SDK agent reference](https://ui-sdk.dev/docs/agents/connect-an-agent/reference)

### Browser-native discovery

For a browser with WebMCP, use the SDK's `registerTools` with the bridge returned by `installAgent()`. Register once at app startup and keep the cleanup function if your host unmounts the app. The browser-side registration is a no-op in browsers without `document.modelContext`; the local bridge continues to work. For example, to share just the shift example’s navigation with the browser agent:

```js
import { registerTools } from "@ui-sdk/react/agent"

const removeTools = registerTools(installAgent(), {
  allow: step => step.component === "staffing" && step.action === "chooseShift" && !step.confirm,
})
```

Adapt those names to the report’s public actions. A tool-capable host can use `snapshot`, `query` and `act` through these registrations. For reports with multiple primitives, `agent.query({text, within})` helps find an item in a long list. A dashboard that embeds data needs no model or API key to expose these operations. [Tool registration and supported browsers](https://ui-sdk.dev/docs/agents/connect-an-agent/reference)
