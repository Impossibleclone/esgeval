// System Status — operate the whole stack from the app, no file edits.
// Admins see the full integration picture (/system/status); everyone else
// sees the public /health baseline. Secrets are never exposed — only whether
// each capability is configured.

import { useEffect, useState } from 'react';
import {
  Activity, Database, HardDrive, Boxes, Cpu, CheckCircle2, XCircle, AlertTriangle, Loader2, ShieldCheck, FileSpreadsheet, KeyRound, Server,
} from 'lucide-react';
import { api } from '../lib/auth';
import { useAuth } from '../context/authContext';
import { PageHeader } from '../components/ui';

function StatusPill({ ok }) {
  if (ok === null || ok === undefined) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-bold text-slate-500">
        <Loader2 className="h-3 w-3 animate-spin" /> Checking
      </span>
    );
  }
  return ok ? (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700 ring-1 ring-inset ring-emerald-200">
      <CheckCircle2 className="h-3 w-3" /> Configured
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-amber-700 ring-1 ring-inset ring-amber-200">
      <XCircle className="h-3 w-3" /> Missing
    </span>
  );
}

export default function SystemStatusPage() {
  const { user } = useAuth();
  const isAdmin = user?.isAdmin;
  const [adminData, setAdminData] = useState(null);
  const [health, setHealth] = useState(null);
  const [kpiCount, setKpiCount] = useState(null);
  const [adminErr, setAdminErr] = useState(false);
  const [status, setStatus] = useState('loading'); // loading | ready | error

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const h = await api.get('/health');
        if (mounted) setHealth(h.data);
        const k = await api.get('/kpis');
        if (mounted) setKpiCount(k.data.count);
      } catch {
        if (mounted) setStatus('error');
      }
      if (isAdmin) {
        try {
          const s = await api.get('/system/status');
          if (mounted) setAdminData(s.data);
        } catch {
          if (mounted) setAdminErr(true);
        }
      }
      if (mounted) setStatus('ready');
    })();
    return () => {
      mounted = false;
    };
  }, [isAdmin]);

  if (status === 'loading') {
    return (
      <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Checking system…
      </div>
    );
  }
  if (status === 'error') {
    return <div className="card p-10 text-center text-sm text-red-600">Backend unreachable.</div>;
  }

  const s = adminData; // may be null for non-admins
  const own = { wallet: user?.wallet, username: user?.username, role: user?.role };

  return (
    <div>
      <PageHeader
        icon={Activity}
        title="System Status"
        description={
          isAdmin
            ? 'Operational picture of the whole stack — integrations, benchmark file, auth hardening and live counts.'
            : 'Integration status for the live stack. Sign in as an admin for the full operational picture.'
        }
        actions={
          <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-semibold text-slate-500">
            <Server className="h-3 w-3" />
            Backend {health?.status || '—'} · DB {health?.db || '—'}
          </span>
        }
      />

      {adminErr && (
        <p className="mb-6 rounded-xl border border-amber-100 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-700">
          Full operational data is admin-only — showing the public subset.
        </p>
      )}

      {/* Integration cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <IntegrationCard
          icon={<HardDrive className="h-5 w-5" />}
          iconClass="bg-sky-50 text-sky-600"
          title="IPFS · Pinata"
          ok={health?.pinata_configured}
          detail={health?.pinata_configured ? 'Reports pin to IPFS with provenance on-chain.' : 'Set PINATA_API_KEY / PINATA_SECRET_API_KEY.'}
        />
        <IntegrationCard
          icon={<Cpu className="h-5 w-5" />}
          iconClass="bg-rose-50 text-rose-600"
          title="AI Extraction · Groq"
          ok={health?.groq_configured}
          detail={health?.groq_configured && s ? `Model: ${s.integrations.ai_model || 'default'}.` : health?.groq_configured ? 'Large-report RAG + single-pass extraction ready.' : 'Set GROQ_API_KEY. RAG chunks with BAAI/bge-small.'}
        />
        <IntegrationCard
          icon={<Boxes className="h-5 w-5" />}
          iconClass="bg-violet-50 text-violet-600"
          title="Blockchain · Polygon Amoy"
          ok={health?.chain_configured}
          detail={(s?.integrations) && !s.integrations.chain
            ? `Missing: ${['chain_rpc', 'chain_contract', 'chain_key'].filter((k) => !s.integrations[k]).join(', ')}.`
            : 'Verdicts commit to the ESG registry contract.'}
        />
        <IntegrationCard
          icon={<Database className="h-5 w-5" />}
          iconClass="bg-emerald-50 text-emerald-600"
          title="PostgreSQL"
          ok={s ? s.db_connected : health?.db === 'connected' || null}
          detail={s ? 'Schema applied via self-healing migrations.' : health?.db === 'connected' ? 'Schema applied via self-healing migrations.' : 'Database unreachable.'}
        />
      </div>

      {/* Counts */}
      {s?.counts ? (
        <div className="mt-6 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {[
            ['Reports', s.counts.reports_total],
            ['Awaiting audit', s.counts.awaiting_audit],
            ['Verified', s.counts.verified],
            ['Auditors', s.counts.auditors],
            ['Admins (env)', s.counts.admins_bootstrap],
            ['Admins (runtime)', s.counts.admins_runtime],
          ].map(([label, value]) => (
            <div key={label} className="card p-4 text-center">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">{label}</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          {[
            ['KPI registry', kpiCount ?? '—'],
            ['Your role', (own.role || 'participant')],
            ['Identity', own.wallet ? `${own.wallet.slice(0, 6)}…${own.wallet.slice(-4)}` : (own.username || '—')],
          ].map(([label, value]) => (
            <div key={label} className="card p-4 text-center">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">{label}</p>
              <p className="mt-1 text-xl font-bold capitalize text-slate-900">{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Admin-only operational cards */}
      {s && (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <div className="card flex items-start gap-4 p-6">
            <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${s.benchmark_present ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'}`}>
              <FileSpreadsheet className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-bold text-slate-800">Benchmark workbook</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">
                {s.benchmark_present
                  ? 'esg_benchmarks.xlsx is mounted — industry-relative scoring is active.'
                  : 'Missing — submissions fall back to pure implied scoring (no industry percentile).'}
              </p>
            </div>
            <span className="ml-auto"><StatusPill ok={s.benchmark_present} /></span>
          </div>

          <div className="card flex items-start gap-4 p-6">
            <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${s.auth.jwt_secret_is_default ? 'bg-amber-50 text-amber-600' : 'bg-emerald-50 text-emerald-600'}`}>
              <KeyRound className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-bold text-slate-800">Auth hardening</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">
                {s.auth.jwt_secret_is_default
                  ? `JWT_SECRET is still the dev default — set a strong secret before production. Sessions last ${s.auth.jwt_ttl_hours}h.`
                  : `Custom JWT_SECRET active. Sessions last ${s.auth.jwt_ttl_hours}h.`}
              </p>
            </div>
            <span className="ml-auto"><StatusPill ok={!s.auth.jwt_secret_is_default} /></span>
          </div>

          <div className="card flex items-start gap-4 p-6">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <ShieldCheck className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-bold text-slate-800">RBAC</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">
                {s.auth.admin_bootstrap_count} bootstrap admin(s) from ADMIN_ADDRESSES plus {s.counts.admins_runtime} runtime admin(s) — managed in-app on the Users &amp; Roles page.
              </p>
            </div>
          </div>

          <div className="card flex items-start gap-4 p-6">
            <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${s.benchmark_present ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'}`}>
              <AlertTriangle className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-bold text-slate-800">Pipeline health</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">
                {s.counts.awaiting_audit > 0
                  ? `${s.counts.awaiting_audit} report(s) queued for audit — open the Audit Dashboard.`
                  : 'No reports awaiting audit. The pipeline is idle.'}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function IntegrationCard({ icon, iconClass, title, ok, detail }) {
  return (
    <div className="card p-5">
      <div className="flex items-center justify-between">
        <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${iconClass}`}>{icon}</span>
        <StatusPill ok={ok} />
      </div>
      <p className="mt-3 text-sm font-bold text-slate-800">{title}</p>
      <p className="mt-1 text-xs leading-relaxed text-slate-500">{detail}</p>
    </div>
  );
}