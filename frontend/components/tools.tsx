'use client'
import { useState } from 'react'
import { useUnsaved } from './use-unsaved'
import { KeyRound, FileCode2, Folder, Settings2, Save } from 'lucide-react'
import { message, settings } from '@/lib/api'
import { usePanel, Card, Form, Empty } from './ui'
import { Controls } from './terminal'

export function Files() {
  const { s, run, notify, pending } = usePanel()
  const [selected, select] = useState(''),
    [original, setOriginal] = useState(''),
    [text, setText] = useState(''),
    [loading, setLoading] = useState(false)
  const dirty = text !== original,
    editable = ['sleep', 'off', 'error'].includes(s.status)
  useUnsaved(dirty, 'Выйти без сохранения изменений?')
  async function open(name: string) {
    if (dirty && !window.confirm('Закрыть файл без сохранения изменений?')) return
    setLoading(true)
    try {
      const data = await run({ op: 'read', name })
      select(name)
      setOriginal(data.text || '')
      setText(data.text || '')
    } catch (e) {
      notify(message(e))
    } finally {
      setLoading(false)
    }
  }
  async function save() {
    try {
      await run({ op: 'write', name: selected, text }, 'Файл сохранён')
      setOriginal(text)
    } catch (e) {
      notify(message(e))
    }
  }
  return (
    <Card title="Конфигурация" icon={Folder} tools={<Controls />}>
      <div className="files">
        <div className="file-list">
          {s.files.map((name) => (
            <button
              key={name}
              disabled={loading || pending}
              aria-pressed={name === selected}
              onClick={() => open(name)}
            >
              <FileCode2 />
              {name}
            </button>
          ))}
          {!s.files.length && <p>Запусти мир для создания файлов</p>}
        </div>
        <div className="stack">
          {selected ? (
            <>
              <div className="row">
                <strong className="grow mono">
                  {selected}
                  {dirty ? ' *' : ''}
                </strong>
                <button className="primary" disabled={!editable || !dirty || pending} onClick={save}>
                  <Save />
                  Сохранить
                </button>
              </div>
              <textarea
                aria-label="Содержимое файла"
                spellCheck={false}
                readOnly={!editable || loading}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
              <p>
                {editable
                  ? 'При сохранении предыдущая версия останется рядом с файлом.'
                  : 'Для редактирования останови сервер или переведи его в сон.'}
              </p>
            </>
          ) : (
            <Empty icon={FileCode2} title="Выбери файл слева" />
          )}
        </div>
      </div>
    </Card>
  )
}

export function SettingsForm() {
  const { s, run } = usePanel()
  const inputs = [
    ['view', 'Дальность прорисовки, чанки', 4, 16],
    ['simulation', 'Дальность симуляции, чанки', 4, 12],
    ['sleep', 'Сон через, мин (0 отключает)', 0, 120],
    ['keep', 'Копии без закрепления', 2, 14],
  ] as const
  return (
    <div className="grid top">
      <Card title="Параметры сервера" icon={Settings2}>
        <Form
          label="Сохранить"
          submit={async (d) => {
            const data = settings(s)
            for (const [key] of inputs) data[key] = Number(d.get(key))
            data.difficulty = String(d.get('difficulty'))
            await run({ op: 'settings', ...data }, 'Настройки сохранены')
          }}
        >
          {inputs.map(([key, title, min, max]) => (
            <label key={key}>
              {title}
              <input type="number" required name={key} min={min} max={max} defaultValue={s[key]} />
            </label>
          ))}
          <label>
            Сложность
            <select name="difficulty" defaultValue={s.difficulty}>
              {['peaceful', 'easy', 'normal', 'hard'].map((v, i) => (
                <option key={v} value={v}>
                  {['Мирная', 'Лёгкая', 'Нормальная', 'Сложная'][i]}
                </option>
              ))}
            </select>
          </label>
          <p>Дальность и сложность применятся при следующем запуске мира.</p>
        </Form>
      </Card>
      <Card title="Доступ к панели" icon={KeyRound}>
        <Form
          label="Сменить пароль"
          submit={async (d) => {
            if (d.get('password') !== d.get('repeat')) throw Error('Пароли не совпадают')
            await run({ op: 'password', password: String(d.get('password')) })
          }}
        >
          <label>
            Новый пароль
            <input
              type="password"
              autoComplete="new-password"
              name="password"
              minLength={8}
              required
              placeholder="Не менее 8 символов"
            />
          </label>
          <label>
            Повтори пароль
            <input type="password" autoComplete="new-password" name="repeat" minLength={8} required />
          </label>
          <p>После смены пароля войди в панель заново.</p>
        </Form>
      </Card>
    </div>
  )
}
