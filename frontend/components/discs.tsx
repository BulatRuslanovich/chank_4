'use client'

import { useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Disc3, Gift, Pause, Play, Trash2, Upload } from 'lucide-react'
import { api, ApiError, duration, message, number } from '@/lib/api'
import { Card, Form, Modal, More, usePanel } from './ui'

type Track = { id: string; title: string; artist: string; seconds: number; size: number }
const megabyte = 1024 * 1024

function UploadDisc({ close }: { close: () => void }) {
  const { notify } = usePanel()
  const qc = useQueryClient()
  const [title, setTitle] = useState('')
  const [artist, setArtist] = useState('')
  const [busy, setBusy] = useState(false)
  function select(file?: File) {
    if (!file) return
    const name = file.name.replace(/\.mp3$/i, '')
    const parts = name.split(/ [–—-] /)
    setArtist(parts.length > 1 ? parts.shift()!.trim() : '')
    setTitle(parts.join(' — ').trim())
  }
  async function submit(data: FormData) {
    const file = data.get('file')
    if (!(file instanceof File) || !file.size || file.size > 50 * megabyte || !/\.mp3$/i.test(file.name))
      throw Error('Выбери MP3 до 50 МБ')
    setBusy(true)
    try {
      const result = await fetch('/api/discs', {
        method: 'POST',
        headers: {
          'Content-Type': 'audio/mpeg',
          'X-Title': encodeURIComponent(title.trim()),
          'X-Artist': encodeURIComponent(artist.trim()),
        },
        body: file,
      })
      if (result.status === 413) throw new ApiError('Сервер отклонил размер файла', 413)
      const track = await result.json()
      if (!result.ok) throw new ApiError(track.error || 'Не удалось добавить пластинку', result.status)
      await qc.invalidateQueries({ queryKey: ['discs'] })
      notify('Добавлена пластинка «' + track.title + '»')
      close()
    } catch (e) {
      throw Error(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="Новая пластинка" close={() => !busy && close()}>
      <Form label={busy ? 'Загрузка…' : 'Добавить'} submit={submit} close={close}>
        <label>
          Файл MP3 до 50 МБ
          <input
            type="file"
            name="file"
            accept=".mp3,audio/mpeg"
            required
            disabled={busy}
            onChange={(e) => select(e.target.files?.[0])}
          />
        </label>
        <label>
          Название
          <input
            value={title}
            required
            maxLength={64}
            disabled={busy}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label>
          Исполнитель
          <input
            value={artist}
            required
            maxLength={64}
            disabled={busy}
            onChange={(e) => setArtist(e.target.value)}
          />
        </label>
        <p>Подпись в игре</p>
        <strong className="disc-caption">
          {artist.trim() || 'Исполнитель'} — {title.trim() || 'Название'}
        </strong>
      </Form>
    </Modal>
  )
}

export function Discs() {
  const { s, notify, confirm } = usePanel()
  const [adding, setAdding] = useState(false)
  const [gift, setGift] = useState<Track>()
  const [sending, setSending] = useState(false)
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState('')
  const [playing, setPlaying] = useState(false)
  const audio = useRef<HTMLAudioElement>(null)
  const library = useQuery({
    queryKey: ['discs'],
    queryFn: ({ signal }) => api<Track[]>('discs', undefined, signal),
    retry: false,
  })
  const tracks = library.data || []
  const current = tracks.find((t) => t.id === selected) || tracks[0]
  const results = tracks.filter((t) =>
    (t.artist + ' ' + t.title).toLowerCase().includes(search.trim().toLowerCase()),
  )
  const players =
    s.players?.filter((p) => s.members.some((m) => m.name === p.name && !m.banned && !m.pending)) || []
  const active =
    s.status === 'online'
      ? s.enabledPlugins?.CustomDiscs && s.enabledPlugins.packetevents && s.enabledPlugins.voicechat
      : s.addons.CustomDiscs.enabled
  const reason = !active
    ? 'Проверь плагины и перезапусти мир для выдачи пластинок.'
    : s.status !== 'online'
      ? 'Выдача станет доступна после запуска мира.'
      : !players.length
        ? 'Для выдачи нужен игрок в сети.'
        : ''

  function play(track: Track) {
    const player = audio.current
    if (!player) return
    if (current.id === track.id && !player.paused) {
      player.pause()
      return
    }
    // Commit the new source before play() while the click still grants playback.
    flushSync(() => setSelected(track.id))
    player.play().catch((e) => {
      if (e.name !== 'AbortError') notify('Не удалось воспроизвести MP3')
    })
  }
  return (
    <>
      <div className="row wrap">
        <div className="grow addon-intro">
          <h2>Музыка в мире</h2>
          <p>Вставь пластинку в проигрыватель. Музыку услышат игроки рядом с модом Simple Voice Chat.</p>
        </div>
        <button className="primary" onClick={() => setAdding(true)}>
          <Upload />
          Загрузить MP3
        </button>
      </div>
      {library.isError && (
        <div className="warning">
          {message(library.error)}
          <button onClick={() => library.refetch()}>Повторить</button>
        </div>
      )}
      {library.isPending && <p>Загружаем коллекцию…</p>}
      {library.data && (
        <section className="card disc-deck">
          <div className="vinyl" aria-hidden="true" />
          <div className="grow">
            {current ? (
              <>
                <h2>{current.title}</h2>
                <p>{current.artist}</p>
                <audio
                  ref={audio}
                  controls
                  preload="metadata"
                  src={'/api/discs/' + current.id}
                  aria-label={'Прослушать ' + current.title}
                  onPlay={() => setPlaying(true)}
                  onPause={() => setPlaying(false)}
                  onEmptied={() => setPlaying(false)}
                />
              </>
            ) : (
              <>
                <h2>Добавь первую пластинку</h2>
                <p>
                  Загрузи MP3 и укажи исполнителя и название. В панели можно слушать музыку, даже когда мир спит.
                </p>
              </>
            )}
          </div>
        </section>
      )}
      {reason && (
        <div className="row wrap">
          <p>{reason}</p>
          {!active && <More href="/plugins/">Плагины</More>}
        </div>
      )}
      {!!tracks.length && (
        <Card
          title={'Коллекция · ' + tracks.length}
          icon={Disc3}
          tools={
            <input
              className="search"
              aria-label="Поиск пластинки"
              placeholder="Название или исполнитель"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          }
        >
          {!results.length && <p>Ничего не найдено</p>}
          {results.map((track) => {
            const live = playing && track.id === current.id
            return (
              <div className="disc-row" key={track.id}>
                <button
                  className={'icon ' + (live ? 'primary' : '')}
                  onClick={() => play(track)}
                  aria-label={(live ? 'Пауза ' : 'Слушать ') + track.title}
                >
                  {live ? <Pause /> : <Play />}
                </button>
                <div className="grow">
                  <strong>{track.title}</strong>
                  <p>{track.artist}</p>
                </div>
                <small>{number(track.size / megabyte)} МБ</small>
                <time>{duration(track.seconds).replace(/^00:/, '')}</time>
                <button disabled={!!reason} title={reason || 'Выдать игроку'} onClick={() => setGift(track)}>
                  <Gift />
                  Выдать
                </button>
                <button
                  className="icon ghost"
                  aria-label={'Удалить ' + track.title}
                  onClick={() =>
                    confirm({
                      title: 'Удалить пластинку?',
                      detail:
                        '«' +
                        track.artist +
                        ' — ' +
                        track.title +
                        '» исчезнет из коллекции. Уже выданные пластинки с этим треком перестанут звучать.',
                      action: { op: 'removeDisc', id: track.id },
                      label: 'Удалить',
                      danger: true,
                    })
                  }
                >
                  <Trash2 />
                </button>
              </div>
            )
          })}
        </Card>
      )}
      {adding && (
        <UploadDisc
          close={() => {
            setAdding(false)
            setSearch('')
          }}
        />
      )}
      {gift && (
        <Modal title="Выдать пластинку" close={() => !sending && setGift(undefined)}>
          <Form
            label={sending ? 'Ждём ответ Paper…' : 'Выдать'}
            close={() => setGift(undefined)}
            submit={async (data) => {
              const name = data.get('name')
              if (reason) throw Error(reason)
              setSending(true)
              try {
                await api('discs/give', { name, id: gift.id })
                notify('Пластинка выдана игроку ' + name)
                setGift(undefined)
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
            <strong className="disc-caption">
              {gift.artist} — {gift.title}
            </strong>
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
      )}
    </>
  )
}
