'use client'
import { useState, type CSSProperties } from 'react'
import { House, Pickaxe, Orbit, Wheat, Castle, Flag } from 'lucide-react'
import type { Pin, Point } from '@/lib/api'
import { Form, Modal, usePanel } from './ui'

export const kinds = {
  home: [House, 'Дом', '#99efb1'],
  mine: [Pickaxe, 'Шахта', '#8acaff'],
  portal: [Orbit, 'Портал', '#c5a5ff'],
  farm: [Wheat, 'Ферма', '#f7d27b'],
  village: [Castle, 'Деревня', '#ffa686'],
  flag: [Flag, 'Другое', '#ff9bc5'],
} as const
export const tint = (color: string) => ({ '--tint': color }) as CSSProperties
const range = { type: 'number', min: -29999984, max: 29999984, step: 1, required: true } as const

export function EditPin({ p, edit, close }: { p: Point; edit?: Pin; close: () => void }) {
  const { run } = usePanel()
  const [kind, choose] = useState<Pin['kind']>(edit?.kind || 'home')
  return (
    <Modal title={edit ? 'Изменить метку' : 'Новая метка'} close={close}>
      <Form
        label={edit ? 'Сохранить' : 'Добавить на карту'}
        close={close}
        submit={async (d) => {
          const name = String(d.get('name')).trim()
          await run(
            {
              op: 'pin',
              id: edit?.id,
              name,
              kind,
              shared: d.has('shared'),
              x: Number(d.get('x')),
              z: Number(d.get('z')),
            },
            'Метка сохранена',
          )
          close()
        }}
      >
        <label>
          Название
          <input
            name="name"
            autoComplete="off"
            placeholder="Например, дом у озера"
            required
            maxLength={32}
            defaultValue={edit?.name}
            data-initial-focus
          />
        </label>
        <div className="pin-kinds">
          {Object.entries(kinds).map(([id, [Icon, label, color]]) => (
            <button
              type="button"
              key={id}
              style={tint(color)}
              aria-pressed={kind === id}
              onClick={() => choose(id as Pin['kind'])}
            >
              <Icon />
              {label}
            </button>
          ))}
        </div>
        <div className="row">
          <label>
            X<input name="x" {...range} defaultValue={p.x} />
          </label>
          <label>
            Z<input name="z" {...range} defaultValue={p.z} />
          </label>
        </div>
        <label className="pin-share">
          <input type="checkbox" name="shared" defaultChecked={edit?.shared} />
          <span>
            Показывать игрокам в /atlas<small>Игроки смогут включить указатель и увидеть координаты.</small>
          </span>
        </label>
      </Form>
    </Modal>
  )
}

export function GoTo({ go, close }: { go: (p: Point) => void; close: () => void }) {
  return (
    <Modal title="Перейти к координатам" close={close}>
      <Form
        label="Показать"
        close={close}
        submit={async (d) => {
          go({ x: Number(d.get('x')), z: Number(d.get('z')) })
          close()
        }}
      >
        <div className="row">
          <label>
            X<input data-initial-focus name="x" {...range} />
          </label>
          <label>
            Z<input name="z" {...range} />
          </label>
        </div>
      </Form>
    </Modal>
  )
}
