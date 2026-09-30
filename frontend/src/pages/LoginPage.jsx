// Login-first entry point: prove the wallet with a one-time MetaMask
// signature. The server mints a role-scoped JWT (admin > auditor >
// participant), and the landing page afterwards is role-aware.

import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  Leaf, Loader2, Wallet, ShieldCheck, UserCheck, Building2, Lock, Shuffle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function LoginPage() {
  const { user, checked, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // Already signed in → straight to the workspace.
  if (checked && user) {
    return <Navigate to={location.state?.from || '/'} replace />;
  }

  const handleLogin = async () => {
    setBusy(true);
    setError(null);
    try {
      await login();
      // user state flips → the <Navigate> above takes over.
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Sign-in failed');
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-900 via-emerald-950 to-slate-900 p-6">
      <div className="w-full max-w-md">
        <div className="rounded-3xl border border-white/10 bg-white p-8 shadow-2xl">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 shadow-lg shadow-emerald-500/30">
              <Leaf className="h-6 w-6 text-white" />
            </div>
            <div>
              <p className="text-lg font-bold tracking-tight text-slate-900">
                ESG<span className="text-emerald-600">Eval</span>
              </p>
              <p className="text-[10px] font-medium uppercase tracking-widest text-slate-400">
                Immutable ESG Suite
              </p>
            </div>
          </div>

          <h1 className="mt-6 text-xl font-bold text-slate-900">Sign in to the workspace</h1>
          <p className="mt-1 text-sm leading-relaxed text-slate-500">
            Sign a one-time challenge with MetaMask to prove your wallet — no password.
            Your role (Admin · Auditor · Company participant) is applied automatically and
            enforced server-side on every request.
          </p>

          <button
            onClick={handleLogin}
            disabled={busy || !checked}
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-slate-700 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wallet className="h-4 w-4" />}
            {busy ? 'Signing…' : 'Connect & sign in'}
          </button>

          {error && (
            <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium leading-relaxed text-red-600">
              {error}
            </p>
          )}

          <div className="mt-6 space-y-2">
            <RoleRow
              icon={ShieldCheck}
              cls="bg-violet-50 text-violet-600"
              title="Admin"
              desc="Manages the auditor allowlist and audits reports"
            />
            <RoleRow
              icon={UserCheck}
              cls="bg-indigo-50 text-indigo-600"
              title="Auditor"
              desc="Allowlisted wallets review and approve reports"
            />
            <RoleRow
              icon={Building2}
              cls="bg-emerald-50 text-emerald-600"
              title="Company / Participant"
              desc="Uploads sustainability reports and submits structured KPIs"
            />
          </div>
        </div>

        <p className="mt-4 flex items-center justify-center gap-1.5 text-[11px] text-slate-400">
          <Shuffle className="h-3 w-3" />
          Your wallet only signs messages — the app never holds your private key.
        </p>
        <p className="mt-1.5 flex items-center justify-center gap-1.5 text-[11px] text-slate-400">
          <Lock className="h-3 w-3" />
          Roles are enforced by the backend, not the UI.
        </p>
      </div>
    </div>
  );
}

function RoleRow({ icon: Icon, cls, title, desc }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3 py-2.5">
      <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${cls}`}>
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <p className="text-xs font-semibold text-slate-800">{title}</p>
        <p className="text-[11px] text-slate-500">{desc}</p>
      </div>
    </div>
  );
}