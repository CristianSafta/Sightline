import { type ProductMove, pp } from './comparison'
import { percent } from './utils'
import './productSteps.css'

export function ProductSteps({
  move: m,
  before,
  after,
}: {
  move: ProductMove
  before: number
  after: number
}) {
  const moved = m.from !== m.to
  const steps = [
    { label: 'Earlier', id: m.from, count: m.earlier_at_origin, total: before },
    ...(moved
      ? [
          {
            label: 'Earlier at destination',
            id: m.to,
            count: m.earlier_at_destination,
            total: before,
            change: m.position_change,
          },
        ]
      : []),
    {
      label: 'Later',
      id: m.to,
      count: m.later_at_destination,
      total: after,
      change: m.change_at_destination,
    },
  ]
  return (
    <section className="product-steps" aria-label="Account for the product change">
      <div className="section-top wrap">
        <h3>
          {m.product} · {moved ? m.from + ' → ' + m.to : m.to}
        </h3>
        <b>{pp(m.product_change)} pp overall</b>
      </div>
      <div className="product-stages">
        {steps.map((s, i) => (
          <div key={i}>
            <span>
              {s.label} · {s.id}
            </span>
            <div>
              <strong>
                {s.count} / {s.total}
              </strong>
              <span>{percent(s.count / s.total, 1)}</span>
            </div>
            <b>
              {s.change === undefined
                ? 'Starting share'
                : pp(s.change) + ' pp ' + (i === 1 && moved ? 'from the position change' : 'at ' + m.to)}
            </b>
          </div>
        ))}
      </div>
      <p>
        {moved ? (
          <>
            Keep the earlier estimates fixed and move the product name to {m.to}. Then compare {m.to}{' '}
            across surveys. The middle count belonged to another product. Starting with the later
            estimates could give a different split.
          </>
        ) : (
          <>
            The product stayed in {m.to}. Its entire change comes from the difference at that position.
          </>
        )}{' '}
        These counts cannot tell us whether placement caused a change.
      </p>
    </section>
  )
}
