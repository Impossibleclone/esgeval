// Public shell for the verified ledger and regulator tools (receipt + verification).
//
// These pages deliberately sit outside the login gate: a regulator, investor or
// journalist should be able to check a published verdict without an account.
// The API endpoints they call are public and verified-only.

import { Link, Outlet } from 'react-router-dom';
import { Leaf, LogIn, LayoutDashboard } from 'lucide-react';
import { useAuth } from '../context/authContext';

export default function PublicLayout() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <Link to="/" className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 shadow-md shadow-emerald-500/25">
              <Leaf className="h-4 w-4 text-white" />
            </span>
            <span>
              <span className="block text-sm font-bold leading-none tracking-tight text-slate-900">
                ESG<span className="text-emerald-600">Eval</span>
              </span>
              <span className="mt-1 block text-[9px] font-semibold uppercase tracking-widest text-slate-400">
                Regulator tools
              </span>
            </span>
          </Link>
          <nav className="flex items-center gap-2">
            <Link to="/history" className="text-xs font-semibold text-slate-500 hover:text-slate-800">
              Public ledger
            </Link>
            <Link to={user ? '/' : '/login'} className="btn-secondary !px-3 !py-1.5 !text-xs">
              {user ? <LayoutDashboard className="h-3.5 w-3.5" /> : <LogIn className="h-3.5 w-3.5" />}
              {user ? 'Workspace' : 'Sign in'}
            </Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-6xl px-6 pb-8 text-[10px] leading-relaxed text-slate-400">
        Polygon Amoy is a public testnet. These tools verify the mechanism and the published record;
        they are not a regulatory filing or an investment recommendation.
      </footer>
    </div>
  );
}
