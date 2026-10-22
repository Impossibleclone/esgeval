// Public Ledger — the consumer-facing verification surface.
//
// Two things live here:
//   * a browsable index of every verified record (newest first), so nobody
//     needs to already know a company id;
//   * an exact lookup for one company, read from the ESGRegistry contract
//     when the chain is reachable and from the verified database otherwise.
//
// Both are public and unauthenticated on purpose: the point of the ledger is
// that a regulator, investor or journalist can check a claim without an
// account, an API key, or trusting our UI.

import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import {
  Search, Globe, ShieldCheck, ExternalLink, FileText, Loader2, ScanSearch, Landmark,
  CheckCircle2, AlertTriangle, RotateCcw, FileJson, ReceiptText,
} from 'lucide-react';
import { PageHeader, ShortAddress, OnChainBadge } from '../components/ui';
import { EvidenceSummary } from '../components/Evidence';
import { scoreTone } from '../lib/score';
import { ipfsUrl } from '../lib/ipfs';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { useAuth } from '../context/authContext';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const AMOY_EXPLORER = 'https://amoy.polygonscan.com';

export default function PublicHistoryPage() {
  const { user } = useAuth();
  const [search, setSearch] = useState('');
  const [result, setResult] = useState(null);
  const [index, setIndex] = useState(null);
  const [indexError, setIndexError] = useState('');
  const [searchError, setSearchError] = useState('');
  const [indexToken, setIndexToken] = useState(0);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  // The public index: everything verified so far, newest first.
  useEffect(() => {
    let mounted = true;
    axios
      .get(`${API_URL}/history?limit=25`)
      .then((res) => mounted && setIndex(res.data))
      .catch((err) => mounted && setIndexError(toUserMessage(err, 'Could not load the public ledger.')));
    return () => {
      mounted = false;
    };
  }, [indexToken]);

  const handleSearch = async (e) => {
    e.preventDefault();
    const company = search.trim();
    if (!company) return;

    setLoading(true);
    setSearched(true);
    setSearchError('');
    setResult(null);
    try {
      const res = await axios.get(`${API_URL}/history/${encodeURIComponent(company)}`);
      setResult(res.data);
    } catch (err) {
      setSearchError(toUserMessage(err, 'Could not query the public ledger.'));
    } finally {
      setLoading(false);
    }
  };

  const recent = index?.records || [];

  return (
    <div className="space-y-8">
      <PageHeader
        icon={Globe}
        title="Public Ledger"
        description="Auditor-verified records. Read from the ESGRegistry contract."
      />

      {/* Search */}
      <form onSubmit={handleSearch} className="card p-6">
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              className="input-field !pl-11"
              placeholder="Company identifier — e.g. NOVA, SAMPLE-COMPANY"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <button type="submit" disabled={loading || !search.trim()} className="btn-primary sm:w-auto">
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            {loading ? 'Searching…' : 'Query ledger'}
          </button>
        </div>
      </form>

      {searchError && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <p className="text-sm font-medium text-red-700">{searchError}</p>
        </div>
      )}

      {/* Search result */}
      {searched && result && (
        result.records.length === 0 ? (
          <div className="card flex flex-col items-center px-6 py-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
              <ScanSearch className="h-6 w-6" />
            </div>
            <h3 className="text-base font-bold text-slate-900">No verified records</h3>
            <p className="mt-1 text-sm text-slate-500">
              Nothing verified for <span className="font-mono font-semibold">{result.company_id}</span> — check the
              recent list below, or try another identifier.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
              <span>
                <span className="font-bold text-slate-900">{result.records.length}</span> verified record
                {result.records.length !== 1 ? 's' : ''} for{' '}
                <span className="font-mono font-bold text-slate-900">{result.company_id}</span>
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold ring-1 ring-inset ${
                  result.source === 'blockchain'
                    ? 'bg-violet-50 text-violet-700 ring-violet-200'
                    : 'bg-slate-100 text-slate-600 ring-slate-200'
                }`}
              >
                {result.source === 'blockchain' ? 'read from ESGRegistry contract' : 'read from verified database'}
              </span>
            </div>

            {result.records.map((record) => {
              const tone = scoreTone(record.provisional_score);
              return (
                <article key={record.id ?? record.cid} className="card overflow-hidden">
                  <div className="flex flex-col gap-5 p-6 sm:flex-row sm:items-start sm:justify-between">
                    <div className="flex items-center gap-5">
                      <div
                        className={`flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-2xl ring-1 ring-inset ${tone.pill} ${tone.ring}`}
                      >
                        <span className="text-2xl font-bold">{record.provisional_score}</span>
                        <span className="text-[9px] font-semibold uppercase tracking-widest opacity-70">Score</span>
                      </div>

                      <div className="min-w-0 space-y-2.5 text-xs">
                        <div>
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Verified by</p>
                          <p className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                            <ShortAddress address={record.auditor_address} className="text-slate-700" />
                            {record.onchain && <OnChainBadge />}
                          </p>
                        </div>
                        {record.reporting_period && (
                          <div>
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Reporting period</p>
                            <p className="mt-0.5 font-semibold text-slate-700">{record.reporting_period}</p>
                          </div>
                        )}
                        <div>
                          <EvidenceSummary evidence={record.evidence} captured={record.evidence_captured} />
                        </div>
                        <div>
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">IPFS CID</p>
                          <a
                            href={ipfsUrl(record.cid)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="mt-0.5 inline-flex max-w-full items-center gap-1 truncate font-mono text-emerald-700 transition-colors hover:text-emerald-600"
                            title={record.cid}
                          >
                            <FileText className="h-3 w-3 shrink-0" />
                            {record.cid}
                            <ExternalLink className="h-3 w-3 shrink-0" />
                          </a>
                          <PinStatus cid={record.cid} canManage={user?.isAdmin} />
                        </div>
                        {record.verdict_cid && (
                          <div>
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Verdict manifest</p>
                            <a
                              href={ipfsUrl(record.verdict_cid)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mt-0.5 inline-flex max-w-full items-center gap-1 truncate font-mono text-emerald-700 transition-colors hover:text-emerald-600"
                              title={record.verdict_cid}
                            >
                              <FileJson className="h-3 w-3 shrink-0" />
                              {record.verdict_cid}
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          </div>
                        )}
                        {record.tx_hash && (
                          <div>
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Tx hash</p>
                            <a
                              href={`${AMOY_EXPLORER}/tx/${record.tx_hash}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mt-0.5 inline-flex items-center gap-1 font-mono text-emerald-700 transition-colors hover:text-emerald-600"
                            >
                              <Landmark className="h-3 w-3" />
                              {record.tx_hash.substring(0, 18)}…
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex shrink-0 flex-col items-start gap-3 sm:items-end">
                      <div className="text-left sm:text-right">
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Verified on</p>
                        <p className="mt-0.5 text-sm font-semibold text-slate-700">
                          {record.verified_at ? new Date(record.verified_at).toLocaleDateString() : '—'}
                        </p>
                      </div>
                      <a href={ipfsUrl(record.cid)} target="_blank" rel="noopener noreferrer" className="btn-secondary !py-2 !text-xs">
                        <FileText className="h-3.5 w-3.5" /> View {record.source === 'form' ? 'source JSON' : 'source PDF'}
                      </a>
                      {record.id && (
                        <div className="flex flex-wrap gap-2 sm:justify-end">
                          <Link to={`/receipt/${record.id}`} className="btn-secondary !py-2 !text-xs">
                            <ReceiptText className="h-3.5 w-3.5" /> Receipt
                          </Link>
                          <Link to={`/verify/${record.id}`} className="btn-secondary !py-2 !text-xs">
                            <ScanSearch className="h-3.5 w-3.5" /> Verify
                          </Link>
                        </div>
                      )}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )
      )}

      {/* Recent verified records */}
      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-bold uppercase tracking-widest text-slate-400">
            Recent verified records
          </h2>
          {recent.length > 0 && (
            <span className="text-[11px] text-slate-400">
              {recent.length} on record{recent.length !== 1 ? 's' : ''}
            </span>
          )}
        </div>

        {indexError ? (
          <div className="card flex flex-col items-center gap-3 px-6 py-10 text-center">
            <AlertTriangle className="h-6 w-6 text-amber-500" />
            <p className="text-sm font-medium text-slate-700">{indexError}</p>
            <button
              onClick={() => {
                setIndex(null);
                setIndexError('');
                setIndexToken((value) => value + 1);
              }}
              className="btn-secondary !text-xs"
            >
              Retry
            </button>
          </div>
        ) : !index ? (
          <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading…
          </div>
        ) : recent.length === 0 ? (
          <div className="card flex flex-col items-center px-6 py-12 text-center">
            <InboxIcon />
            <p className="text-sm font-semibold text-slate-600">Nothing verified yet</p>
            <p className="text-xs text-slate-400">Records appear here the moment an auditor approves a report.</p>
          </div>
        ) : (
          <div className="card divide-y divide-slate-100 overflow-hidden">
            {recent.map((r) => {
              const tone = scoreTone(r.provisional_score);
              return (
                <div key={`${r.company_id}-${r.cid}`} className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
                  <div className="flex min-w-0 items-center gap-4">
                    <span className={`rounded-lg px-2.5 py-1 text-sm font-bold ring-1 ring-inset ${tone.pill} ${tone.ring}`}>
                      {r.provisional_score}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate font-mono text-sm font-semibold text-slate-800">{r.company_id}</p>
                      <p className="truncate text-[11px] text-slate-400">
                        {r.verified_at
                          ? `Verified ${new Date(r.verified_at).toLocaleDateString()}`
                          : r.timestamp
                            ? `Submitted ${new Date(r.timestamp).toLocaleDateString()}`
                            : '—'}
                        {r.auditor_address && (
                          <>
                            {' · '}
                            <ShortAddress address={r.auditor_address} />
                          </>
                        )}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    {r.onchain && <OnChainBadge />}
                    <a
                      href={ipfsUrl(r.cid)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[11px] font-medium text-slate-500 underline-offset-2 hover:text-emerald-600 hover:underline"
                      title="Open the source document on IPFS"
                    >
                      {r.source === 'form' ? 'source JSON' : 'source PDF'}
                    </a>
                    {r.tx_hash && (
                      <a
                        href={`${AMOY_EXPLORER}/tx/${r.tx_hash}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 font-mono text-[11px] font-medium text-emerald-700 hover:text-emerald-600"
                      >
                        <Landmark className="h-3 w-3" /> {r.tx_hash.substring(0, 10)}…
                      </a>
                    )}
                    {r.id && (
                      <>
                        <Link to={`/receipt/${r.id}`} className="text-[11px] font-medium text-slate-500 underline-offset-2 hover:text-emerald-600 hover:underline">
                          receipt
                        </Link>
                        <Link to={`/verify/${r.id}`} className="text-[11px] font-medium text-slate-500 underline-offset-2 hover:text-emerald-600 hover:underline">
                          verify
                        </Link>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

function InboxIcon() {
  return <ScanSearch className="mb-3 h-8 w-8 text-slate-300" />;
}

/**
 * Is the document behind this CID still retrievable from IPFS?
 *
 * A pin can be dropped (deleted in the provider's dashboard, or expired by a
 * policy) while the verdict pointing at it stays on-chain. Because a CID is
 * the hash of the content, re-pinning returns the *same* CID — so the
 * on-chain pointer survives, and an admin can restore it in one click.
 */
function PinStatus({ cid, canManage }) {
  const [state, setState] = useState({ loading: true, resolvable: null, size: null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    let mounted = true;
    api
      .get(`/ipfs/${encodeURIComponent(cid)}/status`)
      .then((res) => mounted && setState({ loading: false, ...res.data }))
      .catch(() => mounted && setState({ loading: false, resolvable: null }));
    return () => {
      mounted = false;
    };
  }, [cid]);

  const repin = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/ipfs/${encodeURIComponent(cid)}/repin`);
      const res = await api.get(`/ipfs/${encodeURIComponent(cid)}/status`);
      setState({ loading: false, ...res.data, restored: true });
    } catch (err) {
      setError(toUserMessage(err, 'Could not re-pin the document.'));
    } finally {
      setBusy(false);
    }
  };

  if (state.loading || state.resolvable === null) return null;

  if (state.resolvable) {
    return (
      <p className="mt-1 flex items-center gap-1 text-[10px] font-medium text-emerald-600">
        <CheckCircle2 className="h-3 w-3" />
        IPFS: retrievable{state.size ? ` · ${formatBytes(state.size)}` : ''}
        {state.restored && <span className="text-slate-400">· re-pinned</span>}
      </p>
    );
  }

  return (
    <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] font-medium text-amber-600">
      <AlertTriangle className="h-3 w-3" />
      IPFS: not retrievable
      {canManage && (
        <button
          onClick={repin}
          disabled={busy}
          className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 hover:bg-amber-100 disabled:opacity-60"
        >
          {busy ? <Loader2 className="h-2.5 w-2.5 animate-spin" /> : <RotateCcw className="h-2.5 w-2.5" />}
          Re-pin
        </button>
      )}
      {error && <span className="text-red-500">{error}</span>}
    </p>
  );
}

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
