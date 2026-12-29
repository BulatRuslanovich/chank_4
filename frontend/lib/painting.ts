export type Painting = { id: string; title: string; width: number; height: number }
export type Gallery = { palette: number[]; paintings: Painting[] }

export function crop(
  width: number,
  height: number,
  cols: number,
  rows: number,
  zoom: number,
  x: number,
  y: number,
) {
  const scale = Math.min(width / cols, height / rows) / zoom
  const w = scale * cols,
    h = scale * rows
  return [(width - w) * x, (height - h) * y, w, h] as const
}

// Cache the nearest Paper map color per 5-bit RGB bucket, independent of the source image.
export function colorTable(palette: number[]) {
  const table = new Uint8Array(32768)
  for (let key = 0; key < table.length; key++) {
    const r = (key >> 10) * 8 + 4
    const g = ((key >> 5) & 31) * 8 + 4
    const b = (key & 31) * 8 + 4
    let best = Infinity
    for (let i = 4; i < palette.length; i++) {
      const color = palette[i]
      const distance =
        3 * (r - (color >> 16)) ** 2 + 5 * (g - ((color >> 8) & 255)) ** 2 + 2 * (b - (color & 255)) ** 2
      if (distance < best) {
        best = distance
        table[key] = i
      }
    }
  }
  return table
}

export function pixels(rgba: Uint8ClampedArray, cols: number, rows: number, table: Uint8Array) {
  const bytes = new Uint8Array(cols * rows * 16384 + 2)
  bytes.set([cols, rows])
  for (let i = 0; i < rgba.length; i += 4) {
    const key = ((rgba[i] >> 3) << 10) | ((rgba[i + 1] >> 3) << 5) | (rgba[i + 2] >> 3)
    bytes[2 + i / 4] = table[key]
  }
  return bytes
}

export function draw(canvas: HTMLCanvasElement, bytes: Uint8Array, palette: number[]) {
  canvas.width = bytes[0] * 128
  canvas.height = bytes[1] * 128
  const ctx = canvas.getContext('2d')!
  const image = ctx.createImageData(canvas.width, canvas.height)
  for (let i = 2; i < bytes.length; i++) {
    const color = palette[bytes[i]]
    const offset = (i - 2) * 4
    image.data[offset] = color >> 16
    image.data[offset + 1] = (color >> 8) & 255
    image.data[offset + 2] = color & 255
    image.data[offset + 3] = 255
  }
  ctx.putImageData(image, 0, 0)
}
