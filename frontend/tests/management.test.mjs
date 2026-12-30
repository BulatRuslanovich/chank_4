import assert from 'node:assert/strict'
import test from 'node:test'
import { colors, compatibleBackup, estimate, inProgress, older } from '../lib/management.ts'

test('MOTD gradient interpolates RGB for Cyrillic including endpoints', () => {
  const gradient = { text: 'Мир', color: '#004400', end: '#ffffff' }
  assert.deepEqual(colors(gradient), ['#004400', '#80a280', '#ffffff'])
  assert.deepEqual(colors({ ...gradient, text: 'Я' }), ['#004400'])
  assert.deepEqual(colors({ ...gradient, text: '' }), [])
  assert.deepEqual(colors({ ...gradient, end: '' }), Array(3).fill('#004400'))
})

test('Chunky uses both radii, chunk boundaries and reserve', () => {
  const area = { shape: 'rectangle', x: -30, z: 128, radius: 32, radiusZ: 48, limit: 10 }
  assert.deepEqual(estimate(area), {
    chunks: 35,
    seconds: 4,
    valid: true,
    required: 2 * 1024 ** 3 + 35 * 65536,
  })
  assert.equal(estimate({ ...area, shape: 'circle' }).chunks, 25)
  for (const bad of [
    { x: 29999960 },
    { z: -29999960 },
    { limit: 0 },
    { limit: 101 },
    { x: 1.5 },
    { radius: 10001 },
    { radiusZ: 15 },
    { radius: NaN },
  ]) {
    assert.equal(estimate({ ...area, ...bad }).valid, false)
  }
  assert.equal(inProgress({ state: 'paused', external: false }), false)
  assert.equal(inProgress({ state: 'paused', external: true }), true)
  assert.equal(inProgress({ state: 'pausing', external: false }), true)
})

test('Paper checks releases numerically and never offers a newer world as a rollback source', () => {
  const previous = { minecraft: '26.2', build: 135 }
  const next = { minecraft: '26.3', build: 1 }
  assert.equal(older(previous, next), true)
  assert.equal(older({ minecraft: '26.10', build: 1 }, next), false)
  assert.equal(older({ minecraft: '26.3.1', build: 1 }, next), false)
  assert.equal(older(next, next), false)
  assert.equal(compatibleBackup(previous, previous), true)
  assert.equal(compatibleBackup(next, previous), false)
  assert.equal(compatibleBackup(previous, next), false)
  assert.equal(compatibleBackup({ ...previous, build: 136 }, previous), false)
  assert.equal(compatibleBackup({ ...previous, build: 134 }, previous), true)
})
