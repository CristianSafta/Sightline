import { useEffect, useState } from 'react'
import { LocalImage } from './clipMedia'
import { type Proposal, selectedPreview } from './visitReview'

export function VisitStill({ strip, image, alt }: { strip: Proposal; image: Blob; alt: string }) {
  const [sharp, update] = useState<{ source: Blob; png: Blob }>()
  // Scrub with the small previews. Only reopen the decoder when the operator
  // stops moving, then upgrade the image at the same verified time.
  useEffect(() => {
    const c = new AbortController()
    const timer = window.setTimeout(() => {
      void selectedPreview(strip, image, c.signal)
        .then((png) => {
          if (!c.signal.aborted) update({ source: image, png })
        })
        .catch(() => {
          // The thumbnail remains available. Final review independently
          // requires decoding all five images in full before any export.
        })
    }, 150)
    return () => {
      window.clearTimeout(timer)
      c.abort()
    }
  }, [strip, image])

  return <LocalImage png={sharp?.source === image ? sharp.png : image} alt={alt} />
}
