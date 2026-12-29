import { createContext, useContext, useEffectEvent, useLayoutEffect, type RefObject } from 'react'

export type HashGuard = (delta: number) => void
export const DraftGuard = createContext<RefObject<HashGuard | null> | null>(null)

// Older browsers do not expose history entry positions. Remember only a number
// on each app route so cancelling Back can go forward without replacing a URL.
export function routePosition(index = 0): { index: number } {
  const entry = window.navigation?.currentEntry
  if (entry) return entry
  const state = window.history.state
  if (typeof state?.sightlineIndex === 'number') return { index: state.sightlineIndex }
  window.history.replaceState({ ...state, sightlineIndex: index }, '')
  return { index }
}

// The review owns the decision. The hash router must leave the workspace mounted
// until the user has explicitly agreed to discard the draft.
export function useDraftGuard(dirty: boolean, ask: (resume: () => void) => void) {
  const guard = useContext(DraftGuard)
  const request = useEffectEvent(ask)
  useLayoutEffect(() => {
    if (!dirty || !guard) return
    const url = window.location.href
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = true
    }

    // A hashchange has already moved the history cursor. Move it back while the
    // decision is open, preserving Back and Forward even after Keep editing.
    guard.current = (delta) => {
      if (window.location.href === url) return
      const target = window.location.hash
      if (delta) window.history.go(-delta)
      else window.history.replaceState(window.history.state, '', url)
      request(() => {
        guard.current = null
        if (delta) window.history.go(delta)
        else window.location.hash = target
      })
    }
    window.addEventListener('beforeunload', warn)
    return () => {
      guard.current = null
      window.removeEventListener('beforeunload', warn)
    }
  }, [dirty, guard])
}
