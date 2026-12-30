'use client'
import { useEffect, useMemo, useState, type PointerEvent } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import {
  Plus,
  Minus,
  Ruler,
  Compass,
  Focus,
  RotateCw,
  Maximize,
  Minimize,
  Pencil,
  Trash2,
  Copy,
  MapPinned,
  LockKeyhole,
  Users,
  Crosshair,
  LocateFixed,
  Navigation,
  Layers3,
  MousePointer2,
  Search,
  Box,
  Map as MapIcon,
} from 'lucide-react'
import { clock, number, chunkUnit, copy, type Pin, type Point } from '@/lib/api'
import { ground, names, project, sample, screen, type Camera, type View } from '@/lib/terrain'
import { usePanel } from './ui'
import { MapInput } from './map-input'
import { iso, useCanvas, useTerrain } from './atlas-canvas'
import { EditPin, GoTo, kinds, tint } from './pin-dialogs'
const coord = (p: Point) => 'X ' + p.x + '  ·  Z ' + p.z

type Target = Point & { key: string; name: string; icon: typeof Compass; color: string; pin?: Pin }
const clamp = (zoom: number) => Math.max(0.015, Math.min(32, zoom))

export function WorldMap() {
  const { s, notify, confirm } = usePanel()
  const params = useSearchParams()
  const { spawn, pins } = s.atlas
  const [view, setView] = useState<View>(iso)
  const [pos, move] = useState<Camera | null>(null)
  const [selected, select] = useState<Point | null>(null)
  const [hover, point] = useState<Point | null>(null)
  const [wide, expand] = useState(false)
  const [editor, edit] = useState<{ p: Point; pin?: Pin } | null>(null)
  const [search, showSearch] = useState(false)
  const [origin, measure] = useState<Point | null>(null)
  const [follow, track] = useState('')
  const { tiles, scene, message } = useTerrain(view)
  const players = s.players?.filter((p) => p.world === 'world') || []
  const tracked = players.find((p) => p.name === follow)
  const locate = (p: Point, v = view) => project(p, v, sample(tiles, p)?.height ?? 62)
  const target = tracked ? locate(tracked) : null
  const focus = useMemo(
    () => (target && pos ? { ...target, zoom: pos.zoom } : pos),
    [target?.u, target?.v, pos],
  )
  const { ref, hit, camera, size } = useCanvas(scene, focus)
  const targets: Target[] = [
    ...players.map((p) => ({ ...p, key: 'player' + p.name, icon: Navigation, color: '#80cdff' })),
    ...(spawn ? [{ ...spawn, key: 'spawn', name: 'Спавн', icon: Compass, color: '#ffdb87' }] : []),
    ...pins.map((p) => ({ ...p, key: p.id, icon: kinds[p.kind][0], color: kinds[p.kind][2], pin: p })),
  ]
  function go(p: Point, player = '') {
    track(player)
    if (!wide && window.matchMedia('(max-width:760px)').matches)
      ref.current?.scrollIntoView({ block: 'center' })
    select({ x: p.x, z: p.z })
    move({ ...locate(p), zoom: Math.max(camera.zoom, 2) })
  }
  useEffect(() => {
    const x = Number(params.get('x')),
      z = Number(params.get('z'))
    if (
      params.has('x') &&
      params.has('z') &&
      [x, z].every((n) => Number.isInteger(n) && Math.abs(n) <= 29999984)
    ) {
      const p = { x, z }
      setView({ flat: true, turn: 0 })
      select(p)
      move({ u: x, v: z, zoom: 2 })
    }
  }, [params])
  useEffect(() => {
    if (follow && !tracked) track('')
  }, [follow, tracked])
  useEffect(() => {
    if (!wide) return
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) expand(false)
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [wide])
  function adjust(factor: number, x = size.width / 2, y = size.height / 2) {
    move((last) => {
      const from = tracked ? camera : last || camera
      const zoom = clamp(from.zoom * factor)
      const shift = 1 / from.zoom - 1 / zoom
      return { zoom, u: from.u + (x - size.width / 2) * shift, v: from.v + (y - size.height / 2) * shift }
    })
  }
  useEffect(() => {
    const el = ref.current!
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      adjust(
        Math.exp(-Math.max(-200, Math.min(200, e.deltaY * (e.deltaMode ? 24 : 1))) * 0.0025),
        e.offsetX,
        e.offsetY,
      )
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [camera, size, tracked])
  function changeView(next: View) {
    if (pos) {
      const center = hit.current?.(size.width / 2, size.height / 2) || ground(camera.u, camera.v, view)
      move({ ...locate(center, next), zoom: camera.zoom })
    }
    setView(next)
  }
  function pan(dx: number, dy: number) {
    track('')
    move((last) => {
      const from = tracked ? camera : last || camera
      return { ...from, u: from.u - dx / from.zoom, v: from.v - dy / from.zoom }
    })
  }
  function pick(e: PointerEvent<HTMLCanvasElement>) {
    const a = e.nativeEvent.offsetX,
      b = e.nativeEvent.offsetY
    const cell = hit.current?.(a, b)
    if (cell && !view.flat) return { x: cell.x, z: cell.z }
    return ground(
      camera.u + (a - size.width / 2) / camera.zoom,
      camera.v + (b - size.height / 2) / camera.zoom,
      view,
    )
  }
  const north = project({ x: 0, z: -1 }, view)
  const picked = tracked || selected || spawn || { x: 0, z: 0 }
  const details = sample(tiles, picked)
  const selectedAt = screen(locate(picked), camera, size)
  const startAt = origin ? screen(locate(origin), camera, size) : null
  const meters = origin ? Math.round(Math.hypot(origin.x - picked.x, origin.z - picked.z)) : 0
  const labels = targets.map((t) => ({ ...screen(locate(t), camera, size), t }))
  const markHere = () => edit({ p: picked })
  const reset = () => {
    move(null)
    select(null)
    track('')
    measure(null)
  }
  const focusTarget = (t: Target) => {
    if (origin) {
      track('')
      select({ x: t.x, z: t.z })
    } else go(t, t.key.startsWith('player') ? t.name : '')
  }
  return (
    <section className={'card atlas' + (wide ? ' expanded' : '')}>
      <div className="atlas-bar">
        <h2>
          <Layers3 />
          Верхний мир{' '}
          <small>
            {s.atlas.count.toLocaleString('ru-RU')} {chunkUnit(s.atlas.count)}
          </small>
        </h2>
        <div className="row">
          <button
            className="ghost"
            aria-label="Координаты · перейти к точке"
            title="Перейти к координатам"
            onClick={() => showSearch(true)}
          >
            <Search />
            <span>Координаты</span>
          </button>
          <button className="primary" onClick={markHere}>
            <Plus />
            Метка
          </button>
          <button
            className="icon ghost"
            aria-label={wide ? 'Свернуть' : 'Развернуть'}
            onClick={() => expand(!wide)}
          >
            {wide ? <Minimize /> : <Maximize />}
          </button>
        </div>
      </div>
      <div className="atlas-body">
        <div className="map-sky">
          <MapInput
            canvasRef={ref}
            point={point}
            pick={pick}
            pan={pan}
            adjust={adjust}
            reset={reset}
            center={() => hit.current?.(size.width / 2, size.height / 2) || ground(camera.u, camera.v, view)}
            select={(p) => {
              track('')
              select(p)
            }}
          />
          {message && <p className="sky-message">{message}</p>}
          {startAt && (
            <svg className="ruler-line" aria-hidden>
              <line x1={startAt.x} y1={startAt.y} x2={selectedAt.x} y2={selectedAt.y} />
              <circle cx={startAt.x} cy={startAt.y} r="5" />
            </svg>
          )}
          {labels.map(({ x, y, t }, i) => {
            if (x < 0 || x > size.width || y < 0 || y > size.height) return null
            const compact = labels.some(
              (p, j) => j !== i && Math.abs(p.x - x) < 155 && Math.abs(p.y - y) < 42,
            )
            return (
              <button
                key={t.key}
                style={{ ...tint(t.color), left: x, top: y }}
                className={'map-pin' + (compact ? ' compact-pin' : '') + (t.pin ? ' custom-pin' : '')}
                onClick={() => focusTarget(t)}
                aria-label={t.name}
                title={t.name + ' · ' + coord(t)}
              >
                <t.icon />
                <span>{t.name}</span>
              </button>
            )
          })}
          {selected && !tracked && (
            <Crosshair className="map-focus" style={{ left: selectedAt.x, top: selectedAt.y }} />
          )}
          <div className="map-mode segment">
            <button aria-pressed={!view.flat} onClick={() => changeView(iso)}>
              <Box />
              3D
            </button>
            <button aria-pressed={view.flat} onClick={() => changeView({ flat: true, turn: 0 })}>
              <MapIcon />
              2D
            </button>
          </div>
          <div className="map-tools">
            <button
              className="icon"
              aria-label="Линейка"
              title="Измерить расстояние от выбранной точки"
              aria-pressed={!!origin}
              onClick={() => measure(origin ? null : { x: picked.x, z: picked.z })}
            >
              <Ruler />
            </button>
            {!view.flat && (
              <button
                className="icon"
                title="Повернуть на 90°"
                aria-label="Повернуть"
                onClick={() => changeView({ ...view, turn: (view.turn + 1) % 4 })}
              >
                <RotateCw />
              </button>
            )}
            <button
              className="icon"
              title="Показать всю карту"
              aria-label="Показать всю карту"
              onClick={reset}
            >
              <Focus />
            </button>
            <button className="icon" aria-label="Приблизить" onClick={() => adjust(1.5)}>
              <Plus />
            </button>
            <button className="icon" aria-label="Отдалить" onClick={() => adjust(1 / 1.5)}>
              <Minus />
            </button>
          </div>
          <div className="map-north" title="Направление на север">
            С<i style={{ transform: 'rotate(' + Math.atan2(north.u, -north.v) + 'rad)' }} />
          </div>
          <span className="pointer-readout mono">
            {origin ? (
              <>
                <Ruler />
                {meters ? number(meters, 0) + ' м по прямой' : 'Выбери вторую точку'}
              </>
            ) : (
              <>
                <MousePointer2 />
                {hover ? coord(hover) : tracked ? 'Слежение · ' + tracked.name : 'Выбери точку на карте'}
              </>
            )}
          </span>
        </div>
        <div className="atlas-side">
          <div className="picked">
            <div className="row">
              <Crosshair />
              <strong>
                {tracked?.name || (selected ? 'Выбранная точка' : spawn ? 'Спавн' : 'Центр мира')}
              </strong>
            </div>
            <div className="row">
              <code>{coord(picked)}</code>
              <button
                className="icon ghost"
                title="Скопировать координаты"
                aria-label="Скопировать координаты"
                onClick={async () =>
                  notify((await copy(coord(picked))) ? 'Координаты скопированы' : coord(picked))
                }
              >
                <Copy />
              </button>
            </div>
            <p>
              {details
                ? names[details.material] + (details.height != null ? ' · высота ≈ ' + details.height : '')
                : 'Местность ещё не исследована'}
            </p>
            <p title="Координаты портала при масштабе 1 к 8">
              Незер · {coord({ x: Math.floor(picked.x / 8), z: Math.floor(picked.z / 8) })}
            </p>
            <button onClick={markHere}>
              <MapPinned />
              Поставить метку
            </button>
            <Link className="more generate-here" href={'/generation/?x=' + picked.x + '&z=' + picked.z}>
              <Layers3 /> Генерировать вокруг точки
            </Link>
          </div>
          <div className="landmarks">
            <h3>
              Ориентиры <small>{targets.length}</small>
            </h3>
            {targets.map((t) => (
              <div key={t.key} className="landmark" style={tint(t.color)}>
                <button className="ghost" title={'Перейти · ' + t.name} onClick={() => focusTarget(t)}>
                  <t.icon />
                  <span>
                    {t.name}
                    <small>{coord(t)}</small>
                  </span>
                  {t.pin ? (
                    t.pin.shared ? (
                      <Users aria-label="Общая" />
                    ) : (
                      <LockKeyhole aria-label="Личная" />
                    )
                  ) : (
                    <LocateFixed />
                  )}
                </button>
                {t.pin && (
                  <>
                    <button
                      className="icon ghost"
                      aria-label={'Изменить · ' + t.name}
                      onClick={() => edit({ p: t, pin: t.pin })}
                    >
                      <Pencil />
                    </button>
                    <button
                      className="icon ghost"
                      aria-label={'Удалить · ' + t.name}
                      onClick={() =>
                        confirm({
                          action: { op: 'unpin', id: t.key },
                          title: 'Удалить метку?',
                          detail: '«' + t.name + '» исчезнет с карты и из навигатора.',
                          label: 'Удалить',
                          danger: true,
                        })
                      }
                    >
                      <Trash2 />
                    </button>
                  </>
                )}
              </div>
            ))}
          </div>
          <p className="atlas-hint">
            <Navigation />
            <span>
              Введи <code>/atlas</code> в игре, чтобы выбрать маршрут к общей метке.
            </span>
          </p>
        </div>
      </div>
      <div className="map-caption row">
        <span className="map-key">
          <i />
          Вода
          <i />
          Лес
          <i />
          Земля
          <i />
          Песок
        </span>
        <span />
        {s.atlas.updated > 0 && <small>Обновлено {clock(s.atlas.updated)}</small>}
      </div>
      {editor && <EditPin p={editor.p} edit={editor.pin} close={() => edit(null)} />}
      {search && <GoTo go={go} close={() => showSearch(false)} />}
    </section>
  )
}
