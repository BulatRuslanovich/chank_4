'use client'
import { Statistics, Ranking } from './statistics'
import { useRef, useState } from 'react'
import {
  Users,
  UserPlus,
  ShieldCheck,
  Copy,
  Search,
  Heart,
  Gift,
  LocateFixed,
  SignalHigh,
  UserRoundX,
  KeyRound,
  VolumeX,
  ShieldBan,
} from 'lucide-react'
import { clock, copy, message, type Member, type Player } from '@/lib/api'
import { usePanel, Card, More, Face, Form, Modal, Events, Empty } from './ui'

function Invite({ reset, close }: { reset?: string; close: () => void }) {
  const { run } = usePanel()
  const [result, set] = useState<{ name: string; code: string }>(),
    [note, say] = useState('')
  const field = useRef<HTMLInputElement>(null)
  return (
    <Modal
      title={result ? 'Приглашение для ' + result.name : reset ? 'Сбросить доступ?' : 'Добавить игрока'}
      close={close}
    >
      {result ? (
        <div className="stack">
          <p>
            Передай код лично. Он действует 24 часа до первого успешного входа. Повторно посмотреть его
            нельзя.
          </p>
          <input
            aria-label="Код приглашения"
            className="code"
            ref={field}
            readOnly
            value={result.code}
            onFocus={(e) => e.target.select()}
          />
          <button
            className="primary"
            onClick={async () => {
              if (await copy(result.code)) say('Скопировано')
              else {
                field.current?.select()
                say('Нажми Ctrl+C')
              }
            }}
          >
            <Copy />
            {note || 'Скопировать код'}
          </button>
          <p>При первом входе игрок задаёт собственный пароль от 8 символов.</p>
        </div>
      ) : (
        <Form
          close={close}
          label="Создать код"
          submit={async (d) => {
            const name = reset || String(d.get('name'))
            const { code } = await run({ op: reset ? 'reset' : 'invite', name })
            if (code) set({ name, code })
          }}
        >
          {reset ? (
            <p>{reset} будет отключён. Старый пароль и код перестанут работать.</p>
          ) : (
            <>
              <label>
                Ник в игре
                <input
                  name="name"
                  required
                  pattern="[A-Za-z0-9_]{3,16}"
                  minLength={3}
                  maxLength={16}
                  placeholder="Ник игрока"
                  autoComplete="off"
                  data-initial-focus
                />
              </label>
              <p>
                Введи точный ник с учётом регистра. Допустимы латинские буквы, цифры и знак подчёркивания.
              </p>
            </>
          )}
        </Form>
      )}
    </Modal>
  )
}

function InviteButton() {
  const [open, set] = useState(false)
  return (
    <>
      <button className="primary" onClick={() => set(true)}>
        <UserPlus />
        Добавить игрока
      </button>
      {open && <Invite close={() => set(false)} />}
    </>
  )
}

function Profile({ name, close }: { name: string; close: () => void }) {
  const { s, run, notify } = usePanel(),
    p = s.players?.find((p) => p.name === name)
  const [sub, choose] = useState<'' | 'tp' | 'give'>('')
  const equip = (items: string[]) => (
    <div className="slots">
      {items.map((item, i) => (
        <div key={i} title={item || 'Пустая ячейка'}>
          {item}
        </div>
      ))}
    </div>
  )
  const send = (text: string) => run({ op: 'command', text }, 'Команда отправлена')
  const command = (text: string) => send(text).catch((e) => notify(message(e), 'error'))
  return (
    <Modal title={name} close={close} wide>
      <Statistics name={name} online={!!p}>
        {p && (
          <div className="stack">
            <div className="row">
              <Face name={p.name} />
              <span className="mono">
                {p.world} · XYZ {p.x} / {p.y} / {p.z}
              </span>
              <SignalHigh />
              {p.ping} мс
            </div>
            <div className="facts">
              {['Здоровье', 'Голод', 'Уровень', 'Минут в игре', 'Убийства', 'Смерти'].map((t, i) => (
                <div key={t}>
                  {t}
                  <strong>{[p.health, p.hunger, p.level, p.minutes, p.kills, p.deaths][i]}</strong>
                </div>
              ))}
            </div>
            <div className="row wrap">
              <button onClick={() => command('effect give ' + name + ' instant_health 1 5')}>
                <Heart />
                Лечить
              </button>
              <button onClick={() => choose('tp')}>
                <LocateFixed />
                Телепорт
              </button>
              <button onClick={() => choose('give')}>
                <Gift />
                Выдать предмет
              </button>
              <button onClick={() => command('gamemode creative ' + name)}>Креатив</button>
              <button onClick={() => command('gamemode survival ' + name)}>Выживание</button>
            </div>
            {sub && (
              <Form
                key={sub}
                label={sub === 'tp' ? 'Телепортировать' : 'Выдать'}
                close={() => choose('')}
                submit={async (d) => {
                  await send(
                    sub === 'tp'
                      ? `tp ${name} ${d.get('x')} ${d.get('y')} ${d.get('z')}`
                      : `give ${name} minecraft:${d.get('item')} ${d.get('count')}`,
                  )
                  choose('')
                }}
              >
                {sub === 'tp' ? (
                  <div className="row">
                    {(['x', 'y', 'z'] as const).map((k) => (
                      <label key={k}>
                        {k.toUpperCase()}
                        <input name={k} type="number" defaultValue={p[k]} required />
                      </label>
                    ))}
                  </div>
                ) : (
                  <div className="row">
                    <label>
                      ID предмета
                      <input name="item" pattern="[a-z0-9_]+" defaultValue="diamond" required />
                    </label>
                    <label>
                      Количество
                      <input name="count" type="number" min={1} max={64} defaultValue={1} required />
                    </label>
                  </div>
                )}
              </Form>
            )}
            <div>
              <h2>Инвентарь</h2>
              {equip(p.inventory)}
            </div>
            <div>
              <h2>Эндер-сундук</h2>
              {equip(p.ender)}
            </div>
          </div>
        )}
      </Statistics>
    </Modal>
  )
}

function LivePlayer({ player: p }: { player: Player }) {
  const [open, set] = useState(false)
  return (
    <>
      <button className="person" onClick={() => set(true)}>
        <Face name={p.name} />
        <strong>{p.name}</strong>
        <SignalHigh />
        {p.ping} мс
      </button>
      {open && <Profile name={p.name} close={() => set(false)} />}
    </>
  )
}
export function Online() {
  const { s } = usePanel()
  return (
    <Card
      icon={Users}
      title="Сейчас в игре"
      tools={<More href="/players/">Все игроки</More>}
      className="online-card"
    >
      {s.players?.length ? (
        <div className="online-list">
          {s.players.map((p) => (
            <LivePlayer key={p.name} player={p} />
          ))}
        </div>
      ) : (
        <div className="quiet-world">
          <img src="/island.svg" alt="" width={154} height={84} />
          <strong>В мире пока тихо</strong>
          <p>Сейчас никто не играет</p>
          <InviteButton />
        </div>
      )}
    </Card>
  )
}

type Penalty = 'ban' | 'mute' | 'kick'
function MemberRow({ m, access }: { m: Member; access: boolean }) {
  const { s, confirm, run, notify } = usePanel()
  const p = s.players?.find((p) => p.name === m.name),
    name = m.name
  const [op, set] = useState<Penalty | 'reset' | 'profile' | null>(null)
  const close = () => set(null)
  const status = m.banned
    ? 'Заблокирован'
    : m.pending
      ? m.expires * 1000 < Date.now()
        ? 'Код истёк'
        : 'Приглашён до ' + clock(m.expires)
      : p
        ? 'В игре'
        : m.last
          ? 'Был в игре ' + clock(m.last)
          : 'Нет входов'
  const release = (op: 'unmute' | 'unban') =>
    run({ op, name }, 'Ограничение снято').catch((e) => notify(message(e), 'error'))
  return (
    <div className="line member">
      <Face name={name} />
      <div className="grow">
        <strong>{name}</strong>
        <p className={p ? 'green-text' : ''}>
          {status}
          {m.muted && ' · Мут'}
        </p>
      </div>
      <button onClick={() => set('profile')}>Профиль</button>
      {p && <button onClick={() => set('kick')}>Кик</button>}
      {access ? (
        <>
          <button onClick={() => set('reset')}>
            <KeyRound />
            Новый код
          </button>
          <button
            className="red-text"
            onClick={() =>
              confirm({
                title: 'Удалить игрока?',
                detail: name + ' потеряет доступ. Постройки и вещи сохранятся.',
                action: { op: 'remove', name },
                label: 'Удалить',
                danger: true,
              })
            }
          >
            <UserRoundX />
            Удалить
          </button>
        </>
      ) : (
        <>
          <button onClick={() => (m.muted ? release('unmute') : set('mute'))}>
            <VolumeX />
            {m.muted ? 'Снять мут' : 'Мут'}
          </button>
          <button className="red-text" onClick={() => (m.banned ? release('unban') : set('ban'))}>
            <ShieldBan />
            {m.banned ? 'Разбанить' : 'Бан'}
          </button>
        </>
      )}
      {op === 'reset' ? (
        <Invite reset={name} close={close} />
      ) : op === 'profile' ? (
        <Profile name={name} close={close} />
      ) : (
        op && (
          <Modal
            title={
              { ban: 'Заблокировать', mute: 'Отключить чат и микрофон', kick: 'Отключить' }[op] + ' · ' + name
            }
            close={close}
          >
            <Form
              label="Применить"
              danger
              close={close}
              submit={async (d) => {
                const reason = String(d.get('reason'))
                await run(
                  op === 'kick'
                    ? { op: 'command', text: 'kick ' + name + ' ' + reason }
                    : { op, name, reason },
                  'Готово',
                )
                close()
              }}
            >
              <label>
                Причина
                <input name="reason" maxLength={90} data-initial-focus placeholder="Необязательно" />
              </label>
            </Form>
          </Modal>
        )
      )}
    </div>
  )
}
export function Players({ section }: { section: 'access' | 'moderation' | 'players' }) {
  const { s } = usePanel()
  const [term, search] = useState(''),
    [only, setOnly] = useState(false)
  const rows = s.members.filter(
    (m) =>
      m.name.toLowerCase().includes(term.toLowerCase()) &&
      (!only ||
        (section === 'players'
          ? s.players?.some((p) => p.name === m.name)
          : section === 'access'
            ? m.pending
            : m.banned || m.muted)),
  )
  return (
    <>
      <Card
        icon={section === 'access' ? ShieldCheck : section === 'moderation' ? ShieldBan : Users}
        title={
          section === 'moderation'
            ? 'Ограничения'
            : (section === 'access' ? 'Доступ' : 'Игроки') + ' · ' + s.members.length
        }
        tools={<InviteButton />}
      >
        <div className="bar">
          <label className="find">
            <Search />
            <input
              type="search"
              aria-label="Поиск по нику"
              placeholder="Поиск по нику"
              value={term}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <div className="segment">
            <button aria-pressed={!only} onClick={() => setOnly(false)}>
              Все
            </button>
            <button aria-pressed={only} onClick={() => setOnly(true)}>
              {{ access: 'Приглашённые', players: 'В игре', moderation: 'С ограничениями' }[section]}
            </button>
          </div>
        </div>
        {rows.length ? (
          rows.map((m) => <MemberRow key={m.name} m={m} access={section === 'access'} />)
        ) : (
          <Empty
            icon={term || only ? Search : section === 'access' ? KeyRound : Users}
            title={
              term
                ? 'Игроки не найдены'
                : only
                  ? {
                      players: 'Сейчас никто не играет',
                      access: 'Нет открытых приглашений',
                      moderation: 'Нет ограничений',
                    }[section]
                  : 'Игроков пока нет'
            }
          >
            {!s.members.length ? (
              <p>Создай персональное приглашение для первого игрока.</p>
            ) : (
              <button
                onClick={() => {
                  search('')
                  setOnly(false)
                }}
              >
                Сбросить фильтры
              </button>
            )}
          </Empty>
        )}
      </Card>
      {section === 'players' && <Ranking />}
      {section === 'moderation' && <Events />}
      {section === 'access' && <p>Код действует 24 часа. Создание нового кода сбрасывает пароль игрока.</p>}
    </>
  )
}
