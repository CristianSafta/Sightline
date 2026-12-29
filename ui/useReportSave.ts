import { useRef } from 'react'
import { api } from './api'

/** Keep one ID across unacknowledged retries in the same dialog. Editing
 * the submission or opening another dialog starts a distinct save. */
export function useReportSave<T>(endpoint: string) {
  const pending = useRef<{ body: string; id: string } | null>(null)
  return async (payload: object) => {
    const body = JSON.stringify(payload)
    if (pending.current?.body !== body)
      pending.current = { body, id: crypto.randomUUID().replaceAll('-', '') }
    const result = await api<T>(endpoint, 'POST', { ...payload, save_id: pending.current.id })
    pending.current = null
    return result
  }
}
