'use client'

import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Disc3, RefreshCw } from 'lucide-react'
import { api, duration, message } from '@/lib/api'
import { ArtEditor, uploadPainting } from './art-editor'
import { Form, Modal, usePanel } from './ui'

type Song = {
  id: string
  title: string
  artist: string
  album: string
  seconds: number
  cover: boolean
  format: string
}
type Catalog = { connected: boolean; tracks: Song[] }
const coverUrl = (song: Song) => '/api/caimack/cover/' + song.id
const pageSize = 12

function Cover({ song }: { song: Song }) {
  return song.cover ? <img src={coverUrl(song)} alt="" loading="lazy" /> : <Disc3 />
}

export function Caimack({ close, imported }: { close: () => void; imported: (id: string) => void }) {
  const { notify } = usePanel()
  const qc = useQueryClient()
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [song, choose] = useState<Song>()
  const [title, setTitle] = useState('')
  const [artist, setArtist] = useState('')
  const [art, setArt] = useState(false)
  const [data, setData] = useState<Uint8Array | null>(null)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState<{ id: string; existing?: boolean }>()
  const [refreshing, setRefreshing] = useState(false)
  const catalog = useQuery({
    queryKey: ['caimack'],
    queryFn: ({ signal }) => api<Catalog>('caimack', undefined, signal),
    staleTime: 60000,
    retry: false,
  })
  const words = query.toLowerCase().trim().split(/\s+/)
  const results = (catalog.data?.tracks || []).filter((t) => {
    const text = [t.artist, t.title, t.album, t.format].join(' ').toLowerCase()
    return words.every((w) => text.includes(w))
  })
  async function refresh() {
    setRefreshing(true)
    try {
      const next = await api<Catalog>('caimack?refresh=1')
      qc.setQueryData(['caimack'], next)
      setPage(0)
    } catch (e) {
      notify(message(e), 'error')
    } finally {
      setRefreshing(false)
    }
  }
  async function submit() {
    if (!song) return
    if (art && !data) throw Error('Дождись предпросмотра обложки')
    setBusy(true)
    try {
      let disc = saved
      if (!disc) {
        try {
          disc = await api<{ id: string; existing?: boolean }>('caimack/import', {
            id: song.id,
            title: title.trim(),
            artist: artist.trim(),
          })
          setSaved(disc)
          imported(disc.id)
          await qc.invalidateQueries({ queryKey: ['discs'] })
        } catch (e) {
          throw Error(message(e))
        }
      }
      if (art && data) {
        try {
          await uploadPainting((artist.trim() + ' — ' + title.trim()).slice(0, 100), data)
          await qc.invalidateQueries({ queryKey: ['paintings'] })
        } catch (e) {
          throw Error(
            'Пластинка сохранена. Повтори загрузку картины. ' + (e instanceof Error ? e.message : ''),
          )
        }
      }
      notify(
        (disc.existing ? 'Пластинка уже в коллекции' : 'Пластинка добавлена') +
          (art ? ' · Картина сохранена' : ''),
      )
      close()
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="Выбрать из Caimack" wide close={() => !busy && close()}>
      {song ? (
        <Form
          label={busy ? 'Сохраняем…' : saved ? 'Сохранить картину' : 'Создать пластинку'}
          submit={submit}
          close={close}
        >
          <div className="row">
            <button
              type="button"
              className="quiet"
              disabled={busy || !!saved}
              onClick={() => {
                choose(undefined)
                setArt(false)
                setData(null)
              }}
            >
              <ChevronLeft />К поиску
            </button>
            <small>{song.format === 'FLAC' ? 'FLAC → MP3 · 192 кбит/с' : song.format}</small>
          </div>
          <div className="song-preview">
            <Cover song={song} />
            <div className="grow">
              <strong>{song.title}</strong>
              <p>
                {song.artist} {song.album && '· ' + song.album}
              </p>
              <audio
                controls
                preload="metadata"
                src={'/api/caimack/audio/' + song.id}
                aria-label="Предпрослушивание"
              />
            </div>
          </div>
          <div className="row wrap art-fields">
            <label>
              Название
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={busy || !!saved}
                maxLength={64}
                required
              />
            </label>
            <label>
              Исполнитель
              <input
                value={artist}
                onChange={(e) => setArtist(e.target.value)}
                disabled={busy || !!saved}
                maxLength={64}
                required
              />
            </label>
          </div>
          {song.cover ? (
            <label className="row art-check">
              <input
                type="checkbox"
                checked={art}
                disabled={busy || !!saved}
                onChange={(e) => {
                  setData(null)
                  setArt(e.target.checked)
                }}
              />
              Создать картину из обложки альбома
            </label>
          ) : (
            <p>В этом файле нет встроенной обложки.</p>
          )}
          {art && <ArtEditor source={coverUrl(song)} change={setData} />}
        </Form>
      ) : (
        <div className="stack">
          <div className="row">
            <input
              data-initial-focus
              type="search"
              aria-label="Поиск в Caimack"
              placeholder="Трек, исполнитель или альбом"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value)
                setPage(0)
              }}
            />
            <button
              className="icon"
              title="Обновить каталог"
              aria-label="Обновить каталог"
              disabled={refreshing || catalog.isFetching}
              onClick={refresh}
            >
              <RefreshCw className={refreshing ? 'spin' : ''} />
            </button>
          </div>
          {catalog.isPending ? (
            <p>Читаем теги музыкальных файлов…</p>
          ) : catalog.error ? (
            <p className="error">{message(catalog.error)}</p>
          ) : !catalog.data?.connected ? (
            <p>Библиотека не подключена. Добавь compose.caimack.yaml в конфигурацию сервера Chank 4.</p>
          ) : !results.length ? (
            <p>{query ? 'Ничего не найдено' : 'Нет треков MP3 или FLAC'}</p>
          ) : (
            <>
              <div className="song-list" key={page + ':' + query}>
                {results.slice(page * pageSize, (page + 1) * pageSize).map((t) => (
                  <button
                    key={t.id}
                    onClick={() => {
                      choose(t)
                      setTitle(t.title.slice(0, 64))
                      setArtist(t.artist.slice(0, 64))
                    }}
                  >
                    <Cover song={t} />
                    <div className="grow">
                      <strong>{t.title}</strong>
                      <p>
                        {t.artist} {t.album && '· ' + t.album}
                      </p>
                    </div>
                    <small>{t.format}</small>
                    <time>{duration(t.seconds).replace(/^00:/, '')}</time>
                    <ChevronRight />
                  </button>
                ))}
              </div>
              <div className="row">
                <small className="grow">
                  {page * pageSize + 1}–{Math.min(results.length, (page + 1) * pageSize)} из {results.length}
                </small>
                <button disabled={page === 0} onClick={() => setPage(page - 1)} aria-label="Назад">
                  <ChevronLeft />
                </button>
                <button
                  disabled={(page + 1) * pageSize >= results.length}
                  onClick={() => setPage(page + 1)}
                  aria-label="Далее"
                >
                  <ChevronRight />
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </Modal>
  )
}
