import { useState } from 'react'
import { ChevronRight, FolderOpen, Plus, Search } from 'lucide-react'
import { type Catalog, isActive, mediaUrl, runName } from './api'
import { Spinner } from './kit'
import { portable } from './portable'
import { seconds, when } from './utils'
import { SavedReports } from './ShelfReports'
import { SavedPhotos } from './PhotoReports'
import { SavedVisits } from './CustomerReports'

export function Library({
  catalog,
  pick,
  create,
  refresh,
}: {
  refresh: boolean
  catalog: Catalog
  pick: (id: string) => void
  create: () => void
}) {
  const [filter, set] = useState('')
  const items = catalog.studies.filter((s) =>
    s.title.toLowerCase().includes(filter.trim().toLowerCase()),
  )
  return (
    <main className="page library">
      <header className="workspace-top">
        <div>
          <h1>Study library</h1>
          <p>
            {catalog.studies.length}{' '}
            {portable
              ? 'bundled video studies'
              : (catalog.studies.length === 1 ? 'study' : 'studies') + ' on this computer'}
            {portable && catalog.photo_study && (
              <>
                {' · '}
                <a href="#/photos/sample" className="text-btn">
                  Explore 8 photos
                </a>
              </>
            )}
          </p>
        </div>
        <label className="search">
          <Search />
          <input
            type="search"
            placeholder={portable ? 'Find a study' : 'Find a study or report'}
            aria-label="Search studies"
            value={filter}
            onChange={(e) => set(e.target.value)}
          />
        </label>
      </header>
      {!portable && (
        <>
          <SavedVisits query={filter} />
          <SavedReports query={filter} />
          <SavedPhotos key={refresh ? 'working' : 'ready'} query={filter} />
        </>
      )}
      {items.length ? (
        <div className="study-list">
          {items.map((item) => {
            const runs = item.runs.filter((r) => r.status === 'done')
            const active = item.runs.find(isActive)
            return (
              <button className="panel library-item" key={item.id} onClick={() => pick(item.id)}>
                <div className="thumb">
                  <img alt="" loading="lazy" src={mediaUrl(item.media_id, 'frame.webp')} />
                  <span>{seconds(item.duration_ms)}</span>
                </div>
                <div className="item-body">
                  <div className="section-top">
                    <h3>{item.title}</h3>
                    <ChevronRight />
                  </div>
                  <p>
                    {item.demo ? 'Synthetic scene' : when(item.created)} ·{' '}
                    {item.layout.rows * item.layout.cols} zones · {runs.length}{' '}
                    {runs.length === 1 ? 'run' : 'runs'}
                  </p>
                  {active ? (
                    <Spinner label={active.progress + '% complete'} />
                  ) : (
                    <div className="tags">
                      {[...new Set(runs.map((r) => runName(r)))].map((m) => (
                        <span className="badge" key={m}>
                          {m}
                        </span>
                      ))}
                      {!runs.length && <span className="badge">Ready to analyse</span>}
                    </div>
                  )}
                </div>
              </button>
            )
          })}
          {!portable && (
            <button className="new-tile" onClick={create}>
              <Plus />
              New analysis
            </button>
          )}
        </div>
      ) : (
        <Empty filtered={!!filter} create={create} />
      )}
    </main>
  )
}

export function Empty({ filtered = false, create }: { filtered?: boolean; create: () => void }) {
  return (
    <div className="page empty-page">
      <FolderOpen />
      <h2>{filtered ? 'No matching results' : 'Create your first study'}</h2>
      <p>
        {filtered
          ? 'Try a different title.'
          : 'Start with a short, fixed-camera recording of a shopper and a shelf.'}
      </p>
      {!portable && (
        <button className="btn primary" onClick={create}>
          <Plus />
          New analysis
        </button>
      )}
    </div>
  )
}
