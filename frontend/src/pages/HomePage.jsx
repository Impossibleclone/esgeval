// Role-aware landing page. Content adapts to the signed-in user's role:
// every role can submit; auditors/admins additionally see the audit queue;
// admins additionally manage the auditor allowlist.

import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  UploadCloud, ClipboardCheck, ShieldCheck, UserCheck, ArrowRight,
  LayoutDashboard, FileSearch, CheckCircle2, Lock, Activity,
} from 'lucide-react';
import { useAuth } from '../context/authContext';
import { api } from '../lib/auth';
import { PageHeader, ShortAddress, StatCard } from '../components/ui';

export default function HomePage() {
  const { user, roleMeta } = useAuth();
  const [queueCount, setQueueCount] = useState(null);
  const [auditorCount, setAuditorCount] = useState(null);

  useEffect(() => {
    let mounted = true;
    if (user?.isAuditor) {
      api
        .get('/reports', { params: { status: 'AWAITING_AUDIT' } })
        .then((r) => mounted && setQueueCount(r.data.length))
        .catch(() => {});
    }
    if (user?.isAdmin) {
      api
        .get('/auditors')
        .then((r) => mounted && setAuditorCount(r.data.count))
        .catch(() => {});
    }
    return () => {
      mounted = false;
    };
  }, [user?.isAuditor, user?.isAdmin]);

  const roleName = user ? `${user.role.charAt(0).toUpperCase()}${user.role.slice(1)}` : '';

  return (
    <div className="space-y-6">
      <PageHeader
        icon={LayoutDashboard}
        title={`Welcome, ${roleName}`}
        description="Your workspace, scoped to your role."
        actions={
          <span className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-[11px] font-bold tracking-wide ${roleMeta?.cls || 'bg-slate-100 text-slate-600'}`}>
            {roleName.toUpperCase()}
            <span className="font-mono text-slate-400">
              {user?.wallet ? <ShortAddress address={user.wallet} /> : user?.username}
            </span>
          </span>
        }
      />

      {/* Stats, role-aware */}
      {(user?.isAuditor || user?.isAdmin) && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {user?.isAuditor && (
            <Link to="/audit" className="transition-opacity hover:opacity-90">
              <StatCard
                icon={ShieldCheck}
                label="Awaiting audit"
                value={queueCount === null ? '…' : queueCount}
                sub="Reports queued for your approval"
                iconClass="bg-indigo-50 text-indigo-600"
              />
            </Link>
          )}
          {user?.isAdmin && (
            <Link to="/roles" className="transition-opacity hover:opacity-90">
              <StatCard
                icon={UserCheck}
                label="Allowlisted auditors"
                value={auditorCount === null ? '…' : auditorCount}
                sub="Wallets that can finalize verdicts"
                iconClass="bg-violet-50 text-violet-600"
              />
            </Link>
          )}
          <StatCard
            icon={CheckCircle2}
            label="Your role"
            value={roleName}
            sub={user?.isAdmin ? 'Full governance access' : user?.isAuditor ? 'Approve + submit' : 'Submit only'}
            iconClass="bg-emerald-50 text-emerald-600"
          />
        </div>
      )}

      {/* Actions */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Link
          to="/upload"
          className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
        >
          <div className="flex items-start justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
              <UploadCloud className="h-5 w-5" />
            </span>
            <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-emerald-500" />
          </div>
          <p className="mt-4 text-sm font-semibold text-slate-900">Report Ingestion</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Upload a PDF — 39 KPIs extracted, scored and queued for audit.
          </p>
        </Link>

        <Link
          to="/forms"
          className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
        >
          <div className="flex items-start justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
              <ClipboardCheck className="h-5 w-5" />
            </span>
            <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-teal-500" />
          </div>
          <p className="mt-4 text-sm font-semibold text-slate-900">Structured Entry</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Enter KPI values directly — same scoring and audit pipeline.
          </p>
        </Link>

        <Link
          to="/submissions"
          className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
        >
          <div className="flex items-start justify-between">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-50 text-slate-600">
              <FileSearch className="h-5 w-5" />
            </span>
            <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-500" />
          </div>
          <p className="mt-4 text-sm font-semibold text-slate-900">Submissions</p>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Every report with its score, extraction mode and provenance.
          </p>
        </Link>

        {user?.isAuditor && (
          <Link
            to="/audit"
            className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
          >
            <div className="flex items-start justify-between">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                <FileSearch className="h-5 w-5" />
              </span>
              <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-indigo-500" />
            </div>
            <p className="mt-4 text-sm font-semibold text-slate-900">Audit Dashboard</p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Review reports and approve with your wallet signature.
            </p>
          </Link>
        )}

        {user?.isAdmin && (
          <Link
            to="/roles"
            className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
          >
            <div className="flex items-start justify-between">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-50 text-violet-600">
                <UserCheck className="h-5 w-5" />
              </span>
              <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-violet-500" />
            </div>
            <p className="mt-4 text-sm font-semibold text-slate-900">Users &amp; Roles</p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Grant or revoke auditor and admin access.
            </p>
          </Link>
        )}

        {user?.isAdmin && (
          <Link
            to="/status"
            className="group rounded-2xl border border-slate-200 bg-white p-5 transition-shadow hover:shadow-md"
          >
            <div className="flex items-start justify-between">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                <Activity className="h-5 w-5" />
              </span>
              <ArrowRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-slate-500" />
            </div>
            <p className="mt-4 text-sm font-semibold text-slate-900">System Status</p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Integrations, configuration and live counts.
            </p>
          </Link>
        )}
      </div>

      {/* Flow summary */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5">
        <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">
          How a verdict is produced
        </p>
        <ol className="mt-3 grid grid-cols-1 gap-3 text-xs text-slate-600 sm:grid-cols-4">
          {[
            ['1 · Submit', 'Company uploads a report or form.'],
            ['2 · AI + Score', 'AI extracts 39 KPIs and scores them.'],
            ['3 · Audit', 'An auditor signs the approval with their wallet.'],
            ['4 · Immutable', 'The verdict is written to the public ledger.'],
          ].map(([t, d]) => (
            <li key={t} className="rounded-xl bg-slate-50 p-3">
              <p className="font-semibold text-slate-800">{t}</p>
              <p className="mt-1 leading-relaxed text-slate-500">{d}</p>
            </li>
          ))}
        </ol>
        <p className="mt-3 flex items-center gap-1.5 text-[11px] text-slate-400">
          <Lock className="h-3 w-3" />
          Every step is gated by role on the server.
        </p>
      </div>
    </div>
  );
}