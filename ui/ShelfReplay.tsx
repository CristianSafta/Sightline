import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Download, ExternalLink, Layers, RotateCcw } from 'lucide-react'
import source from '../docs/shelf-scale.json'
import { checked } from './verifiedMedia'
import { downloadJson } from './portable'
import './shelfReplay.css'

type Interval = keyof typeof source.cases
const matrix = { NY: 'No handling visible', OY: 'One bag leaves the shelf' }
const clock = (ms: number) => (ms / 1000).toFixed(1) + ' s'
const captions: Record<Interval, string[]> = {
  visit: [
    'The blue bag is at the front.',
    'A hand reaches for the blue bag.',
    'The bag moves over the lip of the shelf.',
    'One bag is clear of the shelf. A second is still in the slot.',
    'A blue bag is still visible, further back.',
  ],
  earlier: Array(5).fill('No hand is visible at this slot.'),
}

function median(values: number[]) {
  const a = [...values].sort((a, b) => a - b)
  return (a[59] + a[60]) / 2
}
function Load({ interval }: { interval: Interval }) {
  const { scale } = source.cases[interval]
  const [before, after] = scale.grams.map(median)
  const format = (v: number) => v.toFixed(1) + ' g'
  const diff = (v: number) => (v < 0 ? '−' : '+') + format(Math.abs(v))
  return (
    <section className="sr-load" aria-label="Shelf scale check">
      <div className="sh-line">
        <div className="sh-kicker">Shelf scale · Plate 10</div>
        <strong>{diff(scale.delta)}</strong>
      </div>
      <div className="sr-levels">
        <div>
          <small>Earlier median</small>
          <b>{format(before)}</b>
        </div>
        <ArrowRight />
        <div>
          <small>Later median</small>
          <b>{format(after)}</b>
        </div>
      </div>
      <p>
        {interval === 'visit'
          ? 'The catalogue lists 110 g per blue bag. The drop is close to one bag. A scale alone can’t tell us which bag moved.'
          : 'The change here is less than a gram. The slot looks undisturbed. A steady load alone cannot rule out contact.'}
      </p>
      <details>
        <summary>Check the measurements</summary>
        <p>
          Gondola 3, shelf 5. Each median uses 120 samples over two seconds. The first window starts{' '}
          {scale.starts[0]} s after the recorded case start, the next at {scale.starts[1]} s. Across the
          12 plates the sum of median changes is {diff(scale.shelf)}.
        </p>
        <div className="sr-plates" aria-label="Change by plate">
          {scale.changes.map((d, i) => (
            <span key={i} data-slot={i === 9}>
              <small>Plate {i + 1}</small>
              {diff(d)}
            </span>
          ))}
        </div>
        <p>
          The clocks differ. In this recording the weight drops about two seconds before the camera shows
          the bag clear. These windows compare stable loads on either side. They cannot time a frame.
        </p>
      </details>
    </section>
  )
}

function Case({
  interval,
  five,
  select,
  retry,
}: {
  interval: Interval
  five: boolean
  select: (m: boolean) => void
  retry: () => void
}) {
  const { pictures, pair, sequence } = source.cases[interval]
  const [frames, show] = useState<string[]>([])
  const [failed, fail] = useState(false)
  const allButton = useRef<HTMLButtonElement>(null)
  const [active, choose] = useState(3)
  useEffect(() => {
    const task = new AbortController()
    const owned: string[] = []
    async function prepare() {
      try {
        const blobs = await Promise.all(pictures.map((row) => checked(row, task.signal)))
        task.signal.throwIfAborted()
        for (const blob of blobs) owned.push(URL.createObjectURL(blob))
        await Promise.all(
          owned.map(async (url) => {
            const img = new Image()
            img.src = url
            await img.decode()
            if (img.naturalWidth !== 640 || img.naturalHeight !== 360) throw Error('Wrong dimensions')
          }),
        )
        task.signal.throwIfAborted()
        show([...owned])
      } catch {
        if (!task.signal.aborted) fail(true)
      }
    }
    void prepare()
    return () => {
      task.abort()
      for (const url of owned) URL.revokeObjectURL(url)
    }
  }, [pictures])
  if (failed)
    return (
      <div className="sh-sheet sr-status" role="alert">
        The five pictures could not be verified. Reopen the complete demo or try again.
        <button className="btn" onClick={retry}>
          <RotateCcw /> Retry pictures
        </button>
      </div>
    )
  if (!frames.length)
    return (
      <div role="status" className="sh-sheet sr-status">
        Checking the five original crops…
      </div>
    )
  const answer = five ? sequence : pair
  const stamp = (i: number) => <span className="sr-stamp">{clock(pictures[i].ms)}</span>
  const change = (on: boolean) => {
    choose(3)
    select(on)
  }
  return (
    <div className="sr-layout">
      <article className="sh-sheet sr-film" data-view={five ? 'five' : 'two'}>
        <div className="sr-controls">
          <div className="sh-choices" role="group" aria-label="Pictures shown to Astra">
            <button aria-pressed={!five} onClick={() => change(false)}>
              First and last
            </button>
            <button ref={allButton} aria-pressed={five} onClick={() => change(true)}>
              All five
            </button>
          </div>
          <small>Camera 9 · {clock(pictures[4].ms - pictures[0].ms)} apart</small>
        </div>
        {five ? (
          <>
            <div className="sr-main">
              <img src={frames[active]} alt={captions[interval][active]} />
              {stamp(active)}
            </div>
            <div className="sr-rail" role="group" aria-label="Movement pictures">
              {pictures.map(({ ms }, i) => (
                <button
                  key={i}
                  aria-label={'Picture ' + (i + 1) + ' at ' + clock(ms)}
                  aria-pressed={i === active}
                  onClick={() => choose(i)}
                >
                  <img src={frames[i]} alt="" />
                  <small>{clock(ms)}</small>
                </button>
              ))}
            </div>
            <p aria-live="polite">{captions[interval][active]}</p>
          </>
        ) : (
          <>
            <div className="sr-ends">
              {[0, 4].map((i) => (
                <figure key={i}>
                  <div className="sr-main">
                    <img src={frames[i]} alt={captions[interval][i]} />
                    {stamp(i)}
                  </div>
                  <figcaption>{i === 0 ? 'First picture' : 'Last picture'}</figcaption>
                </figure>
              ))}
            </div>
            <p>
              A blue bag is visible between the dark bag and the red tube in both pictures. Can you tell
              if anyone took one?
            </p>
            <button
              className="btn primary"
              onClick={() => {
                allButton.current?.focus()
                change(true)
              }}
            >
              Show the middle pictures <ArrowRight />
            </button>
          </>
        )}
      </article>
      <aside className="sh-sheet sr-result">
        <section aria-live="polite" className="sr-reply">
          <div className="sh-kicker">Astra · Recorded answer · {five ? '5 pictures' : '2 pictures'}</div>
          <h3>{matrix[answer as keyof typeof matrix]}</h3>
          <p>
            {five && interval === 'visit'
              ? 'A blue bag leaves the slot. Another stays visible. There’s no return in these pictures.'
              : five
                ? 'No hand appears at this slot in any of the five pictures.'
                : 'The two pictures show no hand at this slot. They leave the time between them unresolved.'}
          </p>
          <div className="sr-code">
            <b className="mono">{answer}</b>
            <span>Blue bag still visible at the end</span>
          </div>
        </section>
        <Load interval={interval} />
      </aside>
    </div>
  )
}

export function ShelfReplay() {
  const [interval, pick] = useState<Interval>('visit')
  const [five, select] = useState(false)
  const [attempt, reset] = useState(0)
  return (
    <section className="sr-study">
      <div className="sr-heading">
        <div>
          <div className="sh-kicker">AiFi Nano Store · One staged visit</div>
          <h2>Did a bag leave the shelf?</h2>
        </div>
        <div className="sh-choices" role="group" aria-label="Store interval">
          <button aria-pressed={interval === 'visit'} onClick={() => pick('visit')}>
            Visit
          </button>
          <button aria-pressed={interval === 'earlier'} onClick={() => pick('earlier')}>
            Earlier interval
          </button>
        </div>
      </div>
      <Case
        key={interval + attempt}
        interval={interval}
        five={five}
        select={select}
        retry={() => reset((n) => n + 1)}
      />
      <div className="sr-footer">
        <p>
          One selected example. The scale and camera have separate clocks. No eye direction, identity or
          purchase is measured.
        </p>
        <button className="text-btn" onClick={() => downloadJson(source, 'Sightline-shelf-scale.json')}>
          <Download /> Study data
        </button>
      </div>
      <details className="sh-sheet sr-method">
        <summary>
          <Layers /> How we checked the readings
        </summary>
        <p>
          We chose this example after viewing the recording and sensor data. Four fresh GPT-6.3 Astra
          sessions in Codex each saw one set of cropped pictures, with the same question. The readers saw
          no weights, other replies or timestamps. The earlier interval uses the same gaps between
          pictures. A missing hand in two pictures cannot establish that nothing happened.
        </p>
        <pre>{source.prompt}</pre>
        <p>
          BASELINE-13, camera 9. The video clock starts at zero. We used{' '}
          <a href={source.originSource} target="_blank" rel="noreferrer">
            the CMU team’s case start
          </a>{' '}
          to describe the scale windows. The selected weight sensor corresponds to Chex Mix Traditional
          in the published product table. Other loads, substitutions or restocking can give similar
          changes.
        </p>
        <p>
          {source.credit}{' '}
          <a href={source.source} target="_blank" rel="noreferrer">
            Source files <ExternalLink size={12} />
          </a>{' '}
          ·{' '}
          <a href={source.license} target="_blank" rel="noreferrer">
            Licence
          </a>
        </p>
      </details>
    </section>
  )
}
