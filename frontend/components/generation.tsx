'use client'

import { useState } from 'react'
import { useSearchParams } from 'next/navigation'
import {
  Circle,
  Square,
  RectangleHorizontal,
  LocateFixed,
  Pause,
  Play,
  SquareDashed,
  X,
  Boxes,
  Crosshair,
  Timer,
  LoaderCircle,
} from 'lucide-react'
import { dimensions, type Dimension } from '@/lib/rules'
import { duration, message, number, chunkUnit } from '@/lib/api'
import { estimate, generationTitles, type Area, type Generation } from '@/lib/management'
import { Card, More, usePanel } from './ui'
import { Controls } from './terminal'

const shapes = {
  circle: { title: 'Круг', icon: Circle },
  square: { title: 'Квадрат', icon: Square },
  rectangle: { title: 'Прямоугольник', icon: RectangleHorizontal },
}

function diagram(area: Area) {
  const z = area.shape === 'rectangle' ? area.radiusZ : area.radius
  const factor = 74 / Math.max(1, area.radius, z)
  return { x: area.radius * factor, z: z * factor, rz: z }
}

function AreaPreview({ area }: { area: Area }) {
  const { x, z, rz } = diagram(area)
  const { chunks, required, seconds } = estimate(area)
  return (
    <section className="card gen-preview">
      <div className="area-plan" data-dimension={area.dimension}>
        <svg
          viewBox="0 0 360 224"
          role="img"
          aria-label={shapes[area.shape].title + ' в измерении ' + dimensions[area.dimension]}
        >
          <defs>
            <pattern id="grid" width="12" height="12" patternUnits="userSpaceOnUse" y="4">
              <path d="M12 0H0V12" fill="none" stroke="currentColor" opacity=".22" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="360" height="224" fill="url(#grid)" />
          <g
            transform="translate(180,112)"
            stroke="currentColor"
            strokeWidth="1.5"
            fill="currentColor"
            fillOpacity=".22"
          >
            {area.shape === 'circle' ? <circle r={x} /> : <rect x={-x} y={-z} width={x * 2} height={z * 2} />}
            <path d="M-170 0H170M0 -88V88" strokeDasharray="3 5" opacity=".55" />
            <circle r="4" fillOpacity="1" />
            <g fontSize="12" textAnchor="middle" fillOpacity="1" stroke="none">
              <text y="-91">Z {area.z - rz}</text>
              <text y="102">Z {area.z + rz}</text>
              <text x="-127" y="-10">
                X {area.x - area.radius}
              </text>
              <text x="127" y="-10">
                X {area.x + area.radius}
              </text>
            </g>
          </g>
        </svg>
      </div>
      <div className="stack">
        <h2>
          <Crosshair />
          {dimensions[area.dimension]}
        </h2>
        <p>
          {shapes[area.shape].title} с центром в X {area.x}, Z {area.z}. Размер {number(area.radius * 2)} ×{' '}
          {number(rz * 2)} блоков.
        </p>
        <div className="line">
          <Boxes />
          <span className="grow">
            До {number(chunks)} {chunkUnit(chunks)}
          </span>
          <strong>{number(required / 2 ** 30, 2)} ГиБ</strong>
        </div>
        <div className="line">
          <Timer />
          <span className="grow">Оценка при {area.limit} чанк/с</span>
          <strong>{duration(seconds)}</strong>
        </div>
        <small>
          Оценка по охватывающей сетке с запасом 2 ГиБ. Длительность и место на диске зависят от рельефа и уже
          открытых чанков.
        </small>
      </div>
    </section>
  )
}

function Task({ job }: { job: Generation }) {
  const { s, run, confirm, notify, pending } = usePanel()
  const ready =
    job.available && s.status === 'online' && !pending && !s.plan && (!job.external || job.ownsActive)
  const paused = job.state === 'paused'
  const editable = paused || job.state === 'running'
  const command = paused ? 'resume' : 'pause'
  const task = job.task!
  return (
    <Card title={generationTitles[job.state]} icon={Boxes}>
      <div className="stack">
        <div className="gen-count">
          <strong>{number(job.percent || 0, 2)}%</strong>
          <span>
            {number(job.chunks || 0)} {chunkUnit(job.chunks || 0)}
          </span>
        </div>
        <progress value={job.percent || 0} max={100} aria-label="Готовность области" />
        <div className="row wrap">
          <span className="grow">
            Скорость <strong>{number(job.rate || 0)} чанк/с</strong>
          </span>
          {!!job.eta && <span>Осталось ≈ {duration(job.eta)}</span>}
        </div>
        {job.reason && <p role="status">{job.reason}</p>}
        {paused && job.resumeBlocked && !job.external && (
          <p className="warning" role="status">
            {job.resumeBlocked}
          </p>
        )}
        <p>
          {paused
            ? 'Прогресс сохранён. Мир может перейти в сон.'
            : 'Автосон и плановые операции приостановлены до остановки генерации.'}
        </p>
        {job.area?.pauseWithPlayers && <p>Пауза при подключении игрока включена.</p>}
        <div className="row wrap">
          {editable ? (
            <>
              <button
                className="primary"
                disabled={!ready || (paused && !!job.resumeBlocked)}
                onClick={() =>
                  run({ op: 'generation', command, task }).catch((e) => notify(message(e), 'error'))
                }
              >
                {paused ? <Play /> : <Pause />} {paused ? 'Продолжить' : 'Пауза'}
              </button>
              <button
                className="red-text"
                disabled={!ready}
                onClick={() =>
                  confirm({
                    title: 'Отменить генерацию?',
                    detail: 'Созданные чанки останутся в мире. Возобновить эту задачу будет нельзя.',
                    label: 'Отменить генерацию',
                    danger: true,
                    action: { op: 'generation', command: 'cancel', task },
                  })
                }
              >
                <X />
                Отменить задачу
              </button>
            </>
          ) : (
            <LoaderCircle className="spin" />
          )}
        </div>
      </div>
    </Card>
  )
}

function initialArea(search: string, spawn: { x: number; z: number } | null): Area {
  const query = new URLSearchParams(search)
  const coords =
    query.has('x') && query.has('z') ? { x: Number(query.get('x')), z: Number(query.get('z')) } : spawn
  return {
    x: coords?.x ?? 0,
    z: coords?.z ?? 0,
    dimension: 'overworld',
    shape: 'circle',
    radius: 512,
    radiusZ: 256,
    limit: 10,
    pauseWithPlayers: true,
  }
}

export function GenerationPage() {
  const search = useSearchParams().toString()
  return <GenerationForm key={search} search={search} />
}

function GenerationForm({ search }: { search: string }) {
  const { s, confirm, pending } = usePanel()
  const job = s.generation
  const [area, setArea] = useState(() => initialArea(search, s.atlas.spawn))
  const editing = ['idle', 'completed', 'cancelled'].includes(job.state)
  const active = !editing && job.area ? job.area : area
  const change = (patch: Partial<Area>) => setArea((prev) => ({ ...prev, ...patch }))
  const { valid, required } = estimate(active)
  const online = s.status === 'online'
  const reason = !valid
    ? 'Укажи целые координаты и проверь границы области.'
    : required > s.disk.free
      ? 'Недостаточно места с учётом запаса. Уменьши радиус.'
      : s.plan
        ? 'Сначала отмени запланированную операцию.'
        : area.pauseWithPlayers && (s.players?.length || s.connecting)
          ? 'Дождись выхода игроков или измени условие паузы.'
          : online && (s.tps ?? 0) < 17
            ? 'Подожди, пока TPS поднимется до 17.'
            : online && (s.mspt ?? 0) > 50
              ? 'Сервер перегружен. Подожди, пока время тика опустится до 50 мс.'
              : ''
  function field(key: 'radius' | 'radiusZ' | 'x' | 'z' | 'limit', label: string, min: number, max: number) {
    return (
      <label>
        {label}
        <input
          type="number"
          value={Number.isFinite(area[key]) ? area[key] : ''}
          min={min}
          max={max}
          required
          onChange={(e) => change({ [key]: e.currentTarget.valueAsNumber })}
        />
      </label>
    )
  }
  return (
    <>
      <div className="section-lead">
        <div>
          <h2>Chunky</h2>
          <p>
            Заранее создай чанки вокруг базы, портала или точки появления, чтобы снизить нагрузку во время
            путешествий.
          </p>
        </div>
        <More href="/map/">Выбрать центр на карте</More>
      </div>
      {!online && (
        <div className="maintenance">
          <div className="grow">
            <strong>Для управления нужен запущенный мир</strong>
            <p>Выбрать область можно и во сне.</p>
          </div>
          <Controls />
        </div>
      )}
      {online && (!job.available || job.external) && (
        <div className="warning">
          {job.external
            ? 'В Chunky уже работает другая задача. Дождись её завершения.'
            : 'API Chunky недоступен. Проверь журнал запуска плагина.'}
        </div>
      )}
      {editing && job.state !== 'idle' && (
        <p role="status">
          Предыдущая задача · {generationTitles[job.state].toLowerCase()} · обработано{' '}
          {number(job.chunks || 0)} {chunkUnit(job.chunks || 0)}
        </p>
      )}
      {editing && job.reason && (
        <p role="alert" className="warning">
          {job.reason}
        </p>
      )}
      <div className="manage-grid">
        {!editing ? (
          <Task job={job} />
        ) : (
          <Card title="Область генерации" icon={SquareDashed}>
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault()
                if (!valid || reason) return
                confirm({
                  title: 'Начать генерацию?',
                  detail:
                    dimensions[area.dimension] +
                    ', центр X ' +
                    area.x +
                    ', Z ' +
                    area.z +
                    '. Во время работы мир не уснёт. При нехватке места или падении TPS задача приостановится.',
                  label: 'Начать генерацию',
                  action: { op: 'generation', command: 'start', ...area },
                })
              }}
            >
              <label>
                Измерение
                <select
                  value={area.dimension}
                  onChange={(e) => change({ dimension: e.target.value as Dimension, x: 0, z: 0 })}
                >
                  {Object.entries(dimensions).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <div className="switch-row" role="group" aria-label="Форма области">
                {(Object.keys(shapes) as Area['shape'][]).map((k) => {
                  const Icon = shapes[k].icon
                  return (
                    <button
                      type="button"
                      key={k}
                      aria-pressed={area.shape === k}
                      onClick={() => change({ shape: k })}
                    >
                      <Icon />
                      {shapes[k].title}
                    </button>
                  )
                })}
              </div>
              <div className="row">
                {field('x', 'Центр X', -29999984, 29999984)}
                {field('z', 'Центр Z', -29999984, 29999984)}
                {area.dimension === 'overworld' && s.atlas.spawn && (
                  <button
                    className="icon align-end"
                    type="button"
                    title="По спавну"
                    aria-label="Центр по спавну"
                    onClick={() => change(s.atlas.spawn!)}
                  >
                    <LocateFixed />
                  </button>
                )}
              </div>
              <div className="row">
                {field('radius', area.shape === 'rectangle' ? 'Радиус X, блоки' : 'Радиус, блоки', 16, 10000)}
                {area.shape === 'rectangle' && field('radiusZ', 'Радиус Z, блоки', 16, 10000)}
              </div>
              <div className="line">
                <div className="grow">
                  <strong>Нагрузка</strong>
                  <p>От 1 до 100 чанков в секунду. При низком TPS или остатке менее 2 ГиБ включится пауза.</p>
                </div>
                {field('limit', 'Лимит, чанк/с', 1, 100)}
              </div>
              <label className="check-line">
                <input
                  type="checkbox"
                  checked={area.pauseWithPlayers}
                  onChange={(e) => change({ pauseWithPlayers: e.target.checked })}
                />
                Пауза при подключении игрока
              </label>
              {reason && (
                <p role="alert" className="error">
                  {reason}
                </p>
              )}
              <button
                className="primary"
                disabled={!!reason || !online || !job.available || job.external || pending}
              >
                <Play />
                Начать генерацию
              </button>
            </form>
          </Card>
        )}
        {valid && <AreaPreview area={active} />}
      </div>
    </>
  )
}
