'use client'
import Link from 'next/link'
import { useState, type CSSProperties } from 'react'
import {
  Users,
  Archive,
  HardDrive,
  Map as MapIcon,
  ChevronRight,
  Cpu,
  MemoryStick,
  Activity,
  Clock3,
  Layers3,
  Box,
  Pickaxe,
  Sun,
  Moon,
  CloudRain,
} from 'lucide-react'
import { plural, chunkUnit, number, duration, gameClock, statuses } from '@/lib/api'
import { usePanel, Events } from './ui'
import { Controls, Terminal } from './terminal'
import { Online } from './players'
import { AtlasPreview } from './atlas-canvas'

const metrics = [
  { title: 'Игроки', icon: Users, tint: '#75eab1', unit: '/ 10', key: 3, limit: 10 },
  { title: 'Процессор', icon: Cpu, tint: '#77baff', unit: '%', key: 0, limit: 100 },
  { title: 'Память', icon: MemoryStick, tint: '#c0a3ff', unit: '/ 6 ГБ', key: 1, limit: 6144 },
  { title: 'TPS', icon: Activity, tint: '#ffba78', unit: '/ 20', key: 2, limit: 20 },
]
function Metric({ m }: { m: (typeof metrics)[number] }) {
  const { s } = usePanel()
  const [hover, setHover] = useState<number | null>(null)
  const data = s.history.slice(-60).map((row) => row[m.key])
  const i = hover === null ? data.length - 1 : Math.min(data.length - 1, hover)
  const format = (v: number) => (m.key === 1 ? (v / 1024).toFixed(2) : m.key === 3 ? String(v) : v.toFixed(1))
  const latest = [data.at(-1), data.at(-1), s.tps, s.players?.length || 0][m.key]
  const value = hover === null ? latest : data[i]
  const x = (j: number) => (data.length < 2 ? 100 : (j * 100) / (data.length - 1))
  const y = (v: number) => 40 - Math.min(1, v / m.limit) * 35
  const points = data.map((v, j) => x(j) + ',' + y(v)).join(' ')
  const Icon = m.icon
  return (
    <section className="card metric" style={{ '--tint': m.tint } as CSSProperties}>
      <div className="metric-name">
        <span>
          <Icon />
        </span>
        {m.title}
      </div>
      <div className="number">
        {value === undefined ? '—' : format(value)} <span>{m.unit}</span>
      </div>
      {data.length > 1 && (
        <div
          className="chart"
          onPointerLeave={() => setHover(null)}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect()
            setHover(Math.max(0, Math.round(((e.clientX - r.left) / r.width) * (data.length - 1))))
          }}
        >
          <svg viewBox="0 0 100 48" preserveAspectRatio="none">
            <defs>
              <linearGradient id={'g' + m.key} x2="0" y2="1">
                <stop stopColor="currentColor" stopOpacity=".24" />
                <stop offset="1" stopColor="currentColor" stopOpacity=".01" />
              </linearGradient>
            </defs>
            <polygon points={'0,48 ' + points + ' 100,48'} fill={`url(#g${m.key})`} />
            <polyline
              points={points}
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
            {hover !== null && (
              <line
                x1={x(i)}
                x2={x(i)}
                y1="0"
                y2="48"
                stroke="currentColor"
                vectorEffect="non-scaling-stroke"
                strokeDasharray="3"
              />
            )}
          </svg>
          {hover !== null && (
            <small>{i === data.length - 1 ? 'Сейчас' : (data.length - 1 - i) * 2 + ' с назад'}</small>
          )}
        </div>
      )}
    </section>
  )
}

function RestingStats() {
  const { s } = usePanel()
  const items = [
    {
      label: 'Белый список',
      value: s.members.length,
      unit: plural(s.members.length, 'игрок', 'игрока', 'игроков'),
      icon: Users,
      color: '#92efb4',
      href: '/access/',
    },
    {
      label: 'На карте',
      value: s.atlas.count.toLocaleString('ru-RU'),
      unit: chunkUnit(s.atlas.count),
      icon: MapIcon,
      color: '#82c5ff',
      href: '/map/',
    },
    {
      label: 'Копии мира',
      value: s.backups.length,
      unit: s.backups.some(([name]) => s.savedBackups?.[name]) ? 'всего' : '/ ' + s.keep,
      icon: Archive,
      color: '#c0a3ff',
      href: '/backups/',
    },
    {
      label: 'Свободно',
      value: number(s.disk.free / 2 ** 30),
      unit: 'ГиБ',
      icon: HardDrive,
      color: '#ffca83',
      href: '/backups/',
    },
  ]
  return (
    <div className="stats resting">
      {items.map(({ label, value, unit, icon: Icon, color, href }) => (
        <Link className="card metric" key={label} href={href} style={{ '--tint': color } as CSSProperties}>
          <div className="metric-name">
            <span>
              <Icon />
            </span>
            {label}
            <ChevronRight />
          </div>
          <div className="number">
            {value} <span>{unit}</span>
          </div>
        </Link>
      ))}
    </div>
  )
}

export function Overview() {
  const { s } = usePanel()
  const sleeping = s.status === 'sleep' || s.status === 'off'
  const night = sleeping || ((s.time ?? 0) > 12500 && (s.time ?? 0) < 23500)
  const Weather = s.weather === 'Ясно' ? (night ? Moon : Sun) : CloudRain
  return (
    <>
      <section className={'hero' + (night ? ' night' : '')}>
        {night && (
          <div className="lights" aria-hidden>
            {Array.from({ length: 14 }, (_, i) => (
              <i
                key={i}
                style={{
                  left: 30 + ((i * 31) % 68) + '%',
                  top: 21 + ((i * 29) % 74) + '%',
                  animationDelay: -i * 0.87 + 's',
                }}
              />
            ))}
          </div>
        )}
        <div className="row">
          <span className={'status ' + s.status}>
            {s.status === 'sleep' ? <Moon /> : <i />}
            {statuses[s.status]}
          </span>
          {s.uptime > 0 && (
            <span className="uptime" title="Время работы">
              <Clock3 />
              {duration(s.uptime)}
            </span>
          )}
          {s.status === 'sleep' && <span className="uptime">Автозапуск при входе</span>}
        </div>
        <h2>Chank 4</h2>
        <div className="metadata">
          <span>
            <Box />
            Java {s.versions.Minecraft}
          </span>
          <b>·</b>
          <span>
            <Layers3 />
            Paper #{s.versions.Paper}
          </span>
          <b>·</b>
          <span>
            <Pickaxe />
            Выживание
          </span>
        </div>
        <Controls />
        {s.status === 'online' &&
          !s.plan &&
          !s.connecting &&
          !!s.sleep &&
          !s.players?.length &&
          s.idle > 0 && (
            <span className="sleep-time">
              <Moon />
              До сна ≈ {Math.max(1, Math.ceil(s.sleep - s.idle / 60))} мин
            </span>
          )}
        {s.weather && (
          <div className="weather">
            <Weather />
            {gameClock(s.time)}
            <b>·</b>
            {s.weather}
          </div>
        )}
      </section>
      {sleeping ? (
        <RestingStats />
      ) : (
        <div className="stats">
          {metrics.map((m) => (
            <Metric key={m.key} m={m} />
          ))}
        </div>
      )}
      <div className="overview-grid">
        {sleeping ? <AtlasPreview /> : <Terminal mini />}
        <Online />
      </div>
      {sleeping ? (
        <Events short />
      ) : (
        <div className="overview-grid">
          <Events short />
          <AtlasPreview />
        </div>
      )}
    </>
  )
}
