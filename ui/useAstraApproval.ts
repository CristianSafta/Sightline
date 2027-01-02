import { useCallback, useEffect, useRef, useState } from 'react'
import { api, explain } from './api'

// Capture the connection at the checkbox, before the operator starts a paid run.
// Changing the input must also invalidate a connection lookup still in flight.
export function useAstraApproval(enabled: boolean, fail: (message: string) => void) {
  const [revision, approve] = useState<number | null>(null)
  const [checking, check] = useState(false)
  const lookup = useRef<AbortController | null>(null)
  const reset = useCallback(() => {
    lookup.current?.abort()
    lookup.current = null
    approve(null)
    check(false)
  }, [])
  useEffect(() => {
    if (!enabled) reset()
    return () => lookup.current?.abort()
  }, [enabled, reset])

  async function consent(checked: boolean) {
    reset()
    if (!checked || !enabled) return
    fail('')
    const controller = new AbortController()
    lookup.current = controller
    check(true)
    try {
      const status = await api<{ revision: number; source: string }>(
        '/api/openai/connection',
        'GET',
        undefined,
        controller.signal,
      )
      if (!['server', 'session'].includes(status.source) || !Number.isSafeInteger(status.revision))
        throw Error('Reconnect OpenAI to use Astra.')
      if (!controller.signal.aborted) approve(status.revision)
    } catch (e) {
      if (!controller.signal.aborted) fail(explain(e))
    } finally {
      if (lookup.current === controller) {
        lookup.current = null
        check(false)
      }
    }
  }
  return { revision: enabled ? revision : null, checking, consent, reset }
}
