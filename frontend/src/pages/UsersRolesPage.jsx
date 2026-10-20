// Users & Roles — one place to manage who can do what (RBAC §9/§11).
//
// Two identity types, one role system:
//   wallet  → MetaMask. Can sign, therefore can approve verdicts.
//             Roles: auditor (Auditor allowlist), admin (Administrators tab).
//   account → username + password. Cannot sign, therefore never approves.
//             Roles: participant, admin (Accounts tab).
//
// Admins manage everything; auditors get a read-only view of the wallet tabs.

import { useCallback, useEffect, useState } from 'react';
import {
  UserCheck, ShieldCheck, Crown, Trash2, Plus, Loader2, ShieldAlert, Inbox, Link2, Lock, KeyRound,
  UserRound, RotateCcw, UserX, UserCheck2, Info, Wallet,
} from 'lucide-react';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { useAuth } from '../context/authContext';
import { PageHeader, ShortAddress } from '../components/ui';

const DEFAULT_ETHERSCAN = 'https://amoy.polygonscan.com/address';

const TABS = [
  { id: 'auditors', label: 'Auditor allowlist', hint: 'Wallets that can approve verdicts' },
  { id: 'admins', label: 'Administrators', hint: 'Wallets with full governance access' },
  { id: 'accounts', label: 'Accounts', hint: 'Username + password users' },
];

export default function UsersRolesPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState('auditors');

  const [auditors, setAuditors] = useState([]);
  const [admins, setAdmins] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);

  // Pure fetch (no state changes) so the mount effect never sets state
  // synchronously.
  const fetchAll = useCallback(async () => {
    const [a, m] = await Promise.all([api.get('/auditors'), api.get('/admins')]);
    const accounts = user?.isAdmin ? (await api.get('/users')).data.users || [] : [];
    return {
      auditors: a.data.auditors || [],
      admins: m.data.admins || [],
      accounts,
    };
  }, [user]);

  const load = useCallback(async () => {
    try {
      setStatus('loading');
      const { auditors, admins, accounts } = await fetchAll();
      setAuditors(auditors);
      setAdmins(admins);
      setAccounts(accounts);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, [fetchAll]);

  useEffect(() => {
    if (!user?.isAdmin && !user?.isAuditor) return undefined;
    let cancelled = false;
    fetchAll()
      .then(({ auditors, admins, accounts }) => {
        if (cancelled) return;
        setAuditors(auditors);
        setAdmins(admins);
        setAccounts(accounts);
        setStatus('ready');
      })
      .catch(() => {
        if (!cancelled) setStatus('error');
      });
    return () => {
      cancelled = true;
    };
  }, [fetchAll, user?.isAdmin, user?.isAuditor]);

  if (!user) {
    return (
      <Gate
        icon={<ShieldAlert className="h-10 w-10 text-slate-300" />}
        title="Sign in with MetaMask"
        text="Connect your wallet to manage users and roles."
      />
    );
  }
  if (!user.isAdmin && !user.isAuditor) {
    return (
      <Gate
        icon={<ShieldAlert className="h-10 w-10 text-slate-300" />}
        title="Governance role required"
        text="Only allowlisted auditors and admins can view users & roles. Ask an admin to add your wallet."
      />
    );
  }

  const canManage = user.isAdmin;

  const handleAdd = async (kind, address, label = null) => {
    setError(null);
    setMessage(null);
    try {
      const { data } = await api.post(`/${kind}`, { address: address.trim(), label });
      setMessage(data.message);
      await load();
    } catch (err) {
      setError(toUserMessage(err, `Could not add ${kind.slice(0, -1)}.`));
    }
  };

  const handleRemove = async (kind, addr) => {
    if (!window.confirm(`Remove ${addr} from the ${kind === 'auditors' ? 'auditor allowlist' : 'admin list'}?`)) return;
    setError(null);
    setMessage(null);
    try {
      const { data } = await api.delete(`/${kind}/${addr}`);
      setMessage(data.message);
      await load();
    } catch (err) {
      setError(toUserMessage(err, `Could not remove ${kind.slice(0, -1)}.`));
    }
  };

  return (
    <div>
      <PageHeader
        icon={UserCheck}
        title="Users & Roles"
        description="RBAC governs every action server-side — the UI only mirrors those rules. Auditors finalize verdicts; admins manage both lists."
        actions={
          <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-semibold text-slate-500">
            <Lock className="h-3 w-3" /> Server-enforced
          </span>
        }
      />

      {/* Tabs */}
      <div className="mb-6 flex gap-1 rounded-2xl border border-slate-200 bg-white p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors ${
              tab === t.id ? 'bg-slate-900 text-white' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'
            }`}
          >
            {t.label}
            <span className="ml-2 hidden text-[11px] font-normal opacity-60 sm:inline">{t.hint}</span>
          </button>
        ))}
      </div>

      {error && <p className="mb-4 rounded-xl border border-red-100 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-600">{error}</p>}
      {message && <p className="mb-4 rounded-xl border border-emerald-100 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-600">{message}</p>}

      <RoleExplainer />

      {tab === 'auditors' ? (
        <AllowlistPanel
          canManage={canManage}
          loading={status === 'loading'}
          rows={auditors}
          onAdd={(address, label) => handleAdd('auditors', address, label)}
          onRemove={(addr) => handleRemove('auditors', addr)}
          addPlaceholder="0x auditor wallet address"
          labelPlaceholder="Label (e.g. NIST Lead Auditor)"
          emptyText="No auditors on the allowlist yet."
          addCopy="Add auditor"
          icon={<ShieldCheck className="h-5 w-5" />}
          iconClass="bg-indigo-50 text-indigo-600"
          rowMetaHint="approve verdicts"
        />
      ) : tab === 'admins' ? (
        <AdminPanel
          canManage={canManage}
          loading={status === 'loading'}
          rows={admins}
          onAdd={(address) => handleAdd('admins', address)}
          onRemove={(addr) => handleRemove('admins', addr)}
          error={error}
        />
      ) : (
        <AccountsPanel
          accounts={accounts}
          loading={status === 'loading'}
          canManage={canManage}
          onChanged={load}
        />
      )}

      {!canManage && (
        <p className="mt-4 text-[11px] text-slate-400">
          You are an auditor — this view is read-only. Ask an admin to make changes.
        </p>
      )}
    </div>
  );
}

function AllowlistPanel({ canManage, loading, rows, onAdd, onRemove, addPlaceholder, labelPlaceholder, emptyText, addCopy, icon, iconClass, rowMetaHint }) {
  const [address, setAddress] = useState('');
  const [label, setLabel] = useState('');
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState(null);

  const submit = (e) => {
    e.preventDefault();
    const trimmed = address.trim();
    if (!/^0x[a-fA-F0-9]{40}$/.test(trimmed)) {
      setLocalError('Enter a valid 0x… wallet address (42 characters).');
      return;
    }
    setBusy(true);
    setLocalError(null);
    onAdd(trimmed, label.trim() || null)
      .then(() => {
        setAddress('');
        setLabel('');
      })
      .catch((err) => setLocalError(toUserMessage(err, 'Could not add.')))
      .finally(() => setBusy(false));
  };

  return (
    <div className="space-y-6">
      {canManage && (
        <form onSubmit={submit} className="card p-6">
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
            <span className="inline-flex items-center gap-1.5"><KeyRound className="h-3.5 w-3.5" /> Grant the role</span>
          </p>
          <div className="mt-4 grid gap-3 md:grid-cols-[1fr_1fr_auto]">
            <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder={addPlaceholder} className="input font-mono" />
            {labelPlaceholder && (
              <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder={labelPlaceholder} className="input" />
            )}
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              {addCopy}
            </button>
          </div>
          {localError && <p className="mt-3 text-xs font-medium text-red-600">{localError}</p>}
        </form>
      )}

      <RoleList loading={loading} rows={rows} emptyText={emptyText} onRemove={canManage ? onRemove : null} icon={icon} iconClass={iconClass} rowMetaHint={rowMetaHint} />
    </div>
  );
}

function AdminPanel({ canManage, loading, rows, onAdd, onRemove }) {
  const [address, setAddress] = useState('');
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState(null);

  const submit = (e) => {
    e.preventDefault();
    const trimmed = address.trim();
    if (!/^0x[a-fA-F0-9]{40}$/.test(trimmed)) {
      setLocalError('Enter a valid 0x… wallet address (42 characters).');
      return;
    }
    setBusy(true);
    setLocalError(null);
    onAdd(trimmed)
      .then(() => setAddress(''))
      .catch((err) => setLocalError(toUserMessage(err, 'Could not add.')))
      .finally(() => setBusy(false));
  };

  return (
    <div className="space-y-6">
      {canManage && (
        <form onSubmit={submit} className="card p-6">
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
            <span className="inline-flex items-center gap-1.5"><Crown className="h-3.5 w-3.5" /> Grant admin to another wallet</span>
          </p>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
            Roles are baked into your session at sign-in — the new admin must sign out and sign back in to pick up the role.
          </p>
          <div className="mt-4 grid gap-3 md:grid-cols-[1fr_auto]">
            <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="0x admin wallet address" className="input font-mono" />
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              Grant admin
            </button>
          </div>
          {localError && <p className="mt-3 text-xs font-medium text-red-600">{localError}</p>}
        </form>
      )}

      <RoleList
        loading={loading}
        rows={rows}
        emptyText="No admins beyond the bootstrap wallet."
        onRemove={canManage ? onRemove : null}
        icon={<Crown className="h-5 w-5" />}
        iconClass="bg-amber-50 text-amber-600"
        rowMetaHint="full governance"
        badge={(r) => (r.source === 'bootstrap' ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500">
            <Lock className="h-3 w-3" /> Bootstrap · env
          </span>
        ) : null)}
      />
    </div>
  );
}

function RoleList({ loading, rows, emptyText, onRemove, icon, iconClass, rowMetaHint, badge }) {
  if (loading) {
    return (
      <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading…
      </div>
    );
  }
  if (!rows.length) {
    return (
      <div className="card flex flex-col items-center gap-2 p-10 text-center">
        <Inbox className="h-8 w-8 text-slate-300" />
        <p className="text-sm font-semibold text-slate-600">Nothing here yet</p>
        <p className="text-xs text-slate-400">{emptyText}</p>
      </div>
    );
  }
  return (
    <div className="card divide-y divide-slate-100 overflow-hidden">
      {rows.map((r) => (
        <div key={r.address || r.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconClass}`}>{icon}</div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-800">
                {r.label || 'Wallet'}
                {badge?.(r)}
              </p>
              <a
                href={`${DEFAULT_ETHERSCAN}/${r.address}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-mono text-xs text-slate-400 hover:text-emerald-600"
              >
                <ShortAddress address={r.address} /> <Link2 className="h-3 w-3" />
              </a>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <span className="hidden text-[11px] text-slate-400 sm:block">
              {r.added_by ? (
                <>Added by <span className="font-mono"><ShortAddress address={r.added_by} /></span></>
              ) : (
                rowMetaHint
              )}
            </span>
            {onRemove && (
              <button
                onClick={() => onRemove(r.address)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-100 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-600 transition-colors hover:bg-red-100"
              >
                <Trash2 className="h-3.5 w-3.5" /> Remove
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function Gate({ icon, title, text }) {
  return (
    <div className="card flex flex-col items-center gap-3 p-12 text-center">
      {icon}
      <p className="text-lg font-bold text-slate-800">{title}</p>
      <p className="max-w-md text-sm text-slate-500">{text}</p>
    </div>
  );
}

function RoleExplainer() {
  return (
    <div className="card mb-6 p-6">
      <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-slate-400">
        <Info className="h-3.5 w-3.5" /> How roles work here
      </p>
      <div className="mt-4 grid gap-5 lg:grid-cols-3">
        <div>
          <p className="text-xs font-bold text-slate-800">1 · Who are you?</p>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
            Every person signs in as one of two <span className="font-semibold text-slate-700">identity types</span>:
          </p>
          <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-slate-500">
            <li className="flex gap-1.5">
              <Wallet className="mt-0.5 h-3 w-3 shrink-0 text-indigo-500" />
              <span><span className="font-semibold text-slate-700">Wallet</span> — MetaMask. Proves identity by signature, so it can sign a verdict.</span>
            </li>
            <li className="flex gap-1.5">
              <UserRound className="mt-0.5 h-3 w-3 shrink-0 text-emerald-500" />
              <span><span className="font-semibold text-slate-700">Account</span> — username + password. Cannot sign, so it can never approve.</span>
            </li>
          </ul>
        </div>
        <div>
          <p className="text-xs font-bold text-slate-800">2 · What can you do?</p>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
            Each identity carries one <span className="font-semibold text-slate-700">role</span> (admin &gt; auditor &gt; participant):
          </p>
          <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-slate-500">
            <li><span className="font-semibold text-violet-700">Admin</span> — manage accounts, roles, allowlists, system status.</li>
            <li><span className="font-semibold text-indigo-700">Auditor</span> — review and approve verdicts (wallet only).</li>
            <li><span className="font-semibold text-slate-700">Participant</span> — upload reports, submit forms, track your own submissions.</li>
          </ul>
        </div>
        <div>
          <p className="text-xs font-bold text-slate-800">3 · Where do I assign it?</p>
          <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-slate-500">
            <li><span className="font-semibold text-slate-700">Auditor allowlist</span> tab → add a wallet that may approve.</li>
            <li><span className="font-semibold text-slate-700">Administrators</span> tab → grant admin to a wallet.</li>
            <li><span className="font-semibold text-slate-700">Accounts</span> tab → create username users, set their role, reset passwords, deactivate access.</li>
            <li className="rounded-lg bg-amber-50 px-2 py-1.5 text-amber-700">
              <span className="font-semibold">Bootstrap admins</span> — the first admin wallet(s) come from{' '}
              <code className="font-mono text-[10px]">ADMIN_ADDRESSES</code> in the environment. They are always
              admin and cannot be deleted here, so you can never lock yourself out.
            </li>
          </ul>
        </div>
      </div>
      <p className="mt-4 text-[11px] text-slate-400">
        Roles are baked into the session at sign-in — after a change, sign out and sign back in.
      </p>
    </div>
  );
}

function AccountsPanel({ accounts, loading, canManage, onChanged }) {
  const [form, setForm] = useState({ username: '', email: '', password: '', role: 'participant' });
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState(null);
  const [localMessage, setLocalMessage] = useState(null);

  const setField = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setLocalError(null);
    setLocalMessage(null);
    if (!form.username.trim() || !form.password) {
      setLocalError('Username and password are required.');
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.post('/users', {
        username: form.username.trim(),
        email: form.email.trim() || undefined,
        password: form.password,
        role: form.role,
      });
      setLocalMessage(data.message);
      setForm({ username: '', email: '', password: '', role: 'participant' });
      await onChanged();
    } catch (err) {
      setLocalError(toUserMessage(err, 'Could not create the account.'));
    } finally {
      setBusy(false);
    }
  };

  const changeRole = async (account, role) => {
    setLocalError(null);
    setLocalMessage(null);
    try {
      const { data } = await api.patch(`/users/${account.id}`, { role });
      setLocalMessage(data.message);
      await onChanged();
    } catch (err) {
      setLocalError(toUserMessage(err, 'Could not change the role.'));
    }
  };

  const toggleActive = async (account) => {
    setLocalError(null);
    setLocalMessage(null);
    try {
      const { data } = await api.patch(`/users/${account.id}`, { is_active: !account.is_active });
      setLocalMessage(data.message);
      await onChanged();
    } catch (err) {
      setLocalError(toUserMessage(err, 'Could not update the account.'));
    }
  };

  const resetPassword = async (account) => {
    const next = window.prompt(`New password for "${account.username}" (min 10 characters):`);
    if (!next) return;
    setLocalError(null);
    setLocalMessage(null);
    try {
      const { data } = await api.post(`/users/${account.id}/password`, { new_password: next });
      setLocalMessage(data.message);
      await onChanged();
    } catch (err) {
      setLocalError(toUserMessage(err, 'Could not reset the password.'));
    }
  };

  return (
    <div className="space-y-6">
      {canManage && (
        <form onSubmit={submit} className="card p-6">
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
            <span className="inline-flex items-center gap-1.5"><UserPlusIcon /> Create an account</span>
          </p>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
            Username + password users can upload reports and submit forms. They can never approve
            verdicts — that always requires a wallet. Promote one to admin below if needed.
          </p>
          <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <input value={form.username} onChange={setField('username')} placeholder="Username" className="input" />
            <input value={form.email} onChange={setField('email')} placeholder="Email (optional)" className="input" />
            <input type="password" value={form.password} onChange={setField('password')} placeholder="Password (min 10 chars)" className="input" />
            <select value={form.role} onChange={setField('role')} className="input">
              <option value="participant">Role: Participant</option>
              <option value="admin">Role: Admin</option>
            </select>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              Create account
            </button>
          </div>
          {localError && <p className="mt-3 text-xs font-medium text-red-600">{localError}</p>}
          {localMessage && <p className="mt-3 text-xs font-medium text-emerald-600">{localMessage}</p>}
        </form>
      )}

      {loading ? (
        <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </div>
      ) : !accounts.length ? (
        <div className="card flex flex-col items-center gap-2 p-10 text-center">
          <Inbox className="h-8 w-8 text-slate-300" />
          <p className="text-sm font-semibold text-slate-600">No accounts yet</p>
          <p className="text-xs text-slate-400">
            People can also sign up themselves from the login screen.
          </p>
        </div>
      ) : (
        <div className="card divide-y divide-slate-100 overflow-hidden">
          {accounts.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                  <UserRound className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <p className="flex items-center gap-2 truncate text-sm font-semibold text-slate-800">
                    {a.username}
                    {!a.is_active && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500">Deactivated</span>
                    )}
                    {a.locked && (
                      <span className="rounded-full bg-red-50 px-2 py-0.5 text-[10px] font-bold text-red-500">Locked</span>
                    )}
                  </p>
                  <p className="truncate text-[11px] text-slate-400">
                    {a.email || 'no email'} · last sign-in{' '}
                    {a.last_login_at ? new Date(a.last_login_at).toLocaleString() : 'never'}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full px-2.5 py-1 text-[10px] font-bold tracking-wide ${
                    a.role === 'admin'
                      ? 'bg-violet-100 text-violet-700'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {a.role.toUpperCase()}
                </span>
                {canManage && (
                  <>
                    <select
                      value={a.role}
                      onChange={(e) => changeRole(a, e.target.value)}
                      className="input w-auto py-1 text-xs"
                      title="Change role"
                    >
                      <option value="participant">Participant</option>
                      <option value="admin">Admin</option>
                    </select>
                    <button
                      onClick={() => resetPassword(a)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition-colors hover:bg-slate-50"
                    >
                      <RotateCcw className="h-3.5 w-3.5" /> Password
                    </button>
                    <button
                      onClick={() => toggleActive(a)}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition-colors ${
                        a.is_active
                          ? 'border-red-100 bg-red-50 text-red-600 hover:bg-red-100'
                          : 'border-emerald-100 bg-emerald-50 text-emerald-600 hover:bg-emerald-100'
                      }`}
                    >
                      {a.is_active ? <UserX className="h-3.5 w-3.5" /> : <UserCheck2 className="h-3.5 w-3.5" />}
                      {a.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {!canManage && !loading && (
        <p className="text-[11px] text-slate-400">
          You are an auditor — this view is read-only. Ask an admin to manage accounts.
        </p>
      )}
    </div>
  );
}

function UserPlusIcon() {
  return <UserRound className="h-3.5 w-3.5" />;
}