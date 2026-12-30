'use client'
import { useState } from 'react'
import {
  Archive,
  Clock3,
  HardDrive,
  History,
  LoaderCircle,
  ShieldCheck,
  ShieldAlert,
  Plus,
  Bookmark,
  BookmarkCheck,
  Download,
  Search,
  Database,
  ChevronRight,
} from 'lucide-react'
import { api, clock, message, number, plural, type Server } from '@/lib/api'
import { usePanel, Card, Empty, Form, Modal, More } from './ui'
import { inProgress } from '@/lib/management'
import { Controls } from './terminal'
import { archiveTime, archiveList } from '@/lib/backups'

type Report = {
  files: number
  size: number
  atlas: boolean
  minecraft?: string
  build?: number
  blocked?: string
}
type Result = Report | { error: string }
type Copy = Server['backups'][number]
const bytes = (n: number) => (n >= 2 ** 30 ? number(n / 2 ** 30) + ' ГиБ' : number(n / 2 ** 20) + ' МиБ')

function Storage({ saved, total }: { saved: number; total: number }) {
  const { s } = usePanel()
  return (
    <section className="card storage">
      <div>
        <HardDrive />
        <p>Свободно на диске</p>
        <strong>{bytes(s.disk.free)}</strong>
        <small>из {bytes(s.disk.total)}</small>
        <meter aria-label="Занято на диске" value={s.disk.total - s.disk.free} max={s.disk.total} />
      </div>
      <div>
        <Archive />
        <p>Архивы мира</p>
        <strong>{bytes(total)}</strong>
        <small>
          {s.backups.length - saved} из {s.keep} · закреплено {saved}
        </small>
      </div>
      <div>
        <Clock3 />
        <p>Последняя копия</p>
        <strong>{s.backups.length ? clock(s.backups[0][2]) : '—'}</strong>
        <small>МСК</small>
      </div>
    </section>
  )
}

function BookmarkDialog({ archive, close }: { archive: Copy; close: () => void }) {
  const { s, run } = usePanel()
  const [name, , at] = archive
  const title = s.savedBackups?.[name] ?? ''
  const [remove, setRemove] = useState(false)
  return (
    <Modal title={remove ? 'Открепить копию?' : title ? 'Название копии' : 'Закрепить копию'} close={close}>
      <Form
        close={close}
        danger={remove}
        label={remove ? 'Открепить' : title ? 'Сохранить' : 'Закрепить'}
        submit={async (data) => {
          const text = remove ? '' : String(data.get('title')).trim()
          if (!remove && !text) throw Error('Введи название')
          await run(
            { op: 'bookmark', name, title: text },
            remove ? 'Копия откреплена' : title ? 'Название сохранено' : 'Копия закреплена',
          )
          close()
        }}
      >
        {remove ? (
          <p>
            «{title}» вернётся в общий список. При следующем сохранении сервер может удалить эту копию, если
            она окажется за пределами лимита.
          </p>
        ) : (
          <>
            <label>
              Название · {archiveTime(at)}
              <input
                required
                data-initial-focus
                name="title"
                defaultValue={title}
                maxLength={60}
                placeholder="Перед походом в Энд"
              />
            </label>
            <p>Закреплённые копии хранятся сверх лимита. Сервер пропускает их при автоматической очистке.</p>
            {title && (
              <button className="quiet red-text" type="button" onClick={() => setRemove(true)}>
                Открепить копию
              </button>
            )}
          </>
        )}
      </Form>
    </Modal>
  )
}

function CheckResult({ result }: { result: Result }) {
  if ('error' in result)
    return (
      <p role="alert" className="error">
        {result.error}
      </p>
    )
  return (
    <>
      <p className="green-text" role="status">
        Проверено · {result.minecraft && 'Paper ' + result.minecraft + ' №' + result.build + ' · '}
        {number(result.files)} {plural(result.files, 'файл', 'файла', 'файлов')} · {bytes(result.size)} после
        распаковки · {result.atlas ? 'с картой' : 'без карты'}
      </p>
      {result.blocked && (
        <div role="alert">
          <p className="error">{result.blocked}</p>
          {result.minecraft && <More href="/versions/">Выбрать версию сервера</More>}
        </div>
      )}
    </>
  )
}

function actionTitle(title: string, at: number) {
  return title + ' · ' + archiveTime(at)
}

export function Backups() {
  const { s, confirm, pending } = usePanel()
  const [checking, check] = useState('')
  const [results, set] = useState<Record<string, Result>>({})
  const [editing, edit] = useState<Copy | null>(null)
  const [query, search] = useState('')
  const [pinnedOnly, filter] = useState(false)
  const idle = ['off', 'sleep', 'error'].includes(s.status)
  const generating = inProgress(s.generation)
  const task = generating || s.generation.state === 'paused'
  const { rows, saved, total, expiring } = archiveList(s, query, pinnedOnly)
  async function inspect([name, , at]: Copy, restore = false) {
    check(name)
    try {
      const data = await api<Report>('verify', { name })
      set((previous) => ({ ...previous, [name]: data }))
      if (restore && !data.blocked && s.disk.free >= data.size * 2) {
        const label = s.savedBackups?.[name] ? s.savedBackups[name] + ' · ' + archiveTime(at) : name
        confirm({
          action: { op: 'restore', name },
          title: 'Заменить текущий мир?',
          detail:
            'Архив «' +
            label +
            '» проверен. После распаковки он займёт ' +
            bytes(data.size) +
            '. Сначала сервер сохранит текущий мир. ' +
            (data.atlas
              ? 'Карта и метки вернутся к состоянию на момент копирования.'
              : 'В архиве нет карты. Метки исчезнут, рельеф придётся открыть заново.'),
          label: 'Восстановить',
          danger: true,
        })
      }
    } catch (error) {
      set((previous) => ({ ...previous, [name]: { error: message(error) } }))
    } finally {
      check('')
    }
  }
  return (
    <>
      <Storage saved={saved} total={total} />
      <Card
        icon={Archive}
        title="Копии мира"
        className="backups"
        tools={
          <button
            className="primary"
            disabled={pending || !!s.plan || generating || (!idle && s.status !== 'online')}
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
        {!!s.backups.length && (
          <div className="bar wrap backup-filter">
            <div className="segment">
              <button aria-pressed={!pinnedOnly} onClick={() => filter(false)}>
                Все · {s.backups.length}
              </button>
              <button aria-pressed={pinnedOnly} onClick={() => filter(true)}>
                <Bookmark /> Закреплённые · {saved}
              </button>
            </div>
            <label className="find">
              <Search />
              <input
                aria-label="Поиск копий"
                type="search"
                value={query}
                onChange={(e) => search(e.target.value)}
                placeholder="Название, дата или файл"
              />
            </label>
          </div>
        )}
        {task && (
          <p className="rotation-hint">
            {generating ? 'Для создания копии поставь генерацию на паузу. ' : ''}
            Для восстановления заверши или отмени задачу Chunky.
            <More href="/generation/">Управлять генерацией</More>
          </p>
        )}
        {!!expiring.size && !pinnedOnly && !query && (
          <p className="rotation-hint">
            После проверки следующей копии сервер удалит {expiring.size}{' '}
            {plural(expiring.size, 'старый архив', 'старых архива', 'старых архивов')}. Закрепи нужные записи.
          </p>
        )}
        {rows.map((archive) => {
          const [name, size, at] = archive
          const title = s.savedBackups?.[name]
          const result = results[name]
          const invalid = result && 'error' in result
          const short = result && !invalid && result.size * 2 > s.disk.free
          const busy = checking === name
          const label = title ? 'Изменить закреплённую копию' : 'Закрепить копию'
          return (
            <div key={name} className="backup-row">
              <button
                className={'archive-icon icon ' + (title ? 'saved' : '')}
                disabled={pending || !!s.phase}
                title={label}
                aria-label={actionTitle(label, at)}
                onClick={() => edit(archive)}
              >
                {title ? <BookmarkCheck /> : <Bookmark />}
              </button>
              <div className="grow">
                <strong>{title || archiveTime(at)}</strong>
                {expiring.has(name) && <span className="rotation-note">До следующей копии</span>}
                <p>
                  {title && archiveTime(at) + ' · '}
                  {bytes(size)}{' '}
                  <span className="mono" title={name}>
                    {name}
                  </span>
                </p>
                {result && !busy && <CheckResult result={result} />}
                {short && (
                  <p className="error">Для восстановления нужно {bytes(result.size * 2)} свободного места.</p>
                )}
              </div>
              <div className="backup-tools">
                <button disabled={!!checking || !!s.phase} onClick={() => inspect(archive)}>
                  {busy ? (
                    <LoaderCircle className="spin" />
                  ) : invalid ? (
                    <ShieldAlert className="red-text" />
                  ) : (
                    <ShieldCheck className={result ? 'green-text' : ''} />
                  )}
                  {busy ? 'Проверка…' : 'Проверить'}
                </button>
                <button
                  disabled={
                    !idle ||
                    task ||
                    !!checking ||
                    !!short ||
                    !!invalid ||
                    !!(result && 'blocked' in result && result.blocked) ||
                    pending
                  }
                  title={idle ? 'Проверить архив перед восстановлением' : 'Сначала останови сервер'}
                  onClick={() => inspect(archive, true)}
                >
                  <History /> Восстановить
                </button>
                <a
                  className="icon"
                  title="Скачать ZIP"
                  aria-label={actionTitle('Скачать ZIP', at)}
                  download={name}
                  href={'/api/backups/' + encodeURIComponent(name)}
                >
                  <Download />
                </a>
              </div>
            </div>
          )
        })}
        {!rows.length && (
          <Empty
            icon={pinnedOnly ? Bookmark : Database}
            title={
              !s.backups.length ? 'Копий пока нет' : query ? 'Копии не найдены' : 'Нет закреплённых копий'
            }
          >
            <p>
              {!s.backups.length
                ? 'Здесь появятся архивы мира и персонажей.'
                : query
                  ? 'Попробуй другую дату или название.'
                  : 'Нажми на закладку слева от даты, чтобы сохранить копию сверх лимита.'}
            </p>
            {!!s.backups.length && (
              <button
                onClick={() => {
                  search('')
                  filter(false)
                }}
              >
                Все копии <ChevronRight />
              </button>
            )}
          </Empty>
        )}
      </Card>
      <Card icon={History} title="Автоматическое сохранение" tools={<Controls />}>
        <p>
          При выключении или переходе в сон копия создаётся, если с последней прошло больше суток. В 23:40 МСК
          сервер сохраняет запущенный мир, если в нём никого нет.
        </p>
        <p>
          Закладка защищает копию от очистки. Проверка ZIP доступна во время игры. Скачивай мир только на
          доверенные устройства.
        </p>
      </Card>
      {editing && <BookmarkDialog archive={editing} close={() => edit(null)} />}
    </>
  )
}
