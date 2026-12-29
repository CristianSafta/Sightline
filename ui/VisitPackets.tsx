import { useLayoutEffect, useRef, useState } from 'react'
import { Download } from 'lucide-react'
import { explain } from './api'
import { guideZIP, type ReviewGuide } from './visitReview'

export function VisitPackets({
  packets,
  ready,
  fail,
}: {
  packets: ReviewGuide[]
  ready: boolean
  fail: (message: string) => void
}) {
  const [permit, allow] = useState(false)
  const [busy, start] = useState(false)
  const active = useRef(true)
  useLayoutEffect(() => {
    active.current = true
    return () => {
      active.current = false
    }
  }, [])
  async function save(packet: ReviewGuide) {
    if (!ready || busy || !permit) return
    start(true)
    fail('')
    try {
      const bytes = await guideZIP(packet)
      if (!active.current) return
      const url = URL.createObjectURL(new Blob([new Uint8Array(bytes)], { type: 'application/zip' }))
      const link = document.createElement('a')
      link.download = 'Sightline-' + packet.part + '-' + packet.check + '.zip'
      link.href = url
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (e) {
      if (active.current) fail(explain(e))
    } finally {
      if (active.current) start(false)
    }
  }
  return (
    <>
      <label className="vw-consent">
        <input
          type="checkbox"
          disabled={!ready || busy}
          checked={permit}
          onChange={(e) => allow(e.target.checked)}
        />
        {packets.length === 1 && packets[0].part === 'look'
          ? 'I have permission to export this picture. It can show recognizable people.'
          : packets.length === 1
            ? 'I have permission to export these four pictures. They can show recognizable people.'
            : 'I have permission to export these five pictures. They can show recognizable people.'}
      </label>
      <div className="inline wrap">
        {packets.map((p) => (
          <button
            key={p.part}
            className="btn small-btn"
            disabled={!permit || busy || !ready}
            onClick={() => void save(p)}
          >
            <Download />
            {p.part === 'look' ? 'Look ZIP' : 'Hand ZIP'}
          </button>
        ))}
      </div>
    </>
  )
}
