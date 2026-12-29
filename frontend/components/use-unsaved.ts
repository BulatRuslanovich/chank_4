'use client'
import { useEffect } from 'react'

export function useUnsaved(dirty: boolean, text: string) {
  useEffect(() => {
    if (!dirty) return
    const guard = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = true
    }
    const onLink = (e: MouseEvent) => {
      const anchor = (e.target as Element)?.closest('a[href]')
      if (
        !(anchor instanceof HTMLAnchorElement) ||
        anchor.target === '_blank' ||
        e.ctrlKey ||
        e.metaKey ||
        e.shiftKey
      )
        return
      if (!window.confirm(text)) {
        e.preventDefault()
        e.stopPropagation()
      }
    }
    window.addEventListener('beforeunload', guard)
    document.addEventListener('click', onLink, true)
    return () => {
      window.removeEventListener('beforeunload', guard)
      document.removeEventListener('click', onLink, true)
    }
  }, [dirty, text])
}
