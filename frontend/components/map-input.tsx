'use client'
import { useRef, type PointerEvent, type RefObject } from 'react'
import type { Point } from '@/lib/api'

type Drag = { x: number; y: number; startX: number; startY: number; dragged: boolean }
type Props = {
  canvasRef: RefObject<HTMLCanvasElement | null>
  point: (p: Point | null) => void
  pick: (e: PointerEvent<HTMLCanvasElement>) => Point
  pan: (dx: number, dy: number) => void
  adjust: (factor: number, x?: number, y?: number) => void
  reset: () => void
  center: () => Point
  select: (p: Point) => void
}

export function MapInput({ canvasRef, point, pick, pan, adjust, reset, center, select }: Props) {
  const pointers = useRef(new Map<number, Drag>())
  return (
    <canvas
      ref={canvasRef}
      tabIndex={0}
      aria-label="Карта мира. Стрелки для перемещения, плюс и минус для масштаба, Enter для выбора точки в центре."
      onPointerDown={(e) => {
        if (e.button !== 0) return
        e.currentTarget.setPointerCapture(e.pointerId)
        const x = e.clientX,
          y = e.clientY
        pointers.current.set(e.pointerId, { x, y, startX: x, startY: y, dragged: false })
        if (pointers.current.size > 1) pointers.current.forEach((p) => (p.dragged = true))
      }}
      onPointerMove={(e) => {
        const last = pointers.current.get(e.pointerId)
        if (!last) {
          point(pick(e))
          return
        }
        const x = e.clientX,
          y = e.clientY
        if (!last.dragged && Math.hypot(x - last.startX, y - last.startY) < 4) return
        last.dragged = true
        point(null)
        const other = [...pointers.current.values()].find((p) => p !== last)
        if (other) {
          const d = Math.hypot(last.x - other.x, last.y - other.y)
          const r = e.currentTarget.getBoundingClientRect()
          if (d > 2)
            adjust(
              Math.hypot(x - other.x, y - other.y) / d,
              (x + other.x) / 2 - r.left,
              (y + other.y) / 2 - r.top,
            )
        } else pan(x - last.x, y - last.y)
        last.x = x
        last.y = y
      }}
      onPointerLeave={() => point(null)}
      onPointerUp={(e) => {
        const last = pointers.current.get(e.pointerId)
        if (last && !last.dragged) {
          select(pick(e))
        }
        pointers.current.delete(e.pointerId)
      }}
      onLostPointerCapture={(e) => pointers.current.delete(e.pointerId)}
      onKeyDown={(e) => {
        const keys: Record<string, () => void> = {
          ArrowLeft: () => pan(50, 0),
          ArrowRight: () => pan(-50, 0),
          ArrowUp: () => pan(0, 50),
          ArrowDown: () => pan(0, -50),
          '+': () => adjust(1.4),
          '=': () => adjust(1.4),
          '-': () => adjust(1 / 1.4),
          Home: reset,
          Enter: () => {
            select(center())
          },
        }
        if (Object.hasOwn(keys, e.key)) {
          e.preventDefault()
          keys[e.key]()
        }
      }}
    />
  )
}
