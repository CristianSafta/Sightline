import { useEffect, useRef, useState } from 'react'
import { seconds } from '../utils'
import { playbackTime, verbs, videoPath, type Finding, type Visit } from './data'

type Props = {
  visit: Visit
  item: Finding
  current: number
  jump: (event: Finding, at: number) => void
}

// Use one decoder for the current observation. The main player's clock never
// moves while we seek for thumbnails, and changing the model releases the decoder.
export function EvidenceFrames({ visit, item, current, jump }: Props) {
  const row = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const cells = row.current?.querySelectorAll('canvas')
    if (!cells?.length) return
    const decoder = document.createElement('video')
    decoder.muted = true
    decoder.playsInline = true
    decoder.preload = 'auto'
    let index = 0
    const stop = () => {
      decoder.onloadedmetadata = decoder.onseeked = decoder.onerror = null
      decoder.removeAttribute('src')
      decoder.load()
    }
    const unavailable = () => {
      stop()
      setFailed(true)
    }
    function advance() {
      if (index === item.evidence_ms.length) return stop()
      decoder.currentTime = playbackTime(item.evidence_ms[index], visit.duration_ms)
    }
    decoder.onloadedmetadata = advance
    decoder.onseeked = () => {
      const cell = cells[index]
      const ctx = cell.getContext('2d')
      if (!ctx || !decoder.videoWidth || !decoder.videoHeight) return unavailable()
      const ratio = Math.min(cell.width / decoder.videoWidth, cell.height / decoder.videoHeight)
      const width = decoder.videoWidth * ratio
      const height = decoder.videoHeight * ratio
      ctx.drawImage(decoder, (cell.width - width) / 2, (cell.height - height) / 2, width, height)
      cell.dataset.ready = 'true'
      index++
      advance()
    }
    decoder.onerror = unavailable
    decoder.src = videoPath(visit.media_id)
    return stop
  }, [item, visit])
  return (
    <div className="sl-evidence">
      <div className="sl-line">
        <strong>
          {verbs[item.kind]}
          {item.product && ' · ' + item.product}
        </strong>
        <small>Evidence frames</small>
      </div>
      <div className="sl-frames" ref={row} role="group" aria-label="Evidence frames">
        {item.evidence_ms.map((ms) => (
          <button
            key={ms}
            onClick={() => jump(item, ms)}
            aria-pressed={ms === current}
            aria-label={'Evidence at ' + seconds(ms, 2)}
          >
            {!failed && <canvas aria-hidden width={224} height={126} />}
            <span>{seconds(ms, 2)}</span>
          </button>
        ))}
      </div>
      <p>{item.detail}</p>
    </div>
  )
}
