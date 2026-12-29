import type { Point } from './api'

export type Tiles = Record<string, string>
export type Camera = { u: number; v: number; zoom: number }
export type Size = { width: number; height: number }
export type Cell = Point & { height: number | null; material: string }
type Column = Cell & { u: number; v: number; top: number; left: number; right: number }
export type View = { flat: boolean; turn: number }
const paint: Record<string, number> = {
  g: 0x98c95d,
  w: 0x3587bc,
  s: 0xe9ce87,
  f: 0x428349,
  r: 0x94a39e,
  l: 0xff7c36,
  i: 0xe2f6ff,
}
export const names: Record<string, string> = {
  g: 'Земля',
  w: 'Вода',
  s: 'Песок',
  f: 'Лес',
  r: 'Камень',
  l: 'Лава',
  i: 'Снег и лёд',
}
const SIDE = Math.sqrt(0.75)
const RISE = 0.46
const SEA = 62
const STEP = 4
const dirs = [1, 0, -1, 0]

export function project(p: Point, view: View, height = SEA) {
  if (view.flat) return { u: p.x, v: p.z }
  const c = dirs[view.turn],
    s = dirs[(view.turn + 3) % 4]
  const x = c * p.x - s * p.z,
    z = s * p.x + c * p.z
  return { u: (x - z) * SIDE, v: (x + z) * RISE - (height - SEA) }
}

export function ground(u: number, v: number, view: View): Point {
  if (view.flat) return { x: Math.floor(u), z: Math.floor(v) }
  const a = (v / RISE + u / SIDE) / 2,
    b = (v / RISE - u / SIDE) / 2
  const c = dirs[view.turn],
    s = dirs[(view.turn + 3) % 4]
  return { x: Math.floor(c * a + s * b), z: Math.floor(c * b - s * a) }
}

export function sample(tiles: Tiles, p: Point): Cell | null {
  const x = Math.floor(p.x / 16),
    z = Math.floor(p.z / 16)
  const tile = tiles[x + ',' + z]
  if (!tile) return null
  const index = Math.floor((p.x - x * 16) / STEP) + 4 * Math.floor((p.z - z * 16) / STEP)
  return {
    x: p.x,
    z: p.z,
    material: tile[index],
    height: tile.length === 32 ? tile.charCodeAt(index + 16) - 320 : null,
  }
}

// Native byte order for a Uint32 view of RGBA ImageData.
const little = new Uint8Array(new Uint32Array([1]).buffer)[0] === 1
function shade(color: number, light: number) {
  const r = Math.min(255, (color >> 16) * light) | 0
  const g = Math.min(255, ((color >> 8) & 255) * light) | 0
  const b = Math.min(255, (color & 255) * light) | 0
  return little ? 0xff000000 | (b << 16) | (g << 8) | r : (r << 24) | (g << 16) | (b << 8) | 255
}

type Bounds = { x0: number; x1: number; y0: number; y1: number }
export type Scene = { columns: Column[]; bounds: Bounds; flat: boolean }

export function mesh(tiles: Tiles, view: View): Scene {
  const columns: Column[] = []
  let x0 = Infinity,
    x1 = -Infinity,
    y0 = Infinity,
    y1 = -Infinity
  for (const [key, tile] of Object.entries(tiles)) {
    const [cx, cz] = key.split(',').map(Number)
    for (let i = 0; i < 16; i++) {
      const x = cx * 16 + (i % 4) * STEP + 2,
        z = cz * 16 + (i >> 2) * STEP + 2
      const material = tile[i],
        height = tile.length === 32 ? tile.charCodeAt(16 + i) - 320 : null
      const y = height ?? SEA
      const { u, v } = project({ x, z }, view, y)
      const neighbor = (dx: number, dz: number) => sample(tiles, { x: x + STEP * dx, z: z + STEP * dz })
      const north = neighbor(0, -1),
        west = neighbor(-1, 0),
        south = neighbor(0, 1),
        east = neighbor(1, 0)
      const sides = [south, east, north, west]
      const left = sides[view.turn],
        right = sides[(view.turn + 1) % 4]
      const slope = 2 * y - (north?.height ?? y) - (west?.height ?? y)
      const variation = (((Math.imul(x, 73856093) ^ Math.imul(z, 19349663)) >>> 3) % 101) / 100 - 0.5
      const water = material === 'w'
      const shore = water && sides.some((n) => n && n.material !== 'w')
      const color = shore ? 0x56b9c9 : paint[material] || paint.g
      const light = 1 + Math.min(0.15, Math.max(-0.25, slope * 0.04)) + variation * (water ? 0.065 : 0.18)
      const drop = (n: Cell | null) =>
        view.flat ? 0 : n ? Math.max(0, y - (n.height ?? SEA)) : Math.max(12, y - 39)
      const column = {
        x,
        z,
        height,
        material,
        u,
        v,
        top: shade(color, light),
        left: drop(left),
        right: drop(right),
      }
      columns.push(column)
      x0 = Math.min(x0, u - 4)
      x1 = Math.max(x1, u + 4)
      y0 = Math.min(y0, v - 2)
      y1 = Math.max(y1, v + 2 + Math.max(column.left, column.right))
    }
  }
  if (!view.flat) columns.sort((a, b) => a.v + (a.height ?? SEA) - b.v - (b.height ?? SEA))
  const bounds = columns.length ? { x0, x1, y0, y1 } : { x0: -200, x1: 200, y0: -200, y1: 200 }
  return { columns, bounds, flat: view.flat }
}

export function fit({ bounds: b }: Scene, size: Size, inset = 0.9): Camera {
  return {
    u: (b.x0 + b.x1) / 2,
    v: (b.y0 + b.y1) / 2,
    zoom: Math.min(12, Math.min(size.width / (b.x1 - b.x0), size.height / (b.y1 - b.y0)) * inset),
  }
}

export function screen(p: { u: number; v: number }, camera: Camera, size: Size) {
  return {
    x: size.width / 2 + (p.u - camera.u) * camera.zoom,
    y: size.height / 2 + (p.v - camera.v) * camera.zoom,
  }
}

// Reuse the two large typed buffers while panning and zooming.
type Buffers = { image: ImageData; ids: Uint32Array | null }
const buffers = new WeakMap<HTMLCanvasElement, Buffers>()

// Draw from back to front in integer pixel spans. The ID buffer shares the same
// occlusion rules, so a click on a cliff selects its actual surface sample.
export function render(
  canvas: HTMLCanvasElement,
  scene: Scene,
  camera: Camera,
  size: Size,
  pickable: boolean,
) {
  const ratio = Math.min(2, window.devicePixelRatio || 1, Math.sqrt(4_000_000 / (size.width * size.height)))
  const w = Math.max(1, Math.round(size.width * ratio)),
    h = Math.max(1, Math.round(size.height * ratio))
  if (canvas.width !== w) canvas.width = w
  if (canvas.height !== h) canvas.height = h
  const ctx = canvas.getContext('2d')!
  let frame = buffers.get(canvas)
  if (!frame || frame.image.width !== w || frame.image.height !== h || !!frame.ids !== pickable) {
    frame = { image: ctx.createImageData(w, h), ids: pickable ? new Uint32Array(w * h) : null }
    buffers.set(canvas, frame)
  }
  const { image, ids } = frame
  const pixels = new Uint32Array(image.data.buffer)
  pixels.fill(0)
  ids?.fill(0)
  const scale = camera.zoom * ratio
  const half = (scene.flat ? STEP / 2 : STEP * SIDE) * scale
  const depth = STEP * RISE * scale
  const rock = [shade(0x485368, 0.9), shade(0x485368, 0.66)]
  const dirt = [shade(0x8c644c, 0.9), shade(0x8c644c, 0.72)]
  for (let i = 0; i < scene.columns.length; i++) {
    const col = scene.columns[i]
    const x = (col.u - camera.u) * scale + w / 2,
      y = (col.v - camera.v) * scale + h / 2
    if (x + half < 0 || x - half > w || y - half > h || y + half + Math.max(col.left, col.right) * scale < 0)
      continue
    for (let a = Math.max(0, Math.round(x - half)); a < Math.min(w, Math.round(x + half)); a++) {
      const right = a + 0.5 >= x ? 1 : 0
      const dy = scene.flat ? half : depth * (1 - Math.abs(a + 0.5 - x) / half)
      const edge = y + dy
      const drop = right ? col.right : col.left
      const end = Math.min(h, Math.round(edge + drop * scale))
      const face = drop ? shade(paint[col.material] || paint.g, right ? 0.54 : 0.76) : 0
      const rim = col.material === 'w' ? 12 : col.material === 'f' ? 5 : 2
      for (let b = Math.max(0, Math.round(y - dy)), j = b * w + a; b < end; b++, j += w) {
        const d = (b + 0.5 - edge) / scale
        pixels[j] = d <= 0 ? col.top : d < rim ? face : d < rim + 5 ? dirt[right] : rock[right]
        if (ids) ids[j] = i + 1
      }
    }
  }
  ctx.putImageData(image, 0, 0)
  return (a: number, b: number) => {
    const id = ids?.[Math.floor(b * ratio) * w + Math.floor(a * ratio)]
    return id ? scene.columns[id - 1] : null
  }
}
