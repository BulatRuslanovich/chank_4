'use client'

import { AudioLines, Blocks, Box, Copy, Disc3, ExternalLink, Mic, ShieldCheck, Sofa } from 'lucide-react'
import { copy, message, settings, type Addon } from '@/lib/api'
import { Card, More, usePanel } from './ui'
import { Controls } from './terminal'

const fabric = 'https://fabricmc.net/use/installer/'
const guide = (version: string, mod: string) =>
  [
    'Голосовой чат Chank 4 · Minecraft Java ' + version,
    '1. Установи Fabric Loader для ' + version + ' — ' + fabric,
    '2. Скачай Simple Voice Chat для Fabric и положи JAR в папку mods своего профиля — ' + mod,
    '3. Запусти профиль Fabric, зайди в мир и нажми V. Выбери микрофон и режим разговора.',
    'Слышимость — 32 блока, шёпот — 8. Для разговора на расстоянии создай группу.',
    'Без мода тоже можно играть, но голос слышен только с модом.',
  ].join('\n')

function Toggle({ id }: { id: Exclude<Addon, 'packetevents'> }) {
  const { s, run, pending, notify } = usePanel()
  const { enabled, launched } = s.addons[id]
  const title = id === 'voicechat' ? 'Simple Voice Chat' : id
  return (
    <button
      role="switch"
      aria-checked={enabled}
      aria-label={title}
      className="toggle-switch"
      title={(enabled ? 'Отключить ' : 'Включить ') + title + ' при следующем запуске'}
      disabled={
        pending ||
        (id === 'CustomDiscs' && !s.addons.voicechat.enabled) ||
        ['stopping', 'starting', 'backup', 'switching'].includes(s.status)
      }
      onClick={() =>
        run(
          { op: 'addon', name: id, enabled: !enabled },
          launched === !enabled ? 'Изменение отменено' : 'Применится при следующем запуске',
        ).catch((e) => notify(message(e), 'error'))
      }
    />
  )
}

function PluginState({ id }: { id: Addon }) {
  const { s } = usePanel()
  const { version, enabled, launched } = s.addons[id]
  const active = s.enabledPlugins?.[id]
  const change = launched !== null && enabled !== launched
  const failed = s.status === 'online' && launched && !active
  const label = change
    ? enabled
      ? 'Включится при запуске'
      : 'Отключится при запуске'
    : failed
      ? 'Ошибка загрузки'
      : active && s.status === 'online'
        ? 'Работает'
        : enabled
          ? 'Включён'
          : 'Отключён'
  return (
    <small className="addon-state">
      {id === 'voicechat' ? 'Simple Voice Chat' : id === 'packetevents' ? 'PacketEvents' : id}{' '}
      {active || version}
      <span className={change ? 'queued' : failed ? 'failed' : enabled ? 'enabled' : ''}>{label}</span>
    </small>
  )
}

function Voice() {
  const { notify, s } = usePanel()
  const version = s.versions.Minecraft
  const mod =
    version === '26.3'
      ? 'https://modrinth.com/mod/simple-voice-chat/version/6mgv79ZZ'
      : 'https://modrinth.com/mod/simple-voice-chat/versions?g=' + version + '&l=fabric'
  return (
    <section className="card addon voice">
      <div className="row">
        <span className="addon-icon">
          <Mic />
        </span>
        <div className="grow">
          <h2>Голосовой чат</h2>
          <PluginState id="voicechat" />
        </div>
        <Toggle id="voicechat" />
      </div>
      <div className="voice-info">
        <div>
          <p>
            Установи мод для голоса и нажми <kbd>V</kbd> в игре, чтобы выбрать микрофон. Без мода можно играть
            как обычно.
          </p>
          <div className="row wrap">
            <a href={fabric} target="_blank" rel="noreferrer">
              Fabric Loader <ExternalLink />
            </a>
            <a href={mod} target="_blank" rel="noreferrer">
              Мод для {version} <ExternalLink />
            </a>
            <button
              onClick={async () => {
                if (await copy(guide(version, mod))) notify('Инструкция для игроков скопирована')
                else notify('Не удалось скопировать инструкцию', 'error')
              }}
            >
              <Copy /> Скопировать инструкцию
            </button>
          </div>
        </div>
        <div className="voice-range">
          <div className="row">
            <AudioLines /> Слышимость
          </div>
          <div>
            <span>Шёпот</span>
            <strong>8 блоков</strong>
          </div>
          <div>
            <span>Разговор</span>
            <strong>32 блока</strong>
          </div>
          <div>
            <span>Группа</span>
            <strong>Без ограничения</strong>
          </div>
        </div>
      </div>
    </section>
  )
}

export function Plugins() {
  const { s, run, notify, pending } = usePanel()
  return (
    <>
      <div className="row wrap">
        <div className="grow addon-intro">
          <h2>Vanilla+</h2>
          <p>
            Изменения применятся при следующем запуске мира. Подсказки для игроков — <code>/chank</code>.
          </p>
        </div>
        <Controls />
      </div>
      <Voice />
      <section className="card addon">
        <div className="row">
          <span className="addon-icon">
            <Disc3 />
          </span>
          <div className="grow">
            <h2>Пластинки</h2>
            <PluginState id="CustomDiscs" />
            <PluginState id="packetevents" />
          </div>
          <Toggle id="CustomDiscs" />
        </div>
        <p>
          Для музыки нужен Simple Voice Chat. При его отключении пластинки тоже отключатся. PacketEvents
          включается вместе с CustomDiscs.
        </p>
        <More href="/discs/">Перейти к коллекции</More>
      </section>
      <section className="card addon GSit">
        <div className="row">
          <span className="addon-icon">
            <Sofa />
          </span>
          <div className="grow">
            <h2>Отдых у костра</h2>
            <PluginState id="GSit" />
          </div>
          <Toggle id="GSit" />
        </div>
        <p>
          Нажми пустой рукой на ступеньку или полублок, чтобы сесть. Нажми Shift, чтобы встать. Лежание не
          пропускает ночь.
        </p>
        <div className="row wrap addon-commands">
          <code>/sit</code> Сесть <code>/lay</code> Лечь <code>/crawl</code> Ползти
        </div>
      </section>
      <Card icon={Blocks} title="Серверные плагины">
        <div className="line">
          <div className="grow">
            <PluginState id="Chunky" />
            <p>Подготовка области мира с ограничением нагрузки</p>
          </div>
          <More href="/generation/">Генерация</More>
        </div>
        <div className="line">
          <div className="grow">
            <PluginState id="MiniMOTD" />
            <p>Приветствие и статус в списке серверов</p>
          </div>
          <More href="/motd/">Оформить</More>
        </div>
        <div className="line">
          <ShieldCheck />
          <div className="grow">
            <strong>Chank 4 · {s.enabledPlugins?.Chank || s.versions.Chank}</strong>
            <p>Вход по приглашению, навигация /atlas и статистика игроков</p>
          </div>
          <span className="tag">Обязательный</span>
        </div>
        <div className="line">
          <Box />
          <div className="grow">
            <strong>SkinsRestorer · {s.versions.SkinsRestorer}</strong>
            <p>Скины игроков</p>
          </div>
          <button
            role="switch"
            className="toggle-switch"
            aria-label="SkinsRestorer"
            aria-checked={s.skins}
            disabled={pending}
            onClick={() =>
              run(
                { op: 'settings', ...settings(s), skins: !s.skins },
                'Применится при следующем запуске',
              ).catch((e) => notify(message(e), 'error'))
            }
          />
        </div>
      </Card>
    </>
  )
}
