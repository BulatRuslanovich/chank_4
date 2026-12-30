'use client'
import { useEffect, useRef, useState } from 'react'
import { Moon, Power, RotateCw, Play, SquareTerminal, Pause, Search } from 'lucide-react'
import { CommandLine } from './command-line'
import { Card, usePanel, More } from './ui'
import { message } from '@/lib/api'
import { inProgress } from '@/lib/management'

export function Controls() {
  const { s, run, confirm, pending, notify } = usePanel()
  const live = s.status === 'online',
    off = ['off', 'sleep', 'error'].includes(s.status)
  return (
    <div className="row controls">
      {off && (
        <button
          className="primary"
          disabled={pending || !!s.plan}
          onClick={() => run({ op: 'start' }).catch((e) => notify(message(e), 'error'))}
        >
          <Play />
          Запустить
        </button>
      )}
      {live && (
        <>
          <button
            className="primary"
            disabled={pending || !!s.plan || inProgress(s.generation)}
            title={inProgress(s.generation) ? 'Приостанови генерацию мира' : undefined}
            onClick={() =>
              confirm({
                action: { op: 'restart' },
                title: 'Перезапустить сервер?',
                detail: 'Мир сохранится. Игрокам нужно будет подключиться заново.',
                label: 'Перезапустить',
              })
            }
          >
            <RotateCw />
            Перезапустить
          </button>
          <button
            disabled={
              pending || !!s.players?.length || !!s.connecting || !!s.plan || inProgress(s.generation)
            }
            title={
              inProgress(s.generation)
                ? 'Приостанови генерацию мира'
                : s.players?.length || s.connecting
                  ? 'Дождись выхода игроков'
                  : 'Усыпить до следующего подключения'
            }
            onClick={() =>
              confirm({
                action: { op: 'sleep' },
                title: 'Перевести сервер в сон?',
                detail: 'Мир сохранится и запустится при входе игрока из белого списка.',
                label: 'Перевести в сон',
              })
            }
          >
            <Moon />
            Сон
          </button>
        </>
      )}
      {(live || ['starting', 'sleep', 'stale'].includes(s.status)) && (
        <button
          className="stop"
          disabled={pending || !!s.plan}
          onClick={() =>
            confirm({
              action: { op: 'off' },
              title: 'Выключить сервер?',
              detail: 'Игроки отключатся. Запустить мир заново можно будет только из панели.',
              label: 'Выключить',
              danger: true,
            })
          }
        >
          <Power />
          Выключить
        </button>
      )}
    </div>
  )
}

function LogLine({ text }: { text: string }) {
  const parts = text.match(/^\[(\d+:\d+:\d+) (\w+)\]:? (.*)$/)
  return parts ? (
    <div>
      <time>{parts[1]}</time> <b className={parts[2]}>{parts[2]}</b> {parts[3]}
    </div>
  ) : (
    <div>{text}</div>
  )
}
export function Terminal({ mini = false, readOnly = false }: { mini?: boolean; readOnly?: boolean }) {
  const { s } = usePanel()
  const [query, filter] = useState(''),
    [paused, pause] = useState<string[] | null>(null)
  const log = useRef<HTMLDivElement>(null),
    atEnd = useRef(true)
  const rows = (paused || s.log).filter((line) => line.toLowerCase().includes(query.toLowerCase()))
  useEffect(() => {
    const el = log.current
    if (el && atEnd.current) el.scrollTop = el.scrollHeight
  }, [s.log, query, paused])
  return (
    <Card
      icon={SquareTerminal}
      title={readOnly ? 'Ответ сервера' : 'Консоль'}
      className={'terminal ' + (mini ? 'mini' : '')}
      tools={mini ? !readOnly && <More href="/console/">Открыть</More> : <Controls />}
    >
      {!mini && (
        <div className="bar">
          <label className="find">
            <Search />
            <input
              aria-label="Поиск в журнале консоли"
              placeholder="Поиск в журнале"
              value={query}
              onChange={(e) => filter(e.target.value)}
            />
          </label>
          <button
            onClick={() => {
              pause(paused ? null : s.log)
              atEnd.current = true
            }}
          >
            {paused ? (
              <>
                <Play />
                Продолжить
              </>
            ) : (
              <>
                <Pause />
                Пауза
              </>
            )}
          </button>
        </div>
      )}
      <div
        className="log"
        tabIndex={0}
        ref={log}
        onScroll={(e) => {
          const el = e.currentTarget
          atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 35
        }}
      >
        {rows.length ? (
          rows.slice(mini ? -28 : -200).map((text, i) => <LogLine key={i} text={text} />)
        ) : (
          <p>{query ? 'Ничего не найдено' : 'Здесь появятся сообщения Paper'}</p>
        )}
      </div>
      {!readOnly && (
        <CommandLine
          mini={mini}
          sent={() => {
            filter('')
            pause(null)
            atEnd.current = true
            if (log.current) log.current.scrollTop = log.current.scrollHeight
          }}
        />
      )}
    </Card>
  )
}
