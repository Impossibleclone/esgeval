// Login-first entry point with two identity types:
//
//   MetaMask  → for auditors/admins who must *sign* (approving a verdict is
//               a cryptographic act). One-time nonce + EIP-191 signature.
//   Username  → for everyone else (company staff, reviewers). A password
//               session can never approve — approval needs a wallet.
//
// The server mints a role-scoped JWT (admin > auditor > participant) for
// either path, and the landing page afterwards is role-aware.

import { useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import {
  Leaf, Loader2, Wallet, ShieldCheck, UserCheck, Building2, Lock, Shuffle,
  KeyRound, UserPlus, ArrowLeft,
} from 'lucide-react';
import { useAuth } from '../context/authContext';
import { toUserMessage } from '../lib/errors';

export default function LoginPage() {
  const { user, checked, login, loginWithPassword, registerAccount } = useAuth();
  const location = useLocation();
  const [method, setMethod] = useState('wallet'); // wallet | password
  const [mode, setMode] = useState('login'); // login | register
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [form, setForm] = useState({ username: '', password: '', confirm: '', email: '' });

  // Already signed in → straight to the workspace.
  if (checked && user) {
    return <Navigate to={location.state?.from || '/'} replace />;
  }

  const setField = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const handleWalletLogin = async () => {
    setBusy(true);
    setError(null);
    try {
      await login();
      // user state flips → the <Navigate> above takes over.
    } catch (err) {
      setError(toUserMessage(err, 'Sign-in failed. Please try again.'));
      setBusy(false);
    }
  };

  const handlePasswordLogin = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await loginWithPassword(form.username.trim(), form.password);
    } catch (err) {
      setError(toUserMessage(err, 'Sign-in failed. Please try again.'));
      setBusy(false);
    }
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setError(null);
    if (form.password !== form.confirm) {
      setError('Passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      await registerAccount(form.username.trim(), form.password, form.email.trim());
    } catch (err) {
      setError(toUserMessage(err, 'Could not create the account. Please try again.'));
      setBusy(false);
    }
  };

  const switchTo = (nextMethod, nextMode) => {
    setMethod(nextMethod);
    setMode(nextMode);
    setError(null);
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

          {/* Identity type switch */}
          <div className="mt-4 grid grid-cols-2 gap-1 rounded-2xl border border-slate-200 bg-slate-50 p-1">
            <button
              onClick={() => switchTo('wallet', 'login')}
              className={`flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-colors ${
                method === 'wallet' ? 'bg-slate-900 text-white' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              <Wallet className="h-3.5 w-3.5" /> MetaMask
            </button>
            <button
              onClick={() => switchTo('password', 'login')}
              className={`flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-colors ${
                method === 'password' ? 'bg-slate-900 text-white' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              <KeyRound className="h-3.5 w-3.5" /> Username
            </button>
          </div>

          {method === 'wallet' ? (
            <>
              <p className="mt-4 text-sm leading-relaxed text-slate-500">
                Sign a one-time challenge with MetaMask to prove your wallet — no password.
                Your role (Admin · Auditor · Company participant) is applied automatically and
                enforced server-side on every request.
              </p>

              <button
                onClick={handleWalletLogin}
                disabled={busy || !checked}
                className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-slate-700 disabled:opacity-60"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wallet className="h-4 w-4" />}
                {busy ? 'Signing…' : 'Connect & sign in'}
              </button>

              {error && (
                <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium leading-relaxed text-red-600">
                  {error}
                </p>
              )}

              <p className="mt-4 rounded-xl bg-indigo-50/70 px-3 py-2.5 text-[11px] leading-relaxed text-indigo-700">
                <span className="font-semibold">Use MetaMask if you approve verdicts.</span>{' '}
                Auditors and admins sign the score with their wallet — that signature is
                what the blockchain attests to. A username account can never approve.
              </p>
            </>
          ) : mode === 'login' ? (
            <>
              <p className="mt-4 text-sm leading-relaxed text-slate-500">
                Sign in with your account to upload reports, submit KPI forms and track
                the audit queue. Your role is applied automatically.
              </p>

              <form onSubmit={handlePasswordLogin} className="mt-5 space-y-3">
                <input
                  value={form.username}
                  onChange={setField('username')}
                  placeholder="Username"
                  autoComplete="username"
                  className="input"
                />
                <input
                  type="password"
                  value={form.password}
                  onChange={setField('password')}
                  placeholder="Password"
                  autoComplete="current-password"
                  className="input"
                />
                <button
                  type="submit"
                  disabled={busy || !form.username || !form.password}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-slate-700 disabled:opacity-60"
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
                  {busy ? 'Signing in…' : 'Sign in'}
                </button>
              </form>

              {error && (
                <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium leading-relaxed text-red-600">
                  {error}
                </p>
              )}

              <button
                onClick={() => switchTo('password', 'register')}
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-600 hover:text-emerald-500"
              >
                <UserPlus className="h-3.5 w-3.5" /> Create an account
              </button>
            </>
          ) : (
            <>
              <p className="mt-4 text-sm leading-relaxed text-slate-500">
                Create a participant account to submit reports and forms. An
                administrator can promote you to admin from <span className="font-semibold">Users &amp; Roles</span>.
              </p>

              <form onSubmit={handleRegister} className="mt-5 space-y-3">
                <input
                  value={form.username}
                  onChange={setField('username')}
                  placeholder="Username (3-32 chars)"
                  autoComplete="username"
                  className="input"
                />
                <input
                  type="email"
                  value={form.email}
                  onChange={setField('email')}
                  placeholder="Email (optional)"
                  autoComplete="email"
                  className="input"
                />
                <input
                  type="password"
                  value={form.password}
                  onChange={setField('password')}
                  placeholder="Password (min 10 characters)"
                  autoComplete="new-password"
                  className="input"
                />
                <input
                  type="password"
                  value={form.confirm}
                  onChange={setField('confirm')}
                  placeholder="Confirm password"
                  autoComplete="new-password"
                  className="input"
                />
                <button
                  type="submit"
                  disabled={busy || !form.username || !form.password}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-slate-700 disabled:opacity-60"
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />}
                  {busy ? 'Creating…' : 'Create account'}
                </button>
              </form>

              {error && (
                <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs font-medium leading-relaxed text-red-600">
                  {error}
                </p>
              )}

              <button
                onClick={() => switchTo('password', 'login')}
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-slate-700"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Back to sign in
              </button>
            </>
          )}

          <div className="mt-6 space-y-2">
            <RoleRow
              icon={ShieldCheck}
              cls="bg-violet-50 text-violet-600"
              title="Admin"
              desc="Manages accounts, roles, the auditor allowlist and system status"
            />
            <RoleRow
              icon={UserCheck}
              cls="bg-indigo-50 text-indigo-600"
              title="Auditor"
              desc="Allowlisted wallets review and approve reports (wallet sign-in only)"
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
