import { useEffect, useRef } from 'react'
import { exampleFile, portable } from './portable'
import type { Route } from './shelfChange'

export function reveal(node: HTMLElement | null) {
  if (!node) return
  const box = node.getBoundingClientRect()
  if (box.top < 8 || box.bottom > window.innerHeight - 8) node.scrollIntoView({ block: 'center' })
}

export async function exampleClip(route: Route | 'cycle', signal: AbortSignal) {
  const path = '/api/interactions/route-' + route + '.mp4'
  const name = 'example.mp4'
  let file: File
  if (portable) {
    file = await exampleFile(path, name, signal)
  } else {
    const response = await fetch(path, {
      signal,
      mode: 'same-origin',
      credentials: 'omit',
      redirect: 'error',
    })
    if (!response.ok || !response.headers.get('Content-Type')?.startsWith('video/mp4')) {
      throw new Error('Could not load the sample. Reopen Sightline and try again.')
    }
    file = new File([await response.blob()], name, { type: 'video/mp4' })
  }

  signal.throwIfAborted()
  return file
}

export function LocalImage({
  png,
  alt = '',
  onReady,
  onFailure,
}: {
  png: Blob
  alt?: string
  onReady?: () => void
  onFailure?: () => void
}) {
  const img = useRef<HTMLImageElement>(null)
  useEffect(() => {
    const url = URL.createObjectURL(png)
    const element = img.current!
    element.src = url
    return () => {
      element.removeAttribute('src')
      URL.revokeObjectURL(url)
    }
  }, [png])
  return <img ref={img} alt={alt} draggable={false} onLoad={onReady} onError={onFailure} />
}
