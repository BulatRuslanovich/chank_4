export const sections = [
  'players',
  'access',
  'moderation',
  'console',
  'world',
  'map',
  'plugins',
  'files',
  'backups',
  'settings',
] as const
export type Section = (typeof sections)[number]
export const titles: Record<Section | 'home', string> = {
  home: 'Обзор сервера',
  players: 'Игроки',
  access: 'Белый список',
  moderation: 'Модерация',
  console: 'Консоль',
  world: 'Мир',
  map: 'Карта мира',
  plugins: 'Плагины',
  files: 'Файлы',
  backups: 'Резервные копии',
  settings: 'Настройки',
}
