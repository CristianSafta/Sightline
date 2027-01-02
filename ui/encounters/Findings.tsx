import { useEffect, useRef } from 'react'
import {
  ArrowRight,
  Box,
  Check,
  ChevronRight,
  CircleAlert,
  Clock3,
  Hand,
  Layers,
  ScanEye,
  ScanLine,
  ShoppingBasket,
} from 'lucide-react'
import { seconds } from '../utils'
import { categories, groupItems, verbs, type Finding, type Provider, type Reading } from './data'

type Jump = (event: Finding, at?: number) => void
type Details = { events: Finding[] | null; provider: Provider; jump: Jump }

function Missing({ provider, localName }: { provider: Provider; localName: string }) {
  return (
    <div className="sl-null">
      <span>—</span>
      <p>
        {provider === 'local'
          ? `${localName} estimates attention only. Action and product fields are blank in this view.`
          : 'No verified action reading is available for this run.'}
      </p>
    </div>
  )
}

const iconFor = (e: Finding) =>
  e.kind === 'basket'
    ? ShoppingBasket
    : e.kind === 'inspect' || e.kind === 'compare'
      ? ScanEye
      : e.kind === 'attempt' || e.kind === 'obstruction' || e.kind === 'drop'
        ? CircleAlert
        : e.kind === 'lift' || e.kind === 'return' || e.kind === 'held'
          ? Box
          : e.kind === 'gap' || e.kind === 'misplaced'
            ? Layers
            : Hand

export function Timeline({
  events,
  provider,
  localName,
  jump,
  selected,
}: Details & { localName: string; selected?: Finding }) {
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!selected || !list.current) return
    const row = list.current.querySelector<HTMLElement>('[data-on="true"]')
    if (!row) return
    const bounds = list.current.getBoundingClientRect()
    const item = row.getBoundingClientRect()
    if (item.top < bounds.top || item.bottom > bounds.bottom) {
      list.current.scrollTop += item.top - bounds.top - 8
    }
  }, [selected])
  // Summarize only visible endings. Never infer a choice from a pickup or
  // assign a final outcome after a later interaction with the same product.
  const conclusions = groupItems(events)
    .map((group) => group[group.length - 1])
    .filter((e) => ['held', 'basket', 'return', 'misplaced', 'other'].includes(e.kind))
  return (
    <section className="sl-card sl-timeline" aria-label="Shopper actions">
      <div className="sl-line">
        <h2>
          <Clock3 />
          Key moments
        </h2>
        <span className="sl-chip">{events === null ? '—' : events.length}</span>
      </div>
      {!!events && events.length > 4 && conclusions.length > 0 && conclusions.length <= 2 && (
        <div className="sl-conclusions">
          {conclusions.map((event) => (
            <button
              key={event.product}
              title={'Show evidence at ' + seconds(event.ms, 2)}
              onClick={() => jump(event)}
            >
              <span>{event.kind === 'other' ? 'After contact' : verbs[event.kind]}</span>
              <strong>{event.product}</strong>
              <ChevronRight />
            </button>
          ))}
        </div>
      )}
      {events === null ? (
        <Missing provider={provider} localName={localName} />
      ) : events.length === 0 ? (
        <div className="sl-null">
          <ScanLine size={28} />
          <p>Astra found no clear interaction in the frames it reviewed. Brief actions can be missed.</p>
        </div>
      ) : (
        <div className="sl-scroll">
          <div ref={list}>
            {events.map((e, i) => {
              const Icon = iconFor(e)
              const current = selected === e
              return (
                <div key={i} className="sl-event" data-on={current}>
                  <button className="sl-event-main" onClick={() => jump(e)} aria-pressed={current}>
                    <span className="sl-event-icon">
                      <Icon />
                    </span>
                    <span>
                      <b>{verbs[e.kind]}</b>
                      {e.product && <span className="sl-event-product">{e.product}</span>}
                    </span>
                    <time>{seconds(e.ms, 2)}</time>
                  </button>
                  <div
                    className="sl-event-text"
                    data-summary={!!e.product && e.kind !== 'other' && events.length > 7 && !current}
                  >
                    <p>{e.detail}</p>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}
    </section>
  )
}

export function Insights({ events, jump }: Omit<Details, 'provider'>) {
  const items = groupItems(events)
  const pathNotes = new Set(items.flat().filter((e) => e.kind === 'other'))
  const blank = events === null
  const observed = events ?? []
  const obstacles = observed.filter((e) => e.kind === 'attempt')
  return (
    <div className="sl-insights">
      <section className="sl-card sl-products">
        <h2>
          <Box />
          Product paths
        </h2>
        {blank ? (
          <div className="sl-null">
            <span>—</span>
          </div>
        ) : items.length === 0 ? (
          <p>No product could be followed by name.</p>
        ) : (
          <div className="sl-paths">
            {items.map((group, i) => (
              <div className="sl-product" key={i}>
                <strong>{group[0].product}</strong>
                <div>
                  {group.map((e, n) => (
                    <span key={n} className={e.kind === 'other' ? 'sl-after-touch' : undefined}>
                      {n > 0 && <ChevronRight />}
                      <button onClick={() => jump(e)} title={e.detail}>
                        {e.kind === 'other' ? e.detail : verbs[e.kind]}
                        <small>{seconds(e.ms, 2)}</small>
                      </button>
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
        {events && (
          <p className="sl-help">
            Grouped by the model’s description. Similar packages can be confused. A pickup does not
            establish a purchase.
          </p>
        )}
      </section>
      <section className="sl-card sl-notes">
        <h2>
          <Layers />
          Other observations
        </h2>
        {categories.map(({ name, kinds }) => {
          const matches = observed.filter((e) => !pathNotes.has(e) && kinds.some((k) => e.kind === k))
          return (
            <div className="sl-category" key={name}>
              <div className="sl-line">
                <h3>{name}</h3>
                <span>{blank ? '—' : matches.length || 'None seen'}</span>
              </div>
              {obstacles.length > 1 && kinds.some((k) => k === 'attempt') && (
                <strong className="sl-signal">{obstacles.length} separate short reaches</strong>
              )}
              {matches.map((e, i) => (
                <button className="sl-note" key={i} onClick={() => jump(e)}>
                  <span>{e.detail}</span>
                  <time>
                    {seconds(e.ms, 2)}
                    <ArrowRight />
                  </time>
                </button>
              ))}
            </div>
          )
        })}
        {blank && <p className="sl-help">— means this part of the visit was not assessed.</p>}
        {events && <p className="sl-help">“None seen” applies only to the frames Astra reviewed.</p>}
      </section>
    </div>
  )
}

export function Strip({
  reading,
  map,
  localName,
}: {
  reading: Reading
  map: Reading
  localName: string
}) {
  const events = reading.events
  const lifts = events?.filter((e) => e.kind === 'lift')
  const returns = events?.filter((e) => e.kind === 'return' || e.kind === 'misplaced')
  const held = events?.filter((e) => e.kind === 'held')
  const ending = held?.length
    ? held.map((e) => e.product || 'Item').join(', ')
    : events?.some((e) => e.kind === 'basket')
      ? 'Placed in basket'
      : events
        ? 'No hold confirmed'
        : '—'
  const attention = map.gaze.filter((s) => s.state === 'target').length
  return (
    <div className="sl-strip">
      <div>
        <span>{map === reading ? 'Gaze mapped' : localName + ' mapped'}</span>
        <strong>{map.gaze.length ? attention + ' / ' + map.gaze.length : '—'}</strong>
      </div>
      <div>
        <span>Pickups</span>
        <strong>{lifts?.length ?? '—'}</strong>
      </div>
      <div>
        <span>Put-backs</span>
        <strong>{returns?.length ?? '—'}</strong>
      </div>
      <div>
        <span>{!events ? 'At the end' : held?.length ? 'Held at the end' : 'Visible outcome'}</span>
        <strong>{ending}</strong>
      </div>
    </div>
  )
}

function VideoCoverage({ reading, duration }: { reading: Reading; duration: number }) {
  const video = reading.video
  if (!video) return null
  // Keep each mark on the playback clock. One line per distinct full frame
  // avoids making a repeated read look like more time was covered.
  const marks = video.full_ms.map((ms) => 'M' + ms + ' 0v1').join('')
  const missing = video.gaze_ms.filter((ms) => ms === null).length
  const exact = video.density === 'every'
  const dense = reading.gaze.length > 32
  return (
    <figure className="sl-coverage" aria-label="Astra video coverage">
      <span>Full frames</span>
      <svg
        viewBox={'0 0 ' + duration + ' 1'}
        preserveAspectRatio="none"
        role="img"
        aria-label={video.full_ms.length + ' distinct full frames in ' + seconds(duration)}
      >
        <path d={marks} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      {!!reading.gaze.length && (
        <>
          <span>Gaze checks</span>
          <div
            className="sl-coverage-checks"
            data-dense={dense}
            role="img"
            aria-label={
              reading.gaze.length -
              missing +
              ' of ' +
              reading.gaze.length +
              (exact ? ' gaze checks have an exact frame' : ' gaze checks have a frame within 125 ms')
            }
          >
            {reading.gaze.map(({ ms }, i) => {
              const seen = video.gaze_ms[i]
              return (
                <i
                  key={ms}
                  data-missing={seen === null}
                  title={
                    seconds(ms, 2) +
                    (seen === null ? ' · No matching full frame' : ' · Frame at ' + seconds(seen, 2))
                  }
                  style={{
                    left: (100 * ms) / duration + '%',
                    width: dense
                      ? (100 * ((reading.gaze[i + 1]?.ms ?? duration) - ms)) / duration + '%'
                      : undefined,
                  }}
                />
              )
            })}
          </div>
        </>
      )}
      <div className="sl-coverage-clock">
        <time>0s</time>
        <time>{seconds(duration)}</time>
      </div>
      <figcaption>
        {video.full_ms.length} of {Math.round((duration * 12) / 1000)} playback frames verified. Each
        line marks one time the video reader returned a full frame.
        {!!reading.gaze.length &&
          (dense ? ' The lower strip shows gaze coverage.' : ' Dots show the requested gaze times.')}
        {!!reading.gaze.length &&
          missing > 0 &&
          (dense ? ' Gaps indicate missing evidence.' : ' Hollow dots have no matching frame.')}
      </figcaption>
    </figure>
  )
}

export function Legend({
  localName,
  reading,
  everyFrame,
  astraEveryFrame,
  duration,
  example,
  provider,
  combined,
}: {
  reading: Reading
  localName: string
  everyFrame: boolean
  astraEveryFrame: boolean
  duration: number
  example?: string
  provider: Provider
  combined?: boolean
}) {
  const video = reading.video
  return (
    <details className="sl-audit">
      <summary>How this report was made</summary>
      <div>
        <p>
          <Check />
          {reading.model} · {reading.version}
          {reading.device ? ' · ' + reading.device : ''}
        </p>
        {combined && (
          <p>
            The map shows {localName} estimates. The action timeline comes from Astra. The saved results
            keep their sources separate.
          </p>
        )}
        {provider === 'local' || combined ? (
          <p>
            A detector finds a single head. {localName} estimates the likely target in each image. Weak
            or ambiguous estimates stay off the map. It can rely on head pose and scene context even when
            the eyes are hard to see.
          </p>
        ) : null}
        {provider === 'astra' && (
          <>
            {['encounter-video-v4', 'encounter-video-v3', 'encounter-stills-v2'].includes(
              reading.version,
            ) && (
              <p>
                Astra checks eye direction first. When eye detail is insufficient, it can infer one
                likely region from head pose, body orientation and the scene. Inferred points appear in
                amber in Moment view. The heatmap filter leaves the saved readings, totals and shelf
                projections unchanged.
              </p>
            )}
            {['encounter-video-v2', 'encounter-video-v1', 'encounter-stills-v1'].includes(
              reading.version,
            ) && <p>This earlier run required visible eye and head direction to place a gaze point.</p>}
            {video ? (
              <>
                <p>
                  {astraEveryFrame
                    ? 'Sightline asked Astra to read every frame of the silent video at 12 fps.'
                    : 'Astra received the full silent video and used adaptive sampling.'}{' '}
                  OpenAI confirmed {video.full_ms.length} distinct full-frame timestamps across{' '}
                  {video.reads} video read {video.reads === 1 ? 'request' : 'requests'}. Each action
                  links to those frames. Check the pictures to see whether the label fits.
                </p>
                <VideoCoverage reading={reading} duration={duration} />
                {reading.gaze.length > 0 && (
                  <p>
                    {video.gaze_ms.filter((ms) => ms !== null).length} of {video.gaze_ms.length} gaze
                    samples had{' '}
                    {video.density === 'every'
                      ? 'an exact full-frame match.'
                      : 'a full frame within 125 ms of the requested time. Moment view shows the nearest confirmed frame.'}{' '}
                    Missing frames count as unclear.
                  </p>
                )}
                <p>
                  {video.remote_deleted
                    ? 'OpenAI confirmed deletion of the uploaded MP4.'
                    : 'OpenAI did not confirm deletion of the uploaded MP4. Sightline requested a one-hour expiry.'}
                </p>
              </>
            ) : (
              <p>
                {example === 'codex'
                  ? 'Saved readings from separate Astra sessions in Codex using the same frame packets as the app. No live API call was made for this example.'
                  : example === 'reference'
                    ? 'Scripted reference data for this example.'
                    : 'The local server sent selected stills to the OpenAI API.'}{' '}
                Astra estimates gaze from 12 shuffled pictures. For actions it reviews 12 detailed
                pictures in time order. On longer clips, Astra chooses them from motion and evenly spaced
                previews. Only observations with valid frame references appear.
                {reading.action_frames_ms && (
                  <span className="sl-action-clock">
                    Action review times ·{' '}
                    {reading.action_frames_ms.map((ms) => seconds(ms, 2)).join(' · ')}
                  </span>
                )}
              </p>
            )}
            {reading.requests > 0 && (
              <p>
                {video
                  ? reading.requests +
                    (reading.requests === 1 ? ' API request' : ' API requests · 1 upload')
                  : reading.requests +
                    ' API requests · ' +
                    reading.frames +
                    ' pictures including repeats'}{' '}
                ·{' '}
                {reading.cost_usd === null
                  ? 'Cost unavailable'
                  : 'Estimated $' + reading.cost_usd.toFixed(4) + ' before credits'}
              </p>
            )}
          </>
        )}
        <p>
          {everyFrame
            ? localName +
              ' checks every frame of the silent 12 fps copy independently. The heatmap scales each point by 12 divided by the total frame count. This keeps the same color scale as the 12-sample view.'
            : !combined && video && reading.gaze.length > 12
              ? `The heatmap uses ${reading.gaze.length} scheduled gaze checks. Each point is weighted by 12 divided by the number of checks to keep the color scale comparable.`
              : !combined && !reading.gaze.length
                ? 'No gaze samples were available for the heatmap.'
                : 'The heatmap uses 12 evenly spaced moments. One sample produces a cool spot. Three overlapping samples can produce red.'}{' '}
          Unclear and offscreen estimates stay off the map. Color shows overlap, not confidence or exact
          viewing time.
        </p>
        <p>
          All locations are in the camera image. Products can move. Neither model measures eye fixations
          or establishes what someone intended to buy.
        </p>
      </div>
    </details>
  )
}
