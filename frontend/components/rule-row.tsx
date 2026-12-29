'use client'
import { memo, type Dispatch, type SetStateAction } from 'react'
import { Minus, Plus, RotateCcw, Star, Undo2 } from 'lucide-react'
import { edit, inputValue, label, type Draft, type Value, type Rule } from '@/lib/rules'

function RuleInput({
  rule,
  value,
  onEdit,
  error,
}: {
  rule: Rule
  value: boolean | string
  onEdit: (v: string | boolean) => void
  error?: string
}) {
  if (typeof value === 'boolean')
    return (
      <button
        role="switch"
        aria-checked={value}
        aria-label={rule.title}
        aria-describedby={'hint-' + rule.name}
        className="toggle-switch"
        onClick={() => onEdit(!value)}
      />
    )
  const n = Number(value)
  const min = rule.min!,
    max = rule.max!
  return (
    <div className="stepper">
      <button
        aria-label={'Уменьшить — ' + rule.title}
        disabled={n <= min}
        onClick={() => onEdit(String(Math.max(min, Math.min(n - 1, max))))}
      >
        <Minus />
      </button>
      <input
        type="number"
        step={1}
        value={value}
        min={min}
        max={max}
        required
        aria-label={rule.title}
        aria-invalid={!!error}
        aria-describedby={'hint-' + rule.name}
        onChange={(e) => onEdit(e.target.value)}
      />
      <button
        aria-label={'Увеличить — ' + rule.title}
        disabled={n >= max}
        onClick={() => onEdit(String(Math.min(max, Math.max(n + 1, min))))}
      >
        <Plus />
      </button>
    </div>
  )
}

type RowProps = {
  rule: Rule
  original: Value
  input?: boolean | string
  error?: string
  changed: boolean
  ids: boolean
  marked: boolean
  onStar: (key: string) => void
  setDraft: Dispatch<SetStateAction<Draft>>
}

export const RuleRow = memo(function RuleRow({
  rule,
  original,
  input,
  error,
  changed,
  ids,
  marked,
  onStar,
  setDraft,
}: RowProps) {
  const key = rule.name
  const value = input ?? inputValue(original)
  const isDefault = inputValue(rule.default) === value
  const change = (v: string | boolean) => setDraft((draft) => edit(draft, key, v, original))
  return (
    <div className={'rule-row' + (changed ? ' editing' : '')}>
      <button
        className="icon ghost star"
        aria-pressed={marked}
        aria-label={'В избранное — ' + rule.title}
        title={marked ? 'Убрать из избранного' : 'В избранное'}
        onClick={() => onStar(key)}
      >
        <Star />
      </button>
      <div className="rule-description">
        <strong>{rule.title}</strong>
        {ids && <code>{key}</code>}
        <p id={'hint-' + key}>{rule.hint}</p>
        {error ? (
          <p role="alert" className="error">
            {error}
          </p>
        ) : changed ? (
          <small className="before">Сейчас · {label(original)}</small>
        ) : !isDefault ? (
          <small>По умолчанию · {label(rule.default)}</small>
        ) : null}
      </div>
      <div className="row rule-actions">
        {(changed || !isDefault) && (
          <button
            className="ghost icon"
            aria-label={(changed ? 'Отменить правку — ' : 'Вернуть стандарт — ') + rule.title}
            title={changed ? 'Отменить правку' : 'По умолчанию · ' + label(rule.default)}
            onClick={() => change(inputValue(changed ? original : rule.default))}
          >
            {changed ? <Undo2 /> : <RotateCcw />}
          </button>
        )}
        <RuleInput rule={rule} value={value} onEdit={change} error={error} />
      </div>
    </div>
  )
})
