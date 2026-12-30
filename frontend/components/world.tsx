'use client'
import { useState, useCallback, useEffect } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronRight,
  Clock3,
  Code2,
  Flame,
  Globe2,
  Layers,
  ListFilter,
  LoaderCircle,
  Search,
  Settings2,
  SlidersHorizontal,
  Star,
  X,
} from 'lucide-react'
import { api, message, plural } from '@/lib/api'
import { dimensions, label, matches, preview, type Dimension, type Draft, type RuleBook } from '@/lib/rules'
import { RuleRow } from './rule-row'
import { Sky, Horizon } from './sky'
import { useUnsaved } from './use-unsaved'
import { Empty, Modal, usePanel } from './ui'
import { Controls } from './terminal'

const favoriteKey = 'chank-world-stars'
const discard = 'Выйти без сохранения изменений правил?'
const all = 'Все правила',
  favorites = 'Избранное',
  modified = 'Изменённые',
  drafts = 'Правки'
const icons = { overworld: Globe2, the_nether: Flame, the_end: Layers }
const countLabel = (n: number) => n + ' ' + plural(n, 'правило', 'правила', 'правил')

function readStars(): string[] {
  try {
    const saved = JSON.parse(localStorage.getItem(favoriteKey) || '[]')
    return Array.isArray(saved) ? saved : []
  } catch {
    return []
  }
}

function Rules({ data, ready }: { data: RuleBook; ready: boolean }) {
  const { s, run, notify, pending } = usePanel()
  const [dimension, select] = useState<Dimension>('overworld')
  const [filter, setFilter] = useState('Игроки')
  const [search, find] = useState('')
  const [stars, setStars] = useState(readStars)
  const [ids, showIds] = useState(false)
  const [draft, setDraft] = useState<Draft>({})
  const [review, showReview] = useState(false)
  const [failure, setFailure] = useState('')
  const online = s.status === 'online'
  const values = data.worlds[dimension] || {}
  const catalog = data.catalog.filter((r) => r.name in values)
  const { changes, errors } = preview(catalog, values, draft)
  const bad = Object.keys(errors).length
  const editing = catalog.filter((r) => r.name in changes || r.name in errors)
  const dirty = editing.length > 0
  useUnsaved(dirty, discard)
  const groups = [
    all,
    ...new Set(catalog.map((rule) => rule.group)),
    favorites,
    modified,
    ...(dirty ? [drafts] : []),
  ]
  const selected = groups.includes(filter) ? filter : all
  const searching = !!search.trim()
  function groupItems(group: string) {
    if (group === drafts) return editing
    if (group === all) return catalog
    if (group === favorites) return catalog.filter((r) => stars.includes(r.name))
    if (group === modified) return catalog.filter((r) => values[r.name] !== r.default)
    return catalog.filter((r) => r.group === group)
  }
  const byGroup = new Map(groups.map((group) => [group, groupItems(group)]))
  const visible = searching ? catalog.filter((rule) => matches(rule, search)) : byGroup.get(selected)!
  function changeGroup(group: string) {
    setFilter(group)
    find('')
  }
  function selectDimension(id: Dimension) {
    if (dimension === id || (dirty && !window.confirm(discard))) return
    setDraft({})
    select(id)
  }
  const star = useCallback((key: string) => {
    setStars((current) => (current.includes(key) ? current.filter((id) => id !== key) : [...current, key]))
  }, [])
  useEffect(() => {
    try {
      localStorage.setItem(favoriteKey, JSON.stringify(stars))
    } catch {
      /* Private browsing can disable local preferences. */
    }
  }, [stars])
  async function apply() {
    setFailure('')
    try {
      await run({ op: 'rules', world: dimension, changes }, 'Изменения подтверждены сервером')
      setDraft({})
      showReview(false)
    } catch (e) {
      setFailure(message(e))
    }
  }
  const live = online && ready
  const entries = Object.keys(dimensions) as Dimension[]
  const canApply = live && dirty && !pending && !bad
  return (
    <>
      <section className="card rules">
        <div className="rules-head row wrap">
          <div className="grow">
            <h2>
              <SlidersHorizontal /> Правила игры
            </h2>
            <p>
              {!ready ? 'Обновляем значения…' : online ? 'Значения с сервера' : 'Значения из сохранения'} ·{' '}
              {countLabel(catalog.length)}
            </p>
          </div>
          <div className="segment" role="group" aria-label="Измерение">
            {entries.map((id) => {
              const Icon = icons[id]
              return (
                <button
                  key={id}
                  disabled={!data.worlds[id]}
                  aria-pressed={dimension === id}
                  className={'dim-' + id}
                  onClick={() => selectDimension(id)}
                >
                  <Icon />
                  {dimensions[id]}
                </button>
              )
            })}
          </div>
        </div>
        <div className="rule-tools row">
          <div className="find grow">
            <Search />
            <input
              type="search"
              value={search}
              onChange={(e) => find(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') find('')
              }}
              placeholder="Найти по названию или ID"
              aria-label="Поиск по всем правилам"
            />
            {search && (
              <button className="ghost icon" aria-label="Очистить поиск" onClick={() => find('')}>
                <X />
              </button>
            )}
          </div>
          <button
            aria-label="Показывать ID правил"
            className="rule-ids"
            title="Показывать ID правил"
            aria-pressed={ids}
            onClick={() => showIds(!ids)}
          >
            <Code2 /> ID
          </button>
        </div>
        <div className="rule-body">
          <div className="rule-groups" role="group" aria-label="Категории правил">
            {groups.map((group) => (
              <button
                key={group}
                className={group === favorites ? 'favorite-filter' : undefined}
                aria-pressed={!searching && selected === group}
                onClick={() => changeGroup(group)}
              >
                {group === favorites && <Star />}
                {group === modified && <ListFilter />}
                {group === drafts && <Settings2 />}
                {group}
                <span>{byGroup.get(group)!.length}</span>
              </button>
            ))}
          </div>
          <select
            className="rule-select"
            value={searching ? '' : selected}
            aria-label="Категория правил"
            onChange={(e) => changeGroup(e.target.value)}
          >
            {searching && (
              <option value="" disabled>
                Результаты поиска · {visible.length}
              </option>
            )}
            {groups.map((group) => (
              <option key={group} value={group}>
                {group} · {byGroup.get(group)!.length}
              </option>
            ))}
          </select>
          <div className="rule-items">
            {visible.map((rule) => (
              <RuleRow
                key={rule.name}
                rule={rule}
                original={values[rule.name]}
                input={draft[rule.name]?.input}
                error={errors[rule.name]}
                changed={rule.name in changes || rule.name in errors}
                ids={ids || searching}
                marked={stars.includes(rule.name)}
                onStar={star}
                setDraft={setDraft}
              />
            ))}
            {!visible.length && (
              <Empty
                icon={searching ? Search : Star}
                title={
                  searching
                    ? 'Ничего не найдено'
                    : selected === favorites
                      ? 'Избранное пока пусто'
                      : 'Все значения стандартные'
                }
              >
                <p>
                  {selected === favorites && !searching
                    ? 'Нажми звезду рядом с нужным правилом.'
                    : 'Выбери другую категорию или измени запрос.'}
                </p>
                <button onClick={() => changeGroup(all)}>Показать все правила</button>
              </Empty>
            )}
          </div>
        </div>
      </section>
      {dirty && (
        <div className="rule-save row">
          <button className="ghost grow" onClick={() => changeGroup(drafts)} title="Показать правки">
            <span>
              {countLabel(editing.length)} · {dimensions[dimension]}
            </span>
            <ChevronRight />
          </button>
          {bad > 0 && <span className="error">Проверь значения</span>}
          <button onClick={() => setDraft({})} disabled={pending}>
            Отменить
          </button>
          {!online ? (
            <button
              className="primary"
              disabled={pending || !['off', 'sleep', 'error'].includes(s.status)}
              onClick={() => run({ op: 'start' }).catch((e) => notify(message(e), 'error'))}
            >
              Запустить мир
            </button>
          ) : (
            <button
              className="primary"
              disabled={!canApply}
              onClick={() => {
                setFailure('')
                showReview(true)
              }}
            >
              Проверить <ArrowUpRight />
            </button>
          )}
        </div>
      )}
      {review && (
        <Modal
          title={'Проверка изменений · ' + dimensions[dimension]}
          close={() => {
            if (!pending) showReview(false)
          }}
        >
          <div className="stack">
            <p>Изменения коснутся только выбранного измерения. Перезапуск не нужен.</p>
            <div>
              {editing.map(({ name, title }) => (
                <div key={name} className="rule-diff row">
                  <strong className="grow">{title}</strong>
                  {changes[name] ? (
                    <>
                      <span>{label(changes[name].before)}</span>
                      <ArrowRight />
                      <b>{label(changes[name].after)}</b>
                    </>
                  ) : (
                    <span className="error">Проверь значение</span>
                  )}
                </div>
              ))}
            </div>
            {!live && <p role="alert">Дождись подключения к миру.</p>}
            {failure && (
              <p role="alert" className="error">
                {failure}
              </p>
            )}
            <div className="actions">
              <button disabled={pending} onClick={() => showReview(false)}>
                Назад
              </button>
              <button className="primary" disabled={!canApply} onClick={apply}>
                {pending ? <LoaderCircle className="spin" /> : <Check />}
                {pending ? 'Проверяем…' : 'Применить'}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}

export function World() {
  const { s } = usePanel()
  const data = useQuery({
    queryKey: ['rules', s.rulesRevision],
    queryFn: ({ signal }) => api<RuleBook>('rules', undefined, signal),
    staleTime: Infinity,
    gcTime: 0,
    retry: 1,
    placeholderData: keepPreviousData,
  })
  const online = s.status === 'online'
  return (
    <>
      {online ? (
        <>
          <h2 className="world-title">
            <Globe2 />
            Верхний мир
          </h2>
          <Sky />
        </>
      ) : (
        <section className="card row wrap sleeping-world">
          <Horizon night />
          <div className="grow">
            <h2>
              {s.status === 'sleep'
                ? 'Мир спит'
                : s.status === 'starting'
                  ? 'Мир запускается'
                  : 'Управление миром'}
            </h2>
            <p>Правила можно изменить после запуска. Пока доступен черновик.</p>
          </div>
          <Controls />
        </section>
      )}
      {data.isError ? (
        <div className="warning">
          Не удалось загрузить правила.<button onClick={() => data.refetch()}>Повторить</button>
        </div>
      ) : !data.data ? (
        <div className="row">
          <LoaderCircle className="spin" />
          Загружаем правила…
        </div>
      ) : Object.keys(data.data.worlds).length === 0 ? (
        <Empty icon={Clock3} title="Правила появятся после запуска мира" />
      ) : (
        <Rules data={data.data} ready={!data.isPlaceholderData} />
      )}
    </>
  )
}
