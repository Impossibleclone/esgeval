// Auditor allowlist management — admin only (whitepaper §11 oracle governing).

import { useEffect, useState } from 'react';
import { UserCheck, Trash2, Plus, Loader2, ShieldAlert, ShieldCheck, Link2, Inbox } from 'lucide-react';
import { api } from '../lib/auth';
import { useAuth } from '../context/AuthContext';
import { PageHeader, ShortAddress } from '../components/ui';

const DEFAULT_ETHERSCAN = 'https://amoy.polygonscan.com/address';

export default function AuditorsPage() {
  const { user } = useAuth();
  const [auditors, setAuditors] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [address, setAddress] = useState('');
  const [label, setLabel] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);

  const load = async () => {
    setStatus('loading');
    try {
      const { data } = await api.get('/auditors');
      setAuditors(data.auditors || []);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  };

  useEffect(() => {
    if (user?.isAdmin || user?.isAuditor) load();
  }, [user]);

  if (!user) {
    return <Gate icon={<ShieldAlert className="h-10 w-10 text-slate-300" />} title="Sign in with MetaMask" text="Connect your wallet to manage or view the auditor allowlist." />;
  }
  if (!user.isAdmin && !user.isAuditor) {
    return (
      <Gate
        icon={<ShieldAlert className="h-10 w-10 text-slate-300" />}
        title="Auditor-role required"
        text="Only allowlisted auditors and admins can view this list. Ask an admin to add your wallet."
      />
    );
  }

  const canManage = user.isAdmin;
  if (!canManage) {
    // Auditors can view the list but not edit.
    return (
      <div>
        <PageHeader
          icon={UserCheck}
          title="Auditor Allowlist"
          description="Oracle wallets permitted to approve reports (read-only view for auditors)."
        />
        <AuditorList loading={status === 'loading'} auditors={auditors} />
      </div>
    );
  }

  const handleAdd = async (e) => {
    e.preventDefault();
    const trimmed = address.trim();
    if (!/^0x[a-fA-F0-9]{40}$/.test(trimmed)) {
      setError('Enter a valid 0x… wallet address.');
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const { data } = await api.post('/auditors', { address: trimmed, label: label.trim() || null });
      setMessage(data.message);
      setAddress('');
      setLabel('');
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not add auditor.');
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async (addr) => {
    if (!window.confirm(`Remove ${addr} from the auditor allowlist?`)) return;
    setError(null);
    setMessage(null);
    try {
      const { data } = await api.delete(`/auditors/${addr}`);
      setMessage(data.message);
      await load();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not remove auditor.');
    }
  };

  return (
    <div>
      <PageHeader
        icon={UserCheck}
        title="Auditor Allowlist"
        description="Oracle wallets permitted to approve reports — managed by admins only. Sign-offs from non-allowlisted wallets are rejected."
      />

      {/* Add form */}
      <form onSubmit={handleAdd} className="card mb-6 p-6">
        <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">Add an auditor</p>
        <div className="mt-4 grid gap-3 md:grid-cols-[1fr_1fr_auto]">
          <input
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="0x auditor wallet address"
            className="input font-mono"
          />
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Label (e.g. NIST Lead Auditor)"
            className="input"
          />
          <button
            type="submit"
            disabled={busy}
            className="btn-primary disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
            Add auditor
          </button>
        </div>
        {error && <p className="mt-3 text-xs font-medium text-red-600">{error}</p>}
        {message && <p className="mt-3 text-xs font-medium text-emerald-600">{message}</p>}
      </form>

      {/* List */}
      <AuditorList loading={status === 'loading'} auditors={auditors} onRemove={canManage ? handleRemove : null} />
    </div>
  );
}

function AuditorList({ loading, auditors, onRemove }) {
  if (loading) {
    return (
      <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading allowlist…
      </div>
    );
  }
  if (!auditors.length) {
    return (
      <div className="card flex flex-col items-center gap-2 p-10 text-center">
        <Inbox className="h-8 w-8 text-slate-300" />
        <p className="text-sm font-semibold text-slate-600">No auditors yet</p>
        <p className="text-xs text-slate-400">Navigate to the Auditor page so an allowlisted wallet can be added.</p>
      </div>
    );
  }
  return (
    <div className="card divide-y divide-slate-100 overflow-hidden">
      {auditors.map((a) => (
        <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-800">
                {a.label || 'Unlabelled auditor'}
              </p>
              <a
                href={`${DEFAULT_ETHERSCAN}/${a.address}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-mono text-xs text-slate-400 hover:text-emerald-600"
              >
                <ShortAddress address={a.address} /> <Link2 className="h-3 w-3" />
              </a>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <span className="hidden text-xs text-slate-400 sm:block">
              Added by <span className="font-mono">{a.added_by ? <ShortAddress address={a.added_by} /> : '—'}</span>
            </span>
            {onRemove && (
              <button
                onClick={() => onRemove(a.address)}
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