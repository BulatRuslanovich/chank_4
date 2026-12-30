export const sections = [
  'console',
  'players',
  'access',
  'moderation',
  'map',
  'world',
  'generation',
  'discs',
  'paintings',
  'motd',
  'plugins',
  'versions',
  'backups',
  'files',
  'settings',
] as const
export type Section = (typeof sections)[number]
export type Route = Section | 'home'
export const titles: Record<Route, string> = {
  home: 'Обзор сервера',
  players: 'Игроки',
  access: 'Белый список',
  moderation: 'Модерация',
  console: 'Консоль',
  world: 'Правила мира',
  map: 'Карта мира',
  generation: 'Генерация мира',
  discs: 'Пластинки',
  paintings: 'Картины',
  motd: 'Описание сервера',
  plugins: 'Плагины',
  versions: 'Версии сервера',
  files: 'Файлы',
  backups: 'Резервные копии',
  settings: 'Настройки',
}
const keywords: Partial<Record<Route, string>> = {
  home: 'сон запуск остановка tps',
  generation: 'chunky чанки прегенерация',
  motd: 'minimotd motd приветствие градиент название',
  versions: 'paper minecraft сборки обновление java',
  plugins: 'voicechat gsit customdiscs скины',
  discs: 'caimack музыка mp3',
  world: 'gamerule время погода',
  access: 'приглашение код whitelist',
  moderation: 'журнал бан мут',
  backups: 'архивы восстановление backup',
  settings: 'пароль сложность сон',
}
export function matchesRoute(key: Route, query: string) {
  return [titles[key], key, keywords[key] || ''].join(' ').toLowerCase().includes(query.trim().toLowerCase())
}
