import test from 'node:test'
import assert from 'node:assert/strict'
import { colorTable, crop, pixels } from '../lib/painting.ts'

test('crop preserves the frame aspect ratio, zoom and pan', () => {
  assert.deepEqual(crop(800, 600, 1, 1, 1, 0.5, 0.5), [100, 0, 600, 600])
  assert.deepEqual(crop(900, 600, 3, 2, 2, 1, 1), [450, 300, 450, 300])
  assert.deepEqual(crop(100, 800, 1, 8, 1, 0, 0), [0, 0, 100, 800])
})

test('pixels include dimensions and preserve the full row across map boundaries', () => {
  const table = colorTable([0, 0, 0, 0, 0xff0000, 0x0000ff])
  const rgba = new Uint8ClampedArray(256 * 128 * 4)
  for (let i = 0; i < 256 * 128; i++) rgba[i * 4 + (i % 256 < 128 ? 0 : 2)] = 255
  const result = pixels(rgba, 2, 1, table)
  assert.equal(result.length, 2 + 2 * 16384)
  assert.deepEqual(Array.from(result.slice(0, 3)), [2, 1, 4])
  assert.equal(result[2 + 127], 4)
  assert.equal(result[2 + 128], 5)
  assert.equal(result[2 + 256], 4)
  assert.equal(result.at(-1), 5)
})
