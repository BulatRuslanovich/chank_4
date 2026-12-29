'use client'
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  X,
  LoaderCircle,
  ChevronRight,
  History,
  ShieldCheck,
  Terminal,
  UserPlus,
  Box,
  MapPin,
  Moon,
  HardDrive,
  Settings2,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import Link from 'next/link'
import { clock, message, type Server, type Action } from '@/lib/api'

export type Confirm = { title: string; detail: string; label: string; action: Action; danger?: boolean }
export type Panel = {
  s: Server
  run: (action: Action, note?: string) => Promise<{ code?: string; text?: string }>
  commandHistory: string[]
  rememberCommand: (text: string) => void
  pending: boolean
  notify: (text: string) => void
  confirm: (params: Confirm) => void
  logout: () => Promise<void>
}
export const Context = createContext<Panel | null>(null)
export function usePanel() {
  const data = useContext(Context)
  if (!data) throw Error('Missing panel context')
  return data
}
export function Card({
  icon: Icon,
  title,
  tools,
  children,
  className = '',
}: {
  icon?: LucideIcon
  title: string
  tools?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={'card ' + className}>
      <div className="card-title">
        <h2>
          {Icon && <Icon />}
          {title}
        </h2>
        {tools}
      </div>
      {children}
    </section>
  )
}
export function More({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link className="more" href={href}>
      {children}
      <ChevronRight />
    </Link>
  )
}
export function Modal({
  title,
  children,
  close,
  wide = false,
}: {
  title: string
  children: ReactNode
  close: () => void
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={wide ? 'roomy' : ''}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
    >
      <div className="modal-title">
        <h2>{title}</h2>
        <button className="icon ghost" type="button" aria-label="Закрыть" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  )
}
export function Form({
  children,
  label,
  submit,
  danger = false,
  close,
}: {
  children: ReactNode
  label: string
  submit: (data: FormData) => Promise<unknown>
  danger?: boolean
  close?: () => void
}) {
  const [error, setError] = useState(''),
    [sending, setSending] = useState(false)
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault()
        if (sending) return
        setSending(true)
        setError('')
        try {
          await submit(new FormData(e.currentTarget))
        } catch (e) {
          setError(e instanceof Error ? e.message : message(e))
        } finally {
          setSending(false)
        }
      }}
    >
      {children}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <div className="actions">
        {close && (
          <button type="button" onClick={close} disabled={sending}>
            Отмена
          </button>
        )}
        <button disabled={sending} className={danger ? 'destructive' : 'primary'}>
          {sending && <LoaderCircle className="spin" />}
          {label}
        </button>
      </div>
    </form>
  )
}
export function Empty({
  icon: Icon,
  title,
  children,
}: {
  icon: LucideIcon
  title: string
  children?: ReactNode
}) {
  return (
    <div className="empty">
      <Icon />
      <strong>{title}</strong>
      {children}
    </div>
  )
}
export function Face({ name }: { name: string }) {
  const hue = Array.from(name).reduce((a, c) => a * 17 + c.charCodeAt(0), 0) % 360
  return (
    <svg className="face" viewBox="0 0 8 8" shapeRendering="crispEdges" aria-hidden>
      <rect width="8" height="8" fill="#e7ac83" />
      <path fill={`hsl(${hue} 36% 32%)`} d="M0 0h8v3H6V2H3v1H1v1H0zM2 6h1v1h2V6h1v2H2z" />
      <path stroke="white" d="M1 4.5h2m2 0h2" />
      <path stroke="#425569" d="M2 4.5h1m2 0h1" />
    </svg>
  )
}

function eventIcon(message: string) {
  if (message.startsWith('Метка')) return MapPin
  if (message === 'Сон') return Moon
  if (message.startsWith('Консоль')) return Terminal
  if (message.includes('копия') || message.startsWith('Восстановление')) return HardDrive
  if (message.includes('Paper')) return Box
  if (message.includes('настройки')) return Settings2
  if (message.startsWith('Приглашение')) return UserPlus
  return ShieldCheck
}

export function Events({ short = false }: { short?: boolean }) {
  const { s } = usePanel(),
    [search, setSearch] = useState('')
  const rows = s.audit
    .filter(([, text]) => text.toLowerCase().includes(search.toLowerCase()))
    .slice(0, short ? 5 : 300)
  return (
    <Card
      icon={History}
      title={short ? 'Последние действия' : 'Журнал действий'}
      tools={
        short ? (
          <More href="/moderation/">Весь журнал</More>
        ) : (
          <input
            className="search"
            aria-label="Поиск по журналу"
            placeholder="Поиск по журналу"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        )
      }
    >
      {rows.map(([t, msg], i) => {
        const Icon = eventIcon(msg)
        return (
          <div className="line event" key={t + '-' + i}>
            <Icon />
            <span>{msg}</span>
            <time>{clock(t)}</time>
          </div>
        )
      })}
      {!rows.length && <p>Записей нет</p>}
    </Card>
  )
}
