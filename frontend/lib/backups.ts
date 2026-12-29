import type { Server } from './api'

const timestamp = new Intl.DateTimeFormat('ru-RU', {
  dateStyle: 'short',
  timeStyle: 'medium',
  timeZone: 'Europe/Moscow',
})

export const archiveTime = (at: number) => timestamp.format(new Date(at * 1000))

// The server lists the newest archives first. Reserve one slot for the next ZIP.
export function archiveList(
  { backups, savedBackups = {}, keep }: Pick<Server, 'backups' | 'savedBackups' | 'keep'>,
  term: string,
  onlySaved: boolean,
) {
  const needle = term.trim().toLowerCase()
  const rows = backups.filter(([name, , at]) => {
    const title = savedBackups[name] ?? ''
    return (
      (!onlySaved || !!title) &&
      (!needle || [archiveTime(at), name, title].some((v) => v.toLowerCase().includes(needle)))
    )
  })
  const regular = backups.filter(([name]) => !savedBackups[name])
  return {
    rows,
    saved: backups.length - regular.length,
    expiring: new Set(regular.slice(keep - 1).map(([name]) => name)),
    total: backups.reduce((sum, [, size]) => sum + size, 0),
  }
}
