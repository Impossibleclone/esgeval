import { useCallback, useEffect, useState } from 'react';
import {
  ShieldCheck, FileSearch, ExternalLink, Loader2, CheckCircle2, ChevronDown,
  ChevronUp, TrendingUp, RefreshCw, Gauge, AlertTriangle, AlertCircle, Inbox, Lock, ShieldAlert, Wallet,
  Pencil, Ban, Save, X, FileJson,
} from 'lucide-react';
import { PageHeader, ScorePill, ShortAddress, StatCard } from '../components/ui';
import { EvidenceQuote, EvidenceSummary } from '../components/Evidence';
import { kpiMeta, kpiGroups } from '../data/kpis';
import { api, connectSigner } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { useAuth } from '../context/authContext';
import { ipfsUrl } from '../lib/ipfs';

function MetricRow({ label, value, unit, editing, onChange, kpiKey, evidence, corrected }) {
  if (editing) {
    return (
      <div className="flex items-center justify-between gap-3 py-1.5">
        <span className="min-w-0 truncate text-xs text-slate-500">{label}</span>
        <div className="flex shrink-0 items-center gap-1.5">
          <input
            type="number"
            min="0"
            step="any"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            className="input-field !w-24 !px-2 !py-1 !text-right !text-xs"
          />
          <span className="w-10 text-[10px] text-slate-400">{unit}</span>
        </div>
      </div>
    );
  }
  return (
    <div className="py-1.5">
      <div className="flex items-center justify-between">
        <span className="text-xs text-slate-500">{label}</span>
        <span className="text-xs font-medium text-slate-800">
          {typeof value === 'number' ? value.toLocaleString() : value}{' '}
          <span className="text-slate-400">{unit}</span>
        </span>
      </div>
      <EvidenceQuote evidence={evidence} kpiKey={kpiKey} corrected={corrected} />
    </div>
  );
}

function BenchmarkRow({ kpiKey, kpi }) {
  const meta = kpiMeta(kpiKey);
  const label = meta ? meta.label : kpiKey;
  const unit = meta ? meta.unit : '';
  const Icon = meta ? meta.icon : null;
  const bench = kpi.benchmark;
  const percentile = kpi.pillar_percentile;
  return (
    <div className="border-t border-slate-100 py-2 first:border-t-0">
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-slate-700">
          {Icon && <Icon className="h-3.5 w-3.5 shrink-0 text-slate-400" />}
          <span className="truncate">{label}</span>{' '}
          <span className="text-[10px] text-slate-400">({unit})</span>
        </span>
        <span className="text-xs font-bold text-slate-900">
          {kpi.implied_score} <span className="text-[10px] font-normal text-slate-400">/100</span>
        </span>
      </div>
      <p className="mt-0.5 text-[11px] leading-relaxed text-slate-400">
        {percentile !== null && percentile !== undefined ? (
          <>Beats industry in <span className="font-semibold text-slate-600">{percentile}%</span> of benchmark records</>
        ) : (
          <>Deterministic quality score</>
        )}
        {bench && (
          <> · Industry (n={bench.n}): p50 <span className="font-semibold text-slate-600">{Math.round((bench.p50 ?? 0) * 100)}</span>, p75 <span className="font-semibold text-slate-600">{Math.round((bench.p75 ?? 0) * 100)}</span>, p90 <span className="font-semibold text-slate-600">{Math.round((bench.p90 ?? 0) * 100)}</span></>
        )}
      </p>
    </div>
  );
}

function ReportRow({ report, onApprove, onReject, onCorrect, busyId, busyKind }) {
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({});
  const [note, setNote] = useState('');
  const [rejecting, setRejecting] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [localError, setLocalError] = useState('');

  const busy = busyId === report.id;
  const corrected = (report.corrections || []).length > 0;

  const startEditing = () => {
    const initial = {};
    Object.keys(report.metrics || {}).forEach((key) => {
      initial[key] = String(report.metrics[key] ?? 0);
    });
    setDraft(initial);
    setNote('');
    setLocalError('');
    setRejecting(false);
    setExpanded(true);
    setEditing(true);
  };

  const saveCorrections = async () => {
    const corrections = {};
    for (const [key, raw] of Object.entries(draft)) {
      if (raw === '' || raw === null) continue;
      const value = Number(raw);
      if (!Number.isFinite(value) || value < 0) {
        setLocalError('Every value must be a non-negative number.');
        return;
      }
      const meta = kpiMeta(key);
      if (meta?.unit === '%' && value > 100) {
        setLocalError(`${meta.label} is a percentage and cannot exceed 100.`);
        return;
      }
      if (value !== Number(report.metrics[key] ?? 0)) corrections[key] = value;
    }
    if (Object.keys(corrections).length === 0) {
      setLocalError('No values changed — adjust at least one KPI.');
      return;
    }
    if (note.trim().length < 5) {
      setLocalError('Add a short note explaining the correction — it is part of the audit trail.');
      return;
    }
    setLocalError('');
    const ok = await onCorrect(report, corrections, note.trim());
    if (ok) {
      setEditing(false);
      setDraft({});
      setNote('');
    }
  };

  const submitRejection = async () => {
    if (rejectReason.trim().length < 5) {
      setLocalError('Give a reason of at least 5 characters — the submitter needs to know what to fix.');
      return;
    }
    setLocalError('');
    const ok = await onReject(report, rejectReason.trim());
    if (ok) {
      setRejecting(false);
      setRejectReason('');
    }
  };

  return (
    <>
      <tr className="group transition-colors hover:bg-slate-50/70">
        <td className="px-6 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-slate-900">{report.company_id}</span>
            {report.source === 'form' && (
              <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-sky-600 ring-1 ring-inset ring-sky-200">
                Form
              </span>
            )}
            {corrected && (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-amber-700 ring-1 ring-inset ring-amber-200">
                Corrected
              </span>
            )}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400">
            {report.reporting_period && (
              <span className="rounded-full bg-white px-2 py-0.5 font-semibold text-slate-500 ring-1 ring-inset ring-slate-200">
                {report.reporting_period}
              </span>
            )}
            {report.extraction_mode && (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-500">
                {report.extraction_mode === 'single_pass'
                  ? 'single-pass'
                  : report.extraction_mode === 'rag'
                    ? 'RAG'
                    : 'RAG + sweep'}
              </span>
            )}
            {report.submitted_by && (
              <span className="inline-flex items-center gap-1">
                by <ShortAddress address={report.submitted_by} className="text-slate-400" />
              </span>
            )}
          </div>
        </td>
        <td className="px-6 py-4">
          {report.cid ? (
            <a
              href={ipfsUrl(report.cid)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-mono text-xs text-emerald-700 hover:text-emerald-600"
              title={report.cid}
            >
              {report.cid.substring(0, 14)}…
              <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          )}
        </td>
        <td className="px-6 py-4">
          <ScorePill score={report.provisional_score} />
        </td>
        <td className="px-6 py-4 text-xs text-slate-500">
          {report.timestamp ? new Date(report.timestamp).toLocaleString() : '—'}
        </td>
        <td className="px-6 py-4 text-right">
          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              onClick={() => setExpanded(!expanded)}
              className="btn-secondary !px-3 !py-1.5 !text-xs"
            >
              {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              Details
            </button>
            <button
              onClick={() => {
                setRejecting(true);
                setEditing(false);
                setExpanded(true);
                setLocalError('');
              }}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-white px-3 py-1.5 text-xs font-semibold text-red-600 transition-colors hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Ban className="h-3.5 w-3.5" />
              Reject
            </button>
            <button
              onClick={() => onApprove(report)}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy && busyKind === 'approve' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <ShieldCheck className="h-3.5 w-3.5" />
              )}
              {busy && busyKind === 'approve' ? 'Preparing & signing…' : 'Approve, Sign & Commit'}
            </button>
          </div>
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan="5" className="bg-slate-50/80 px-6 py-5">
            <div className="space-y-5">
              {rejecting && (
                <div className="rounded-2xl border border-red-200 bg-red-50/70 p-4">
                  <p className="flex items-center gap-2 text-sm font-semibold text-red-800">
                    <Ban className="h-4 w-4" /> Reject this submission
                  </p>
                  <p className="mt-1 text-[11px] leading-relaxed text-red-700/80">
                    Nothing has been written on-chain yet. The submitter sees your reason and can fix the
                    document and submit it again.
                  </p>
                  <textarea
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    rows={2}
                    placeholder="What is wrong — wrong company, unreadable document, missing period…"
                    className="input-field mt-3 !text-xs"
                  />
                  <div className="mt-3 flex items-center justify-end gap-2">
                    <button
                      onClick={() => {
                        setRejecting(false);
                        setRejectReason('');
                        setLocalError('');
                      }}
                      className="btn-secondary !px-3 !py-1.5 !text-xs"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={submitRejection}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                    >
                      {busy && busyKind === 'reject' ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Ban className="h-3.5 w-3.5" />
                      )}
                      {busy && busyKind === 'reject' ? 'Rejecting…' : 'Confirm rejection'}
                    </button>
                  </div>
                </div>
              )}

              {report.audit_note && !editing && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-widest text-amber-700">Audit note</p>
                  <p className="mt-1 text-xs leading-relaxed text-amber-900">{report.audit_note}</p>
                  {corrected && (
                    <p className="mt-1 text-[11px] text-amber-700/80">
                      {report.corrections.length} value{report.corrections.length === 1 ? '' : 's'} corrected
                      {report.original_metrics ? ' · the original AI extraction is preserved' : ''}.
                    </p>
                  )}
                </div>
              )}

              <div>
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-400">
                    {editing ? 'Correct extracted values' : `Extracted metrics · ${Object.keys(report.metrics || {}).length}`}
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <EvidenceSummary evidence={report.evidence} />
                    {!editing && (
                      <button onClick={startEditing} className="btn-secondary !px-3 !py-1 !text-[11px]">
                        <Pencil className="h-3 w-3" /> Correct values
                      </button>
                    )}
                  </div>
                </div>

                {editing && (
                  <p className="mb-3 rounded-xl bg-indigo-50/70 px-4 py-2.5 text-[11px] leading-relaxed text-indigo-800">
                    Changing a value recalculates the score. The original extraction is kept, and the
                    correction note becomes part of the signed verdict manifest.
                  </p>
                )}

                <div className="space-y-4">
                  {kpiGroups(Object.keys(report.metrics || {})).map(({ pillar, meta: PMeta, keys }) => (
                    <div key={pillar}>
                      <p className={`mb-1.5 inline-flex items-center gap-1.5 rounded-lg px-2 py-0.5 text-[10px] font-bold ${PMeta.chip}`}>
                        <PMeta.icon className="h-3 w-3" /> {PMeta.label}
                      </p>
                      <div className="grid grid-cols-1 divide-y divide-slate-100 rounded-xl border border-slate-200/80 bg-white px-4 py-2 sm:grid-cols-2 sm:divide-y-0 sm:gap-x-8">
                        {keys.map((key) => {
                          const meta = kpiMeta(key);
                          return (
                            <MetricRow
                              key={key}
                              label={meta ? meta.label : key}
                              value={editing ? draft[key] ?? '' : report.metrics[key]}
                              unit={meta ? meta.unit : ''}
                              editing={editing}
                              onChange={(value) => setDraft((current) => ({ ...current, [key]: value }))}
                              kpiKey={key}
                              evidence={report.evidence}
                              corrected={(report.corrections || []).some((entry) => entry.key === key)}
                            />
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>

                {editing && (
                  <div className="mt-4 rounded-xl border border-slate-200 bg-white p-3">
                    <label className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">
                      Why are you changing these values?
                    </label>
                    <textarea
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      rows={2}
                      placeholder="e.g. The report states 55 tCO2e on p.42 — the extraction read 100."
                      className="input-field mt-2 !text-xs"
                    />
                    <div className="mt-3 flex items-center justify-end gap-2">
                      <button
                        onClick={() => {
                          setEditing(false);
                          setDraft({});
                          setNote('');
                          setLocalError('');
                        }}
                        className="btn-secondary !px-3 !py-1.5 !text-xs"
                      >
                        <X className="h-3.5 w-3.5" /> Cancel
                      </button>
                      <button
                        onClick={saveCorrections}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                      >
                        {busy && busyKind === 'correct' ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Save className="h-3.5 w-3.5" />
                        )}
                        {busy && busyKind === 'correct' ? 'Rescoring…' : 'Save corrections & rescore'}
                      </button>
                    </div>
                  </div>
                )}

                {localError && (
                  <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-[11px] font-medium text-red-600">
                    {localError}
                  </p>
                )}
              </div>

              {report.score_breakdown?.kpis ? (
                <div>
                  <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-widest text-slate-400">
                    <TrendingUp className="h-3.5 w-3.5 text-emerald-500" /> Benchmark analysis
                  </p>
                  <div className="grid grid-cols-1 gap-x-8 rounded-xl border border-slate-200/80 bg-white px-4 py-2 lg:grid-cols-2">
                    {Object.entries(report.score_breakdown.kpis).map(([key, kpi]) => (
                      <BenchmarkRow key={key} kpiKey={key} kpi={kpi} />
                    ))}
                  </div>
                  <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
                    {report.score_breakdown.benchmark_used
                      ? 'Final score blends deterministic KPI quality (70%) with an industry-relative index (30%) from the S&P 500 ESG dataset.'
                      : 'Benchmark workbook unavailable — scores use the deterministic implied-quality curve only.'}
                  </p>
                </div>
              ) : (
                <div className="flex items-center justify-center rounded-xl border border-dashed border-slate-200 p-6 text-xs text-slate-400">
                  No benchmark breakdown available
                </div>
              )}

              {report.verdict_cid && (
                <p className="flex items-center gap-1.5 text-[11px] text-slate-400">
                  <FileJson className="h-3.5 w-3.5" /> Verdict manifest prepared:
                  <a
                    href={ipfsUrl(report.verdict_cid)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-mono text-emerald-700 hover:text-emerald-600"
                  >
                    {report.verdict_cid.substring(0, 18)}… <ExternalLink className="h-3 w-3" />
                  </a>
                </p>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export default function AuditPage() {
  const { user } = useAuth();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState({ id: null, kind: null });
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  // Pure fetch (no state changes) so the mount effect never sets state
  // synchronously; the Refresh button uses `refresh`.
  const fetchReports = useCallback(async () => {
    const res = await api.get('/reports');
    return res.data;
  }, []);

  const refresh = async () => {
    setLoading(true);
    try {
      setReports(await fetchReports());
    } catch (error) {
      console.error('Failed to fetch reports:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!user?.isAuditor) return undefined;
    let cancelled = false;
    fetchReports()
      .then((data) => {
        if (!cancelled) setReports(data);
      })
      .catch((error) => {
        if (!cancelled) console.error('Failed to fetch reports:', error);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [user?.isAuditor, fetchReports]);

  const handleApprove = async (report) => {
    if (!window.ethereum) {
      setErrorMsg('MetaMask is not installed. Install the browser extension to approve reports.');
      return;
    }

    try {
      setBusy({ id: report.id, kind: 'approve' });
      setSuccessMsg('');
      setErrorMsg('');

      const { signer, address: signerAddress } = await connectSigner();
      if (signerAddress !== user.wallet) {
        setErrorMsg(
          'MetaMask is connected to a different wallet than the one you signed in with. ' +
            'Switch to the same account in MetaMask and try again.',
        );
        return;
      }

      // Two-step approval: the backend pins the verdict manifest (values,
      // score breakdown, corrections, provenance) and returns the exact
      // message to sign. The signature therefore covers the manifest CID.
      const prepared = await api.post(`/audit/prepare/${report.id}`);
      const { message, manifest_cid: manifestCid } = prepared.data;
      const signature = await signer.signMessage(message);

      // The api instance attaches the session token; the backend additionally
      // requires this signing wallet to match the session wallet.
      const res = await api.post('/audit/approve', {
        report_id: report.id,
        auditor_address: signerAddress,
        signature,
        manifest_cid: manifestCid,
      });

      const { tx_hash, onchain } = res.data;
      const short = `${signerAddress.substring(0, 6)}…${signerAddress.substring(signerAddress.length - 4)}`;
      setSuccessMsg(
        onchain
          ? `Report #${report.id} verified by ${short} and committed to Polygon Amoy (${tx_hash.substring(0, 18)}…)`
          : `Report #${report.id} verified by ${short} (chain commit pending — configure Alchemy/contract keys)`
      );
      refresh();
    } catch (error) {
      console.error('Signing failed:', error);
      setErrorMsg(
        toUserMessage(error, 'Signing or approval failed. Please try again.'),
      );
    } finally {
      setBusy({ id: null, kind: null });
    }
  };

  const handleCorrect = async (report, corrections, note) => {
    setBusy({ id: report.id, kind: 'correct' });
    setSuccessMsg('');
    setErrorMsg('');
    try {
      const res = await api.post('/audit/correct', {
        report_id: report.id,
        corrections,
        note,
      });
      setSuccessMsg(
        `Report #${report.id} corrected — new provisional score ${res.data.provisional_score}. ` +
          'Prepare the verdict again when you approve it.',
      );
      await refresh();
      return true;
    } catch (error) {
      setErrorMsg(toUserMessage(error, 'Could not save the correction. Please try again.'));
      return false;
    } finally {
      setBusy({ id: null, kind: null });
    }
  };

  const handleReject = async (report, reason) => {
    setBusy({ id: report.id, kind: 'reject' });
    setSuccessMsg('');
    setErrorMsg('');
    try {
      await api.post('/audit/reject', { report_id: report.id, reason });
      setSuccessMsg(`Report #${report.id} rejected. The submitter can fix it and submit again.`);
      await refresh();
      return true;
    } catch (error) {
      setErrorMsg(toUserMessage(error, 'Could not reject the report. Please try again.'));
      return false;
    } finally {
      setBusy({ id: null, kind: null });
    }
  };

  const avgScore = reports.length
    ? Math.round(reports.reduce((sum, r) => sum + (r.provisional_score ?? 0), 0) / reports.length)
    : 0;
  const flagged = reports.filter((r) => (r.provisional_score ?? 100) < 40).length;

  if (!user) {
    return (
      <Gate
        icon={<Lock className="h-10 w-10 text-slate-300" />}
        title="Sign in as an auditor"
        text="Approving reports is reserved for allowlisted auditors. Connect your wallet with MetaMask using the sidebar panel."
      />
    );
  }
  if (!user.isAuditor) {
    return (
      <Gate
        icon={<ShieldAlert className="h-10 w-10 text-slate-300" />}
        title="Not an allowlisted auditor"
        text={`Your ${user.wallet ? `wallet (${user.wallet})` : `account (${user.username})`} is signed in as a ${user.role}, but approvals require the auditor role. Ask an admin to add your wallet on the Auditors page.`}
      />
    );
  }

  if (!user.canSign) {
    return (
      <Gate
        icon={<Lock className="h-10 w-10 text-slate-300" />}
        title="Wallet sign-in required to approve"
        text="You can review reports here, but approving a verdict signs it with a wallet — the signature is what the blockchain attests to. Sign in with MetaMask (an allowlisted auditor wallet) to approve."
      />
    );
  }

  if (loading) {
    return (
      <div className="flex h-64 flex-col items-center justify-center text-slate-400">
        <Loader2 className="mb-3 h-8 w-8 animate-spin" />
        <p className="text-sm">Loading reports…</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon={ShieldCheck}
        title="Audit Dashboard"
        description="Review, correct or reject AI results — then sign the verdict and commit it on-chain."
        actions={
          <button onClick={refresh} className="btn-secondary">
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        }
      />

      {/* Stats */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard icon={Inbox} label="Awaiting audit" value={reports.length} sub="Reports in the review queue" iconClass="bg-emerald-50 text-emerald-600" />
        <StatCard icon={Gauge} label="Avg provisional score" value={avgScore} sub="0 – 100 blended score" iconClass="bg-indigo-50 text-indigo-600" />
        <StatCard icon={AlertTriangle} label="Flagged for review" value={flagged} sub="Reports scoring below 40" iconClass="bg-red-50 text-red-600" />
      </div>

      {/* Approval identity */}
      <div className="card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
            <Wallet className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-slate-900">Allowlisted auditor: <ShortAddress address={user.wallet} className="text-emerald-700" /></p>
            <p className="text-xs text-slate-500">
              Approvals are signed by this wallet.
            </p>
          </div>
        </div>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" /> Oracle approved
        </span>
      </div>

      {/* Success banner */}
      {successMsg && (
        <div className="flex items-center gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 animate-[fade-up_0.3s_ease-out]">
          <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-500" />
          <p className="text-sm font-medium text-emerald-700">{successMsg}</p>
        </div>
      )}

      {/* Error banner — always a clean, human sentence (never a raw dump) */}
      {errorMsg && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4 animate-[fade-up_0.3s_ease-out]">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <p className="text-sm font-medium leading-relaxed text-red-700">{errorMsg}</p>
        </div>
      )}

      {/* Table / empty state */}
      {reports.length === 0 ? (
        <div className="card flex flex-col items-center px-6 py-16 text-center">
          <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
            <FileSearch className="h-7 w-7" />
          </div>
          <h3 className="text-lg font-bold text-slate-900">No reports awaiting audit</h3>
          <p className="mt-1 max-w-sm text-sm text-slate-500">
            Upload a sustainability report on the Ingestion page — it will appear here ready for review.
          </p>
          <a href="/" className="btn-primary mt-5">Go to Report Ingestion</a>
        </div>
      ) : (
        <div className="card overflow-hidden">
          <table className="min-w-full divide-y divide-slate-100">
            <thead className="bg-slate-50/80">
              <tr>
                <th className="px-6 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">Company</th>
                <th className="px-6 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">IPFS CID</th>
                <th className="px-6 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">Score</th>
                <th className="px-6 py-3 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">Submitted</th>
                <th className="px-6 py-3 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {reports.map((report) => (
                <ReportRow
                  key={report.id}
                  report={report}
                  onApprove={handleApprove}
                  onReject={handleReject}
                  onCorrect={handleCorrect}
                  busyId={busy.id}
                  busyKind={busy.kind}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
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
