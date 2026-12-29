import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { AlertCircle, Check, ChevronDown, LoaderCircle, X } from 'lucide-react'

export function Dialog({
  title,
  close,
  children,
  wide = false,
  className = '',
}: {
  title: string
  close: () => void
  children: ReactNode
  wide?: boolean
  className?: string
}) {
  const element = useRef<HTMLDialogElement>(null)
  const id = useId()
  // Close while still connected, so the browser can restore focus to the opener.
  useLayoutEffect(() => {
    const d = element.current!
    // Avoid advancing a study behind a modal while the operator is reading.
    document.querySelectorAll('video').forEach((v) => {
      if (!d.contains(v)) v.pause()
    })
    d.showModal()
    return () => d.close()
  }, [])
  return (
    <dialog
      className={`${wide ? 'wide' : ''} ${className}`}
      ref={element}
      onCancel={(e) => {
        e.stopPropagation()
        e.preventDefault()
        close()
      }}
      aria-labelledby={id}
      onClick={(e) => {
        if (e.target === element.current) {
          const b = element.current.getBoundingClientRect()
          if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
            close()
        }
      }}
    >
      <header className="dialog-head">
        <h2 id={id}>{title}</h2>
        <button className="icon" aria-label="Close dialog" onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  )
}

export function Menu({
  label,
  children,
  iconOnly = false,
  text,
  active = false,
  style = '',
}: {
  label: ReactNode
  children: ReactNode
  iconOnly?: boolean
  text: string
  active?: boolean
  style?: string
}) {
  const [open, set] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    if (!open) return
    const panel = ref.current?.querySelector<HTMLElement>('.popover')
    if (!panel) return
    const align = () => {
      panel.style.translate = ''
      const { left, right } = panel.getBoundingClientRect()
      const shift = Math.max(10 - left, Math.min(0, document.documentElement.clientWidth - 10 - right))
      if (shift) panel.style.translate = shift + 'px'
    }
    align()
    const sizes = new ResizeObserver(align)
    sizes.observe(panel)
    window.addEventListener('resize', align)
    return () => {
      sizes.disconnect()
      window.removeEventListener('resize', align)
    }
  }, [open])
  useEffect(() => {
    if (!open) return
    const click = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) set(false)
    }
    const esc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        set(false)
        ref.current?.querySelector('button')?.focus()
      }
    }
    document.addEventListener('pointerdown', click)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('pointerdown', click)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  return (
    <div
      className={'menu ' + style}
      ref={ref}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) set(false)
      }}
    >
      <button
        className={(iconOnly ? 'icon' : 'btn') + (active ? ' active' : '')}
        aria-label={text}
        aria-expanded={open}
        onClick={() => set(!open)}
      >
        {label}
        {!iconOnly && <ChevronDown size={14} />}
      </button>
      {open && (
        <div
          className="popover"
          onClick={(e) => {
            if ((e.target as HTMLElement).closest('a,button')) set(false)
          }}
        >
          {children}
        </div>
      )}
    </div>
  )
}
export function reveal(element: HTMLElement | null) {
  if (!element) return
  element.focus({ preventScroll: true })
  element.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' })
}
export function Notice({
  children,
  tone = 'info',
  bringIntoView = false,
}: {
  children: ReactNode
  tone?: 'error' | 'good' | 'info' | 'warn'
  bringIntoView?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (bringIntoView) reveal(ref.current)
  }, [bringIntoView])
  return (
    <div
      ref={ref}
      tabIndex={bringIntoView ? -1 : undefined}
      className={'notice ' + tone}
      role={tone === 'error' ? 'alert' : 'status'}
    >
      {tone === 'good' ? <Check /> : <AlertCircle />}
      <div>{children}</div>
    </div>
  )
}
export function Spinner({ label }: { label?: string }) {
  return (
    <span className="spinner">
      <LoaderCircle className="spin" />
      {label}
    </span>
  )
}
export function Confirm({
  title,
  explain,
  action,
  onClose,
  onAccept,
}: {
  title: string
  explain: string
  action: string
  onClose: () => void
  onAccept: () => Promise<void>
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return (
    <Dialog
      title={title}
      close={() => {
        if (!busy) onClose()
      }}
    >
      <div className="dialog-body">
        <p>{explain}</p>
        {error && <Notice tone="error">{error}</Notice>}
      </div>
      <div className="dialog-footer">
        <button className="btn" disabled={busy} onClick={onClose}>
          Cancel
        </button>
        <button
          className="btn danger"
          disabled={busy}
          onClick={async () => {
            try {
              setBusy(true)
              await onAccept()
              onClose()
            } catch (e) {
              setError((e as Error).message)
            } finally {
              setBusy(false)
            }
          }}
        >
          {busy ? <Spinner /> : action}
        </button>
      </div>
    </Dialog>
  )
}
