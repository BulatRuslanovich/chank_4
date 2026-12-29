import test from 'node:test'
import assert from 'node:assert/strict'
import { fit, ground, mesh, project, render, sample } from '../lib/terrain.ts'

const flat = { flat: true, turn: 0 }
const tiles = {
  '-1,0': 'wsfg'.repeat(4) + Array.from({ length: 16 }, (_, i) => String.fromCharCode(320 + i)).join(''),
}

test('negative coordinates and missing elevation', () => {
  assert.equal(sample(tiles, { x: -1, z: 0 }).height, 3)
  assert.equal(sample(tiles, { x: -16, z: 15 }).material, 'w')
  assert.equal(sample(tiles, { x: 0, z: 0 }), null)
  assert.equal(sample({ '0,0': 'w'.repeat(16) }, { x: 0, z: 0 }).height, null)
})
test('all four camera directions project and unproject the sea plane', () => {
  for (let turn = 0; turn < 4; turn++) {
    const view = { flat: false, turn }
    const { u, v } = project({ x: -42.5, z: 123.5 }, view)
    assert.deepEqual(ground(u, v, view), { x: -43, z: 123 })
  }
})
test('hit buffer distinguishes blank space, flat cells and the top of a column', () => {
  globalThis.window = { devicePixelRatio: 1 }
  const size = { width: 400, height: 400 }
  const ctx = {
    createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
    putImageData: () => {},
  }
  const canvas = { getContext: () => ctx }
  for (const view of [flat, { flat: false, turn: 1 }]) {
    const scene = mesh(tiles, view)
    assert.equal(scene.columns.length, 16)
    const p = project({ x: -2, z: 14 }, view, 15)
    const pick = render(canvas, scene, { ...p, zoom: 8 }, size, true)
    assert.equal(pick(200, 200).height, 15)
    assert.equal(pick(0, 0), null)
    assert.ok(fit(scene, size).zoom > 0)
  }
  assert.ok(Number.isFinite(fit(mesh({}, flat), size).zoom))
})
