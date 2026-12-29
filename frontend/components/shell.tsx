'use client'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  Menu,
  LayoutDashboard,
  Users,
  ShieldCheck,
  Gavel,
  SquareTerminal,
  Earth,
  Map as MapIcon,
  Blocks,
  Disc3,
  Images,
  Folder,
  Archive,
  Settings,
  LogOut,
  Search,
  Copy,
  ArrowRight,
  ChevronRight,
  RefreshCw,
  Eye,
  EyeOff,
  KeyRound,
  Radio,
  LoaderCircle,
  WifiOff,
  Check,
  LockKeyhole,
} from 'lucide-react'
import { api, ApiError, copy, message, type Action, type Server } from '@/lib/api'
import { titles, sections } from '@/lib/routes'
import { Context, Modal, usePanel, type Confirm } from './ui'
import { AppearanceButton, AppearancePicker } from './appearance'
import { ActionDialog, Operations } from './maintenance'

const navigation = ['home', ...sections] as const
const icons = {
  home: LayoutDashboard,
  players: Users,
  access: ShieldCheck,
  moderation: Gavel,
  console: SquareTerminal,
  world: Earth,
  map: MapIcon,
  plugins: Blocks,
  discs: Disc3,
  paintings: Images,
  files: Folder,
  backups: Archive,
  settings: Settings,
}
const groups: Partial<Record<(typeof navigation)[number], string>> = {
  home: 'Сервер',
  world: 'Управление',
  backups: 'Система',
}
function Brand() {
  return (
    <div className="brand">
      <img src="/logo.svg" width="38" height="41" alt="" />
      Chank 4
    </div>
  )
}
function Login({ reload }: { reload: () => Promise<unknown> }) {
  const [visible, toggle] = useState(false)
  const login = useMutation({
    mutationFn: async (password: string) => {
      await api('login', { password })
      await reload()
    },
  })
  return (
    <main className="login">
      <Brand />
      <AppearanceButton />
      <div className="login-inner">
        <h1>Вход в панель</h1>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            login.mutate(String(new FormData(e.currentTarget).get('password')))
          }}
          className="stack"
        >
          <label>
            Пароль администратора
            <div className="pass">
              <KeyRound />
              <input
                required
                name="password"
                autoComplete="current-password"
                type={visible ? 'text' : 'password'}
                placeholder="Введи пароль"
              />
              <button
                className="icon ghost"
                type="button"
                aria-label={visible ? 'Скрыть пароль' : 'Показать пароль'}
                onClick={() => toggle(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {login.error && (
            <p className="error" role="alert">
              {message(login.error)}
            </p>
          )}
          <button className="primary" disabled={login.isPending}>
            Войти в панель {login.isPending ? <LoaderCircle className="spin" /> : <ArrowRight />}
          </button>
        </form>
      </div>
      <div className="login-foot">
        <LockKeyhole /> Панель управления сервером
      </div>
    </main>
  )
}

function Navigation({ logout, notify }: { logout: () => Promise<void>; notify: (msg: string) => void }) {
  const path = usePathname()
  const [drawer, showDrawer] = useState(false)
  const [find, setFind] = useState(false),
    [term, setTerm] = useState(''),
    [cursor, setCursor] = useState(0)
  const index = Math.max(
    0,
    navigation.findIndex((k) => path.split('/')[1] === k),
  )
  const address = usePanel().s.gameAddress ?? window.location.hostname + ':25565'
  const url = (i: number) => (i === 0 ? '/' : '/' + navigation[i] + '/')
  const matches = navigation
    .map((_, i) => i)
    .filter((i) => titles[navigation[i]].toLowerCase().includes(term.toLowerCase()))
  function open() {
    setTerm('')
    setCursor(0)
    setFind(true)
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.code === 'KeyK') {
        e.preventDefault()
        if (!document.querySelector('dialog[open]')) open()
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  const links = (
    <>
      <nav>
        {navigation.map((k, i) => {
          const Icon = icons[navigation[i]]
          return (
            <div key={k}>
              {groups[k] && <h3>{groups[k]}</h3>}
              <Link
                onClick={() => showDrawer(false)}
                href={url(i)}
                aria-current={index === i ? 'page' : undefined}
              >
                <Icon />
                {i ? titles[k] : 'Обзор'}
              </Link>
            </div>
          )
        })}
      </nav>
      <div className="profile">
        <div className="portrait">
          <ShieldCheck />
        </div>
        <div>
          Администратор<small>Владелец</small>
        </div>
        <button aria-label="Выйти" title="Выйти" className="icon ghost" onClick={() => void logout()}>
          <LogOut />
        </button>
      </div>
    </>
  )
  return (
    <>
      <aside>
        <Link href="/" aria-label="На главную">
          <Brand />
        </Link>
        {links}
      </aside>
      {drawer && (
        <Modal title="Chank 4" close={() => showDrawer(false)}>
          <div className="mobile-links">{links}</div>
        </Modal>
      )}
      <header>
        <button className="icon ghost menu-toggle" aria-label="Меню" onClick={() => showDrawer(true)}>
          <Menu />
        </button>
        <h1>{titles[navigation[index]]}</h1>
        <div className="row">
          <button
            className="quiet address"
            aria-label="Скопировать адрес игры"
            onClick={async () => notify((await copy(address)) ? 'Адрес сервера скопирован' : address)}
            title={address}
          >
            <Radio />
            <span>{address}</span>
            <Copy />
          </button>
          <AppearanceButton />
          <button onClick={open} className="quick" aria-label="Поиск по разделам">
            <Search />
            <span>Поиск</span> <kbd>Ctrl K</kbd>
          </button>
        </div>
      </header>
      {find && (
        <Modal title="Перейти к разделу" close={() => setFind(false)}>
          <input
            autoFocus
            aria-label="Название раздела"
            placeholder="Например, консоль"
            value={term}
            onChange={(e) => {
              setTerm(e.target.value)
              setCursor(0)
            }}
            onKeyDown={(e) => {
              if (!matches.length) return
              if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
                e.preventDefault()
                setCursor((cursor + (e.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length)
                requestAnimationFrame(() =>
                  document.querySelector('.results .chosen')?.scrollIntoView({ block: 'nearest' }),
                )
              }
              if (e.key === 'Enter') {
                e.preventDefault()
                document.querySelector<HTMLAnchorElement>('.results .chosen')?.click()
              }
            }}
          />
          <div className="results">
            {matches.map((i, n) => {
              const Icon = icons[navigation[i]]
              return (
                <Link
                  key={i}
                  href={url(i)}
                  onClick={() => setFind(false)}
                  className={n === cursor ? 'chosen' : ''}
                >
                  <Icon />
                  {titles[navigation[i]]}
                  <ChevronRight />
                </Link>
              )
            })}
            {!matches.length && <p>Раздел не найден</p>}
          </div>
        </Modal>
      )}
    </>
  )
}

function Session({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [confirm, ask] = useState<Confirm | null>(null)
  const [toast, setToast] = useState('')
  const [commandHistory, setHistory] = useState<string[]>([])
  function rememberCommand(text: string) {
    setHistory((lines) => [text, ...lines.filter((line) => line !== text)].slice(0, 40))
  }
  const timeout = useRef<ReturnType<typeof setTimeout> | null>(null)
  function notify(msg: string) {
    if (timeout.current) clearTimeout(timeout.current)
    setToast(msg)
    timeout.current = setTimeout(() => setToast(''), 3200)
  }
  const state = useQuery({
    queryKey: ['server'],
    queryFn: async ({ signal }) => {
      return api<Server | null>('session', undefined, signal)
    },
    refetchInterval: (q) => (q.state.data === null ? false : 2400),
    retry: false,
  })
  // The session can also end on the server when another browser signs in.
  useEffect(() => {
    if (state.data === null) {
      setHistory([])
      qc.removeQueries({ queryKey: ['completions'] })
      qc.removeQueries({ queryKey: ['discs'] })
      qc.removeQueries({ queryKey: ['paintings'] })
      qc.removeQueries({ queryKey: ['caimack'] })
    }
  }, [state.data === null, qc])
  async function expire() {
    await qc.cancelQueries()
    qc.removeQueries({ queryKey: ['rules'] })
    qc.removeQueries({ queryKey: ['map'] })
    qc.removeQueries({ queryKey: ['profiles'] })
    qc.setQueryData(['server'], null)
    ask(null)
    setToast('')
  }
  async function logout() {
    try {
      await api('logout', {})
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) {
        notify(message(e))
        return
      }
    }
    await expire()
  }
  const action = useMutation({
    mutationFn: (payload: Action) => api<{ code?: string; text?: string }>('action', payload),
    onError: async (e) => {
      if (e instanceof ApiError && e.status === 401) await expire()
    },
    onSuccess: async (_, input) => {
      if (input.op === 'password') await expire()
      else if (input.op !== 'read') {
        await qc.invalidateQueries({ queryKey: ['server'] })
        if (input.op === 'removePainting') await qc.invalidateQueries({ queryKey: ['paintings'] })
        if (input.op === 'removeDisc') await qc.invalidateQueries({ queryKey: ['discs'] })
        if (['invite', 'color', 'remove', 'settings', 'restore'].includes(input.op))
          await qc.invalidateQueries({ queryKey: ['profiles'] })
      }
    },
    gcTime: 0,
  })
  async function run(payload: Action, note?: string) {
    try {
      const data = await action.mutateAsync(payload)
      if (note) notify(note)
      return data
    } finally {
      action.reset()
    }
  }
  if (state.data === null) return <Login reload={() => state.refetch({ throwOnError: true })} />
  if (!state.data)
    return (
      <div className="loader">
        <Brand />
        {state.isError ? (
          <>
            <p>Нет связи с сервером</p>
            <button onClick={() => state.refetch()}>
              <RefreshCw />
              Повторить
            </button>
          </>
        ) : (
          <LoaderCircle className="spin" />
        )}
      </div>
    )
  const s = state.data
  return (
    <Context.Provider
      value={{
        s,
        run,
        commandHistory,
        rememberCommand,
        confirm: ask,
        pending: action.isPending,
        notify,
        logout,
      }}
    >
      <div className="app">
        <Navigation logout={logout} notify={notify} />
        <main className="workspace">
          {state.isError && (
            <div className="warning">
              <WifiOff />
              Нет связи. Показаны последние полученные данные.
            </div>
          )}
          <Operations />
          {s.fault && <div className="warning">{s.fault}</div>}
          {children}
        </main>
      </div>
      {confirm && <ActionDialog confirm={confirm} close={() => ask(null)} />}
      {toast && (
        <div role="status" className="toast">
          <Check />
          {toast}
        </div>
      )}
    </Context.Provider>
  )
}
export function Shell({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient())
  return (
    <QueryClientProvider client={client}>
      <AppearancePicker />
      <Session>{children}</Session>
    </QueryClientProvider>
  )
}
