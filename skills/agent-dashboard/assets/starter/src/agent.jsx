import { definePrimitive } from "@ui-sdk/core"
import { createAgent } from "@ui-sdk/react/agent"
import { usePart, usePrimitive } from "@ui-sdk/react/primitive"

export function installAgent() {
  const agent = createAgent()
  window.agent = agent
  return agent
}

export function makeReport({ name, label, initial, describe, actions }) {
  const describeState = (selection) => ({ ...describe(selection), selection })
  const initialState = describeState(initial)
  const publicKeys = Object.keys(initialState)
  const primitive = definePrimitive({
    name,
    controlled: publicKeys,
    state: () => initialState,
    api({ store }) {
      return Object.fromEntries(Object.entries(actions).map(([action, transition]) => {
        function apply(...args) {
          const { selection, options } = store.get()
          const choices = options?.[action]
          if (choices && (args.length !== 1 || !choices.includes(args[0]))) {
            throw new RangeError(`${action} expects one of: ${choices.join(", ")}`)
          }
          const next = describeState(transition(selection, ...args))
          // The SDK merges patches. Clear absent fields when a selection has no result.
          store.set(Object.fromEntries(publicKeys.map(key => [key, next[key] ?? null])))
        }
        return [action, apply]
      }))
    },
    slots: (slot) => ({ root: slot({ state: (state) => state }) }),
    agent: { actions: Object.keys(actions) },
  })

  return function Report({ children }) {
    const handle = usePrimitive(primitive, {})
    return usePart(handle, "root", {}, {
      "aria-label": label,
      children: (snapshot) => children(snapshot, handle.api),
    }, "section")
  }
}
