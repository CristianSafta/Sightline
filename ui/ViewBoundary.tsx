import { Component, Suspense, type ReactNode } from 'react'
import { Notice, Spinner } from './kit'

type Props = { route: string; children: ReactNode; close?: () => void }

// A server restart can invalidate an old tab's module URLs. Keep navigation
// available, and never reload automatically while someone may have a draft.
export class ViewBoundary extends Component<Props> {
  state = { failed: false, route: this.props.route }

  static getDerivedStateFromProps({ route }: Props, state: { route: string }) {
    return route === state.route ? null : { route, failed: false }
  }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="page stack-gap" role="alert">
          <Notice tone="error">
            This view couldn’t open. Reload to get the latest files. Unsaved edits may be lost.
          </Notice>
          <div>
            {this.props.close && (
              <button className="btn" onClick={this.props.close}>
                Close
              </button>
            )}
            <button className="btn" onClick={() => window.location.reload()}>
              Reload Sightline
            </button>
          </div>
        </div>
      )
    }
    return (
      <Suspense
        fallback={
          <div className="loading" role="status">
            <Spinner label="Opening view…" />
          </div>
        }
      >
        {this.props.children}
      </Suspense>
    )
  }
}
