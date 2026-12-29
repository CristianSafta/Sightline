import { useState, type CSSProperties } from 'react'
import { ArrowRight, Copy, ScanSearch, ZoomIn, ZoomOut } from 'lucide-react'
import { Original } from './CustomerPlayer'
import { episodeLink, fps, frameNote, products, sampleFrames, type Product } from './customer'
import { Dialog } from './kit'
import { contrastFor, cropAt, type SceneChange } from './oneFrame'
import './oneFrame.css'

const steps = ['Opening', 'Reach', 'Grip', 'Pull?', 'End']
export function OneFrame({ opening, target }: { opening: Product; target: Product }) {
  const [open, show] = useState(false)
  return (
    <>
      <button className="text-btn of-open" aria-haspopup="dialog" onClick={() => show(true)}>
        <ScanSearch size={16} /> Which picture changed the answer? <ArrowRight size={14} />
      </button>
      {open && <Difference opening={opening} target={target} close={() => show(false)} />}
    </>
  )
}

function Difference({
  opening,
  target,
  close,
}: {
  opening: Product
  target: Product
  close: () => void
}) {
  const [mode, change] = useState<SceneChange>('item')
  const [selected, select] = useState<number>()
  const [zoom, toggle] = useState(true)
  const { visits, different, changedIndex } = contrastFor(opening, target, mode)
  const item = mode === 'item'
  const index = selected ?? changedIndex
  const current = sampleFrames[index]
  const crop = cropAt(index, target)
  const style = zoom
    ? ({
        '--zoom': 1280 / crop.width,
        '--dx': 50 - (100 * crop.x) / 1280 + '%',
        '--dy': 50 - (100 * crop.y) / 720 + '%',
      } as CSSProperties)
    : undefined
  return (
    <Dialog title="One picture changes the answer" close={close} wide className="of-dialog">
      <div className="dialog-body of-main">
        <div className="of-head">
          <div className="sh-choices" role="group" aria-label="Change one picture">
            {(['item', 'look'] as const).map((m, i) => (
              <button
                key={m}
                aria-pressed={mode === m}
                onClick={() => {
                  change(m)
                  select(undefined)
                }}
              >
                {['Change the lift', 'Change the look'][i]}
              </button>
            ))}
          </div>
          <button className="text-btn" onClick={() => toggle(!zoom)}>
            {zoom ? <ZoomOut size={16} /> : <ZoomIn size={16} />}
            {zoom ? 'Full pictures' : 'Zoom in'}
          </button>
        </div>
        <div className="of-frames" role="group" aria-label="Compare the five inputs">
          {sampleFrames.map((n, i) => (
            <button
              key={n}
              aria-pressed={i === index}
              data-different={different[i]}
              aria-label={
                'Picture ' +
                (i + 1) +
                ', ' +
                steps[i] +
                ', ' +
                (different[i] ? 'different' : 'identical')
              }
              onClick={() => select(i)}
            >
              <span>{steps[i]}</span>
              <small>
                {different[i] ? <ScanSearch /> : <Copy />} {different[i] ? 'Changed' : 'Same'}
              </small>
            </button>
          ))}
        </div>
        <div className="of-inspect" aria-live="polite">
          <div className="of-lede">
            <b>
              Picture {index + 1} · {(current / fps).toFixed(2)} s
            </b>
            <span>{different[index] ? 'The only different picture' : 'Identical in both visits'}</span>
          </div>
          <div className="of-pair" style={style}>
            {visits.map(({ clip, views, answers }, side) => (
              <section key={side}>
                <div className="of-image">
                  <Original
                    picture={views[index]}
                    alt={'Visit ' + (side + 1) + '. ' + frameNote(clip, current)}
                  />
                </div>
                <div className="of-caption">
                  <small>{item ? 'Astra · Item' : 'Astra · First look'}</small>
                  <a
                    href={episodeLink(clip)}
                    onClick={close}
                    aria-label={'Inspect visit ' + (side + 1) + ', ' + answers[item ? 2 : 0]}
                  >
                    {answers[item ? 2 : 0]} <ArrowRight size={15} />
                  </a>
                </div>
              </section>
            ))}
          </div>
          <p>
            {item ? (
              <>
                Both visits start with a look at <b>{products[opening]}</b> and a reach for{' '}
                <b>{products[target]}</b>. Only picture 4 shows whether the can came clear of the shelf.
                At the end, it’s back in the same spot.
              </>
            ) : (
              <>
                The first pictures show different head and eye positions. The four hand pictures are
                identical. Astra recorded the same reach for <b>{products[target]}</b> and the same
                return.
              </>
            )}
          </p>
        </div>
        <p className="of-note">
          These are the five original inputs from scripted visits. GPT-6.3 Astra saw the opening
          separately from the four action pictures. The answers use each full input, even when you zoom.
          Selecting an identical picture leaves the answers for the whole visit in place.
        </p>
      </div>
    </Dialog>
  )
}
