'use client'

import { useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ChevronRight,
  CornerDownLeft,
  History,
  ListFilter,
  SquareTerminal,
  UserRound,
  Braces,
} from 'lucide-react'
import { api, message } from '@/lib/api'
import { complete, ghostText, nextWord, type Suggestion, type Catalog } from '@/lib/completion'
import { usePanel } from './ui'

const icons = { command: SquareTerminal, argument: Braces, player: UserRound, history: History }
type Mode = 'auto' | 'all' | 'hidden' | 'history'

function Suggestions({
  id,
  items,
  index,
  accept,
  history,
}: {
  id: string
  items: Suggestion[]
  index: number
  accept: (item: Suggestion) => void
  history: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const list = box.current
    const option = list?.children[index] as HTMLElement | undefined
    if (!list || !option) return
    if (option.offsetTop < list.scrollTop) list.scrollTop = option.offsetTop
    const end = option.offsetTop + option.offsetHeight
    if (end > list.scrollTop + list.clientHeight) list.scrollTop = end - list.clientHeight
  }, [index, items[index]?.text])
  return (
    <div className="command-menu" onMouseDown={(e) => e.preventDefault()}>
      <div role="listbox" aria-label={history ? 'История команд' : 'Подсказки'} ref={box} id={id}>
        {items.map((item, i) => {
          const Icon = icons[item.kind]
          return (
            <button
              type="button"
              key={item.text}
              tabIndex={-1}
              role="option"
              aria-selected={i === index}
              id={id + '-' + i}
              title={item.label + ' · ' + item.detail}
              onClick={() => accept(item)}
            >
              <Icon />
              <code>{item.label}</code>
              <span>{item.detail}</span>
            </button>
          )
        })}
      </div>
      {!items.length && <p role="status">{history ? 'В истории нет совпадений' : 'Нет подсказок'}</p>}
    </div>
  )
}

export function CommandLine({ mini, sent }: { mini: boolean; sent: () => void }) {
  const { s, run, notify, pending, commandHistory, rememberCommand } = usePanel()
  const id = useId()
  const input = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const [caret, setCaret] = useState(0)
  const [focus, setFocus] = useState(false)
  const [mode, setMode] = useState<Mode>('auto')
  // The first suggestion is a preview until the user moves the selection.
  const [selected, select] = useState(-1)
  const [composing, setComposing] = useState(false)
  const browsing = useRef({ index: -1, draft: '' })
  const searchDraft = useRef('')
  const restore = useRef<number | null>(null)
  const ghost = useRef<HTMLDivElement>(null)
  const live = s.status === 'online'
  const { data: catalog } = useQuery({
    queryKey: ['completions', s.commandRevision],
    queryFn: ({ signal }) => api<Catalog>('completions', undefined, signal),
    enabled: focus,
    staleTime: Infinity,
    retry: 1,
  })

  const searching = mode === 'history'
  const items = useMemo(() => {
    if (!focus || composing || caret < 0 || mode === 'hidden' || (!text && mode === 'auto')) return []
    return complete(
      text,
      caret,
      {
        catalog: catalog ?? {},
        online: (s.players ?? []).map((p) => p.name),
        members: s.members.filter((m) => !m.banned).map((m) => m.name),
        history: commandHistory,
      },
      mode === 'history',
    )
  }, [text, caret, mode, focus, composing, catalog, s.players, s.members, commandHistory])
  const index = selected >= 0 && selected < items.length ? selected : 0
  const active = items[index]
  const suffix = ghostText(text, caret, active)
  const open = focus && !composing && caret >= 0 && (!!active || searching || mode === 'all')
  const canSend = live && !pending && !!text.trim() && !searching

  function syncScroll() {
    if (ghost.current && input.current)
      ghost.current.style.transform = 'translateX(-' + input.current.scrollLeft + 'px)'
  }
  useLayoutEffect(() => {
    if (restore.current != null) {
      input.current?.setSelectionRange(restore.current, restore.current)
      restore.current = null
    }
    syncScroll()
  }, [text, caret, suffix])

  function show(next: Mode) {
    setMode(next)
    select(-1)
    browsing.current.index = -1
  }
  function insert(value: string, pos = value.length) {
    restore.current = pos
    setText(value)
    setCaret(pos)
    input.current?.focus({ preventScroll: true })
  }
  function accept(item: Suggestion, word = false) {
    show('auto')
    if (word) insert(nextWord(text, item))
    else insert(item.text, item.caret)
  }
  function historyStep(delta: number) {
    const cursor = browsing.current
    if (cursor.index === -1) cursor.draft = text
    cursor.index = Math.max(-1, Math.min(commandHistory.length - 1, cursor.index + delta))
    insert(commandHistory[cursor.index] ?? cursor.draft)
    setMode('hidden')
    select(-1)
  }
  function key(e: KeyboardEvent<HTMLInputElement>) {
    if (composing || e.nativeEvent.isComposing || e.shiftKey || e.metaKey) return
    if (e.ctrlKey && e.code === 'KeyR') {
      e.preventDefault()
      if (searching && items.length) select((index + 1) % items.length)
      else if (!searching) {
        searchDraft.current = text
        show('history')
      }
    } else if (e.ctrlKey && e.code === 'Space') {
      e.preventDefault()
      show('all')
    } else if (e.key === 'Escape') {
      e.preventDefault()
      if (searching) insert(searchDraft.current)
      show('hidden')
    } else if (e.key === 'Tab' && !e.ctrlKey && !e.altKey) {
      if (active) {
        e.preventDefault()
        accept(active)
      } else if (!text && mode === 'auto') {
        e.preventDefault()
        show('all')
      }
    } else if (e.key === 'ArrowRight' && suffix && active) {
      e.preventDefault()
      accept(active, e.ctrlKey || e.altKey)
    } else if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && !e.ctrlKey && !e.altKey) {
      e.preventDefault()
      const delta = e.key === 'ArrowUp' ? -1 : 1
      if (items.length) select((index + delta + items.length) % items.length)
      else if (!searching && commandHistory.length) historyStep(-delta)
    } else if (e.key === 'Enter' && (searching || selected >= 0 || e.repeat)) {
      e.preventDefault()
      if (active && !e.repeat) accept(active)
    }
  }

  return (
    <>
      <form
        className="command"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!canSend || composing) return
          try {
            await run({ op: 'command', text: text.trim() })
            rememberCommand(text.trim())
            if (input.current?.value === text) {
              setText('')
              setCaret(0)
              show('auto')
            }
            sent()
          } catch (error) {
            notify(message(error), 'error')
          }
        }}
      >
        {open && <Suggestions id={id} items={items} index={index} accept={accept} history={searching} />}
        {searching ? <History /> : <ChevronRight />}
        <div className="command-field">
          {suffix && (
            <div className="command-ghost" ref={ghost} aria-hidden="true">
              <span>{text}</span>
              {suffix}
            </div>
          )}
          <input
            ref={input}
            value={text}
            maxLength={512}
            role="combobox"
            aria-label="Команда"
            aria-autocomplete="both"
            aria-expanded={open}
            aria-controls={open ? id : undefined}
            aria-activedescendant={active ? id + '-' + index : undefined}
            autoCapitalize="none"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            placeholder={
              suffix ? '' : searching ? 'Поиск в истории…' : live ? 'Введите команду…' : 'Черновик команды…'
            }
            onFocus={() => setFocus(true)}
            onBlur={() => {
              setFocus(false)
              show('auto')
            }}
            onCompositionStart={() => setComposing(true)}
            onCompositionEnd={() => setComposing(false)}
            onScroll={syncScroll}
            onKeyDown={key}
            onSelect={(e) => {
              const { selectionStart, selectionEnd } = e.currentTarget
              const pos = selectionStart === selectionEnd ? (selectionStart ?? 0) : -1
              if (pos !== caret) {
                setCaret(pos)
                show(searching ? 'history' : 'auto')
              }
            }}
            onChange={(e) => {
              setText(e.target.value)
              setCaret(e.target.selectionStart ?? 0)
              show(searching ? 'history' : 'auto')
            }}
          />
        </div>
        <button
          type="button"
          className="icon suggest"
          aria-label="Подсказки"
          title="Подсказки (Ctrl + пробел)"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            input.current?.focus({ preventScroll: true })
            show(open ? 'hidden' : 'all')
          }}
        >
          <ListFilter />
        </button>
        <button
          type="submit"
          className="icon"
          aria-label="Отправить"
          title={live ? 'Отправить (Enter)' : 'Сначала запусти сервер'}
          disabled={!canSend}
        >
          <CornerDownLeft />
        </button>
      </form>
      {!mini && (
        <div className="command-keys">
          <span>
            <kbd>Tab</kbd> дополнить
          </span>
          <span>
            <kbd>Ctrl →</kbd> по слову
          </span>
          <span>
            <kbd>↑↓</kbd> выбор
          </span>
          <span>
            <kbd>Ctrl R</kbd> история
          </span>
          <span>
            <kbd>Esc</kbd> {searching ? 'отмена' : 'скрыть'}
          </span>
          {live && (
            <span className="command-enter">
              <kbd>Enter</kbd> {searching || selected >= 0 ? 'вставить' : 'отправить'}
            </span>
          )}
          {!live && <small>Для отправки запусти сервер</small>}
        </div>
      )}
    </>
  )
}
