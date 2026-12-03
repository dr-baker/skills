import { useId } from "react"
import { RadioGroup, RadioGroupItem } from "./radio-group"

export function ReportChoices({ label, value, options, onChange, format = String }) {
  const labelId = useId()
  function selectOption(value) {
    const option = options.find(candidate => String(candidate) === value)
    if (option !== undefined) onChange(option)
  }
  return (
    <div className="report-choices">
      <span id={labelId}>{label}</span>
      <RadioGroup aria-labelledby={labelId} value={String(value)} onValueChange={selectOption}
        className="flex flex-wrap items-center gap-x-4 gap-y-1">
        {options.map(option => (
          <label key={option}>
            <RadioGroupItem value={String(option)} aria-label={format(option)} />
            {format(option)}
          </label>
        ))}
      </RadioGroup>
    </div>
  )
}
