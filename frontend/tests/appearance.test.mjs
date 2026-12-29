import test from 'node:test'
import assert from 'node:assert/strict'
import { defaults, landscape, readAppearance } from '../lib/appearance.ts'

test('appearance falls back on missing or corrupt preferences', () => {
  for (const raw of [null, 'null', '[]', '{', '{"palette":"constructor","font":["inter"],"scenery":"false"}'])
    assert.deepEqual(readAppearance(raw), defaults)
})
test('appearance preserves independent choices when another option is removed', () => {
  const selected = { palette: 'frost', font: 'inter', scenery: false }
  assert.deepEqual(readAppearance(JSON.stringify(selected)), selected)
  assert.deepEqual(readAppearance(JSON.stringify({ ...selected, palette: 'unknown' })), {
    ...selected,
    palette: defaults.palette,
  })
})

test('cover tracks the overworld clock and falls back when the clock stops', () => {
  assert.equal(landscape(), 'cover')
  assert.deepEqual([0, 10999, 11000, 12999, 13000, 22999, 23000, 23999].map(landscape), [
    'day',
    'day',
    'dusk',
    'dusk',
    'night',
    'night',
    'dusk',
    'dusk',
  ])
})
