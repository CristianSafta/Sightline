import { ArrowRight, ExternalLink } from 'lucide-react'
import { type Episode, episodeLink } from './customer'
import { MarkerTest } from './MarkerTest'
import { TurnTest } from './TurnTest'
import { PairTest } from './PairTest'
import './elevationLab.css'

export function ElevationLab({ start, test }: { start: Episode; test: string | null }) {
  const turn = test === 'turn'
  const pairs = test === 'pairs'
  const link = episodeLink(start) + '&part=elevation'
  return (
    <div className="gc-study el-study">
      <section className="sh-sheet gc-results">
        <div className="sh-line el-head">
          <div>
            <div className="sh-kicker">
              Gaze4HRI · 50 people · {turn ? 'Local model' : pairs ? 'Head turns' : 'GPT-6.3 Astra'}
            </div>
            <h2>
              {turn
                ? 'Did the target actually change?'
                : pairs
                  ? 'Can Astra follow the change both ways?'
                  : 'Which photo shows a steeper look?'}
            </h2>
          </div>
          <div className="el-links">
            <a href={link} aria-current={!turn && !pairs ? 'page' : undefined}>
              Compare readers
            </a>
            <a href={link + '&test=pairs'} aria-current={pairs ? 'page' : undefined}>
              Turn the head
            </a>
            <a href={link + '&test=turn'} aria-current={turn ? 'page' : undefined}>
              Try a cutoff
            </a>
          </div>
        </div>
        {turn ? <TurnTest /> : pairs ? <PairTest /> : <MarkerTest link={link} />}
        <div className="sh-line el-foot">
          <a className="text-btn" href="#/shopper?view=counts">
            Check the effect on visit counts <ArrowRight size={15} />
          </a>
          <span>
            Adapted from{' '}
            <a href="https://gazeforhri.github.io/" target="_blank" rel="noreferrer">
              Gaze4HRI, Sezer et al. <ExternalLink size={12} />
            </a>{' '}
            ·{' '}
            <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
              CC BY 4.0
            </a>
          </span>
        </div>
      </section>
    </div>
  )
}
