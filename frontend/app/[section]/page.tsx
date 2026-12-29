import { sections, titles, type Section } from '@/lib/routes'
import { Players } from '@/components/players'
import { Terminal } from '@/components/terminal'
import { WorldMap } from '@/components/map'
import { Backups } from '@/components/backups'
import { Plugins } from '@/components/plugins'
import { Paintings } from '@/components/paintings'
import { Discs } from '@/components/discs'
import { World } from '@/components/world'
import { Files, SettingsForm } from '@/components/tools'

type Props = { params: Promise<{ section: Section }> }
export const dynamicParams = false
export function generateStaticParams() {
  return sections.map((section) => ({ section }))
}
export async function generateMetadata({ params }: Props) {
  return { title: titles[(await params).section] }
}
export default async function Page({ params }: Props) {
  const { section } = await params
  switch (section) {
    case 'players':
    case 'access':
    case 'moderation':
      return <Players key={section} section={section} />
    case 'console':
      return <Terminal />
    case 'world':
      return <World />
    case 'map':
      return <WorldMap />
    case 'plugins':
      return <Plugins />
    case 'paintings':
      return <Paintings />
    case 'discs':
      return <Discs />
    case 'files':
      return <Files />
    case 'backups':
      return <Backups />
    case 'settings':
      return <SettingsForm />
  }
}
