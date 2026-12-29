'use client'
import { useEffect, useRef, useState } from 'react'
import { Rotate3D } from 'lucide-react'

type Skin = { hash: string; slim: boolean }
type Part = [
  x: number,
  y: number,
  width: number,
  height: number,
  depth: number,
  u: number,
  v: number,
  coatU: number,
  coatV: number,
]
const unit = 7

// Coordinates in the skin atlas, in pixels. Each cuboid has a separate outer layer.
function parts(slim: boolean, legacy: boolean): Part[] {
  const a = slim ? 3 : 4
  return [
    [0, -12, 8, 8, 8, 0, 0, 32, 0],
    [0, -2, 8, 12, 4, 16, 16, 16, 32],
    [-4 - a / 2, -2, a, 12, 4, 40, 16, 40, 32],
    [4 + a / 2, -2, a, 12, 4, legacy ? 40 : 32, legacy ? 16 : 48, 48, 48],
    [-2, 10, 4, 12, 4, 0, 16, 0, 32],
    [2, 10, 4, 12, 4, legacy ? 0 : 16, legacy ? 16 : 48, 0, 48],
  ]
}

function Block({
  part,
  index,
  url,
  outer,
  legacy,
}: {
  part: Part
  index: number
  url: string
  outer: boolean
  legacy: boolean
}) {
  const [x, y, w, h, d, u1, v1, u2, v2] = part
  const [u, v] = outer ? [u2, v2] : [u1, v1]
  const margin = outer ? (index === 0 ? 1 : 0.5) : 0
  const planes: [number, number, number, number, number, string, number][] = [
    [u + d, v + d, w, h, d, 'rotateY(0deg)', 1],
    [u + d + w + d, v + d, w, h, d, 'rotateY(180deg)', 0.85],
    [u, v + d, d, h, w, 'rotateY(-90deg)', 0.76],
    [u + d + w, v + d, d, h, w, 'rotateY(90deg)', 0.82],
    [u + d, v, w, d, h, 'rotateX(90deg)', 1.08],
    [u + d + w, v, w, d, h, 'rotateX(-90deg)', 0.62],
  ]
  const colors = ['#255152', '#56ba90', '#479e7b', '#479e7b', '#344158', '#344158']
  return (
    <div
      className="skin-block"
      style={{
        transform: `translate3d(${x * unit}px,${y * unit}px,0) scaleX(${legacy && (index === 3 || index === 5) ? -1 : 1})`,
      }}
    >
      {planes.map(([left, top, width, height, depth, rotation, light], i) => {
        const sx = (unit * (width + margin)) / width,
          sy = (unit * (height + margin)) / height
        return (
          <i
            key={i}
            style={{
              width: width * sx,
              height: height * sy,
              transform: `translate(-50%,-50%) ${rotation} translateZ(${((depth + margin) * unit) / 2}px)`,
              filter: `brightness(${light})`,
              backgroundColor: outer ? 'transparent' : colors[index],
              backgroundImage: url ? `url("${url}")` : undefined,
              backgroundSize: `${64 * sx}px ${(legacy ? 32 : 64) * sy}px`,
              backgroundPosition: `${-left * sx}px ${-top * sy}px`,
            }}
          >
            {!url && index === 0 && !i && <b />}
          </i>
        )
      })}
    </div>
  )
}

export function Avatar({ name, skin }: { name: string; skin: Skin | null }) {
  const [angle, turn] = useState(-26)
  const [loaded, set] = useState({ url: '', legacy: false })
  const drag = useRef(0)
  const source = skin ? `/api/skin/${name}/${skin.hash}` : ''
  useEffect(() => {
    if (!source) return
    const img = new Image()
    img.onload = () => set({ url: source, legacy: img.naturalHeight === 32 })
    img.src = source
    return () => {
      img.onload = null
    }
  }, [source])
  const url = loaded.url === source ? source : ''
  const legacy = !!url && loaded.legacy
  return (
    <div
      className="avatar-stage"
      tabIndex={0}
      role="slider"
      aria-label="Поворот модели"
      aria-valuemin={0}
      aria-valuemax={360}
      aria-valuenow={Math.round(((angle % 360) + 360) % 360)}
      onKeyDown={(e) => {
        if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
          e.preventDefault()
          turn(angle + (e.key === 'ArrowRight' ? 15 : -15))
        }
      }}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId)
        drag.current = e.clientX - angle
      }}
      onPointerMove={(e) => {
        if (e.currentTarget.hasPointerCapture(e.pointerId)) turn(e.clientX - drag.current)
      }}
    >
      <div className="skin-model" style={{ transform: `rotateX(-10deg) rotateY(${angle}deg)` }}>
        {parts(!!url && !!skin?.slim && !legacy, legacy).map((part, index) => {
          const props = { part, index, url, legacy }
          return (
            <div key={index} style={{ display: 'contents' }}>
              <Block {...props} outer={false} />
              {url && (!legacy || index === 0) && <Block {...props} outer />}
            </div>
          )
        })}
      </div>
      <small>
        <Rotate3D />
        {url ? 'Поверни мышью' : 'Базовая модель'}
      </small>
    </div>
  )
}
