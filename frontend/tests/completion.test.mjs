import test from 'node:test'
import assert from 'node:assert/strict'
import { complete, ghostText, nextWord } from '../lib/completion.ts'

// One deliberately small Brigadier tree with both alias and root redirects.
const nodes = [
  { name: '', next: [1, 5, 8, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25] },
  { name: 'give', next: [2] },
  { name: 'targets', argument: 'EntityArgument', next: [3] },
  { name: 'item', argument: 'ItemArgument', next: [4] },
  { name: 'count', argument: 'IntegerArgumentType' },
  { name: 'execute', next: [6, 7] },
  { name: 'run', redirect: 0 },
  { name: 'as', next: [14] },
  { name: 'gamerule', next: [9, 27] },
  { name: 'keep_inventory', next: [10] },
  { name: 'value', argument: 'BoolArgumentType' },
  { name: 'tick' },
  { name: 'time', next: [15] },
  { name: 'weather' },
  { name: 'targets', argument: 'EntityArgument', redirect: 5 },
  { name: 'set', next: [26] },
  { name: 'stop' },
  { name: 'restart' },
  { name: 'reload' },
  { name: 'tp', redirect: 20 },
  { name: 'teleport', next: [21, 22] },
  { name: 'destination', argument: 'EntityArgument' },
  { name: 'targets', argument: 'EntityArgument', next: [21, 29] },
  { name: 'voicechat' },
  { name: 'setblock', next: [30] },
  { name: 'gamemode', next: [32] },
  { name: 'timemarker', argument: 'IdentifierArgument' },
  { name: 'random_tick_speed', next: [28] },
  { name: 'value', argument: 'IntegerArgumentType' },
  { name: 'location', argument: 'Vec3Argument' },
  { name: 'pos', argument: 'BlockPosArgument', next: [31] },
  { name: 'block', argument: 'BlockStateArgument' },
  { name: 'gamemode', argument: 'GameModeArgument', next: [33] },
  { name: 'target', argument: 'EntityArgument' },
]
const catalog = {
  nodes,
  items: ['deepslate_diamond_ore', 'diamond', 'diamond_pickaxe', 'minecart'],
  blocks: ['oak_planks'],
  rules: { keep_inventory: ['Сохранять инвентарь', false], random_tick_speed: ['Скорость тиков', 3] },
}
const ctx = { catalog, online: ['Alex', 'Steve'], members: ['Offline', 'Alex'], history: [] }
const suggest = (line, context = ctx) => complete(line, line.length, context)
const first = (line) => suggest(line)[0]?.text

test('real command names, namespaces, substring matches, Russian descriptions and disabled actions', () => {
  assert.equal(first('/ti'), '/time ')
  assert.equal(first('пог'), 'weather')
  assert.equal(first('voice'), 'voicechat')
  assert.equal(first('gamerule инв'), 'gamerule keep_inventory ')
  assert.equal(first('/minecraft:give @a minecraft:diam'), '/minecraft:give @a minecraft:diamond ')
  assert.equal(first('give @a mine'), 'give @a minecart ')
  assert.equal(first('give @a pick'), 'give @a diamond_pickaxe ')
  assert(!suggest('').some((item) => ['stop', 'restart', 'reload'].includes(item.label)))
  assert.equal(first('execute run stop'), undefined)
  assert.equal(first('unknown anything'), undefined)
})

test('selectors, quoted spaces and redirects preserve the complete command prefix', () => {
  const head = '/execute as @a[name="A B", scores={x=1..}] run give @p '
  assert.equal(first(head + 'dia'), head + 'diamond ')
  assert.equal(first('execute run execute run ti'), 'execute run execute run time ')
  assert.equal(first('time set n'), 'time set noon')
  assert.equal(first('give   @a diamond 6'), 'give   @a diamond 64')
  assert.equal(
    first('give @a[name="A B"] diamond[custom_name="A B"] 3'),
    'give @a[name="A B"] diamond[custom_name="A B"] 32',
  )
})

test('redirected tp accepts a second player or coordinates and no duplicate names', () => {
  assert.deepEqual(
    suggest('tp St').map((s) => s.text),
    ['tp Steve '],
  )
  assert.equal(first('tp Steve Al'), 'tp Steve Alex')
  assert.equal(first('tp Steve ~ '), 'tp Steve ~ ~ ~')
  assert.equal(first('setblock 10 ~ 30 oak'), 'setblock 10 ~ 30 oak_planks')
  assert.equal(first('gamemode cre'), 'gamemode creative ')
  assert.equal(first('gamemode survival a'), 'gamemode survival Alex')
  assert.equal(first('gamemode survival Off'), undefined)
  assert.equal(suggest('give Off', { ...ctx, online: [] })[0].text, 'give Offline ')
})

test('rules use the catalog types and localized defaults even when Paper is asleep', () => {
  assert.equal(first('gamerule keep_inventory f'), 'gamerule keep_inventory false')
  assert.equal(first('gamerule minecraft:random_tick_speed '), 'gamerule minecraft:random_tick_speed 3')
  assert.equal(
    suggest('gamerule keep', { ...ctx, catalog: { rules: catalog.rules } })[0].text,
    'gamerule keep_inventory ',
  )
  assert.equal(suggest('gamem', { ...ctx, catalog: {} })[0].text, 'gamemode ')
})

test('token replacement never discards later arguments or previews a different prefix', () => {
  const line = 'give @p diaXX 16'
  const pos = line.indexOf('XX')
  const item = complete(line, pos, ctx)[0]
  assert.equal(item.text, 'give @p diamond 16')
  assert.equal(item.caret, 'give @p diamond '.length)
  const withData = 'give @a dia[custom_name="A B"] 16'
  assert.equal(
    complete(withData, withData.indexOf('['), ctx)[0].text,
    'give @a diamond[custom_name="A B"] 16',
  )
  assert.equal(ghostText(line, pos, item), '')
  assert.equal(ghostText('пог', 3, suggest('пог')[0]), '')
  assert.equal(first(' '.repeat(510) + 'ti'), undefined)
})

test('history wins by prefix, searches substrings on demand, and supports partial acceptance', () => {
  const recent = { ...ctx, history: ['/time set night', 'give Alex diamond 16', 'time set noon'] }
  const item = suggest('/ti', recent)[0]
  assert.equal(item.kind, 'history')
  assert.equal(item.text, '/time set night')
  assert.equal(ghostText('/ti', 3, item), 'me set night')
  assert.equal(nextWord('/ti', item), '/time ')
  assert.equal(nextWord('/time ', item), '/time set ')
  assert.equal(suggest('night', recent).length, 0)
  assert.equal(complete('night', 5, recent, true)[0].text, 'time set night')
  assert.equal(suggest('', recent)[0].kind, 'command')
  assert.equal(complete('', 0, recent, true).length, 3)
})
