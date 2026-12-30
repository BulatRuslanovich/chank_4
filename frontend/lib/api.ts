import type { Changes, Dimension } from './rules'
import type { Area, Generation, Motd, PaperStatus, Release } from './management'
export type Member = {
  name: string
  banned: boolean
  muted: boolean
  pending: boolean
  expires: number
  last?: number
}
export type Player = {
  name: string
  world: string
  x: number
  y: number
  z: number
  health: number
  hunger: number
  level: number
  ping: number
  kills: number
  deaths: number
  minutes: number
  inventory: string[]
  ender: string[]
}
export type Settings = {
  view: number
  simulation: number
  keep: number
  sleep: number
  difficulty: string
  skins: boolean
}
export const statuses = {
  online: 'В сети',
  sleep: 'Спит',
  off: 'Выключен',
  starting: 'Запускается',
  stopping: 'Останавливается',
  backup: 'Работа с копией',
  error: 'Ошибка запуска',
  stale: 'Нет ответа',
  switching: 'Смена версии',
}
export type Point = { x: number; z: number }
export type Pin = Point & {
  id: string
  name: string
  kind: 'home' | 'mine' | 'portal' | 'farm' | 'village' | 'flag'
  shared: boolean
}
export type Atlas = {
  revision: string
  updated: number
  count: number
  spawn: Point | null
  pins: Pin[]
  error: string
}
export type Addon = 'voicechat' | 'GSit' | 'CustomDiscs' | 'packetevents' | 'Chunky' | 'MiniMOTD'
export type Operation = 'restart' | 'backup' | 'off'
export type Plan = { id: string; action: Operation; delay: number; remaining: number | null }
export type Server = Settings & {
  gameAddress?: string
  gamePort?: number
  addons: Record<Addon, { version: string; enabled: boolean; launched: boolean | null }>
  enabledPlugins?: Record<string, string>
  rulesRevision: string
  commandRevision: string
  atlas: Atlas
  disk: { free: number; total: number }
  status: keyof typeof statuses
  members: Member[]
  players?: Player[]
  uptime: number
  idle: number
  versions: { Paper: string; Minecraft: string; SkinsRestorer: string; Chank: string }
  generation: Generation
  paper: PaperStatus
  runtime?: { minecraft: string; build: number; java: number }
  motd: Motd
  tps?: number
  mspt?: number
  time?: number
  weather?: string
  spawnX?: number
  spawnZ?: number
  log: string[]
  fault: string
  history: [number, number, number, number][]
  audit: [number, string][]
  files: string[]
  backups: [string, number, number][]
  savedBackups?: Record<string, string>
  plan: Plan | null
  phase: string
  connecting: number
}
export type Action =
  | { op: 'motd'; config: Motd; previous: Motd }
  | ({ op: 'generation'; command: 'start' } & Area)
  | { op: 'generation'; command: 'pause' | 'resume' | 'cancel'; task: string }
  | { op: 'paper'; command: 'refresh' }
  | ({ op: 'paper'; command: 'download' } & Release)
  | ({ op: 'paper'; command: 'switch'; source: 'current' | 'fresh' | 'archive'; archive?: string } & Release)
  | { op: 'rules'; world: Dimension; changes: Changes }
  | { op: 'addon'; name: Exclude<Addon, 'packetevents'>; enabled: boolean }
  | { op: 'removeDisc' | 'removePainting'; id: string }
  | ({ op: 'pin'; id?: string } & Omit<Pin, 'id'>)
  | { op: 'unpin'; id: string }
  | { op: 'start' | 'off' | 'sleep' | 'restart' | 'backup' }
  | { op: 'schedule'; action: Operation; delay: number }
  | { op: 'cancel'; id: string }
  | { op: 'bookmark'; name: string; title: string }
  | {
      op: 'restore' | 'invite' | 'remove' | 'reset' | 'mute' | 'unmute' | 'ban' | 'unban' | 'read'
      name: string
      reason?: string
    }
  | { op: 'write'; name: string; text: string; revision: string }
  | { op: 'color'; name: string; color: string }
  | { op: 'password'; password: string }
  | { op: 'command'; text: string }
  | ({ op: 'settings' } & Settings)

export function settings(s: Server): Settings {
  const { view, simulation, keep, sleep, difficulty, skins } = s
  return { view, simulation, keep, sleep, difficulty, skins }
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message)
  }
}

export async function api<T>(url: string, body?: object, signal?: AbortSignal): Promise<T> {
  const res = await fetch('/api/' + url, {
    signal,
    cache: 'no-store',
    ...(body
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      : {}),
  })
  const data = await res.json().catch(() => {
    throw new ApiError('Сервер не вернул данные панели. Проверь подключение.', res.status)
  })
  if (!res.ok) throw new ApiError(data.error || 'Запрос отклонён', res.status)
  return data
}

export const pad = (n: number) => String(n).padStart(2, '0')
export const duration = (seconds: number) =>
  [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map(pad).join(':')
export const gameClock = (t?: number) => {
  if (t == null) return '—'
  const m = Math.floor((((t + 6000) % 24000) * 60) / 1000)
  return pad(Math.floor(m / 60)) + ':' + pad(m % 60)
}
const format = new Intl.DateTimeFormat('ru-RU', {
  day: '2-digit',
  month: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'Europe/Moscow',
})
export const clock = (unix: number) => format.format(new Date(unix * 1000))
export const message = (e: unknown) =>
  e instanceof ApiError ? e.message : 'Связь с панелью потеряна. Повтори попытку.'

export async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const el = document.createElement('textarea')
    el.value = text
    el.style.cssText = 'position:fixed;left:-2000px;top:0'
    ;(document.querySelector('dialog[open]') || document.body).append(el)
    try {
      el.select()
      return document.execCommand('copy')
    } catch {
      return false
    } finally {
      el.remove()
    }
  }
}

const plurals = new Intl.PluralRules('ru-RU')
export function plural(n: number, one: string, few: string, many: string) {
  const form = plurals.select(n)
  return form === 'one' ? one : form === 'few' ? few : many
}
export const chunkUnit = (n: number) => plural(n, 'чанк', 'чанка', 'чанков')
export const number = (n: number, decimals = 1) =>
  n.toLocaleString('ru-RU', { maximumFractionDigits: decimals })
