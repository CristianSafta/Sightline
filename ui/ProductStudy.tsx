import { useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  EyeOff,
  ScanLine,
  X,
} from 'lucide-react'
import { downloadJson } from './portable'
import type { ActionRoute } from './Actions'
import { ScanBudget } from './ScanBudget'
import {
  decisionText,
  labelFor,
  localMethods,
  methodNames,
  modes,
  parseProducts,
  phoneCase,
  phoneCount,
  phoneNames,
  phoneReport,
  phoneTotals,
  productFrame,
  productsUrl,
  rankedCases,
  shelfCount,
  shelfNames,
  shelfPhoto,
  shelfReport,
  stepProduct,
  totalsFor,
  type Decision,
  type Local,
  type Method,
  type ProductFrame,
  type View,
  type WindowMode,
} from './products'
import './products.css'

type Move = (value: Partial<View>, focus?: boolean) => void
type Browse = { view: View; move: Move }
const fmt = (i: number) => String(i).padStart(2, '0')
const headings = { shift: 'Shifted', centre: 'Centred' }
const examples = [
  [14, 'Four wrong answers'],
  [38, 'Raspberry or strawberry?'],
  [20, 'A rival next door'],
  [25, 'The answer flips'],
  [42, 'Neither offered'],
  [11, 'Same shelf setup'],
] as const
const lesson: Record<number, string> = {
  14: 'Banana is absent from the options. All four readers picked peach in both crops. With the shifted window, all four accepted it. The publisher labels this carton banana.',
  38: 'Strawberry is missing from the choices. Astra picked raspberry at 99/100 in both views. This mistake made the top twelve.',
  20: 'The shifted crop includes more of the orange bottle. The colour model already preferred orange. The shift puts that guess on its shortlist.',
  25: 'The right answer is missing. Astra went from unclear in the centre to accepting peach in the shifted crop.',
  42: 'Astra rejected both choices. The colour model accepted banana even though the peach blend was missing.',
  11: 'Both strawberry examples come from the same shelf arrangement as this target. A new photo can still show a familiar setup.',
  9: 'In the shifted crop Astra accepted the right flavour. It had withheld that same guess in the centred view.',
  35: 'Only 30 pixels wide. Astra accepted peach in the centre and withheld that guess after a ten-pixel shift.',
  40: 'Astra changed from unclear to accepting the correct blend after a 15-pixel shift.',
}
function BrowseProducts({ view, move }: Browse) {
  const onShelf = view.set === 'shelf'
  const count = onShelf ? shelfCount : phoneCount
  return (
    <section className="panel product-browse">
      <div className="act-segments" role="group" aria-label="Product study">
        <button aria-pressed={onShelf} onClick={() => !onShelf && move({ set: 'shelf', n: 38 })}>
          Shelf · 48
        </button>
        <button aria-pressed={!onShelf} onClick={() => onShelf && move({ set: 'phone', n: 88 })}>
          Phone · 96
        </button>
      </div>
      <span>
        {onShelf
          ? 'Two examples per option · Same five views for each reader'
          : 'Astra saw a phone photo and a list of names'}
      </span>
      <div className="product-step">
        <button
          className="btn small"
          aria-label="Previous product"
          onClick={() => move({ n: stepProduct(view, -1) })}
        >
          <ChevronLeft />
        </button>
        <select
          aria-label="Product picture"
          value={view.n}
          onChange={(e) => move({ n: Number(e.target.value) })}
        >
          {Array.from({ length: count }, (_, i) => (
            <option key={i} value={i + 1}>
              Picture {fmt(i + 1)} / {count}
            </option>
          ))}
        </select>
        <button
          className="btn small"
          aria-label="Next product"
          onClick={() => move({ n: stepProduct(view, 1) })}
        >
          <ChevronRight />
        </button>
      </div>
    </section>
  )
}

function QueryImage({ frame, only }: { frame: ProductFrame; only: boolean }) {
  const { frameWidth, width, height, index, left } = frame
  const shown = only ? width : frameWidth
  return (
    <div className="product-canvas">
      <div
        className="product-frame"
        style={{
          width: 'min(100cqw, ' + (100 * shown) / height + 'cqh)',
          aspectRatio: shown + '/' + height,
        }}
      >
        <img
          alt={'Shelf target, source ' + frame.target.image}
          src={shelfPhoto(index)}
          style={{
            width: (100 * frameWidth) / shown + '%',
            left: (only ? (-100 * left) / width : 0) + '%',
          }}
        />
        {!only && (
          <i
            className="product-window"
            aria-hidden="true"
            style={{ left: (100 * left) / frameWidth + '%', width: (100 * width) / frameWidth + '%' }}
          />
        )}
      </div>
    </div>
  )
}

function ShelfGallery({ view, move, frame, hide }: Browse & { frame: ProductFrame; hide: boolean }) {
  const [only, exact] = useState(false)
  const { target, refs, dx } = frame
  const showOnly = only || hide
  return (
    <section className="panel product-gallery">
      <div className="act-row">
        <div>
          <h2>{hide ? 'Which option matches?' : target.family}</h2>
          <p>
            {showOnly
              ? 'The five inputs are shown to fit this screen.'
              : 'Readers saw the outlined crop and four examples.'}
          </p>
        </div>
        <div className="act-segments" role="group" aria-label="Crop position">
          {modes.map((m) => (
            <button key={m} aria-pressed={view.mode === m} onClick={() => move({ mode: m })}>
              {headings[m]}
            </button>
          ))}
        </div>
      </div>
      <div className="product-pictures">
        <figure className="product-target">
          <QueryImage frame={frame} only={showOnly} />
          <figcaption>
            <b>
              Target · {frame.width} × {frame.height} px
            </b>
            <span>{dx === 0 ? 'Original box' : (dx < 0 ? '← ' : '→ ') + Math.abs(dx) + ' px'}</span>
          </figcaption>
        </figure>
        <div className="product-refs">
          {refs.map(({ sku, examples, letter, name }) => (
            <figure key={sku}>
              <div>
                {examples.map(({ index, source }, i) => (
                  <img
                    key={index}
                    src={shelfPhoto(index)}
                    alt={'Option ' + letter + ', example ' + (i + 1)}
                    title={'Source ' + source}
                  />
                ))}
              </div>
              <figcaption>
                <b>{letter}</b>
                {hide ? 'Examples' : name}
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
      <div className="act-row">
        {hide ? (
          <p>Names were hidden. The answer can be missing.</p>
        ) : (
          <>
            <button className="btn small" aria-pressed={only} onClick={() => exact(!only)}>
              <ScanLine />
              {only ? 'Show context' : 'Crop only'}
            </button>
            <span className="tiny">Same target · Shift by ⅓ of its width</span>
          </>
        )}
      </div>
    </section>
  )
}

function Readout({
  name,
  value,
  names,
  options,
  selected,
}: {
  name: string
  value: Decision
  names: Record<number, string>
  options: number[]
  selected: boolean
}) {
  const status =
    value.grade === 'hit'
      ? 'Correct match'
      : value.grade === 'false'
        ? 'False match'
        : value.grade === 'wrong'
          ? 'Wrong sibling'
          : 'No match accepted'
  const text = decisionText(value, names)
  const metric =
    name === methodNames.astra ? value.rank + '/100 support' : value.rank.toFixed(3) + ' gap'
  return (
    <div className="product-reading">
      <div className="act-row">
        <b>{name}</b>
        <span data-grade={value.grade}>{status}</span>
      </div>
      <div className="product-result">
        {value.accept ? labelFor(options, value.guess) + ' · ' : ''}
        {text}
      </div>
      <p>
        {!value.accept && 'Best guess ' + names[value.guess] + ' · '}
        {metric}
        {selected ? ' · Shortlisted' : ''}
      </p>
    </div>
  )
}
function Review({
  view,
  move,
  frame,
  blind,
  answer,
  pick,
  toggle,
}: Browse & {
  frame: ProductFrame
  blind: boolean
  answer: string
  pick: (choice: string) => void
  toggle: (v: boolean) => void
}) {
  const { answers, target } = frame
  const show = !blind || !!answer
  const shortlisted = (m: Method) => rankedCases(m, view.mode).some((c) => c.n === view.n)
  return (
    <section className="panel product-review">
      <div className="act-row">
        <h2>{show ? 'Which product is it?' : 'Make your call'}</h2>
        <button className="text-btn" onClick={() => toggle(!blind)}>
          {!blind && <EyeOff />}
          {blind ? 'End practice' : 'Test yourself'}
        </button>
      </div>
      {show ? (
        <>
          <div className="product-truth" aria-live="polite">
            <span>Publisher label{answer ? ' · You chose ' + answer : ''}</span>
            <b>{shelfNames[target.label]}</b>
            {frame.key === 'Neither' ? 'Missing from the choices' : 'Listed as ' + frame.key}
          </div>
          <Readout
            name={methodNames.astra}
            names={shelfNames}
            value={answers.astra}
            options={target.options}
            selected={shortlisted('astra')}
          />
          <select
            aria-label="Local product reader"
            value={view.local}
            onChange={(e) => move({ local: e.target.value as Local })}
          >
            {localMethods.map((m) => (
              <option key={m} value={m}>
                Compare with {methodNames[m]}
              </option>
            ))}
          </select>
          <Readout
            name={methodNames[view.local]}
            names={shelfNames}
            value={answers[view.local]}
            options={target.options}
            selected={shortlisted(view.local)}
          />
          <p>
            {lesson[view.n] ??
              'Support and the local similarity gap rank cases. Neither measures the probability of a correct match.'}
          </p>
          {blind && (
            <button className="btn primary" onClick={() => move({ n: stepProduct(view, 1) }, true)}>
              Next practice case <ArrowRight />
            </button>
          )}
        </>
      ) : (
        <>
          <p>
            Choose the exact variant at the centre of the target picture. Each option has two examples.
          </p>
          <div className="product-choices">
            {['A', 'B', 'Neither', 'Unclear'].map((s) => (
              <button key={s} className="btn" onClick={() => pick(s)}>
                {s}
              </button>
            ))}
          </div>
          <p>Your answer stays on this screen and clears when you change the picture or crop.</p>
        </>
      )}
    </section>
  )
}

function Shortlist({
  method,
  mode,
  n,
  open,
}: {
  method: Method
  mode: WindowMode
  n: number
  open: (v: number) => void
}) {
  const ranked = rankedCases(method, mode)
  const totals = totalsFor(method, mode)
  const { budget } = totals
  return (
    <div className="product-shortlist">
      <div>
        <h3>{methodNames[method]}</h3>
        <p>
          <b>{budget.hit}/12</b> correct · {budget.false} absent · {budget.wrong} wrong sibling
        </p>
      </div>
      <div className="product-ranking" role="group" aria-label={methodNames[method] + ' suggestions'}>
        {ranked.map((r) => (
          <button
            key={r.n}
            aria-label={
              'Picture ' +
              r.n +
              (r.hit ? ' correct' : r.reason === 'false' ? ' absent' : ' wrong sibling')
            }
            aria-current={n === r.n ? 'true' : undefined}
            title={
              'Picture ' +
              r.n +
              ' · ' +
              r.guess +
              ' proposed for ' +
              r.truth +
              (r.tied ? ' · tied at cutoff' : '')
            }
            className={r.hit ? 'right' : 'wrong'}
            onClick={() => open(r.n)}
          >
            {r.hit ? <Check /> : <X />}
            {fmt(r.n)}
          </button>
        ))}
      </div>
    </div>
  )
}
function ShelfResults({ view, move }: Browse) {
  const { mode, local, n } = view
  const open = (n: number) => move({ n }, true)
  const scores = totalsFor('astra', mode)
  return (
    <section className="panel product-summary">
      <div className="act-row">
        <div>
          <h2>Which guesses ranked highest?</h2>
          <p>
            Top three per family by score, including guesses a reader withheld. Select any of the twelve.
          </p>
        </div>
        <button
          className="btn"
          onClick={() => downloadJson(shelfReport, 'sightline-shelf-products.json')}
        >
          <Download />
          Shelf results
        </button>
      </div>
      <div className="product-list-head">
        <b>{headings[mode]} crop</b>
        <div>
          {['Bakoma', 'Hortex', 'Piątnica', 'Tymbark'].map((f) => (
            <span key={f}>{f}</span>
          ))}
        </div>
      </div>
      <Shortlist method="astra" {...{ mode, n, open }} />
      <Shortlist method={local} {...{ mode, n, open }} />
      <p>
        Astra could score {scores.budget.low}–{scores.budget.high} depending on which tied pictures make
        the cut. A photo hash resolves ties here. The colours compare each guess with the source label.
      </p>
      <div className="product-secondary">
        <div>
          <h3>What if staff accept every match?</h3>
          <p>
            In 24 of the 48 pictures the right variant is absent from the choices. Compare the cases each
            reader accepted on its own.
          </p>
          <div className="product-measures">
            <div>
              <span>Reader</span>
              <span>Correct if listed</span>
              <span>False if absent</span>
            </div>
            {(['astra', ...localMethods] as const).map((m) => {
              const t = totalsFor(m, mode)
              return (
                <div key={m}>
                  <span>{methodNames[m]}</span>
                  <b>{t.listed.hit}/24</b>
                  <b>{t.missing.false}/24</b>
                </div>
              )
            })}
          </div>
        </div>
        <div>
          <h3>One picture, two windows</h3>
          <p>
            Each of 48 shelf photos was read twice in separate Codex sessions with GPT-6.3 Astra. The
            original box comes from the dataset. Both crops contain the same target. Reference names
            appear here for review.
          </p>
          <p>
            The shifted crop simulates alignment error. Only three shifted windows include a different
            listed neighbour. Some staged shelves repeat. SigLIP 2 was a follow-up on the same pictures.
            These counts cannot tell us whether a shopper handled a product.
          </p>
          <details>
            <summary>How the readers decide</summary>
            <p>
              We asked Astra to match, reject both options or say it was unclear, and give a best guess
              with a support score. The local methods use the gap between two average image similarities.
              They accept only if both example pairs favour the same product and its average beats the
              similarity of its own two examples. A high rank can still be a mistaken substitute.
            </p>
          </details>
        </div>
      </div>
    </section>
  )
}

function PhoneReview({ view, move }: Browse) {
  const row = phoneCase(view.n)
  const inList = row.options.includes(row.target)
  return (
    <>
      <div className="product-phone">
        <section className="panel product-phone-options">
          <div>
            <h2>{row.family}</h2>
            <p>One real phone photo. Here are the choices Astra saw.</p>
          </div>
          <div className="product-names">
            {row.options.map((o, i) => (
              <div key={o}>
                <b>{'ABC'[i]}</b>
                {phoneNames[o]}
              </div>
            ))}
          </div>
          <div className="product-truth">
            <span>Publisher label</span>
            <b>{row.name}</b>
            {inList ? 'Listed as ' + labelFor(row.options, row.target) : 'Missing from the choices'}
          </div>
          {view.n === 88 && (
            <p>
              The carton says <i>eko</i>. Astra chose regular milk with 97/100 support. Both visual
              models had the same best guess and withheld it.
            </p>
          )}
          {view.n === 61 && (
            <p>
              The blurry photo led all three readers to withhold the right guess. This was Astra’s one
              deferral on a listed product.
            </p>
          )}
          {row.link && (
            <a className="text-btn" target="_blank" rel="noreferrer" href={row.link}>
              See original photo on GitHub <ExternalLink />
            </a>
          )}
          <p>Only numerical records and answers are bundled here. The photos stay with the source.</p>
        </section>
        <section className="panel product-review">
          <h2>Recorded answers</h2>
          {(['astra', 'colour', 'plain'] as const).map((m) => (
            <Readout
              key={m}
              name={methodNames[m]}
              value={row.answers[m]}
              options={row.options}
              names={phoneNames}
              selected={Object.values(phoneReport.study.families).some((f) =>
                f[m].budget.selected.includes(row.key),
              )}
            />
          ))}
          <p>
            Astra had the family name and an incomplete list of products. The local readers used labelled
            training photos with the missing variant withheld. The local gap is a difference in
            classifier scores.
          </p>
        </section>
      </div>
      <div className="product-examples">
        <b>Review a case</b>
        <button className="text-btn" onClick={() => move({ n: 88 }, true)}>
          Confident mistake <ArrowRight />
        </button>
        <button className="text-btn" onClick={() => move({ n: 61 }, true)}>
          Blurred carton <ArrowRight />
        </button>
      </div>
      <section className="panel product-summary">
        <div className="act-row">
          <div>
            <h2>96 phone photos from four families</h2>
            <p>Score the answers, then the six highest ranked guesses in each family.</p>
          </div>
          <button
            className="btn"
            onClick={() => downloadJson(phoneReport, 'sightline-phone-products.json')}
          >
            <Download />
            Phone results
          </button>
        </div>
        <div className="product-measures phone-totals">
          <div>
            <span>Reader</span>
            <span>Correct if listed</span>
            <span>False if absent</span>
            <span>Top 24 correct</span>
          </div>
          {(['astra', 'colour', 'plain', 'ocr'] as const).map((m) => {
            const r = phoneTotals[m]
            return (
              <div key={m}>
                <span>{methodNames[m]}</span>
                <b>{r.present.hit}/48</b>
                <b>{r.missing.false}/48</b>
                <b>{r.budget.correct}/24</b>
              </div>
            )
          })}
        </div>
        <p>
          Cases 1–96 follow the trial order. The text reader used a custom dictionary. Only aggregate
          text results are available. Both extra correct Astra suggestions over DINOv2 with colour came
          from one juice family. The phone and shelf studies used different inputs. Keep their totals
          separate.
        </p>
      </section>
      <p className="product-credit">
        Klasson, Zhang &amp; Kjellström ·{' '}
        <a href="https://github.com/marcusklasson/GroceryStoreDataset" rel="noreferrer" target="_blank">
          Grocery Store Dataset
        </a>{' '}
        · MIT. Recorded answers from GPT-6.3 Astra in Codex.
      </p>
    </>
  )
}

export function Products({ query, replaceView }: ActionRoute) {
  const view = parseProducts(query)
  const stage = useRef<HTMLDivElement>(null)
  const [blind, ask] = useState(false)
  const [answer, pick] = useState('')
  const move: Move = (value, focus) => {
    const next = { ...view, ...value }
    if (next.set !== view.set) ask(false)
    if (next.n !== view.n || next.mode !== view.mode || next.set !== view.set) pick('')
    replaceView(productsUrl(next))
    if (focus)
      requestAnimationFrame(() => {
        stage.current?.focus({ preventScroll: true })
        stage.current?.scrollIntoView({ block: 'start' })
      })
  }
  const toggle = (v: boolean) => {
    ask(v)
    pick('')
    if (v) move({ n: stepProduct(view, 1) }, true)
  }
  const onShelf = view.set === 'shelf'
  const frame = onShelf ? productFrame(view.n, view.mode) : undefined
  const hide = blind && !answer
  return (
    <>
      <div className="act-row path-nav">
        <a className="text-btn" href="#/actions?study=transfer">
          <ArrowLeft />
          Transfers &amp; placement
        </a>
        <a className="text-btn" href="#/actions?study=packs">
          <ScanLine /> Check a pack
        </a>
        <a className="text-btn" href="#/actions?study=recover">
          Find a real can <ArrowRight />
        </a>
      </div>
      <div className="product-visual" ref={stage} tabIndex={-1}>
        <BrowseProducts {...{ view, move }} />
        {frame && (
          <div className="product-main">
            <ShelfGallery {...{ view, move, frame, hide }} />
            <Review {...{ view, move, frame, blind, answer, pick, toggle }} />
          </div>
        )}
      </div>
      {frame ? (
        <>
          {!hide && (
            <>
              <div className="product-examples">
                <b>Explore cases</b>
                {examples.map(([n, title]) => (
                  <button
                    className="text-btn"
                    key={n}
                    aria-current={view.n === n ? 'true' : undefined}
                    onClick={() => move({ n }, true)}
                  >
                    {title}
                    <ArrowRight />
                  </button>
                ))}
              </div>
              <ShelfResults {...{ view, move }} />
              <ScanBudget {...{ view, move }} />
            </>
          )}
          <p className="product-credit">
            ShelfWise by FORM ·{' '}
            <a
              target="_blank"
              rel="noreferrer"
              href="https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL"
            >
              SKUs on shelves PL
            </a>{' '}
            ·{' '}
            <a rel="noreferrer" target="_blank" href="https://creativecommons.org/licenses/by/4.0/">
              CC BY 4.0
            </a>
            . Cropped, encoded as lossless WebP and overlaid for review. Co-financed from European Funds
            under “Recognition of store products using image analysis”. Target {frame.target.image} ·
            Annotation {frame.target.annotation}.
          </p>
        </>
      ) : (
        <>
          <PhoneReview {...{ view, move }} />
          <ScanBudget {...{ view, move }} />
        </>
      )}
    </>
  )
}
