type Node = {
  name: string
  argument?: string
  next?: number[]
  redirect?: number
}

export type Catalog = {
  nodes?: Node[]
  rules?: Record<string, [string, boolean | number]>
  items?: string[]
  blocks?: string[]
  entities?: string[]
  effects?: string[]
  enchantments?: string[]
  biomes?: string[]
  sounds?: string[]
  particles?: string[]
  structures?: string[]
  attributes?: string[]
}
export type Context = {
  catalog: Catalog
  online: string[]
  members: string[]
  history: string[]
}
export type Suggestion = {
  label: string
  detail: string
  kind: 'command' | 'argument' | 'player' | 'history'
  text: string
  caret: number
}

const descriptions: Record<string, string> = {
  list: 'Игроки в сети',
  time: 'Время мира',
  weather: 'Погода',
  gamemode: 'Режим игрока',
  gamerule: 'Правила мира',
  defaultgamemode: 'Режим по умолчанию',
  give: 'Выдать предмет',
  tp: 'Телепортация',
  teleport: 'Телепортация',
  say: 'Сообщение всем',
  tell: 'Личное сообщение',
  msg: 'Личное сообщение',
  tps: 'Производительность',
  mspt: 'Время тика',
  difficulty: 'Сложность',
  effect: 'Эффекты',
  execute: 'Выполнить в контексте',
  summon: 'Призвать сущность',
  enchant: 'Зачарование',
  locate: 'Поиск в мире',
  setblock: 'Поставить блок',
  fill: 'Заполнить область',
  spawnpoint: 'Точка возрождения',
  help: 'Справка',
  kick: 'Отключить игрока',
  ban: 'Заблокировать игрока',
  clear: 'Очистить инвентарь',
  experience: 'Опыт',
  xp: 'Опыт',
  plugins: 'Установленные плагины',
  voicechat: 'Голосовой чат',
  skin: 'Скины',
  whitelist: 'Белый список Paper',
  version: 'Версия сервера',
  'save-all': 'Сохранить мир',
  seed: 'Сид мира',
  worldborder: 'Граница мира',
  title: 'Текст на экране',
  tick: 'Скорость игры',
  playsound: 'Воспроизвести звук',
  particle: 'Частицы',
  kill: 'Убрать сущность',
  pardon: 'Снять блокировку',
  op: 'Выдать права оператора',
  deop: 'Снять права оператора',
  scoreboard: 'Таблица счёта',
  chank: 'Меню сервера',
  atlas: 'Метки на карте',
}
const priority = new Map(Object.keys(descriptions).map((name, i) => [name, i]))
const subcommands: Record<string, string> = {
  'weather clear': 'Ясно',
  'weather rain': 'Дождь',
  'weather thunder': 'Гроза',
  'difficulty peaceful': 'Мирная',
  'difficulty easy': 'Лёгкая',
  'difficulty normal': 'Нормальная',
  'difficulty hard': 'Сложная',
  'time set': 'Задать время',
  'time add': 'Перемотать вперёд',
  'time query': 'Узнать время',
  'effect give': 'Добавить эффект',
  'effect clear': 'Снять эффект',
  'execute run': 'Выполнить команду',
  'execute as': 'От имени сущности',
  'execute at': 'В позиции сущности',
  'execute in': 'В измерении',
  'execute if': 'Если условие выполнено',
  'execute unless': 'Если условие не выполнено',
}
const blocked = new Set(['stop', 'restart', 'reload'])
const selectors = {
  '@a': 'Все игроки',
  '@p': 'Ближайший игрок',
  '@r': 'Случайный игрок',
  '@s': 'Исполнитель',
  '@e': 'Все сущности',
}
const modes = {
  survival: 'Выживание',
  creative: 'Творческий',
  adventure: 'Приключение',
  spectator: 'Наблюдатель',
}
const markers = { day: 'День', noon: 'Полдень', night: 'Ночь', midnight: 'Полночь' }
const playerTargets = new Set(['give', 'clear', 'kick', 'msg', 'tell', 'w', ...Object.keys(modes)])
const simple = (value: string) => value.replace(/^minecraft:/i, '')
const normalize = (value: string) => value.toLowerCase().replaceAll('ё', 'е')
const coordinate = /^(?:[~^](-?\d+(?:\.\d+)?)?|-?\d+(?:\.\d+)?)$/

// Ignore spaces inside quoted messages, item components and entity selectors.
function tokens(text: string) {
  const words: string[] = []
  let start = 0,
    depth = 0,
    quote = ''
  for (let i = 0; i < text.length; i++) {
    const c = text[i]
    if (quote) {
      if (c === '\\') i++
      else if (c === quote) quote = ''
    } else if (c === '"' || c === "'") quote = c
    else if (c === '[' || c === '{') depth++
    else if (c === ']' || c === '}') depth = Math.max(0, depth - 1)
    else if (c === ' ' && !depth) {
      if (i > start) words.push(text.slice(start, i))
      start = i + 1
    }
  }
  return { words, fragment: text.slice(start) }
}

function width(argument?: string) {
  switch (argument) {
    case 'BlockPosArgument':
    case 'Vec3Argument':
      return 3
    case 'Vec2Argument':
    case 'ColumnPosArgument':
    case 'RotationArgument':
      return 2
    default:
      return 1
  }
}

// Follow Brigadier literals and redirects. A coordinate consumes two or three words.
function options(nodes: Node[], words: string[]): { root: boolean; choices: Node[] } {
  let index = 0
  for (let i = 0; i < words.length;) {
    const choices = nodes[index]?.next ?? []
    const word = simple(words[i].toLowerCase())
    const literal = choices.find((id) => !nodes[id].argument && nodes[id].name === word)
    const position = coordinate.test(word) ? choices.find((id) => width(nodes[id].argument) > 1) : undefined
    // "tp Steve" is both executable and the start of "tp Steve Alex".
    const args = choices.filter((id) => nodes[id].argument && width(nodes[id].argument) === 1)
    const match = literal ?? position ?? args.find((id) => nodes[id].next?.length) ?? args[0]
    if (match == null) return { root: false, choices: [] }
    const size = width(nodes[match].argument)
    if (i + size > words.length)
      return {
        root: false,
        choices: [{ ...nodes[match], argument: 'Coordinate', name: String(i + size - words.length) }],
      }
    i += size
    index = nodes[match].redirect ?? match
  }
  const choices = nodes[index]?.next?.map((n) => nodes[n]) ?? []
  if (index === 0) {
    choices.sort(
      (a, b) =>
        (priority.get(a.name) ?? priority.size) - (priority.get(b.name) ?? priority.size) ||
        a.name.localeCompare(b.name),
    )
  } else if (nodes[index]?.name === 'gamerule') {
    choices.sort((a, b) => a.name.localeCompare(b.name))
  } else if (nodes[index]?.name === 'teleport') {
    // Prefer "tp <targets> " over the shorter form with a single destination.
    choices.sort((a, b) => Number(b.name === 'targets') - Number(a.name === 'targets'))
  }
  return { root: index === 0, choices }
}

type Offer = (name: string, detail: string, kind?: Suggestion['kind'], more?: boolean) => void

function argumentsFor(node: Node, ctx: Context, words: string[], offer: Offer) {
  const { catalog: c, online, members } = ctx
  const last = simple(words.at(-1) ?? '')
  const more = !!node.next?.length || node.redirect != null
  function list(values: string[] | undefined, detail: string) {
    for (const value of values ?? []) offer(value, detail, 'argument', more)
  }
  function pairs(names: Record<string, string>) {
    for (const [name, detail] of Object.entries(names)) offer(name, detail, 'argument', more)
  }
  switch (node.argument) {
    case 'EntityArgument':
    case 'GameProfileArgument':
    case 'ScoreHolderArgument':
      for (const player of online) offer(player, 'В игре', 'player', more)
      if (node.argument === 'GameProfileArgument' || !online.length)
        for (const name of members) offer(name, 'Белый список', 'player', more)
      for (const [selector, detail] of Object.entries(selectors)) {
        if (selector === '@e' && (node.argument === 'GameProfileArgument' || playerTargets.has(last)))
          continue
        if (node.name === 'destination' && (selector === '@e' || selector === '@a')) continue
        offer(selector, detail, 'argument', more)
      }
      return
    case 'GameModeArgument':
      return pairs(modes)
    case 'BoolArgumentType':
      return pairs({ true: 'Включить', false: 'Выключить' })
    case 'DimensionArgument':
      return pairs({ overworld: 'Верхний мир', the_nether: 'Незер', the_end: 'Энд' })
    case 'ItemArgument':
    case 'ItemPredicateArgument':
      return list(c.items, 'Предмет')
    case 'BlockStateArgument':
    case 'BlockPredicateArgument':
      return list(c.blocks, 'Блок')
    case 'ParticleArgument':
      return list(c.particles, 'Частица')
    case 'EntityAnchorArgument':
      return pairs({ feet: 'Ступни', eyes: 'Глаза' })
    case 'Coordinate':
      return offer(Array(Number(node.name)).fill('~').join(' '), 'Оставшиеся координаты', 'argument', more)
    case 'IntegerArgumentType': {
      const rule = c.rules?.[last]
      if (rule && typeof rule[1] === 'number') return offer(String(rule[1]), 'По умолчанию')
      if (node.name === 'count') return list(['1', '16', '32', '64'], 'Количество')
      if (node.name === 'seconds') return list(['30', '60', '300'], 'Секунды')
      return
    }
    case 'StringArgumentType':
      if (last === 'help')
        for (const n of options(c.nodes ?? [], []).choices)
          if (!blocked.has(n.name)) offer(n.name, descriptions[n.name] || 'Справка')
      return
  }
  if (width(node.argument) > 1)
    return offer(
      Array(width(node.argument)).fill('~').join(' '),
      'Относительные координаты',
      'argument',
      more,
    )
  switch (node.name) {
    case 'timemarker':
      return pairs(markers)
    case 'entity':
      return list(c.entities, 'Сущность')
    case 'effect':
      return list(c.effects, 'Эффект')
    case 'enchantment':
      return list(c.enchantments, 'Зачарование')
    case 'sound':
      return list(c.sounds, 'Звук')
    case 'structure':
      return list(c.structures, 'Структура')
    case 'attribute':
      return list(c.attributes, 'Атрибут')
    case 'biome':
      return list(c.biomes, 'Биом')
  }
}

export function complete(text: string, caret: number, ctx: Context, historyOnly = false): Suggestion[] {
  const prefix = text.slice(0, caret)
  const leading = prefix.match(/^ *\/?/)![0]
  const command = prefix.slice(leading.length)
  const { words, fragment } = tokens(command)
  const head = prefix.slice(0, caret - fragment.length)
  // Preserve any selector filters, item components and subsequent arguments.
  const tail = text.slice(caret).replace(/^[^ [{]*/, '')
  const matches: Suggestion[] = []
  const seen = new Set<string>()
  const needle = command.toLowerCase()
  function add(item: Suggestion) {
    const key = item.text.trimEnd()
    if (item.text.length > 512 || seen.has(key) || (item.text === text && !historyOnly)) return
    seen.add(key)
    matches.push(item)
  }
  if (caret === text.length || historyOnly) {
    for (const line of ctx.history) {
      const label = line.replace(/^\//, '')
      const normalized = label.toLowerCase()
      if (historyOnly ? normalized.includes(needle) : needle && normalized.startsWith(needle))
        add({
          kind: 'history',
          label,
          detail: 'История',
          text: leading + label,
          caret: leading.length + label.length,
        })
    }
  }
  if (historyOnly) return matches
  const nodes = ctx.catalog.nodes ?? []
  const { root, choices } = options(nodes, words)
  const typed = normalize(fragment)
  const namespaced = typed.startsWith('minecraft:')
  const partial = simple(typed)
  const parent = simple(words.at(-1) ?? '')
  const maxResults = root ? Infinity : 64
  const localized = /[а-я]/.test(partial)
  const lower: Suggestion[] = []
  const offer: Offer = (value, detail, kind = 'argument', more = false) => {
    if (matches.length >= maxResults) return
    if (!value || (kind === 'command' && blocked.has(value))) return
    const label = (namespaced && !value.includes(':') ? 'minecraft:' : '') + value
    const name = label.toLowerCase()
    const exactPrefix = name.startsWith(typed)
    if (!exactPrefix) {
      if (partial.length < 2 || lower.length >= maxResults) return
      if (!name.includes(partial) && !(localized && normalize(detail).includes(partial))) return
    }
    const before = head + label
    const space = more && !tail ? ' ' : ''
    const result = before + space + tail
    const item = {
      kind,
      detail,
      label,
      text: result,
      caret: before.length + (space || tail.startsWith(' ') ? 1 : 0),
    }
    if (exactPrefix) add(item)
    else lower.push(item)
  }
  for (const node of choices) {
    if (node.argument) argumentsFor(node, ctx, words, offer)
    else if (!node.name.startsWith('minecraft:')) {
      const detail = root
        ? descriptions[node.name] || 'Команда'
        : ctx.catalog.rules?.[node.name]?.[0] || subcommands[parent + ' ' + node.name] || 'Подкоманда'
      offer(node.name, detail, root ? 'command' : 'argument', !!node.next?.length || node.redirect != null)
    }
  }
  if (!nodes.length) {
    if (!words.length)
      for (const [name, detail] of Object.entries(descriptions)) offer(name, detail, 'command', true)
    else if (words[0] === 'gamerule' && words.length === 1)
      for (const [name, [hint]] of Object.entries(ctx.catalog.rules ?? {}))
        offer(name, hint, 'argument', true)
  }
  for (const item of lower) {
    if (matches.length >= maxResults) break
    add(item)
  }
  return matches
}

export function ghostText(text: string, caret: number, item?: Suggestion) {
  if (!item || caret !== text.length || !item.text.toLowerCase().startsWith(text.toLowerCase())) return ''
  return item.text.slice(caret)
}

export function nextWord(text: string, item: Suggestion) {
  const part = item.text.slice(text.length).match(/^ *[^ ]+ */)?.[0]
  return part ? text + part : item.text
}
