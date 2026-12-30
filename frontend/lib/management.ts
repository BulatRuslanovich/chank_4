import type { Dimension } from './rules'

export type Line = {
  text: string
  color: string
  end: string
  bold: boolean
  italic: boolean
  underlined: boolean
}
export type Motd = Record<'name' | 'online' | 'sleep', Line>

export function colors(line: Line) {
  const size = line.text.length
  if (!line.end || size < 2) return Array<string>(size).fill(line.color)
  const rgb = (color: string) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16))
  const a = rgb(line.color),
    b = rgb(line.end)
  return Array.from(
    { length: size },
    (_, i) =>
      '#' +
      a
        .map((v, k) =>
          Math.round(v + ((b[k] - v) * i) / (size - 1))
            .toString(16)
            .padStart(2, '0'),
        )
        .join(''),
  )
}

export type Area = {
  dimension: Dimension
  shape: 'circle' | 'square' | 'rectangle'
  x: number
  z: number
  radius: number
  radiusZ: number
  limit: number
  pauseWithPlayers: boolean
}

export const generationTitles = {
  idle: 'Нет задачи',
  starting: 'Запуск',
  running: 'Генерация идёт',
  pausing: 'Сохраняем прогресс',
  paused: 'На паузе',
  resuming: 'Возобновляем',
  cancelling: 'Отменяем',
  cancelled: 'Отменена',
  completed: 'Завершена',
}
export type Generation = {
  state: keyof typeof generationTitles
  available: boolean
  external: boolean
  ownsActive: boolean
  resumeBlocked: string
  reason?: string
  area?: Area
  task?: string
  chunks?: number
  rate?: number
  percent?: number
  eta?: number
}
export function inProgress(g: Generation) {
  return g.external || !['idle', 'cancelled', 'completed', 'paused'].includes(g.state)
}

export function estimate(area: Area) {
  const z = area.shape === 'rectangle' ? area.radiusZ : area.radius
  const chunks = (2 * Math.ceil(area.radius / 16) + 1) * (2 * Math.ceil(z / 16) + 1)
  return {
    chunks,
    seconds: Math.ceil(chunks / area.limit),
    required: 2 * 1024 ** 3 + chunks * 65536,
    valid:
      [area.x, area.z, area.radius, z, area.limit].every(Number.isInteger) &&
      Math.max(Math.abs(area.x) + area.radius, Math.abs(area.z) + z) <= 29999984 &&
      Math.min(area.radius, z) >= 16 &&
      Math.max(area.radius, z) <= 10000 &&
      area.limit >= 1 &&
      area.limit <= 100,
  }
}

export type Release = { minecraft: string; build: number }
export type PaperStatus = {
  action: '' | 'refresh' | 'download' | 'switch'
  revision: number
  bytes: number
  total: number
  updated: number
  error: string
  result: string
}
export type Build = Release & {
  java: number
  protocol: number
  size: number
  sha256: string
  selected: boolean
  installed: boolean
}
export type Catalog = PaperStatus & {
  java: number | null
  current: (Release & { sha256?: string }) | null
  migration: boolean
  builds: Build[]
  plugins: Record<string, string>
  issues: Record<string, string[]>
  blocked: Record<string, string>
  archives: (Release & { name: string })[]
}
export function older(target: Release, current: Release) {
  const a = target.minecraft.split('.').map(Number),
    b = current.minecraft.split('.').map(Number)
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const diff = (a[i] ?? 0) - (b[i] ?? 0)
    if (diff) return diff < 0
  }
  return target.build < current.build
}
export function compatibleBackup(backup: Release, target: Release) {
  return target.minecraft === backup.minecraft && backup.build <= target.build
}
