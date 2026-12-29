'use client'

import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Gift, Images, Trash2, Upload } from 'lucide-react'
import { draw, type Painting } from '@/lib/painting'
import { message } from '@/lib/api'
import { Empty, Form, Modal, usePanel } from './ui'
import { GiveItem, useRecipients } from './give-item'
import { ArtEditor, uploadPainting, useGallery } from './art-editor'

function NewPainting({ close }: { close: () => void }) {
  const { notify } = usePanel()
  const qc = useQueryClient()
  const [file, setFile] = useState<File>()
  const [title, setTitle] = useState('')
  const [data, setData] = useState<Uint8Array | null>(null)
  const [busy, setBusy] = useState(false)
  return (
    <Modal title="Новая картина" wide close={() => !busy && close()}>
      <Form
        label="Сохранить в галерею"
        close={close}
        submit={async () => {
          if (!data) throw Error('Дождись предпросмотра изображения')
          setBusy(true)
          try {
            await uploadPainting(title, data)
            await qc.invalidateQueries({ queryKey: ['paintings'] })
            notify('Картина сохранена')
            close()
          } finally {
            setBusy(false)
          }
        }}
      >
        <div className="row wrap art-fields">
          <label>
            PNG, JPEG или WebP до 16 МБ
            <input
              type="file"
              required
              accept="image/png,image/jpeg,image/webp"
              disabled={busy}
              onChange={(e) => {
                const next = e.target.files?.[0]
                setData(null)
                setFile(next)
                setTitle(next?.name.replace(/\.[^.]+$/, '').slice(0, 100) || '')
              }}
            />
          </label>
          <label>
            Название
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              maxLength={100}
              disabled={busy}
            />
          </label>
        </div>
        {file && <ArtEditor key={file.name + file.lastModified} source={file} change={setData} />}
      </Form>
    </Modal>
  )
}

function Preview({ painting, palette }: { painting: Painting; palette: number[] }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const target = canvas.current!
    const cancel = new AbortController()
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return
      observer.disconnect()
      fetch('/api/paintings/' + painting.id, { signal: cancel.signal })
        .then(async (r) => {
          if (!r.ok) throw Error()
          draw(target, new Uint8Array(await r.arrayBuffer()), palette)
        })
        .catch(() => {
          if (!cancel.signal.aborted) setFailed(true)
        })
    })
    observer.observe(target)
    return () => {
      observer.disconnect()
      cancel.abort()
    }
  }, [painting.id, palette])
  return (
    <div className="art-stage">
      <canvas hidden={failed} ref={canvas} aria-label={painting.title} />
      {failed && <p>Нет изображения</p>}
    </div>
  )
}

export function Paintings() {
  const { confirm } = usePanel()
  const [adding, setAdding] = useState(false)
  const [gift, setGift] = useState<Painting>()
  const gallery = useGallery()
  const { reason } = useRecipients()
  return (
    <>
      <div className="row wrap">
        <div className="grow addon-intro">
          <h2>Галерея</h2>
          <p>
            Размести на стене пустые рамки и нажми картиной на верхнюю левую. Остальные заполнятся
            автоматически.
          </p>
        </div>
        <button className="primary" onClick={() => setAdding(true)}>
          <Upload />
          Загрузить картину
        </button>
      </div>
      {gallery.isPending && <p>Загружаем галерею…</p>}
      {gallery.error && (
        <div className="warning">
          {message(gallery.error)}
          <button onClick={() => gallery.refetch()}>Повторить</button>
        </div>
      )}
      {gallery.data &&
        (!gallery.data.paintings.length ? (
          <section className="card">
            <Empty icon={Images} title="Добавь первую картину">
              <p>Выбери изображение, настрой кадр и размер от 1×1 до 8×8 блоков.</p>
            </Empty>
          </section>
        ) : (
          <>
            {reason && <p>{reason}</p>}
            <div className="art-grid">
              {gallery.data.paintings.map((p) => (
                <section className="card" key={p.id}>
                  <Preview painting={p} palette={gallery.data.palette} />
                  <strong>{p.title}</strong>
                  <div className="row">
                    <small className="grow">
                      {p.width} × {p.height} · рамок {p.width * p.height}
                    </small>
                    <button disabled={!!reason} title={reason} onClick={() => setGift(p)}>
                      <Gift />
                      Выдать
                    </button>
                    <button
                      className="icon ghost"
                      aria-label={'Удалить ' + p.title}
                      onClick={() =>
                        confirm({
                          title: 'Удалить картину?',
                          detail:
                            '«' +
                            p.title +
                            '» исчезнет из галереи. Выданные предметы и карты на стенах сохранятся.',
                          action: { op: 'removePainting', id: p.id },
                          label: 'Удалить',
                          danger: true,
                        })
                      }
                    >
                      <Trash2 />
                    </button>
                  </div>
                </section>
              ))}
            </div>
          </>
        ))}
      {adding && <NewPainting close={() => setAdding(false)} />}
      {gift && (
        <GiveItem
          kind="paintings"
          id={gift.id}
          label={gift.title + ' · ' + gift.width + '×' + gift.height}
          close={() => setGift(undefined)}
        />
      )}
    </>
  )
}
