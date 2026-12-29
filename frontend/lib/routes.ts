export const sections = [
  'players',
  'access',
  'moderation',
  'console',
  'world',
  'map',
  'discs',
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
  discs: 'Пластинки',
  plugins: 'Плагины',
  files: 'Файлы',
  backups: 'Резервные копии',
  settings: 'Настройки',
}
