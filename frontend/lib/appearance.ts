export const palettes = { lake: 'Берег', sunset: 'Закат', frost: 'Иней', spruce: 'Тайга' }
export const fonts = { golos: 'Golos', onest: 'Onest', inter: 'Inter' }
export type Appearance = {
  palette: keyof typeof palettes
  font: keyof typeof fonts
  scenery: boolean
}

export const preferencesKey = 'chank.appearance'
export const defaults: Appearance = { palette: 'lake', font: 'golos', scenery: true }

export function readAppearance(saved: string | null): Appearance {
  if (!saved) return defaults
  try {
    const data = JSON.parse(saved)
    return {
      palette:
        typeof data?.palette === 'string' && Object.hasOwn(palettes, data.palette)
          ? data.palette
          : defaults.palette,
      font: typeof data?.font === 'string' && Object.hasOwn(fonts, data.font) ? data.font : defaults.font,
      scenery: typeof data?.scenery === 'boolean' ? data.scenery : defaults.scenery,
    }
  } catch {
    return defaults
  }
}

// Minecraft tick zero is 06:00. With no live clock the cover follows the local palette.
export function landscape(time?: number) {
  if (time == null) return 'cover'
  if (time >= 13000 && time < 23000) return 'night'
  if (time >= 11000) return 'dusk'
  return 'day'
}
