import { useLayoutEffect, useRef, useState } from 'react'
import { ZoomIn, ZoomOut } from 'lucide-react'
import { LocalImage } from './clipMedia'
import { Dialog } from './kit'
import './visitRecheck.css'

// On a narrow screen, fitting the image to the dialog alone enlarges it
// very little. Keep the selected point in view as the picture expands.
export function VisitDetail({ png, close, index }: { png: Blob; close: () => void; index?: number }) {
  const description = index ? 'picture ' + index : 'opening'
  const ref = useRef<HTMLButtonElement>(null)
  const [point, center] = useState<{ x: number; y: number }>()
  useLayoutEffect(() => {
    const view = ref.current!
    if (point)
      view.scrollTo(
        point.x * view.scrollWidth - view.clientWidth / 2,
        point.y * view.scrollHeight - view.clientHeight / 2,
      )
  }, [point])
  return (
    <Dialog
      title={index ? 'Picture ' + index : 'Opening picture'}
      wide
      className="vw-zoom"
      close={close}
    >
      <button
        ref={ref}
        aria-label={
          point ? (index ? 'Fit ' + description : 'Fit opening picture') : 'Zoom in on ' + description
        }
        className="vw-zoom-picture"
        data-detail={!!point}
        onClick={(e) => {
          if (point) return center(undefined)
          const image = e.currentTarget.querySelector('img')!.getBoundingClientRect()
          if (!image.width || !image.height) return
          center(
            e.detail
              ? { x: (e.clientX - image.left) / image.width, y: (e.clientY - image.top) / image.height }
              : { x: 0.5, y: 0.5 },
          )
        }}
      >
        <LocalImage png={png} alt={'Enlarged ' + description} />
      </button>
      <small>
        {point ? (
          <>
            <ZoomOut /> Scroll to move. Select again to fit.
          </>
        ) : (
          <>
            <ZoomIn /> Select a detail to zoom in.
          </>
        )}
      </small>
    </Dialog>
  )
}
