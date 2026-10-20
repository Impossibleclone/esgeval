import { useState } from 'react';
import axios from 'axios';
import {
  Search, Globe, ShieldCheck, ExternalLink, FileText, Loader2, ScanSearch, Landmark,
} from 'lucide-react';
import { PageHeader, ShortAddress, OnChainBadge } from '../components/ui';
import { scoreTone } from '../lib/score';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const PINATA_GATEWAY = 'https://gateway.pinata.cloud/ipfs';
const AMOY_EXPLORER = 'https://amoy.polygonscan.com';

const METRIC_CELLS = [
  { key: 'carbon_emissions', label: 'Carbon', unit: 'tCO₂e' },
  { key: 'energy_consumption', label: 'Energy', unit: 'MWh' },
  { key: 'water_usage', label: 'Water', unit: 'm³' },
  { key: 'board_diversity_percentage', label: 'Board diversity', unit: '%' },
];

export default function PublicHistoryPage() {
  const [search, setSearch] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!search.trim()) return;

    setLoading(true);
    setSearched(true);
    try {
      const res = await axios.get(`${API_URL}/history/${search.trim().toUpperCase()}`);
      setData(res.data);
    } catch (err) {
      console.error(err);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-8">
      <PageHeader
        icon={Globe}
        title="Public Ledger"
        description="Query auditor-verified ESG records. Scores are immutable once committed to the blockchain."
      />

      {/* Search */}
      <form onSubmit={handleSearch} className="card p-6">
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              className="input-field !pl-11"
              placeholder="Enter company identifier — e.g. AAPL, TSLA, NOVA"
              value={search}
              onChange={(e) => setSearch(e.target.value.toUpperCase())}
            />
          </div>
          <button type="submit" disabled={loading || !search.trim()} className="btn-primary sm:w-auto">
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            {loading ? 'Searching…' : 'Query ledger'}
          </button>
        </div>
        <p className="mt-2.5 text-[11px] text-slate-400">
          Reads the append-only ESGRegistry contract first, falling back to the verified database records.
        </p>
      </form>

      {/* Results */}
      {searched && (
        data ? (
          data.records.length === 0 ? (
            <div className="card flex flex-col items-center px-6 py-16 text-center">
              <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                <ScanSearch className="h-7 w-7" />
              </div>
              <h3 className="text-lg font-bold text-slate-900">No verified records found</h3>
              <p className="mt-1 max-w-sm text-sm text-slate-500">
                Company <span className="font-mono font-semibold text-slate-700">{data.company_id}</span> has no
                auditor-verified reports yet.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              {/* Result meta */}
              <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500">
                <span>
                  Showing <span className="font-bold text-slate-900">{data.records.length}</span> verified record
                  {data.records.length !== 1 ? 's' : ''} for{' '}
                  <span className="font-mono font-bold text-slate-900">{data.company_id}</span>
                </span>
                {data.source === 'blockchain' ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-violet-50 px-2.5 py-0.5 text-[10px] font-bold text-violet-700 ring-1 ring-inset ring-violet-200">
                    read from ESGRegistry contract
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[10px] font-bold text-slate-600 ring-1 ring-inset ring-slate-200">
                    read from verified database
                  </span>
                )}
              </div>

              {data.records.map((record) => {
                const tone = scoreTone(record.provisional_score);
                return (
                  <article key={record.id ?? record.cid} className="card overflow-hidden animate-[fade-up_0.35s_ease-out]">
                    <div className="flex flex-col gap-5 p-6 sm:flex-row sm:items-start sm:justify-between">
                      {/* Score + verifier */}
                      <div className="flex items-center gap-5">
                        <div className={`flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-2xl ring-1 ring-inset ${tone.pill} ${tone.ring}`}>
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
                          <div>
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">IPFS CID</p>
                            <a
                              href={`${PINATA_GATEWAY}/${record.cid}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mt-0.5 inline-flex max-w-full items-center gap-1 truncate font-mono text-emerald-700 transition-colors hover:text-emerald-600"
                              title={record.cid}
                            >
                              <FileText className="h-3 w-3 shrink-0" />
                              {record.cid}
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          </div>
                          {record.tx_hash && (
                            <div>
                              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Tx hash</p>
                              <a
                                href={`${AMOY_EXPLORER}/tx/${record.tx_hash}`}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="mt-0.5 inline-flex items-center gap-1 font-mono text-emerald-700 transition-colors hover:text-emerald-600"
                              >
                                <Landmark className="h-3 w-3 shrink-0" />
                                {record.tx_hash.substring(0, 18)}…
                                <ExternalLink className="h-3 w-3 shrink-0" />
                              </a>
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Date + source PDF */}
                      <div className="flex shrink-0 flex-col items-start gap-3 sm:items-end">
                        <div className="text-left sm:text-right">
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Verified on</p>
                          <p className="mt-0.5 text-sm font-semibold text-slate-700">
                            {record.timestamp ? new Date(record.timestamp).toLocaleDateString() : '—'}
                          </p>
                        </div>
                        <a
                          href={`${PINATA_GATEWAY}/${record.cid}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="btn-secondary !py-2 !text-xs"
                        >
                          <FileText className="h-3.5 w-3.5" /> View source PDF
                        </a>
                      </div>
                    </div>

                    {/* Metrics strip */}
                    {record.metrics && (
                      <div className="grid grid-cols-2 divide-x divide-y divide-slate-100 border-t border-slate-100 sm:grid-cols-4 sm:divide-y-0">
                        {METRIC_CELLS.map(({ key, label, unit }) => (
                          <div key={key} className="px-6 py-4">
                            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
                            <p className="mt-0.5 text-sm font-bold text-slate-800">
                              {record.metrics[key] !== null && record.metrics[key] !== undefined
                                ? typeof record.metrics[key] === 'number'
                                  ? record.metrics[key].toLocaleString()
                                  : record.metrics[key]
                                : '—'}
                              <span className="ml-1 text-[11px] font-normal text-slate-400">{unit}</span>
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )
        ) : (
          <div className="card flex flex-col items-center px-6 py-16 text-center text-slate-400">
            <Search className="mb-3 h-8 w-8" />
            <p className="text-sm">
              No records for <span className="font-mono font-semibold text-slate-600">{search.trim().toUpperCase()}</span> — try another company.
            </p>
          </div>
        )
      )}
    </div>
  );
}