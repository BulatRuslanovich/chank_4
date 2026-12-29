'use client'
import { useLayoutEffect, useState } from 'react'
import { Check, Image as Landscape, Palette, X } from 'lucide-react'
import { defaults, fonts, palettes, preferencesKey, readAppearance, type Appearance } from '@/lib/appearance'

export function AppearanceButton() {
  return (
    <button
      className="icon ghost appearance-trigger"
      popoverTarget="appearance"
      title="Оформление"
      aria-label="Оформление"
    >
      <Palette />
    </button>
  )
}

export function AppearancePicker() {
  const [prefs, setPrefs] = useState(defaults)
  const [temporary, setTemporary] = useState(false)

  useLayoutEffect(() => {
    function restore(event?: StorageEvent) {
      if (event?.key != null && event.key !== preferencesKey) return
      try {
        setPrefs(readAppearance(localStorage.getItem(preferencesKey)))
      } catch {
        setTemporary(true)
      }
    }
    restore()
    window.addEventListener('storage', restore)
    return () => window.removeEventListener('storage', restore)
  }, [])

  useLayoutEffect(() => {
    const root = document.documentElement.dataset
    root.palette = prefs.palette
    root.font = prefs.font
    root.scenery = String(prefs.scenery)
  }, [prefs])

  function change(values: Partial<Appearance>) {
    const next = { ...prefs, ...values }
    setPrefs(next)
    try {
      localStorage.setItem(preferencesKey, JSON.stringify(next))
      setTemporary(false)
    } catch {
      setTemporary(true)
    }
  }

  return (
    <section id="appearance" className="card appearance" popover="auto" aria-label="Оформление">
      <div className="card-title">
        <h2>Оформление</h2>
        <button
          className="icon ghost"
          popoverTarget="appearance"
          popoverTargetAction="hide"
          aria-label="Закрыть"
        >
          <X />
        </button>
      </div>
      <h3>Палитра</h3>
      <div className="swatch-grid">
        {(Object.keys(palettes) as Appearance['palette'][]).map((id) => (
          <button key={id} onClick={() => change({ palette: id })} aria-pressed={id === prefs.palette}>
            <span className="swatch" data-palette={id}>
              {id === prefs.palette && <Check />}
            </span>
            {palettes[id]}
          </button>
        ))}
      </div>
      <h3>Шрифт интерфейса</h3>
      <div className="swatch-grid">
        {(Object.keys(fonts) as Appearance['font'][]).map((id) => (
          <button
            key={id}
            data-font={id}
            onClick={() => change({ font: id })}
            aria-pressed={id === prefs.font}
          >
            <span aria-hidden>Аа</span> {fonts[id]}
          </button>
        ))}
      </div>
      <div className="row scenery">
        <Landscape />
        <span className="grow">Пейзаж на обложке</span>
        <button
          className="toggle-switch"
          role="switch"
          aria-label="Пейзаж на обложке"
          aria-checked={prefs.scenery}
          onClick={() => change({ scenery: !prefs.scenery })}
        />
      </div>
      <p>{temporary ? 'Настройки действуют до перезагрузки страницы.' : 'Сохраняется в этом браузере.'}</p>
    </section>
  )
}
