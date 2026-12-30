'use client'
import Link from 'next/link'
import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  MapPin,
  Trophy,
  Pickaxe,
  Boxes,
  Skull,
  Footprints,
  Clock3,
  Swords,
  Gem,
  Award,
  ChartColumn,
  Check,
  Crosshair,
} from 'lucide-react'
import { api, clock, message } from '@/lib/api'
import { Card, usePanel } from './ui'
import { causes, awards } from '@/lib/achievements'
import { Avatar } from './avatar'

type Profile = {
  name: string
  skin: { hash: string; slim: boolean } | null
  color: string
  ticks: number
  cm: number
  diamonds: number
  placed: number
  broken: number
  mobs: number
  kills: number
  deaths: number
  awards: [string, number][]
  days: Record<string, number>
  since: number | null
  recent: { at: number; cause: string; x: number; y: number; z: number; world: string }[]
}
type Data = { profiles: Profile[]; dates: string[]; palette: string[] }
function useProfiles() {
  return useQuery({
    queryKey: ['profiles'],
    queryFn: ({ signal }) => api<Data>('profiles', undefined, signal),
    refetchInterval: 10000,
    retry: 1,
  })
}
function time(ticks: number) {
  const min = Math.floor(ticks / 1200)
  return min >= 60
    ? `${Math.floor(min / 60)} ч ${min % 60} мин`
    : min
      ? min + ' мин'
      : Math.floor(ticks / 20) + ' с'
}
const num = (n: number) => n.toLocaleString('ru-RU', { maximumFractionDigits: 2 })
const metrics = [
  ['ticks', 'Время в игре', Clock3, '#92efb4'],
  ['diamonds', 'Алмазная руда', Gem, '#78dcff'],
  ['cm', 'Расстояние', Footprints, '#bdacff'],
  ['broken', 'Сломано блоков', Pickaxe, '#ffd284'],
  ['placed', 'Поставлено', Boxes, '#92efb4'],
  ['awards', 'Достижения', Award, '#ffd284'],
  ['mobs', 'Убито мобов', Swords, '#ff9985'],
  ['kills', 'Убито игроков', Crosshair, '#bdacff'],
  ['deaths', 'Смерти', Skull, '#ff97bc'],
] as const
type Key = (typeof metrics)[number][0]
function score(p: Profile, k: Key) {
  return k === 'awards' ? p.awards.length : p[k]
}
function format(n: number, k: Key) {
  if (k === 'ticks') return time(n)
  if (k === 'cm') return n >= 100000 ? num(n / 100000) + ' км' : num(Math.round(n / 100)) + ' м'
  return num(n)
}
function history(p: Profile) {
  return (
    <div className="past">
      <section>
        <h2>
          <Award />
          Достижения · {p.awards.length}
        </h2>
        {!p.awards.length && <p>Пока нет полученных достижений</p>}
        {p.awards.map(([key, at]) => {
          const id = key.replace('minecraft:', '')
          return (
            <div key={key} title={key}>
              <strong>{awards[id] || id.split('/').pop()?.replaceAll('_', ' ')}</strong>
              <small>{at ? clock(at) : ''}</small>
            </div>
          )
        })}
      </section>
      <section>
        <h2>
          <Skull />
          Последние смерти
        </h2>
        {!p.recent.length && <p>Записей пока нет</p>}
        {p.recent.map((d, i) => (
          <div key={i}>
            <span>
              <strong>{causes[d.cause] || d.cause.replaceAll('_', ' ')}</strong>
              {d.world === 'world' ? (
                <Link
                  className="death-link"
                  title="Показать место смерти на карте"
                  href={'/map/?x=' + d.x + '&z=' + d.z}
                >
                  <MapPin />
                  {d.x} / {d.y} / {d.z}
                </Link>
              ) : (
                <small>
                  {d.world} · {d.x} / {d.y} / {d.z}
                </small>
              )}
            </span>
            <small>{clock(d.at)}</small>
          </div>
        ))}
      </section>
    </div>
  )
}
function Activity({ dates, p }: { dates: string[]; p: Profile }) {
  const days = dates.map((k) => p.days[k] || 0)
  const peak = Math.max(1, ...days)
  const [hover, set] = useState<number | null>(null)
  const label = (d: string) => d.slice(8) + '.' + d.slice(5, 7)
  return (
    <div className="activity">
      <div className="row">
        <ChartColumn />
        <strong>Активность</strong>
        <small>{hover === null ? '14 дней' : label(dates[hover])}</small>
        <strong className="green-text">
          {p.since ? time(hover === null ? days.reduce((a, b) => a + b, 0) : days[hover]) : '—'}
        </strong>
      </div>
      <div className="bars" onMouseLeave={() => set(null)}>
        {dates.map((d, i) => (
          <div key={d} title={label(d) + ' · ' + time(days[i])} onMouseEnter={() => set(i)}>
            <div>
              <i
                style={{
                  height: days[i] ? Math.max(5, (100 * days[i]) / peak) + '%' : '2px',
                  background: days[i] ? 'var(--accent)' : undefined,
                }}
              />
            </div>
            <small>{d.slice(-2)}</small>
          </div>
        ))}
      </div>
    </div>
  )
}
export function Statistics({
  name,
  online,
  children,
}: {
  name: string
  online: boolean
  children: ReactNode
}) {
  const { run, notify, pending } = usePanel()
  const { data, error } = useProfiles()
  const [tab, set] = useState(0)
  const p = data?.profiles.find((x) => x.name === name)
  const page = tab === 2 && !online ? 0 : tab
  return (
    <>
      <div className="bar stat-nav">
        <div className="segment">
          {['Статистика', 'Достижения и смерти', ...(online ? ['Управление и вещи'] : [])].map((t, i) => (
            <button key={i} aria-pressed={i === page} onClick={() => set(i)}>
              {t}
            </button>
          ))}
        </div>
        <small className={online ? 'green-text' : ''}>{online ? '● В игре' : 'Не в сети'}</small>
      </div>
      {page === 2 ? (
        children
      ) : !data || !p ? (
        <p>{error ? message(error) : 'Загружаем статистику…'}</p>
      ) : page === 1 ? (
        history(p)
      ) : (
        <>
          <div className="stat-grid">
            <div className="avatar-card">
              <Avatar name={name} skin={p.skin} />
              <strong style={{ color: p.color }}>{name}</strong>
              <small>Цвет ника в TAB и чате</small>
              <div className="swatches">
                {data.palette.map((color, i) => {
                  const label = ['Мятный', 'Голубой', 'Сиреневый', 'Золотой', 'Розовый', 'Коралловый'][i]
                  return (
                    <button
                      key={color}
                      title={label}
                      aria-label={label}
                      aria-pressed={color === p.color}
                      disabled={pending}
                      style={{ background: color }}
                      onClick={() =>
                        run({ op: 'color', name, color }, 'Цвет ника обновлён').catch((e) =>
                          notify(message(e), 'error'),
                        )
                      }
                    >
                      {p.color === color && <Check />}
                    </button>
                  )
                })}
              </div>
            </div>
            <div className="numbers">
              {metrics.map(([k, label, Icon, color]) => (
                <div key={k}>
                  <span>
                    <Icon style={{ color }} />
                    {label}
                  </span>
                  <strong>{k === 'placed' && !p.since ? '—' : format(score(p, k), k)}</strong>
                </div>
              ))}
              <Activity dates={data.dates} p={p} />
            </div>
          </div>
          <small className="stat-note">
            Поставленные блоки, причины смерти и активность по дням{' '}
            {p.since
              ? 'учитываются с ' + clock(p.since) + ' (МСК).'
              : 'начнут учитываться при следующем входе.'}
          </small>
        </>
      )}
    </>
  )
}

export function Ranking() {
  const { data, error } = useProfiles()
  const [metric, select] = useState<Key>('ticks')
  const sorted = (data?.profiles || [])
    .filter((p) => p.ticks > 0 || score(p, metric) > 0)
    .sort((a, b) => score(b, metric) - score(a, metric))
  const top = sorted.length ? score(sorted[0], metric) : 0
  return (
    <Card
      icon={Trophy}
      title="Рейтинг игроков"
      tools={
        <select
          className="rank-select"
          aria-label="Рейтинг по показателю"
          value={metric}
          onChange={(e) => select(e.target.value as Key)}
        >
          {metrics.map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      }
    >
      {top === 0 ? (
        <p>{error ? message(error) : !data ? 'Загрузка…' : 'По этому показателю пока нет результатов'}</p>
      ) : (
        sorted.slice(0, 10).map((p) => {
          const value = score(p, metric)
          if (!value) return null
          const rank = 1 + sorted.findIndex((other) => score(other, metric) === value)
          return (
            <div className="ranking" key={p.name}>
              <b>{rank}</b>
              <strong>{p.name}</strong>
              <div>
                <i style={{ background: p.color, width: (100 * value) / top + '%' }} />
              </div>
              <span className="mono">{format(value, metric)}</span>
            </div>
          )
        })
      )}
    </Card>
  )
}
