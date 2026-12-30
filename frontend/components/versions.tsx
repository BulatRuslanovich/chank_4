'use client'

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  ArrowUpCircle,
  Archive,
  Box,
  Check,
  CircleCheck,
  Download,
  FileCheck2,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Database,
} from 'lucide-react'
import { api, clock, message, number } from '@/lib/api'
import { compatibleBackup, inProgress, older, type Catalog, type Build } from '@/lib/management'
import { Card, Empty, More, usePanel } from './ui'

type Mode = 'current' | 'fresh' | 'archive'

function Source({ data, target }: { data: Catalog; target: Build }) {
  const { s, run, confirm, notify, pending } = usePanel()
  const backups = data.archives.filter((a) => compatibleBackup(a, target))
  const downgrade = data.current && older(target, data.current)
  const [mode, choose] = useState<Mode | null>(downgrade || target.selected ? null : 'current')
  const [selected, select] = useState('')
  const archive = selected ? backups.find((a) => a.name === selected)?.name : backups[0]?.name
  const issues = data.issues[target.minecraft]
  const busy = pending || !!s.paper.action
  const switching = s.paper.action === 'switch'
  const incompatible = issues.length > 0 || s.status === 'stale'
  const inUse = inProgress(s.generation) || s.generation.state === 'paused'
  const unavailable = !['off', 'sleep', 'online', 'error'].includes(s.status)
    ? 'Дождись готовности сервера.'
    : inUse
      ? 'Заверши или отмени задачу Chunky.'
      : s.plan
        ? 'Сначала отмени запланированную операцию.'
        : s.players?.length || s.connecting
          ? 'Дождись выхода всех игроков.'
          : ''
  const targetName = 'Paper ' + target.minecraft + ' №' + target.build
  const modes = [
    {
      id: 'current',
      title: 'Текущий мир',
      icon: Box,
      disabled: !!downgrade || target.selected,
      detail: downgrade
        ? 'Мир создан в более новой версии. Понижение заблокировано.'
        : target.selected
          ? 'Сборка уже используется.'
          : 'Сохраним прогресс и обновим мир в отдельной копии.',
    },
    {
      id: 'archive',
      title: 'Из резервной копии',
      icon: Archive,
      disabled: !backups.length,
      detail: backups.length
        ? 'Доступны копии этой версии Minecraft с подходящей сборкой.'
        : 'Подходящих копий нет.',
    },
    {
      id: 'fresh',
      title: 'Новый мир',
      icon: Database,
      disabled: false,
      detail: 'Откроется пустой мир. Предыдущий останется в закреплённой копии.',
    },
  ] as const
  const activeMode = modes.find((m) => m.id === mode)
  const params = { minecraft: target.minecraft, build: target.build }
  return (
    <div className="stack">
      <div className="row wrap">
        <strong className="grow">{targetName}</strong>
        <span className="tag">{number(target.size / 2 ** 20)} МиБ</span>
        {target.installed && (
          <span className="row green-text">
            <FileCheck2 />
            Проверено
          </span>
        )}
      </div>
      <details className="digest">
        <summary>SHA-256 · PaperMC</summary>
        <code>{target.sha256}</code>
      </details>
      {issues.map((m) => (
        <p key={m} className="error">
          {m}
        </p>
      ))}
      {!target.installed ? (
        <button
          className="primary"
          disabled={busy || incompatible}
          onClick={() =>
            run({ op: 'paper', command: 'download', ...params }).catch((e) => notify(message(e), 'error'))
          }
        >
          <Download />
          Скачать и проверить
        </button>
      ) : (
        <>
          <div role="group" aria-label="Источник мира" className="source-list">
            {modes.map(({ id, title, disabled, detail, icon: Icon }) => (
              <button
                key={id}
                disabled={disabled || busy}
                aria-pressed={!disabled && mode === id}
                onClick={() => choose(id)}
              >
                <Icon />
                <span className="grow">
                  <strong>{title}</strong>
                  <small>{detail}</small>
                </span>
                {mode === id && !disabled && <Check />}
              </button>
            ))}
          </div>
          {mode === 'archive' && (
            <label>
              Совместимая копия
              <select
                value={archive ?? ''}
                disabled={busy || !backups.length}
                onChange={(e) => select(e.target.value)}
              >
                {!archive && (
                  <option value="" disabled>
                    Копия недоступна. Выбери другую
                  </option>
                )}
                {backups.map((a) => {
                  const file = s.backups.find(([name]) => name === a.name)
                  return (
                    <option key={a.name} value={a.name}>
                      {file ? clock(file[2]) : a.name} · №{a.build} {s.savedBackups?.[a.name]}
                    </option>
                  )
                })}
              </select>
            </label>
          )}
          {unavailable && !switching && <p>{unavailable}</p>}
          <button
            className="primary"
            disabled={
              busy ||
              incompatible ||
              !!unavailable ||
              !activeMode ||
              activeMode.disabled ||
              (mode === 'archive' && !archive)
            }
            onClick={() =>
              activeMode &&
              mode &&
              confirm({
                title: 'Переключить на ' + targetName + '?',
                label: 'Переключить версию',
                detail:
                  activeMode.title +
                  '. ' +
                  (mode === 'archive' ? 'Будет восстановлен ' + archive + '.' : activeMode.detail) +
                  ' Сервер остановится, создаст проверенную копию существующего мира и запустится на выбранной сборке. При ошибке запуска вернётся исходный каталог.',
                danger: mode !== 'current',
                action: {
                  op: 'paper',
                  command: 'switch',
                  ...params,
                  source: mode,
                  archive: mode === 'archive' ? archive : undefined,
                },
              })
            }
          >
            {switching ? <LoaderCircle className="spin" /> : <ArrowUpCircle />}
            {switching ? 'Переключаем версию…' : 'Переключить версию'}
          </button>
        </>
      )}
    </div>
  )
}

function Selector({ data }: { data: Catalog }) {
  const { s } = usePanel()
  const [version, setVersion] = useState('')
  const [build, setBuild] = useState(0)
  const versions = [...new Set(data.builds.map((b) => b.minecraft))]
  const mc = versions.includes(version) ? version : versions[0]
  const builds = data.builds.filter((b) => b.minecraft === mc)
  const selected = builds.find((b) => b.build === build) ?? builds[0]
  if (!selected)
    return (
      <Empty title="Загрузи список сборок" icon={Download}>
        <p>Обновление каталога не остановит сервер и не изменит мир.</p>
      </Empty>
    )
  return (
    <div className="stack">
      <div className="grid">
        <label>
          Minecraft Java
          <select
            value={mc}
            disabled={!!s.paper.action}
            onChange={(e) => {
              setVersion(e.target.value)
              setBuild(0)
            }}
          >
            {versions.map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        <label>
          Сборка Paper
          <select
            value={selected.build}
            disabled={!!s.paper.action}
            onChange={(e) => setBuild(Number(e.target.value))}
          >
            {builds.map((b, i) => (
              <option key={b.build} value={b.build}>
                №{b.build}
                {b.selected ? ' · текущая' : i === 0 ? ' · последняя' : b.installed ? ' · скачана' : ''}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Source key={selected.sha256 + (data.current?.sha256 || '')} target={selected} data={data} />
    </div>
  )
}

export function Versions() {
  const { s, run, pending, notify } = usePanel()
  const status = s.paper
  const data = useQuery({
    queryKey: [
      'paper',
      status.revision,
      status.updated,
      s.versions.Minecraft,
      s.versions.Paper,
      s.backups[0]?.[0],
      s.skins,
      s.addons,
    ],
    queryFn: ({ signal }) => api<Catalog>('paper', undefined, signal),
    retry: 1,
    placeholderData: (prev) => prev,
  })
  const info = data.data
  const busy = pending || !!status.action || data.isFetching
  return (
    <>
      <div className="section-lead">
        <div>
          <h2>
            Minecraft {s.versions.Minecraft} <ArrowRight /> Paper №{s.versions.Paper || '—'}
          </h2>
          <p>
            {status.updated ? 'Каталог обновлён ' + clock(status.updated) + ' МСК. ' : ' '}Только стабильные
            сборки с официального сервиса PaperMC.
          </p>
        </div>
        <button
          disabled={busy}
          className={!status.updated ? 'primary' : ''}
          onClick={() => run({ op: 'paper', command: 'refresh' }).catch((e) => notify(message(e), 'error'))}
        >
          <RefreshCw className={status.action === 'refresh' ? 'spin' : ''} />
          {status.action === 'refresh' ? 'Проверяем…' : 'Обновить каталог'}
        </button>
      </div>
      {status.action === 'download' && (
        <div className="download-state" role="status">
          <div className="row">
            <LoaderCircle className="spin" />
            Скачиваем Paper{' '}
            <strong>
              {number(status.bytes / 2 ** 20)} / {number(status.total / 2 ** 20)} МиБ
            </strong>
          </div>
          <progress value={status.bytes} max={status.total} aria-label="Загрузка Paper" />
        </div>
      )}
      {info?.migration && (
        <div className="warning">
          Версия определена по миру. Для первого запуска обнови каталог и выбери ту же или более новую сборку.
          Панель сохранит копию до перехода.
        </div>
      )}
      {status.error && (
        <div role="alert" className="warning">
          {status.error}
        </div>
      )}
      {status.result && (
        <div role="status" className="row green-text">
          <CircleCheck />
          {status.result}
        </div>
      )}
      {data.isError && (
        <p className="error" role="alert">
          {message(data.error)} <button onClick={() => data.refetch()}>Повторить</button>
        </p>
      )}
      {info && (
        <div className="manage-grid">
          <Card title="Выбор сборки" icon={Box}>
            <Selector data={info} />
          </Card>
          <div className="stack">
            <Card title="Совместимость" icon={ShieldCheck} tools={<More href="/plugins/">Плагины</More>}>
              <div className="line">
                <strong className="grow">Java</strong>
                <span>{info.java || s.runtime?.java || 'Проверяется при обновлении каталога'}</span>
              </div>
              {Object.entries(info.plugins).map(([name, v]) => (
                <div className="line version-plugin" key={name}>
                  <span className="grow">{name}</span>
                  <span>{v}</span>
                  {s.enabledPlugins?.[name] === v && (
                    <CircleCheck className="green-text" aria-label="Работает" />
                  )}
                </div>
              ))}
              <p>
                Перед сменой версии панель проверит Java и файлы плагинов. После запуска дождётся двух ответов
                Chank с данными о сборке и измерениях.
              </p>
            </Card>
            {!!Object.keys(info.blocked).length && (
              <div className="explainer">
                <h3>Недоступные версии</h3>
                {Object.entries(info.blocked).map(([v, text]) => (
                  <p key={v}>
                    <strong>{v}</strong> — {text}
                  </p>
                ))}
              </div>
            )}
            <div className="explainer">
              <h3>Сохранность мира</h3>
              <p>
                Смена версии требует свободного места для архива и рабочей копии. Закреплённые архивы
                сохраняются сверх лимита. Для возврата выбери подходящую копию или новый мир.
              </p>
              <More href="/backups/">Открыть копии</More>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
