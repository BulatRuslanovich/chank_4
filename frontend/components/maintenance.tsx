'use client'

import { useState, useEffect } from 'react'
import { Clock3, LoaderCircle, Timer, Users, Zap } from 'lucide-react'
import { duration, message, type Operation, type Plan } from '@/lib/api'
import { Form, Modal, usePanel, type Confirm } from './ui'

const labels: Record<Operation, string> = {
  restart: 'Перезапуск сервера',
  off: 'Выключение сервера',
  backup: 'Резервная копия мира',
}

function Countdown({ seconds }: { seconds: number }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => {
    const end = Date.now() + seconds * 1000
    setLeft(seconds)
    const timer = setInterval(() => setLeft(Math.max(0, Math.ceil((end - Date.now()) / 1000))), 500)
    return () => clearInterval(timer)
  }, [seconds])
  return (
    <strong className="mono" role="timer">
      {duration(left).slice(3)}
    </strong>
  )
}

function Scheduled({ plan }: { plan: Plan }) {
  const { s, run, notify, pending } = usePanel()
  const waiting = plan.remaining === null
  return (
    <div className="maintenance">
      <div className="maintenance-icon">{waiting ? <Users /> : <Timer />}</div>
      <div className="grow">
        <strong>{labels[plan.action]}</strong>
        <p>
          {plan.delay
            ? 'Игроки получат предупреждения в чате'
            : waiting
              ? 'Ждём выхода игроков и завершения подключений'
              : 'Сервер пуст. Новый вход остановит отсчёт'}
        </p>
      </div>
      {plan.remaining !== null && <Countdown seconds={plan.remaining} />}
      <button
        disabled={pending || !!s.phase}
        onClick={() =>
          run({ op: 'cancel', id: plan.id }, 'Задача отменена').catch((e) => notify(message(e), 'error'))
        }
      >
        Отменить
      </button>
    </div>
  )
}

export function Operations() {
  const { s } = usePanel()
  if (s.plan) return <Scheduled key={s.plan.id} plan={s.plan} />
  if (!s.phase && s.status !== 'starting') return null
  return (
    <div className="maintenance busy" role="status">
      <LoaderCircle className="spin" />
      <strong>{s.phase || 'Запуск Paper'}</strong>
      <small>Можно перейти в другой раздел</small>
    </div>
  )
}

const modes = [
  { id: 'empty', title: 'Когда все выйдут', icon: Users },
  { id: 'timer', title: 'По таймеру', icon: Clock3 },
  { id: 'now', title: 'Сейчас', icon: Zap },
] as const

function ScheduleForm({
  confirm,
  close,
  action,
}: {
  confirm: Confirm
  close: () => void
  action: Operation
}) {
  const { s, run } = usePanel()
  const [mode, choose] = useState<(typeof modes)[number]['id']>(
    s.players?.length || s.connecting ? 'empty' : 'now',
  )
  const [seconds, setSeconds] = useState(300)
  const players = s.players ?? []
  const now = mode === 'now'
  return (
    <Form
      label={now ? confirm.label : 'Запланировать'}
      danger={now && (confirm.danger || !!players.length || !!s.connecting)}
      close={close}
      submit={async () => {
        if (s.status !== 'online' || s.plan) throw Error('Состояние сервера изменилось. Открой окно заново.')
        if (now) await run(confirm.action)
        else await run({ op: 'schedule', action, delay: mode === 'empty' ? 0 : seconds })
        close()
      }}
    >
      <div className="maintenance-players">
        <Users />{' '}
        <div>
          {players.length ? 'В игре · ' + players.map((p) => p.name).join(', ') : 'Сейчас в мире никого нет'}
          {!!s.connecting && <div>Подключаются · {s.connecting}</div>}
        </div>
      </div>
      <div className="schedule-options" role="group" aria-label="Когда выполнить">
        {modes.map(({ id, title, icon: Icon }) => (
          <button type="button" key={id} aria-pressed={mode === id} onClick={() => choose(id)}>
            <Icon />
            {title}
          </button>
        ))}
      </div>
      {mode === 'timer' && (
        <div className="schedule-times" role="group" aria-label="Задержка">
          {[60, 300, 600].map((n) => (
            <button key={n} type="button" aria-pressed={seconds === n} onClick={() => setSeconds(n)}>
              {n / 60} мин
            </button>
          ))}
        </div>
      )}
      <p>
        {now
          ? confirm.detail
          : mode === 'empty'
            ? 'Подождём 10 секунд после последнего выхода. При новом подключении отсчёт начнётся заново.'
            : 'Покажем предупреждения в игровом чате. По истечении времени игроки отключатся.'}
      </p>
      {!now && (
        <small>Задачу можно отменить на любой странице. Таймер работает и при закрытой вкладке.</small>
      )}
    </Form>
  )
}

export function ActionDialog({ confirm, close }: { confirm: Confirm; close: () => void }) {
  const { s, run } = usePanel()
  const op = confirm.action.op
  const [online] = useState(s.status === 'online')
  return (
    <Modal title={confirm.title} close={close}>
      {online && (op === 'off' || op === 'restart' || op === 'backup') ? (
        <ScheduleForm action={op} confirm={confirm} close={close} />
      ) : (
        <Form
          close={close}
          label={confirm.label}
          danger={confirm.danger}
          submit={async () => {
            if ((op === 'off' || op === 'backup') && !online && s.status === 'online')
              throw Error('Мир запустился. Открой окно заново.')
            await run(confirm.action, op === 'unpin' ? 'Метка удалена' : 'Запрос принят')
            close()
          }}
        >
          <p>{confirm.detail}</p>
        </Form>
      )}
    </Modal>
  )
}
