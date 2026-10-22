// Independent verification view: database row vs IPFS manifest vs chain.
//
// The important UX rule: a gateway/RPC outage is a warning, not proof of
// tampering. Failed checks are explicit and never softened.

import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ShieldCheck, Search, Loader2, AlertCircle, CheckCircle2, AlertTriangle, XCircle,
  FileJson, ExternalLink, ReceiptText, ScanSearch, Link2,
} from 'lucide-react';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { ipfsUrl } from '../lib/ipfs';
import { EvidenceSummary } from '../components/Evidence';

const STATE_META = {
  verified: {
    label: 'Verified',
    cls: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
    icon: ShieldCheck,
    text: 'The database row, the pinned manifest and the on-chain record agree.',
  },
  verified_with_warnings: {
    label: 'Verified with warnings',
    cls: 'bg-amber-50 text-amber-800 ring-amber-200',
    icon: AlertTriangle,
    text: 'The checks that could run passed, but something was unavailable or predates the current workflow.',
  },
  failed: {
    label: 'Verification failed',
    cls: 'bg-red-50 text-red-800 ring-red-200',
    icon: XCircle,
    text: 'At least one check found a disagreement. Do not rely on this record until it is explained.',
  },
};

const CHECK_META = {
  pass: { icon: CheckCircle2, cls: 'text-emerald-600', chip: 'bg-emerald-50 text-emerald-700' },
  warn: { icon: AlertTriangle, cls: 'text-amber-600', chip: 'bg-amber-50 text-amber-700' },
  fail: { icon: XCircle, cls: 'text-red-600', chip: 'bg-red-50 text-red-700' },
};

export default function VerifyPage() {
  const { reportId } = useParams();
  const navigate = useNavigate();
  const [input, setInput] = useState(reportId || '');
  const [loaded, setLoaded] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [formError, setFormError] = useState('');
  const [reloadToken, setReloadToken] = useState(0);

  const load = useCallback(async (id) => {
    const res = await api.get(`/verify/${encodeURIComponent(id)}`);
    return res.data;
  }, []);

  useEffect(() => {
    let cancelled = false;
    if (!reportId) return undefined;
    load(reportId)
      .then((data) => !cancelled && setLoaded(data))
      .catch((err) =>
        !cancelled &&
        setLoadError({
          id: reportId,
          message: toUserMessage(err, 'Could not verify that report.'),
        }),
      );
    return () => {
      cancelled = true;
    };
  }, [reportId, load, reloadToken]);

  // Navigation back to the empty lookup must not keep showing an old result.
  const result = reportId && loaded && String(loaded.report_id) === String(reportId) ? loaded : null;
  const loadErrorMessage = loadError && loadError.id === reportId ? loadError.message : '';
  const errorMessage = formError || loadErrorMessage;
  const busy = Boolean(reportId) && !result && !errorMessage;

  const submit = (event) => {
    event.preventDefault();
    const id = input.trim();
    if (!/^\d+$/.test(id)) {
      setFormError('Enter the numeric report id shown in the ledger or receipt.');
      return;
    }
    setFormError('');
    if (id === reportId) {
      // Allow an explicit retry after a gateway/RPC failure.
      setLoaded(null);
      setLoadError(null);
      setReloadToken((value) => value + 1);
      return;
    }
    navigate(`/verify/${id}`);
  };

  const meta = result ? STATE_META[result.state] || STATE_META.verified : null;
  const StateIcon = meta?.icon;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
          <ScanSearch className="h-6 w-6 text-emerald-600" /> Verify a verdict
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Checks the stored record against the IPFS manifest and the ESGRegistry contract.
        </p>
      </div>

      <form onSubmit={submit} className="card flex flex-col gap-3 p-5 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Report id — e.g. 31"
            className="input-field !pl-11"
            inputMode="numeric"
          />
        </div>
        <button type="submit" disabled={busy} className="btn-primary sm:w-auto">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ScanSearch className="h-4 w-4" />}
          {busy ? 'Verifying…' : 'Run verification'}
        </button>
      </form>

      {errorMessage && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <p className="text-sm font-medium text-red-700">{errorMessage}</p>
        </div>
      )}

      {busy && (
        <div className="card flex h-40 items-center justify-center gap-2 text-sm text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin" /> Reading the manifest and chain…
        </div>
      )}

      {result && (
        <>
          <section className={`card border p-5 ring-1 ring-inset ${meta.cls}`}>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex gap-3">
                <StateIcon className="mt-0.5 h-6 w-6 shrink-0" />
                <div>
                  <p className="text-sm font-bold">{meta.label}</p>
                  <p className="mt-0.5 text-xs opacity-80">{result.summary}</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-[10px] font-semibold uppercase tracking-wider opacity-70">Report #{result.report_id}</p>
                <p className="text-sm font-bold">{result.company_id}</p>
                <p className="text-xs opacity-80">{result.reporting_period || 'period unknown'} · score {result.score}</p>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <EvidenceSummary evidence={result.manifest ? { captured: result.manifest.evidence_captured, kpis_with_evidence: result.manifest.evidence_kpis, extracted_kpis: result.manifest.evidence_extracted_kpis } : null} captured={result.manifest?.evidence_captured} />
              <Link to={`/receipt/${result.report_id}`} className="btn-secondary !px-3 !py-1.5 !text-[11px]">
                <ReceiptText className="h-3.5 w-3.5" /> Open receipt
              </Link>
              {result.verdict_cid && (
                <a href={ipfsUrl(result.verdict_cid)} target="_blank" rel="noopener noreferrer" className="btn-secondary !px-3 !py-1.5 !text-[11px]">
                  <FileJson className="h-3.5 w-3.5" /> Manifest on IPFS
                </a>
              )}
              {result.tx_hash && (
                <a href={`https://amoy.polygonscan.com/tx/${result.tx_hash}`} target="_blank" rel="noopener noreferrer" className="btn-secondary !px-3 !py-1.5 !text-[11px]">
                  <Link2 className="h-3.5 w-3.5" /> Transaction
                </a>
              )}
            </div>
          </section>

          <section className="card p-5">
            <h2 className="text-sm font-bold text-slate-900">Checks</h2>
            <div className="mt-3 space-y-2">
              {result.checks.map((check) => {
                const checkMeta = CHECK_META[check.status] || CHECK_META.warn;
                const Icon = checkMeta.icon;
                return (
                  <div key={check.id} className="flex gap-3 rounded-xl border border-slate-100 px-4 py-3">
                    <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${checkMeta.cls}`} />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-xs font-semibold text-slate-800">{check.label}</p>
                        <span className={`rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide ${checkMeta.chip}`}>{check.status}</span>
                      </div>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{check.detail}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          {result.manifest && (
            <section className="card p-5">
              <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <FileJson className="h-4 w-4 text-emerald-500" /> Manifest snapshot
              </h2>
              <div className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
                <KV label="Schema version" value={result.manifest.schema_version ?? '—'} />
                <KV label="Manifest report id" value={result.manifest.report_id ?? '—'} />
                <KV label="Manifest company" value={result.manifest.company_id || '—'} />
                <KV label="Manifest score" value={result.manifest.score ?? '—'} />
                <KV label="Document CID" value={<span className="font-mono text-[10px]">{result.manifest.document_cid || '—'}</span>} />
                <KV label="Evidence" value={result.manifest.evidence_captured ? `${result.manifest.evidence_kpis ?? 0} KPIs located` : 'not captured'} />
              </div>
              {result.verdict_cid && (
                <a href={ipfsUrl(result.verdict_cid)} target="_blank" rel="noopener noreferrer" className="mt-3 inline-flex items-center gap-1 font-mono text-[11px] text-emerald-700 hover:underline">
                  {result.verdict_cid} <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </section>
          )}

          <section className="rounded-2xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-bold text-slate-900">What this does and does not prove</h2>
            <ul className="mt-2 space-y-1.5 text-[11px] leading-relaxed text-slate-500">
              <li>• <span className="font-semibold text-slate-700">Proves:</span> the auditor signed this score, document CID and manifest CID; the chain and pinned manifest agree with the stored record.</li>
              <li>• <span className="font-semibold text-slate-700">Shows:</span> where evidence was captured, the manifest records the page and quoted sentence for each located KPI. The verifier confirms those locators are present, not that every quote is a complete proof — check the quote against the PDF.</li>
              <li>• <span className="font-semibold text-slate-700">Does not prove:</span> that the company&apos;s underlying data is true, or that <span className="font-mono">company_id</span> is bound to a legal entity.</li>
              <li>• Polygon Amoy is a testnet. The transaction demonstrates the mechanism, not a regulatory approval.</li>
            </ul>
          </section>
        </>
      )}
    </div>
  );
}

function KV({ label, value }) {
  return (
    <div className="flex items-baseline justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2">
      <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</span>
      <span className="text-right text-slate-700">{value}</span>
    </div>
  );
}
