'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, message } from '@/lib/api'
import { colorTable, crop, draw, pixels, type Gallery } from '@/lib/painting'

export function useGallery() {
  return useQuery({
    queryKey: ['paintings'],
    queryFn: ({ signal }) => api<Gallery>('paintings', undefined, signal),
    retry: false,
  })
}

export async function uploadPainting(title: string, data: Uint8Array) {
  const response = await fetch('/api/paintings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream', 'X-Title': encodeURIComponent(title.trim()) },
    body: new Uint8Array(data),
  })
  if (!response.ok) {
    if (response.status === 413) throw Error('Проверь лимит загрузки картин в Caddy')
    throw Error((await response.json()).error || 'Не удалось сохранить картину')
  }
}

export function ArtEditor({
  source,
  change,
}: {
  source: File | string
  change: (data: Uint8Array | null) => void
}) {
  const gallery = useGallery()
  const palette = gallery.data?.palette
  const table = useMemo(() => (palette?.length === 248 ? colorTable(palette) : null), [palette])
  const [image, setImage] = useState<ImageBitmap>()
  const [failure, setFailure] = useState('')
  const [cols, setCols] = useState(2)
  const [rows, setRows] = useState(2)
  const [zoom, setZoom] = useState(1)
  const [x, setX] = useState(0.5)
  const [y, setY] = useState(0.5)
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    let bitmap: ImageBitmap | undefined
    setImage(undefined)
    setFailure('')
    change(null)
    async function load() {
      const file =
        typeof source === 'string'
          ? await (await fetch(source, { signal: controller.signal })).blob()
          : source
      if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 16 * 1024 * 1024)
        throw Error('Выбери PNG, JPEG или WebP до 16 МБ')
      bitmap = await createImageBitmap(file)
      if (controller.signal.aborted) return bitmap.close()
      setImage(bitmap)
    }
    load().catch((e) => {
      if (!controller.signal.aborted)
        setFailure(e instanceof Error && e.name === 'Error' ? e.message : 'Не удалось открыть изображение')
    })
    return () => {
      controller.abort()
      bitmap?.close()
    }
  }, [source, change])

  useEffect(() => {
    if (!canvas.current || !table || !palette || !image) return
    const area = crop(image.width, image.height, cols, rows, zoom, x, y)
    const temp = document.createElement('canvas')
    temp.width = cols * 128
    temp.height = rows * 128
    const ctx = temp.getContext('2d', { alpha: false })!
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(image, ...area, 0, 0, temp.width, temp.height)
    const result = pixels(ctx.getImageData(0, 0, temp.width, temp.height).data, cols, rows, table)
    draw(canvas.current, result, palette)
    change(result)
  }, [image, palette, table, x, y, zoom, cols, rows, change])

  if (failure || gallery.error) return <p className="error">{failure || message(gallery.error)}</p>
  if (palette && !table) return <p>Запусти мир один раз, чтобы получить палитру Paper.</p>
  if (!image || !table) return <p>Готовим изображение…</p>
  const size = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => <option key={n}>{n}</option>)
  const area = crop(image.width, image.height, cols, rows, zoom, x, y)
  return (
    <div className="art-editor">
      <div className="art-stage">
        <canvas ref={canvas} aria-label="Предпросмотр в цветах Minecraft" />
      </div>
      <div className="stack">
        <div className="row">
          <label>
            Ширина
            <select value={cols} onChange={(e) => setCols(+e.target.value)}>
              {size}
            </select>
          </label>
          <label>
            Высота
            <select value={rows} onChange={(e) => setRows(+e.target.value)}>
              {size}
            </select>
          </label>
        </div>
        <label>
          Масштаб · {Math.round(zoom * 100)} %
          <input
            type="range"
            min="1"
            max="4"
            step="0.01"
            value={zoom}
            onChange={(e) => setZoom(+e.target.value)}
          />
        </label>
        <label>
          По горизонтали
          <input
            type="range"
            min="0"
            max="1"
            step="0.001"
            value={x}
            disabled={area[2] >= image.width}
            onChange={(e) => setX(+e.target.value)}
          />
        </label>
        <label>
          По вертикали
          <input
            type="range"
            min="0"
            max="1"
            step="0.001"
            value={y}
            disabled={area[3] >= image.height}
            onChange={(e) => setY(+e.target.value)}
          />
        </label>
        <small>
          Рамок на стене · {cols * rows} · {cols * 128} × {rows * 128} пикс.
        </small>
      </div>
    </div>
  )
}
