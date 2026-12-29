'use client'
import { useState } from 'react'
import {
  Archive,
  ArchiveRestore,
  Clock3,
  HardDrive,
  History,
  LoaderCircle,
  ShieldCheck,
  ShieldAlert,
  Plus,
} from 'lucide-react'
import { api, clock, message, number, plural } from '@/lib/api'
import { usePanel, Card, Empty } from './ui'
import { Controls } from './terminal'

type Report = { files: number; size: number; atlas: boolean }
type Result = Report | { error: string }
const bytes = (n: number) => (n >= 2 ** 30 ? number(n / 2 ** 30) + ' ГиБ' : number(n / 2 ** 20) + ' МиБ')

export function Backups() {
  const { s, confirm } = usePanel()
  const [checking, check] = useState('')
  const [results, set] = useState<Record<string, Result>>({})
  const idle = ['off', 'sleep', 'error'].includes(s.status)
  const total = s.backups.reduce((sum, [, size]) => sum + size, 0)
  async function inspect(name: string) {
    check(name)
    try {
      const data = await api<Report>('verify', { name })
      set((previous) => ({ ...previous, [name]: data }))
    } catch (error) {
      set((previous) => ({ ...previous, [name]: { error: message(error) } }))
    } finally {
      check('')
    }
  }
  return (
    <>
      <section className="card storage">
        <div>
          <HardDrive />
          <p>Свободно на диске</p>
          <strong>{bytes(s.disk.free)}</strong>
          <small>из {bytes(s.disk.total)}</small>
        </div>
        <div>
          <Archive />
          <p>Архивы мира</p>
          <strong>{bytes(total)}</strong>
          <small>
            {s.backups.length} из {s.keep}
          </small>
        </div>
        <div>
          <Clock3 />
          <p>Последняя копия</p>
          <strong>{s.backups.length ? clock(s.backups[0][2]) : '—'}</strong>
          <small>МСК</small>
        </div>
      </section>
      <Card
        icon={Archive}
        title="Копии мира"
        className="backups"
        tools={
          <button
            className="primary"
            disabled={!idle && s.status !== 'online'}
            onClick={() =>
              confirm({
                title: 'Создать резервную копию?',
                detail: idle
                  ? 'Будут сохранены три измерения, карта и данные персонажей.'
                  : 'Игроки отключатся. После сохранения и проверки мира сервер запустится снова.',
                action: { op: 'backup' },
                label: 'Создать копию',
              })
            }
          >
            <Plus />
            Создать копию
          </button>
        }
      >
        <p>Проверка читает все файлы архива и сверяет контрольные суммы. Играть в это время можно.</p>
        {s.backups.length ? (
          s.backups.map(([name, size, at]) => {
            const result = results[name]
            const invalid = result && 'error' in result
            const busy = checking === name
            return (
              <div key={name} className="line">
                <div className="archive-icon">
                  {invalid ? (
                    <ShieldAlert className="red-text" />
                  ) : result ? (
                    <ShieldCheck className="green-text" />
                  ) : (
                    <ArchiveRestore />
                  )}
                </div>
                <div className="grow">
                  <strong>
                    {clock(at)} · {bytes(size)}
                  </strong>
                  <p className="mono">{name}</p>
                  {result &&
                    !busy &&
                    (invalid ? (
                      <p role="alert" className="error">
                        {result.error}
                      </p>
                    ) : (
                      <p className="green-text" role="status">
                        Проверено · {number(result.files)} {plural(result.files, 'файл', 'файла', 'файлов')} ·{' '}
                        {bytes(result.size)} после распаковки{result.atlas ? ' · с картой' : ''}
                      </p>
                    ))}
                </div>
                <button disabled={!!checking || s.status === 'backup'} onClick={() => inspect(name)}>
                  {busy ? <LoaderCircle className="spin" /> : <ShieldCheck />}
                  {busy ? 'Проверка…' : 'Проверить'}
                </button>
                <button
                  disabled={!idle || busy || invalid}
                  title={idle ? 'Восстановить мир' : 'Сначала останови сервер'}
                  onClick={() =>
                    confirm({
                      action: { op: 'restore', name },
                      title: 'Заменить текущий мир?',
                      detail:
                        'После проверки архива сервер сохранит текущий мир и восстановит копию ' +
                        name +
                        '. Карта и метки тоже вернутся к состоянию на момент копирования. В старых копиях их может не быть.',
                      label: 'Восстановить',
                      danger: true,
                    })
                  }
                >
                  <History />
                  Восстановить
                </button>
              </div>
            )
          })
        ) : (
          <Empty icon={Archive} title="Копий пока нет">
            <p>Здесь появятся архивы мира и персонажей.</p>
          </Empty>
        )}
      </Card>
      <Card icon={History} title="Автоматическое сохранение" tools={<Controls />}>
        <p>
          При выключении или переходе в сон копия создаётся, если с последней прошло больше суток. В 23:40 МСК
          создаётся дополнительная копия, если мир запущен и пуст. Старые копии удаляются только после
          проверки новой.
        </p>
      </Card>
    </>
  )
}
