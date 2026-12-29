'use client'

import { useState } from 'react'
import { api, ApiError } from '@/lib/api'
import { Form, Modal, usePanel } from './ui'

export function useRecipients(disc = false) {
  const { s } = usePanel()
  const players =
    s.players?.filter((p) => s.members.some((m) => m.name === p.name && !m.banned && !m.pending)) || []
  const active =
    s.status === 'online'
      ? s.enabledPlugins?.CustomDiscs && s.enabledPlugins.packetevents && s.enabledPlugins.voicechat
      : s.addons.CustomDiscs.enabled
  const reason =
    disc && !active
      ? 'Проверь плагины и перезапусти мир для выдачи пластинок.'
      : s.status !== 'online'
        ? 'Выдача станет доступна после запуска мира.'
        : !players.length
          ? 'Для выдачи нужен игрок в сети.'
          : ''
  return { players, reason, active }
}

export function GiveItem({
  kind,
  id,
  label,
  close,
}: {
  kind: 'discs' | 'paintings'
  id: string
  label: string
  close: () => void
}) {
  const { notify } = usePanel()
  const [sending, setSending] = useState(false)
  const { players, reason } = useRecipients(kind === 'discs')
  return (
    <Modal title={kind === 'discs' ? 'Выдать пластинку' : 'Выдать картину'} close={() => !sending && close()}>
      <Form
        label={sending ? 'Ждём ответ Paper…' : 'Выдать'}
        close={close}
        submit={async (data) => {
          if (reason) throw Error(reason)
          const name = data.get('name')
          setSending(true)
          try {
            await api(kind + '/give', { name, id })
            notify((kind === 'discs' ? 'Пластинка' : 'Картина') + ' выдана игроку ' + name)
            close()
          } catch (e) {
            throw Error(
              e instanceof ApiError
                ? e.message
                : 'Нет подтверждения. Проверь инвентарь перед повторной выдачей.',
            )
          } finally {
            setSending(false)
          }
        }}
      >
        <strong className="disc-caption">{label}</strong>
        <label>
          Игрок в сети
          <select name="name" required disabled={sending} defaultValue="">
            <option value="" disabled>
              Выбери игрока
            </option>
            {players.map((p) => (
              <option key={p.name}>{p.name}</option>
            ))}
          </select>
        </label>
        <p>{reason || 'В инвентаре игрока должен быть свободный слот.'}</p>
      </Form>
    </Modal>
  )
}
