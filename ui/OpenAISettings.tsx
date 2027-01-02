import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { Check, CheckCircle2, ExternalLink, KeyRound, LockKeyhole, Plug, ScanEye } from 'lucide-react'
import { api, ApiError } from './api'
import { Dialog, Notice, Spinner } from './kit'
import { decodeBase64, portable } from './portable'

export const OpenAISettings = createContext<() => void>(() => {})
export function OpenAIButton({
  header = false,
  connected = false,
}: {
  header?: boolean
  connected?: boolean
}) {
  const open = useContext(OpenAISettings)
  const label = connected ? 'OpenAI settings' : 'Connect OpenAI'
  return (
    <button
      type="button"
      className={header ? 'oa-trigger' : 'text-btn oa-inline'}
      data-active={connected}
      aria-label={label}
      title={label}
      onClick={open}
    >
      {connected ? <CheckCircle2 /> : <Plug />}
      <span>{connected ? 'OpenAI' : 'Connect OpenAI'}</span>
    </button>
  )
}

type Connection = { source: 'session' | 'server' | 'none'; revision: number }
const path = '/api/openai/connection'

async function sendKey(input: HTMLInputElement) {
  // Never put the secret in React state, a form submission, a URL or a request log.
  const bytes = new TextEncoder().encode(input.value.trim())
  input.value = ''
  if (bytes.length > 318 || bytes.length < 20) {
    bytes.fill(0)
    throw new ApiError(
      422,
      bytes.length > 318
        ? 'For longer keys use Start Sightline Astra.cmd.'
        : 'Paste the complete project key.',
    )
  }
  let sealed: ArrayBuffer
  try {
    const { spki } = await api<{ spki: string }>('/api/openai/prepare', 'POST')
    const publicKey = await crypto.subtle.importKey(
      'spki',
      decodeBase64(spki),
      { name: 'RSA-OAEP', hash: 'SHA-256' },
      false,
      ['encrypt'],
    )
    sealed = await crypto.subtle.encrypt({ name: 'RSA-OAEP' }, publicKey, bytes)
  } finally {
    bytes.fill(0)
  }
  return api<Connection>(path, 'POST', sealed)
}

type Props = { close: () => void; update: (connected: boolean) => void }

export function ConnectionDialog({ close, update }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [status, setStatus] = useState<Connection>()
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const local =
    !portable && ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) && !!crypto.subtle
  const connected = status && status.source !== 'none'

  useEffect(() => {
    if (!local) return
    let live = true
    void api<Connection>(path)
      .then((s) => {
        if (live) {
          setStatus(s)
          update(s.source !== 'none')
        }
      })
      .catch(() => {
        if (live) setError('Cannot reach the local server. Restart Sightline and reload this page.')
      })
    return () => {
      live = false
    }
  }, [local, update])
  useEffect(() => {
    if (status?.source === 'none') input.current?.focus()
  }, [status])

  async function act(action: 'Connect' | 'Disconnect' | 'Check access') {
    if (busy || !status || !local) return
    setError('')
    setBusy(action)
    setChecked(false)
    try {
      if (action === 'Check access') {
        await api('/api/openai/check', 'POST')
        setChecked(true)
      } else {
        const s =
          action === 'Connect' ? await sendKey(input.current!) : await api<Connection>(path, 'DELETE')
        setStatus(s)
        update(s.source !== 'none')
      }
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.message
          : 'Could not reach the local server. Reopen this dialog to check your connection.',
      )
    } finally {
      setBusy('')
    }
  }
  function leave() {
    if (busy) return
    if (input.current) input.current.value = ''
    close()
  }

  return (
    <Dialog title={connected ? 'OpenAI settings' : 'Connect OpenAI'} close={leave} className="oa-dialog">
      <div className="dialog-body oa-body">
        <div className="oa-model">
          <ScanEye />
          <div>
            <h3>GPT-6.3 Astra</h3>
            <p>Shopper clips, photos and workspace videos</p>
          </div>
        </div>
        {!local ? (
          <>
            <h3>Open the installed app to connect</h3>
            <p>This preview keeps your work offline. It cannot accept API keys.</p>
            <ol>
              <li>
                In the Sightline folder, double-click <b>Start Sightline.cmd</b>.
              </li>
              <li>
                Choose <b>Connect OpenAI</b> at the top of the local dashboard.
              </li>
              <li>
                Paste your key in the masked field and choose <b>Connect</b>.
              </li>
            </ol>
          </>
        ) : connected ? (
          <>
            <div className="oa-status" role="status">
              <CheckCircle2 />
              <div>
                <b>
                  {checked
                    ? 'Astra model access confirmed'
                    : status.source === 'server'
                      ? 'Server key configured'
                      : 'Key connected for this session'}
                </b>
                <p>
                  {checked
                    ? 'OpenAI returned the model details. Billing and analysis permissions may still vary.'
                    : 'Choose Check access to request the model details from OpenAI. No images or video are sent.'}
                </p>
              </div>
            </div>
            <p>Each analysis needs your approval and may use paid API credits.</p>
            <p className="oa-note">
              {status.source === 'server'
                ? 'The server key is supplied by your environment. Disconnect disables it until the next server start.'
                : 'Disconnect removes the key from this Sightline session for all local tabs.'}{' '}
              Requests already sent can finish.
            </p>
          </>
        ) : status ? (
          <>
            <div className="oa-field">
              <div>
                <label htmlFor="oa-project">OpenAI project key</label>
                <a href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer">
                  Create a key <ExternalLink />
                </a>
              </div>
              <div className="oa-secret">
                <KeyRound />
                <input
                  ref={input}
                  type="password"
                  id="oa-project"
                  placeholder="Paste your API key"
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  autoCorrect="off"
                  data-1p-ignore="true"
                  data-lpignore="true"
                  disabled={!!busy}
                  aria-describedby="oa-privacy"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      void act('Connect')
                    }
                  }}
                />
              </div>
            </div>
            <div className="oa-security" id="oa-privacy">
              <LockKeyhole />
              <div>
                <b>For this session only</b>
                <p>
                  The key is encrypted before it goes to your local server. It stays in server memory
                  until you disconnect or stop Sightline. All local tabs share this connection.
                </p>
              </div>
            </div>
            <p>
              Connecting stays local. You approve each analysis before it uses{' '}
              <a
                href="https://platform.openai.com/settings/organization/billing/overview"
                target="_blank"
                rel="noreferrer"
              >
                API credits
              </a>
              .
            </p>
          </>
        ) : !error ? (
          <Spinner />
        ) : null}
        {error && <Notice tone="error">{error}</Notice>}
      </div>
      <footer className="dialog-footer oa-footer">
        {connected && (
          <button
            className="text-btn oa-remove"
            disabled={!!busy}
            onClick={() => void act('Disconnect')}
          >
            Disconnect
          </button>
        )}
        {connected && !checked && (
          <button className="btn" disabled={!!busy} onClick={() => void act('Check access')}>
            {busy === 'Check access' && <Spinner />} Check access
          </button>
        )}
        {status && !connected && (
          <button className="btn" disabled={!!busy} onClick={leave}>
            Cancel
          </button>
        )}
        {status && !connected ? (
          <button className="btn primary" disabled={!!busy} onClick={() => void act('Connect')}>
            {busy ? <Spinner /> : <Plug />} Connect
          </button>
        ) : (
          <button className="btn primary" disabled={!!busy} onClick={leave}>
            <Check /> Done
          </button>
        )}
      </footer>
    </Dialog>
  )
}
