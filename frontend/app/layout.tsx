import type { Metadata } from 'next'
import type { ReactNode } from 'react'
import '@fontsource-variable/onest'
import '@fontsource-variable/golos-text'
import '@fontsource-variable/unbounded'
import '@fontsource-variable/inter'
import '@fontsource-variable/jetbrains-mono'
import './appearance.css'
import './theme.css'
import './atlas.css'
import './plugins.css'
import './discs.css'
import './art.css'
import './adaptive.css'
import './world.css'
import './console.css'
import './operations.css'
import './management.css'
import './daylight.css'
import { Shell } from '@/components/shell'

export const metadata: Metadata = {
  title: { default: 'Chank 4 · Обзор', template: '%s · Chank 4' },
  icons: { icon: { url: '/logo.svg?v=c4', type: 'image/svg+xml', sizes: 'any' } },
  robots: { index: false, follow: false },
}
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  )
}
