export type Value = boolean | number
export type Values = Record<string, Value>
export type Rule = {
  name: string
  group: string
  title: string
  hint: string
  default: Value
  min: number | null
  max: number | null
}
export type RuleBook = {
  catalog: Rule[]
  worlds: Record<string, Values>
  revision: string
}
export type Changes = Record<string, { before: Value; after: Value }>
export type Draft = Record<string, { before: Value; input: string | boolean }>
export const dimensions = { overworld: 'Верхний мир', the_nether: 'Незер', the_end: 'Энд' }
export type Dimension = keyof typeof dimensions
export const label = (v: Value) => (typeof v === 'boolean' ? (v ? 'Вкл' : 'Выкл') : String(v))
export const inputValue = (v: Value) => (typeof v === 'boolean' ? v : String(v))

export function edit(draft: Draft, key: string, value: string | boolean, current: Value): Draft {
  const next = { ...draft }
  if (value === inputValue(current)) delete next[key]
  else next[key] = { before: draft[key]?.before ?? current, input: value }
  return next
}

export function preview(catalog: Rule[], values: Values, draft: Draft) {
  const changes: Changes = {}
  const errors: Record<string, string> = {}
  for (const rule of catalog) {
    const key = rule.name
    if (!draft[key]) continue
    const { before, input } = draft[key]
    const after = typeof input === 'boolean' ? input : Number(input)
    if (
      typeof rule.default === 'number' &&
      (typeof input !== 'string' ||
        !/^-?\d+$/.test(input) ||
        !Number.isSafeInteger(after) ||
        Number(input) < rule.min! ||
        Number(input) > rule.max!)
    ) {
      errors[key] = 'Укажи целое число от ' + rule.min + ' до ' + rule.max
    } else if (values[key] === after) continue
    else if (values[key] !== before)
      errors[key] = 'Значение изменилось на сервере. Отмени правку и проверь ещё раз.'
    else changes[key] = { before, after }
  }
  return { changes, errors }
}

function normalize(text: string) {
  return text
    .toLowerCase()
    .replaceAll('ё', 'е')
    .replace(/[^a-zа-я0-9]/g, '')
}
export function matches(rule: Rule, query: string) {
  const searchable = normalize([rule.title, rule.name, rule.hint].join(' '))
  return query
    .replace(/^minecraft:/i, '')
    .trim()
    .split(/\s+/)
    .every((word) => searchable.includes(normalize(word)))
}

export function ticks(time: string) {
  const [hours, minutes] = time.split(':').map(Number)
  return Math.ceil(((hours + 18) % 24) * 1000 + (minutes * 1000) / 60)
}
