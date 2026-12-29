import test from 'node:test'
import assert from 'node:assert/strict'
import { edit, preview, matches, ticks } from '../lib/rules.ts'

const rule = {
  name: 'random_tick_speed',
  title: 'Скорость случайных тиков',
  hint: 'Рост растений',
  default: 3,
  min: 0,
  max: 100,
}
const flag = { name: 'keep_inventory', title: 'Сохранять инвентарь', hint: 'Вещи и опыт', default: false }
const catalog = [rule, flag]
const values = { random_tick_speed: 3, keep_inventory: false }

test('match localized text, resource names and mixed case', () => {
  assert(matches(flag, 'minecraft:keep_inventory'))
  assert(matches(flag, 'KeepInventory'))
  assert(matches(rule, 'ТИК растен'))
  assert(!matches(rule, 'мобы'))
})
test('input, cancel, conflict and server confirmation', () => {
  const edited = edit({}, rule.name, '4', 3)
  const draft = edit(edited, flag.name, true, false)
  assert.deepEqual(preview(catalog, values, draft).changes, {
    random_tick_speed: { before: 3, after: 4 },
    keep_inventory: { before: false, after: true },
  })
  assert.deepEqual(edit(draft, flag.name, false, false), edited)
  assert(preview(catalog, { ...values, random_tick_speed: 6 }, draft).errors.random_tick_speed)
  assert.deepEqual(preview(catalog, { random_tick_speed: 4, keep_inventory: true }, draft), {
    changes: {},
    errors: {},
  })
})
test('integer limits and empty strings', () => {
  for (const bad of ['', '-1', '1.5', '2e1', '101', 'NaN']) {
    assert(preview(catalog, values, edit({}, rule.name, bad, 3)).errors[rule.name])
  }
  for (const valid of ['0', '100']) {
    assert.equal(
      preview(catalog, values, edit({}, rule.name, valid, 3)).changes[rule.name].after,
      Number(valid),
    )
  }
})
test('game clock is based at 6am, minute rounds up to the first suitable tick', () => {
  assert.equal(ticks('06:00'), 0)
  assert.equal(ticks('12:00'), 6000)
  assert.equal(ticks('00:00'), 18000)
  assert.equal(ticks('03:47'), 21784)
})
