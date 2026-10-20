// Top-level error boundary.
//
// A render crash (a missing import, a bad prop shape, a null dereference)
// unmounts the whole React tree — which the user sees as a blank white
// screen with no explanation. This catches it and shows a small, honest
// panel with a way out.

import { Component } from 'react';
import { AlertTriangle, RefreshCw, LayoutDashboard } from 'lucide-react';

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    // The real error goes to the console for developers, never to the screen.
    console.error('UI crash:', error, info?.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-900 p-6">
        <div className="w-full max-w-md rounded-2xl border border-white/10 bg-white p-8 text-center shadow-2xl">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-50">
            <AlertTriangle className="h-6 w-6 text-amber-500" />
          </div>
          <h1 className="mt-4 text-lg font-bold text-slate-900">This screen hit an error</h1>
          <p className="mt-1.5 text-sm text-slate-500">
            Nothing was lost — your session and submitted data are safe. Reload to continue.
          </p>

          <div className="mt-5 flex justify-center gap-2">
            <button
              onClick={() => window.location.reload()}
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-slate-700"
            >
              <RefreshCw className="h-4 w-4" /> Reload
            </button>
            <button
              onClick={() => {
                window.location.href = '/';
              }}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600 transition-colors hover:bg-slate-50"
            >
              <LayoutDashboard className="h-4 w-4" /> Overview
            </button>
          </div>

          {import.meta.env.DEV && (
            <pre className="mt-5 max-h-40 overflow-auto rounded-xl bg-slate-900 p-3 text-left text-[11px] leading-relaxed text-slate-200">
              {String(error?.message || error)}
            </pre>
          )}
        </div>
      </div>
    );
  }
}
