import { useImperativeHandle, useLayoutEffect, useRef, type ComponentPropsWithRef } from 'react'

type Props = ComponentPropsWithRef<'video'> & { src: string }

// A fast local or offline video can fire metadata and error events while
// Suspense still holds the detached element. Start it after React commits the
// player and its handlers. Keep the same playback position across rerenders.
export function MountedVideo({ src, ref, ...props }: Props) {
  const video = useRef<HTMLVideoElement>(null)
  useImperativeHandle(ref, () => video.current!, [])
  useLayoutEffect(() => {
    const element = video.current!
    if (element.getAttribute('src') !== src) element.src = src
  }, [src])
  return <video {...props} ref={video} />
}
