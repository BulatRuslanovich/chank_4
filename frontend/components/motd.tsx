'use client'

import { useState } from 'react'
import {
  Bold,
  Italic,
  Underline,
  Moon,
  Radio,
  Monitor,
  RotateCcw,
  Save,
  Brush,
  ArrowLeftRight,
  Signal,
} from 'lucide-react'
import { usePanel, Card } from './ui'
import { useUnsaved } from './use-unsaved'
import { message } from '@/lib/api'
import { colors, type Line, type Motd } from '@/lib/management'

type Key = keyof Motd
const formats = {
  bold: { icon: Bold, title: 'Жирный' },
  italic: { icon: Italic, title: 'Курсив' },
  underlined: { icon: Underline, title: 'Подчёркнутый' },
}
const fields = {
  name: { title: 'Название сервера', max: 36 },
  online: { title: 'Когда мир в сети', max: 48 },
  sleep: { title: 'Когда мир спит', max: 38 },
}
const palette = ['#ffffff', '#ffce79', '#ff8a7f', '#ff98d5', '#c1acff', '#90bafa', '#80e6dc', '#82e791']

function ColorEditor({ value, onChange }: { value: string; onChange: (color: string) => void }) {
  const [hex, setHex] = useState(value)
  function apply(text: string) {
    setHex(text)
    if (/^#[a-f0-9]{6}$/i.test(text)) onChange(text.toLowerCase())
  }
  return (
    <div className="color-editor">
      <div className="row">
        <label className="grow">
          HEX
          <input
            aria-label="HEX"
            value={hex}
            maxLength={7}
            pattern="#[0-9a-fA-F]{6}"
            required
            onChange={(e) => apply(e.target.value)}
          />
        </label>
        <label className="system-color">
          Палитра
          <input type="color" value={value} onChange={(e) => apply(e.target.value)} />
        </label>
      </div>
      <div className="color-preset">
        {palette.map((color) => (
          <button
            type="button"
            className="color-dot"
            key={color}
            aria-label={color}
            style={{ backgroundColor: color }}
            onClick={() => apply(color)}
          />
        ))}
      </div>
    </div>
  )
}

function StyleLine({
  id,
  line,
  change,
  select,
}: {
  id: Key
  line: Line
  change: (patch: Partial<Line>) => void
  select: () => void
}) {
  const { title, max } = fields[id]
  const gradient = !!line.end
  const [editing, edit] = useState<'color' | 'end' | null>(null)
  function dot(key: 'color' | 'end') {
    const text = (key === 'color' ? 'Цвет · ' : 'Конец градиента · ') + title
    return (
      <button
        type="button"
        className="color-dot"
        aria-label={text}
        aria-expanded={editing === key}
        title={line[key]}
        style={{ backgroundColor: line[key] }}
        onClick={() => edit(editing === key ? null : key)}
      />
    )
  }
  return (
    <section className="style-line" onFocus={select}>
      <label>
        <span className="row">
          <span className="grow">{title}</span>
          <small>
            {line.text.length} / {max}
          </small>
        </span>
        <span className="text-line">
          {id === 'sleep' && <span>Спит •</span>}
          <input
            aria-label={title}
            value={line.text}
            required
            maxLength={max}
            onChange={(e) => change({ text: e.target.value })}
          />
        </span>
      </label>
      <div role="group" aria-label={'Оформление · ' + title} className="format-tools">
        {dot('color')}
        {gradient && (
          <>
            <button
              type="button"
              className="icon ghost"
              aria-label={'Поменять цвета · ' + title}
              onClick={() => {
                edit(null)
                change({ end: line.color, color: line.end })
              }}
            >
              <ArrowLeftRight />
            </button>
            {dot('end')}
          </>
        )}
        <button
          type="button"
          aria-pressed={gradient}
          onClick={() => {
            edit(null)
            change({ end: gradient ? '' : '#8de1dd' })
          }}
        >
          Градиент
        </button>
        <div className="row">
          {(Object.keys(formats) as (keyof typeof formats)[]).map((k) => {
            const Icon = formats[k].icon
            return (
              <button
                key={k}
                type="button"
                className="icon"
                title={formats[k].title}
                aria-label={formats[k].title + ' · ' + title}
                aria-pressed={line[k]}
                onClick={() => change({ [k]: !line[k] })}
              >
                <Icon />
              </button>
            )
          })}
        </div>
      </div>
      {editing && line[editing] && (
        <ColorEditor key={editing} value={line[editing]} onChange={(color) => change({ [editing]: color })} />
      )}
      <div className="mobile-motd">
        <PreviewLine line={id === 'sleep' ? { ...line, text: 'Спит • ' + line.text } : line} />
      </div>
    </section>
  )
}

function PreviewLine({ line }: { line: Line }) {
  const palette = colors(line)
  return (
    <div
      className="mc-line"
      style={{
        fontWeight: line.bold ? 800 : 400,
        fontStyle: line.italic ? 'italic' : 'normal',
        textDecoration: line.underlined ? 'underline' : 'none',
      }}
    >
      {line.text.split('').map((ch, i) => (
        <span key={i} style={{ color: palette[i] }}>
          {ch}
        </span>
      ))}
    </div>
  )
}

export function MotdEditor() {
  const { s, run, pending } = usePanel()
  const [draft, setDraft] = useState<{ base: Motd; config: Motd } | null>(null)
  const [sleep, setSleep] = useState(s.status === 'sleep')
  const [error, setError] = useState('')
  const [reset, clearEditors] = useState(0)
  const config = draft?.config ?? s.motd
  const dirty = JSON.stringify(config) !== JSON.stringify(s.motd)
  const conflict = !!draft && dirty && JSON.stringify(draft.base) !== JSON.stringify(s.motd)
  const blocked = ['switching', 'starting', 'stopping', 'backup', 'stale'].includes(s.status)
  useUnsaved(dirty, 'Уйти без сохранения описания сервера?')
  const first = { ...config.name, text: config.name.text.trim() }
  const second = sleep
    ? { ...config.sleep, text: 'Спит • ' + config.sleep.text.trim() }
    : { ...config.online, text: config.online.text.trim() }
  return (
    <>
      <div className="section-lead">
        <div>
          <h2>MiniMOTD</h2>
          <p>
            Задай две строки под именем сервера в списке Minecraft. Вторая строка меняется, когда мир
            засыпает.
          </p>
        </div>
      </div>
      <div className="manage-grid motd-grid">
        <Card title="Текст и цвет" icon={Brush}>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault()
              if (pending || !dirty || blocked || conflict) return
              setError('')
              try {
                await run(
                  { op: 'motd', config, previous: draft?.base ?? s.motd },
                  'Описание сервера сохранено',
                )
                setDraft(null)
                clearEditors((i) => i + 1)
              } catch (err) {
                setError(message(err))
              }
            }}
          >
            {(Object.keys(fields) as Key[]).map((id) => (
              <StyleLine
                key={id + reset}
                id={id}
                line={config[id]}
                select={() => {
                  if (id !== 'name') setSleep(id === 'sleep')
                }}
                change={(patch) => {
                  const next = { ...config, [id]: { ...config[id], ...patch } }
                  setDraft(
                    JSON.stringify(next) === JSON.stringify(s.motd)
                      ? null
                      : { base: draft?.base ?? s.motd, config: next },
                  )
                  setError('')
                }}
              />
            ))}
            {(error || conflict) && (
              <p className="error" role="alert">
                {error || 'Описание изменено в другой вкладке. Скопируй правки и сбрось черновик.'}
              </p>
            )}
            {blocked && <p>Для сохранения дождись окончания операции на сервере.</p>}
            <div className="actions wrap">
              <button
                type="button"
                disabled={!dirty || pending}
                onClick={() => {
                  setDraft(null)
                  clearEditors((i) => i + 1)
                  setError('')
                }}
              >
                <RotateCcw />
                Сбросить
              </button>
              <button className="primary" disabled={!dirty || pending || blocked || conflict}>
                <Save />
                Сохранить
              </button>
            </div>
          </form>
        </Card>
        <div className="stack motd-side">
          <Card title="Список серверов" icon={Monitor}>
            <div className="switch-row" role="group" aria-label="Режим предпросмотра">
              <button aria-pressed={!sleep} onClick={() => setSleep(false)}>
                <Radio />В сети
              </button>
              <button aria-pressed={sleep} onClick={() => setSleep(true)}>
                <Moon />
                Спит
              </button>
            </div>
            <div className="mc-preview" role="img" aria-label={first.text + '. ' + second.text}>
              <img src="/server-icon.png" width={64} height={64} alt="" />
              <div className="grow">
                <div className="mc-title">
                  <strong>Minecraft Server</strong>
                  <span>{sleep ? 0 : s.players?.length || 0}/10</span>
                  <Signal />
                </div>
                <PreviewLine line={first} />
                <PreviewLine line={second} />
              </div>
            </div>
            <p>
              Верхнее имя задаёт игрок при добавлении сервера. На ширину строк влияют масштаб и шрифт его
              клиента.
            </p>
          </Card>
          <div className="explainer">
            <h3>Как это видят игроки</h3>
            <p>
              После сохранения обнови список серверов в игре. Прокси показывает тот же текст, даже когда Paper
              выключен. Проверка статуса не будит мир.
            </p>
            <p>При запуске, выключении и обслуживании вторая строка показывает состояние сервера.</p>
          </div>
        </div>
      </div>
    </>
  )
}
