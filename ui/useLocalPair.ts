import { useEffect, useRef, useState } from 'react'
import { explain, type Layout } from './api'
import { hasManualResult, pairedEstimate, UnavailablePhoto } from './headBatch'
import type { PhotoItem, PhotoResult } from './photo'

type Results = (PhotoResult | undefined)[]
type Job = { controller: AbortController; stop: boolean }

export function pairTargets(items: PhotoItem[], results: Results) {
  return items.flatMap((item, i) => (hasManualResult(item) && !results[i] ? [i] : []))
}

// The selected files stay in order and an accepted camera answer is locked for this survey.
// Keep estimates at the original indices as further answers arrive, including withheld answers.
export function useLocalPair(items: PhotoItem[], grid: Layout, enabled: boolean) {
  const [results, save] = useState<Results>(() => items.map(() => undefined))
  const [current, show] = useState<number | null>(null)
  const [stopping, setStopping] = useState(false)
  const [cancelled, setCancelled] = useState<number | null>(null)
  const [skipped, setSkipped] = useState<Set<number>>(() => new Set())
  const [error, fail] = useState('')
  const job = useRef<Job | null>(null)
  const pending = pairTargets(items, results)
  const total = items.filter(hasManualResult).length

  useEffect(() => {
    return () => {
      job.current?.controller.abort()
      job.current = null
    }
  }, [])

  function finish(task: Job) {
    if (job.current !== task) return
    job.current = null
    show(null)
    setStopping(false)
  }

  function stop() {
    const task = job.current
    if (!task) return
    if (task.stop) {
      task.controller.abort()
      setCancelled(current)
      finish(task)
      return
    }
    task.stop = true
    setStopping(true)
  }

  async function run() {
    if (!enabled || job.current || !pending.length) return
    const task = { controller: new AbortController(), stop: false }
    job.current = task
    const { signal } = task.controller
    let expected = results.find((r) => r !== undefined)
    setCancelled(null)
    fail('')
    try {
      for (const index of pending) {
        if (task.stop) break
        show(index)
        try {
          const result = await pairedEstimate(items[index], grid, signal, expected)
          signal.throwIfAborted()
          expected ??= result
          save((list) => {
            const next = list.slice()
            next[index] = result
            return next
          })
        } catch (e) {
          if (signal.aborted) return
          if (e instanceof UnavailablePhoto) {
            setSkipped((indices) => new Set(indices).add(index))
            continue
          }
          fail('Photo ' + (index + 1) + ' · ' + explain(e))
          break
        }
      }
    } finally {
      finish(task)
    }
  }

  return {
    results,
    total,
    completed: total - pending.length,
    remaining: pending.length,
    current,
    running: current !== null,
    stopping,
    cancelled,
    unavailable: pending.filter((index) => skipped.has(index)),
    error,
    run,
    stop,
  }
}

export type LocalPair = ReturnType<typeof useLocalPair>
