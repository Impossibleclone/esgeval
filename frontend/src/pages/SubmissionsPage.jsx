// Submissions — full operator view of every report in the pipeline.
// Admins/auditors see everything; participants see only their own records
// (server-side via `mine=true` — the API never leaks others' submissions).

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileText, Inbox, Loader2, ChevronDown, ChevronUp, User, Fingerprint, ShieldCheck, Link2,
  Lock, AlertTriangle, FileJson, ScanSearch,
} from 'lucide-react';
import { api } from '../lib/auth';
import { useAuth } from '../context/authContext';
import { PageHeader, ShortAddress, ScorePill } from '../components/ui';
import { EvidenceList, EvidenceSummary } from '../components/Evidence';
import { ipfsUrl } from '../lib/ipfs';

const DEFAULT_ETHERSCAN = 'https://amoy.polygonscan.com/address';

const STATUS_META = {
  PENDING: { label: 'Pending', cls: 'bg-slate-100 text-slate-600' },
  AWAITING_AUDIT: { label: 'Awaiting audit', cls: 'bg-amber-50 text-amber-700' },
  VERIFIED: { label: 'Verified', cls: 'bg-emerald-50 text-emerald-700' },
  REJECTED: { label: 'Rejected', cls: 'bg-red-50 text-red-700' },
};

const MODE_META = {
  single_pass: { label: 'Single-pass AI', cls: 'bg-sky-50 text-sky-700' },
  rag: { label: 'RAG-assisted', cls: 'bg-violet-50 text-violet-700' },
  'rag+fallback': { label: 'RAG + coverage sweep', cls: 'bg-fuchsia-50 text-fuchsia-700' },
};

const FILTERS = [
  { id: 'ALL', label: 'All' },
  { id: 'AWAITING_AUDIT', label: 'Awaiting audit' },
  { id: 'VERIFIED', label: 'Verified' },
  { id: 'REJECTED', label: 'Rejected' },
  { id: 'PENDING', label: 'Pending' },
];

export default function SubmissionsPage() {
  const { user } = useAuth();
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [filter, setFilter] = useState('ALL');
  const [openId, setOpenId] = useState(null);

  // A session can be cleared while the page is mounted — never assume a user.
  const mine = !(user?.isAuditor || user?.isAdmin);

  // Pure fetch (no state changes) so effects can call it without setting
  // state synchronously.
  const fetchRows = useCallback(async () => {
    const { data } = await api.get('/reports', { params: { status: 'ALL', mine: mine || undefined } });
    return data || [];
  }, [mine]);

  useEffect(() => {
    let cancelled = false;
    if (!user) return undefined;
    fetchRows()
      .then((data) => {
        if (cancelled) return;
        setRows(data);
        setStatus('ready');
      })
      .catch(() => {
        if (!cancelled) setStatus('error');
      });
    return () => {
      cancelled = true;
    };
  }, [fetchRows, user]);

  const filtered = useMemo(
    () => (filter === 'ALL' ? rows : rows.filter((r) => r.status === filter)),
    [rows, filter],
  );

  if (!user) {
    return (
      <div className="card flex flex-col items-center gap-3 p-12 text-center">
        <Lock className="h-10 w-10 text-slate-300" />
        <p className="text-lg font-bold text-slate-800">Sign in to see submissions</p>
        <p className="max-w-md text-sm leading-relaxed text-slate-500">
          Reports that are still in review are private to the company that filed
          them. Sign in with the wallet or account that submitted the report.
        </p>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        icon={FileText}
        title="Submissions"
        description={
          mine
            ? 'Everything you have submitted — status, score and provenance.'
            : 'The whole pipeline, newest first — extraction, score, verdict, provenance.'
        }
      />

      {/* Filters */}
      <div className="mb-6 flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => {
          const count = f.id === 'ALL' ? rows.length : rows.filter((r) => r.status === f.id).length;
          return (
            <button
              key={f.id}
              onClick={() => setFilter(f.id)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${
                filter === f.id
                  ? 'bg-slate-900 text-white'
                  : 'border border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
              }`}
            >
              {f.label}
              <span className={`rounded-full px-1.5 text-[10px] ${filter === f.id ? 'bg-white/20' : 'bg-slate-100 text-slate-400'}`}>{count}</span>
            </button>
          );
        })}
        {mine && (
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1.5 text-[11px] font-medium text-slate-500">
            <User className="h-3 w-3" /> Showing your submissions only
          </span>
        )}
      </div>

      {/* List */}
      {status === 'loading' && (
        <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading submissions…
        </div>
      )}
      {status === 'error' && (
        <div className="card p-10 text-center text-sm text-red-600">Could not load submissions.</div>
      )}
      {status === 'ready' && !filtered.length && (
        <div className="card flex flex-col items-center gap-2 p-10 text-center">
          <Inbox className="h-8 w-8 text-slate-300" />
          <p className="text-sm font-semibold text-slate-600">No submissions{filter !== 'ALL' ? ` in “${filter}”` : ''}</p>
          <p className="text-xs text-slate-400">
            {mine ? 'Upload a report or use the structured form to get started.' : 'Nothing here yet.'}
          </p>
        </div>
      )}

      <div className="space-y-3">
        {filtered.map((r) => (
          <SubmissionRow key={r.id} row={r} open={openId === r.id} onToggle={() => setOpenId(openId === r.id ? null : r.id)} />
        ))}
      </div>
    </div>
  );
}

function SubmissionRow({ row, open, onToggle }) {
  const meta = STATUS_META[row.status] || STATUS_META.PENDING;
  const mode = MODE_META[row.extraction_mode];
  const onchain = Boolean(row.contract_address);
  const sourceLabel = row.source === 'form' ? 'Structured form' : 'AI extraction';

  return (
    <div className="card overflow-hidden">
      <button onClick={onToggle} className="flex w-full flex-wrap items-center gap-4 px-6 py-4 text-left transition-colors hover:bg-slate-50">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
          <FileText className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-bold text-slate-900">{row.company_id}</p>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${meta.cls}`}>{meta.label}</span>
            {onchain && (
              <span className="inline-flex items-center gap-1 rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-bold text-violet-700 ring-1 ring-inset ring-violet-200">
                <ShieldCheck className="h-3 w-3" /> On-chain
              </span>
            )}
            {(row.corrections || []).length > 0 && (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold text-amber-700 ring-1 ring-inset ring-amber-200">
                Corrected by auditor
              </span>
            )}
            <EvidenceSummary evidence={row.evidence} />
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
            <span>#{row.id}</span>
            <span>{sourceLabel}</span>
            {row.reporting_period && <span>{row.reporting_period}</span>}
            {row.timestamp && <span>{new Date(row.timestamp).toLocaleString()}</span>}
            <span className="inline-flex items-center gap-1">
              <Fingerprint className="h-3 w-3" />
              {mode ? mode.label : row.extraction_mode || '—'}
            </span>
            <span className="inline-flex items-center gap-1">
              <User className="h-3 w-3" />
              <ShortAddress address={row.submitted_by} />
            </span>
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <ScorePill score={row.provisional_score} />
          {open ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
        </div>
      </button>

      {open && (
        <div className="border-t border-slate-100 bg-slate-50/60 px-6 py-5">
          {row.status === 'REJECTED' && row.audit_note && (
            <div className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3">
              <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-red-700">
                <AlertTriangle className="h-3.5 w-3.5" /> Rejected — reason
              </p>
              <p className="mt-1 text-xs leading-relaxed text-red-900">{row.audit_note}</p>
              <p className="mt-1 text-[11px] text-red-700/80">
                This report was never written on-chain. Correct the document and submit it again.
              </p>
            </div>
          )}
          {row.status !== 'REJECTED' && row.audit_note && (
            <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-amber-700">Auditor note</p>
              <p className="mt-1 text-xs leading-relaxed text-amber-900">{row.audit_note}</p>
            </div>
          )}
          <div className="grid gap-5 lg:grid-cols-2">
            {/* Score breakdown */}
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Score breakdown</p>
              {row.score_breakdown ? (
                <div className="mt-2 space-y-2">
                  <PillarBar label="Environment" value={row.score_breakdown.pillar_scores?.E} />
                  <PillarBar label="Social" value={row.score_breakdown.pillar_scores?.S} />
                  <PillarBar label="Governance" value={row.score_breakdown.pillar_scores?.G} />
                  <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400">
                    <span>Implied</span>
                    <span className="font-mono font-semibold text-slate-600">{row.score_breakdown.implied_final}</span>
                    <span>Industry index</span>
                    <span className="font-mono font-semibold text-slate-600">{row.score_breakdown.industry_index}</span>
                  </div>
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-400">Score not computed yet.</p>
              )}
            </div>

            {/* Verdict + provenance */}
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Verdict & provenance</p>
              <div className="mt-2 space-y-2 text-xs text-slate-600">
                <KV k="Status" v={row.status} />
                <KV k="Source" v={sourceLabel} />
                <KV k="Reporting period" v={row.reporting_period || '—'} />
                <KV k="Extraction mode" v={mode ? mode.label : (row.extraction_mode || 'single_pass')} />
                <KV k="Submitted by" v={row.submitted_by ? <a className="font-mono text-emerald-600 hover:underline" href={`${DEFAULT_ETHERSCAN}/${row.submitted_by}`} target="_blank" rel="noopener noreferrer"><ShortAddress address={row.submitted_by} /></a> : '—'} />
                <KV k="Auditor" v={row.auditor_address ? <a className="font-mono text-emerald-600 hover:underline" href={`${DEFAULT_ETHERSCAN}/${row.auditor_address}`} target="_blank" rel="noopener noreferrer"><ShortAddress address={row.auditor_address} /></a> : '—'} />
                <KV k="IPFS CID" v={row.cid ? <span className="font-mono">{row.cid.slice(0, 20)}…</span> : '—'} />
                <KV
                  k="Verdict manifest"
                  v={row.verdict_cid ? (
                    <a className="inline-flex items-center gap-1 font-mono text-emerald-600 hover:underline" href={ipfsUrl(row.verdict_cid)} target="_blank" rel="noopener noreferrer">
                      <FileJson className="h-3 w-3" /> {row.verdict_cid.slice(0, 20)}…
                    </a>
                  ) : '—'}
                />
                <KV
                  k="Tx hash"
                  v={row.tx_hash ? (
                    <a className="inline-flex items-center gap-1 font-mono text-emerald-600 hover:underline" href={`https://amoy.polygonscan.com/tx/${row.tx_hash}`} target="_blank" rel="noopener noreferrer">
                      <ShortAddress address={row.tx_hash} /> <Link2 className="h-3 w-3" />
                    </a>
                  ) : '—'}
                />
                {row.status === 'VERIFIED' && (
                  <div className="flex flex-wrap gap-2 pt-2">
                    <Link to={`/receipt/${row.id}`} className="btn-secondary !px-3 !py-1.5 !text-[11px]">
                      <FileJson className="h-3.5 w-3.5" /> Regulator receipt
                    </Link>
                    <Link to={`/verify/${row.id}`} className="btn-secondary !px-3 !py-1.5 !text-[11px]">
                      <ScanSearch className="h-3.5 w-3.5" /> Verify independently
                    </Link>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Metric snapshot */}
          {row.metrics && Object.keys(row.metrics).length > 0 && (
            <div className="mt-5">
              <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">
                Extracted metrics ({Object.keys(row.metrics).length})
              </p>
              <div className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
                {Object.entries(row.metrics)
                  .filter(([, v]) => Number(v) > 0)
                  .sort((a, b) => Number(b[1]) - Number(a[1]))
                  .slice(0, 12)
                  .map(([k, v]) => (
                    <div key={k} className="flex items-baseline justify-between gap-2 rounded-lg bg-white px-3 py-1.5 ring-1 ring-inset ring-slate-100">
                      <span className="truncate text-[10px] font-medium text-slate-500">{k.replace(/_/g, ' ')}</span>
                      <span className="shrink-0 font-mono text-xs font-bold text-slate-700">{v}</span>
                    </div>
                  ))}
              </div>
            </div>
          )}

          <div className="mt-5">
            <EvidenceList evidence={row.evidence} corrections={row.corrections} limit={8} />
          </div>
        </div>
      )}
    </div>
  );
}

function PillarBar({ label, value }) {
  return (
    <div className="flex items-center gap-3">
      <span className="w-24 shrink-0 text-[11px] font-medium text-slate-500">{label}</span>
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
        <div
          className={`h-full rounded-full ${value >= 70 ? 'bg-emerald-500' : value >= 40 ? 'bg-amber-500' : 'bg-red-500'}`}
          style={{ width: `${Math.max(0, Math.min(100, value ?? 0))}%` }}
        />
      </div>
      <span className="w-8 shrink-0 text-right font-mono text-xs font-bold text-slate-700">{value ?? '—'}</span>
    </div>
  );
}

function KV({ k, v }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <span className="shrink-0 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{k}</span>
      <span className="text-right text-slate-700">{v}</span>
    </div>
  );
}