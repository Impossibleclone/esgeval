// Users & Roles — one place to manage who can do what (RBAC §9/§11).
// Tabs: Auditor allowlist (approve verdicts) + Administrators (governance).
// Admins manage both; auditors get a read-only view of both.

import { useEffect, useState } from 'react';
import {
  UserCheck, ShieldCheck, Crown, Trash2, Plus, Loader2, ShieldAlert, Inbox, Link2, Lock, KeyRound,
} from 'lucide-react';
import { api } from '../lib/auth';
import { useAuth } from '../context/AuthContext';
import { PageHeader, ShortAddress } from '../components/ui';

const DEFAULT_ETHERSCAN = 'https://amoy.polygonscan.com/address';

const TABS = [
  { id: 'auditors', label: 'Auditor allowlist', hint: 'Wallets that can approve verdicts' },
  { id: 'admins', label: 'Administrators', hint: 'Wallets with full governance access' },
];

export default function UsersRolesPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState('auditors');

  const [auditors, setAuditors] = useState([]);
  const [admins, setAdmins] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);

  const load = async () => {
    setStatus('loading');
    setError(null);
    try {
      const [a, m] = await Promise.all([api.get('/auditors'), api.get('/admins')]);
      setAuditors(a.data.auditors || []);
      setAdmins(m.data.admins || []);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  };

  useEffect(() => {
    if (user?.isAdmin || user?.isAuditor) load();
  }, [user]);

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
      setError(err?.response?.data?.detail || `Could not add ${kind.slice(0, -1)}.`);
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
      setError(err?.response?.data?.detail || `Could not remove ${kind.slice(0, -1)}.`);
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

      {tab === 'auditors' ? (
        <AllowlistPanel
          kind="auditors"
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
      ) : (
        <AdminPanel
          canManage={canManage}
          loading={status === 'loading'}
          rows={admins}
          onAdd={(address) => handleAdd('admins', address)}
          onRemove={(addr) => handleRemove('admins', addr)}
          error={error}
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

function AllowlistPanel({ kind, canManage, loading, rows, onAdd, onRemove, addPlaceholder, labelPlaceholder, emptyText, addCopy, icon, iconClass, rowMetaHint }) {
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
      .catch((err) => setLocalError(err?.response?.data?.detail || 'Could not add.'))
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
      .catch((err) => setLocalError(err?.response?.data?.detail || 'Could not add.'))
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