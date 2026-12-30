'use client'

import { useState } from 'react'
import { Clock3, CloudRain, CloudSun, CloudLightning, Sun, Moon, Sunrise, Sunset } from 'lucide-react'
import { gameClock, message } from '@/lib/api'
import { ticks } from '@/lib/rules'
import { Modal, usePanel } from './ui'

const times = [
  ['Утро', '06:00', Sunrise],
  ['День', '12:00', Sun],
  ['Закат', '18:00', Sunset],
  ['Ночь', '00:00', Moon],
] as const
const weather = [
  ['Ясно', 'clear', Sun],
  ['Дождь', 'rain', CloudRain],
  ['Гроза', 'thunder', CloudLightning],
] as const

// A small pixel-art horizon for the current phase of the overworld.
export function Horizon({
  night,
  weather = false,
  wet = false,
  storm = false,
}: {
  night: boolean
  weather?: boolean
  wet?: boolean
  storm?: boolean
}) {
  return (
    <svg
      className="horizon"
      viewBox="0 0 152 40"
      preserveAspectRatio="xMaxYMid slice"
      aria-hidden="true"
      shapeRendering="crispEdges"
    >
      <g fill="#e1edff" opacity=".8">
        {night &&
          [
            [54, 8],
            [66, 14],
            [81, 6],
            [91, 13],
            [135, 9],
            [145, 15],
          ].map(([x, y]) => <rect key={x} x={x} y={y} width="1" height="1" />)}
        {!wet && <path d="M66 14h8v-2h10v2h5v2H66z M119 19h11v-3h10v3h12v2h-33z" opacity=".55" />}
      </g>
      {weather && !wet ? (
        <>
          <path
            d="M66 20h9v-4h13v-4h12v5h8v6H66z M119 11h8V7h11v-3h10v4h6v6h-35z"
            fill="#cfe5fc"
            opacity=".8"
          />
          <path d="M74 17h10v-4h14v4h8v3H74z M123 11h8V7h7V4h10v4h6v3z" fill="#f3f5ff" opacity=".85" />
        </>
      ) : wet ? (
        <>
          <path d="M72 12h10V8h12V5h18v4h8v3h10v5H72z M123 4h9V1h20v10h-29z" fill="#75849e" />
          {Array.from({ length: 14 }, (_, i) => (
            <path key={i} d={`M${76 + i * 5} ${19 + (i % 3) * 3}v4`} stroke="#9cd1fc" opacity=".68" />
          ))}
          {storm && <path fill="#fff5c3" d="M107 13h7l-6 7h5l-12 12 5-10h-4z" />}
        </>
      ) : (
        <>
          <rect x="101" y="7" width="13" height="13" fill={night ? '#d5e5ff' : '#ffeeb1'} opacity=".24" />
          <rect x="103" y="9" width="9" height="9" fill={night ? '#e1edff' : '#fff4cd'} />
          {night && <path fill="#8297be" d="M105 11h3v2h-3z M109 15h2v2h-2z" />}
        </>
      )}
      {weather ? (
        <g>
          <path fill="#405e75" d="M38 40v-5h22v-6h15v-4h13v6h26v-5h16v-7h10v-2h10v-3h3v26z" />
          <path fill="#233f52" d="M0 39h55v-4h21v-4h20v-3h9v-5h6v-4h8v-4h6v4h5v5h6v4h16v12z" />
          <path fill="#dfecf8" d="M111 19h8v-4h6v4h5v4h-5v-2h-4v3h-5v-1h-5z" />
          <path fill="#467496" d="M66 34h86v6H66z" />
          <path fill="#72acca" d="M84 36h17v1H84z M108 38h9v1h-9z M121 35h9v1h-9z" />
          <path fill="#102b37" d="M33 40v-6h28v-5h13v4h10v3h6v2h9v2z M122 40v-2h10v-3h8v-4h12v9z" />
        </g>
      ) : (
        <>
          <path
            d="M29 36h16v-7h9v-3h6v-4h5v-2h5v4h6v3h8v5h23v-5h12v-4h7v-4h8v-3h12v5h6v19H29z"
            fill="#25364b"
            opacity=".78"
          />
          <path d="M0 39h43v-2h16v-4h14v-3h8v2h10v3h20v-2h10v-3h9v-4h22v14H0z" fill="#132730" />
          {[55, 70, 78, 94, 117, 127, 138, 147].map((x, i) => (
            <path
              key={x}
              fill="#101d26"
              transform={`translate(${x} ${[34, 35, 34, 39, 36, 32, 28, 30][i]}) scale(${i % 3 === 0 ? 1.15 : 0.8})`}
              d="M-1 0v-3h-5v-3h2v-3h-1v-2h3v-4h1v-3h2v3h1v4h3v2H4v3h2v3H1v3z"
            />
          ))}
        </>
      )}
    </svg>
  )
}

export function Sky() {
  const { s, run, notify, pending } = usePanel()
  const [custom, setCustom] = useState(false)
  const disabled = pending
  const time = s.time ?? 0
  const night = time >= 13000 && time < 23000
  async function send(command: string) {
    try {
      await run({ op: 'command', text: command }, 'Команда отправлена')
      setCustom(false)
    } catch (e) {
      notify(message(e), 'error')
    }
  }
  return (
    <div className="grid sky-grid">
      {[false, true].map((isWeather) => {
        const wet = isWeather && (s.weather === 'Дождь' || s.weather === 'Гроза')
        const storm = wet && s.weather === 'Гроза'
        const name = isWeather ? 'Погода' : 'Время суток'
        return (
          <section
            className={
              'card sky ' +
              (wet ? 'wet' : night ? 'night' : time >= 11000 ? 'sunset' : isWeather ? 'clear' : 'day')
            }
            key={name}
          >
            <div className="sky-art">
              <Horizon weather={isWeather} night={night} wet={wet} storm={storm} />
              <div className="sky-value">
                <small>
                  {isWeather ? <CloudSun /> : <Clock3 />}
                  {name}
                </small>
                <strong>{isWeather ? s.weather : gameClock(s.time)}</strong>
              </div>
              {!isWeather && (
                <button className="custom-time" onClick={() => setCustom(true)}>
                  Задать время
                </button>
              )}
            </div>
            <div className="sky-options">
              {(isWeather ? weather : times).map(([title, value, Icon]) => (
                <button
                  key={title}
                  disabled={disabled}
                  title={isWeather ? title : value}
                  className={isWeather && title === s.weather ? 'current' : ''}
                  onClick={() => send(isWeather ? 'weather ' + value : 'time set ' + ticks(value))}
                >
                  <Icon />
                  {title}
                </button>
              ))}
            </div>
          </section>
        )
      })}
      {custom && (
        <Modal title="Время в Верхнем мире" close={() => setCustom(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              const time = String(new FormData(e.currentTarget).get('time'))
              void send('time set ' + ticks(time))
            }}
          >
            <label>
              Игровое время
              <input type="time" name="time" required data-initial-focus defaultValue={gameClock(s.time)} />
            </label>
            <button className="primary" disabled={disabled}>
              Установить
            </button>
          </form>
        </Modal>
      )}
    </div>
  )
}
