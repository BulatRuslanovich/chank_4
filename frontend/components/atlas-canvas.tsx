'use client'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { ArrowUpRight, Layers3, Map as MapIcon, MapPin } from 'lucide-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, chunkUnit } from '@/lib/api'
import { fit, mesh, render, type Camera, type Cell, type Tiles, type View } from '@/lib/terrain'
import { usePanel } from './ui'

const empty: Tiles = {}
export const iso = { flat: false, turn: 0 }
export function useTerrain(view: View) {
  const { s } = usePanel()
  const { data, isLoading, isError } = useQuery({
    queryKey: ['map', s.atlas.revision],
    queryFn: ({ signal }) => api<Tiles>('map', undefined, signal),
    staleTime: Infinity,
    gcTime: 10000,
    placeholderData: keepPreviousData,
    retry: 1,
  })
  const tiles = data || empty
  const scene = useMemo(() => mesh(tiles, view), [tiles, view])
  const message =
    s.atlas.error ||
    (isError
      ? 'Не удалось загрузить карту'
      : isLoading
        ? 'Загрузка карты…'
        : !scene.columns.length
          ? 'Здесь появятся исследованные участки мира'
          : '')
  return { scene, tiles, message }
}

export function useCanvas(scene: ReturnType<typeof mesh>, position: Camera | null, mini = false) {
  const ref = useRef<HTMLCanvasElement>(null)
  const hit = useRef<((x: number, y: number) => Cell | null) | null>(null)
  const [size, resize] = useState({ width: 1, height: 1 })
  const camera = useMemo(
    () => position || fit(scene, size, mini ? 0.94 : 0.88),
    [position, scene, size, mini],
  )
  useLayoutEffect(() => {
    const canvas = ref.current!
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      if (width && height) resize({ width, height })
    })
    observer.observe(canvas)
    return () => observer.disconnect()
  }, [])
  useLayoutEffect(() => {
    hit.current = render(ref.current!, scene, camera, size, !mini)
  }, [scene, camera, size, mini])
  return { ref, hit, camera, size }
}

export function AtlasPreview() {
  const { s } = usePanel()
  const { scene, message } = useTerrain(iso)
  const { ref } = useCanvas(scene, null, true)
  return (
    <Link href="/map/" className="card atlas-preview">
      <div className="card-title">
        <h2>
          <MapIcon />
          Карта мира
        </h2>
        <span className="more">
          Открыть <ArrowUpRight />
        </span>
      </div>
      <div className="map-sky">
        <canvas ref={ref} aria-label="Рельеф основного мира" />
        {message && <p className="sky-message">{message}</p>}
      </div>
      <div className="row map-caption">
        <Layers3 />
        {s.atlas.count.toLocaleString('ru-RU')} {chunkUnit(s.atlas.count)} <span />
        <MapPin />
        Меток · {s.atlas.pins.length}
      </div>
    </Link>
  )
}
