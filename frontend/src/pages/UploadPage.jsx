import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FileUp, Cloud, AlertCircle, Loader2, ArrowRight, Lock,
  Sparkles, ChartBar, Fingerprint, Database, Layers,
} from 'lucide-react';
import { PageHeader, ScoreRing } from '../components/ui';
import { scoreTone } from '../lib/score';
import { kpiGroups, kpiMeta, iconCls, PILLAR_META } from '../data/kpis';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { useAuth } from '../context/authContext';
import { MAX_UPLOAD_MB } from '../lib/limits';
import { ipfsUrl } from '../lib/ipfs';

const PIPELINE = [
  { icon: Cloud, title: 'Pin to IPFS', desc: 'The report PDF is content-addressed and pinned via Pinata to a permanent IPFS CID.' },
  { icon: Sparkles, title: 'AI Extraction', desc: 'A Groq-hosted LLM reads the document and extracts all 39 ESG KPIs across the Environmental, Social and Governance pillars.' },
  { icon: ChartBar, title: 'Benchmark Scoring', desc: 'A deterministic engine blends KPI quality with S&P 500 ESG industry percentiles (E 40% · S 30% · G 30%).' },
  { icon: Fingerprint, title: 'Auditor Signature', desc: 'An auditor approves and signs the verdict with MetaMask — verified server-side by EIP-191.' },
  { icon: Database, title: 'Immutable Commit', desc: 'CID, score and auditor are append-only on the ESGRegistry contract, public to anyone.' },
];

export default function UploadPage() {
  const { user } = useAuth();
  const [file, setFile] = useState(null);
  const [companyId, setCompanyId] = useState('');
  const [reportingPeriod, setReportingPeriod] = useState('');
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [dragActive, setDragActive] = useState(false);

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') setDragActive(true);
    else setDragActive(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!file || !companyId) return;
    if (!user) {
      setErrorMsg('Sign in first — your session identifies who submitted the report.');
      setStatus('error');
      return;
    }
    // Same limit the server enforces (MAX_UPLOAD_MB) — caught here first so
    // the user is not left waiting for a 50 MB upload to fail.
    if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setErrorMsg(
        `That file is ${(file.size / 1024 / 1024).toFixed(1)} MB — the limit is ${MAX_UPLOAD_MB} MB.`,
      );
      setStatus('error');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('company_id', companyId);
    if (reportingPeriod.trim()) formData.append('reporting_period', reportingPeriod.trim());

    try {
      setStatus('uploading');
      setResult(null);
      setErrorMsg('');
      // The api instance attaches the MetaMask session token (Bearer).
      const response = await api.post('/report', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setResult(response.data);
      setStatus('success');
      setFile(null);
    } catch (error) {
      console.error(error);
      setErrorMsg(
        toUserMessage(
          error,
          'Processing failed. Check the backend logs and ensure the Groq & Pinata API keys are configured.',
        ),
      );
      setStatus('error');
    }
  };

  const scoreToneClasses = result ? scoreTone(result.provisional_score).text : '';
  const metricKeys = result ? Object.keys(result.metrics || {}) : [];
  const resultGroups = result ? kpiGroups(metricKeys) : [];

  return (
    <div className="space-y-8">
      <PageHeader
        icon={FileUp}
        title="Report Ingestion"
        description="Upload a sustainability PDF — pinned to IPFS, 39 KPIs extracted with AI."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Left — upload form */}
        <div className="lg:col-span-3">
          <form onSubmit={handleSubmit} className="card overflow-hidden">
            <div className="border-b border-slate-100 px-6 py-4">
              <p className="text-sm font-semibold text-slate-900">Upload Sustainability Report</p>
              <p className="mt-0.5 text-xs text-slate-500">PDF documents only · analysed instantly</p>
            </div>

            <div className="space-y-5 p-6">
              {/* Company ID + reporting period */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Company identifier
                  </label>
                  <input
                    type="text"
                    required
                    autoFocus
                    className="input-field"
                    placeholder="e.g. AAPL, TSLA, NOVA"
                    value={companyId}
                    onChange={(e) => setCompanyId(e.target.value.toUpperCase())}
                  />
                  <p className="mt-1.5 text-[11px] text-slate-400">Used to store and query records on-chain.</p>
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Reporting period <span className="font-normal normal-case text-slate-400">· optional</span>
                  </label>
                  <input
                    type="text"
                    className="input-field"
                    placeholder="e.g. FY2024, Q1 2025"
                    value={reportingPeriod}
                    onChange={(e) => setReportingPeriod(e.target.value)}
                  />
                  <p className="mt-1.5 text-[11px] text-slate-400">Recorded in the signed verdict manifest.</p>
                </div>
              </div>

              {/* Dropzone */}
              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Report document
                </label>
                <div
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  onDragOver={handleDrag}
                  onDrop={handleDrop}
                  className={`group relative flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-all ${
                    dragActive
                      ? 'border-emerald-500 bg-emerald-50/60'
                      : file
                        ? 'border-emerald-400 bg-emerald-50/40'
                        : 'border-slate-200 bg-slate-50/50 hover:border-emerald-400 hover:bg-emerald-50/30'
                  }`}
                >
                  <input
                    type="file"
                    accept="application/pdf"
                    className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                    onChange={(e) => setFile(e.target.files[0])}
                  />
                  <div
                    className={`mb-3 flex h-12 w-12 items-center justify-center rounded-2xl transition-colors ${
                      file ? 'bg-emerald-100 text-emerald-600' : 'bg-white text-slate-400 ring-1 ring-slate-200 group-hover:text-emerald-500'
                    }`}
                  >
                    <FileUp className="h-6 w-6" />
                  </div>
                  {file ? (
                    <>
                      <p className="text-sm font-semibold text-emerald-700">{file.name}</p>
                      <p className="mt-0.5 text-xs text-slate-400">
                        {(file.size / 1024 / 1024).toFixed(2)} MB · ready to process
                      </p>
                    </>
                  ) : (
                    <>
                      <p className="text-sm text-slate-600">
                        <span className="font-semibold text-emerald-600">Click to upload</span> or drag & drop
                      </p>
                      <p className="mt-1 text-xs text-slate-400">PDF up to {MAX_UPLOAD_MB} MB</p>
                    </>
                  )}
                </div>
              </div>
            </div>

            {/* Submit */}
            <div className="flex items-center justify-between gap-3 border-t border-slate-100 bg-slate-50/60 px-6 py-4">
              {user ? (
                <p className="text-[11px] text-slate-400">AI analysis + IPFS pin on submit</p>
              ) : (
                <p className="flex items-center gap-1.5 text-[11px] font-medium text-amber-600">
                  <Lock className="h-3 w-3" /> Sign in with MetaMask (sidebar) to submit
                </p>
              )}
              <button
                type="submit"
                disabled={status === 'uploading' || !file || !companyId || !user}
                className="btn-primary disabled:opacity-60"
              >
                {status === 'uploading' ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" /> Analyzing…
                  </>
                ) : (
                  <>
                    Process report <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </div>
          </form>

          {/* Error */}
          {status === 'error' && (
            <div className="mt-6 flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
              <div>
                <p className="text-sm font-semibold text-red-800">Processing failed</p>
                <p className="mt-0.5 text-sm text-red-600">
                  {errorMsg || 'Check the backend logs and ensure the Groq & Pinata API keys are configured in backend/.env.'}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Right — pipeline explainer */}
        <div className="lg:col-span-2">
          <div className="card p-6">
            <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">The 5-phase pipeline</p>
            <ol className="mt-5 space-y-5">
              {PIPELINE.map(({ icon: Icon, title, desc }, i) => (
                <li key={title} className="relative flex gap-4">
                  <div className="flex flex-col items-center">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-500 ring-1 ring-inset ring-slate-200">
                      <Icon className="h-4 w-4" />
                    </div>
                    {i < PIPELINE.length - 1 && <span className="mt-2 w-px flex-1 bg-slate-200" aria-hidden />}
                  </div>
                  <div className="pb-1">
                    <p className="text-sm font-semibold text-slate-800">
                      <span className="mr-1.5 text-xs font-bold text-emerald-500">{String(i + 1).padStart(2, '0')}</span>
                      {title}
                    </p>
                    <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{desc}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>

      {/* Results */}
      {status === 'success' && result && (
        <div className="card overflow-hidden animate-[fade-up_0.4s_ease-out]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-gradient-to-r from-emerald-50 to-teal-50/50 px-6 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-600 text-white">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <p className="text-sm font-bold text-slate-900">Analysis complete</p>
                <p className="text-xs text-slate-500">
                  {metricKeys.length} KPIs extracted · pipeline phases 1–3 finished · awaiting auditor sign-off
                </p>
              </div>
            </div>
            <span className="inline-flex items-center rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-700 ring-1 ring-inset ring-amber-200">
              AWAITING AUDIT
            </span>
            {result.extraction_mode && (
              <span
                title="How KPIs were extracted from this report"
                className="inline-flex items-center rounded-full bg-white px-3 py-1 text-xs font-semibold text-slate-600 ring-1 ring-inset ring-slate-200"
              >
                {result.extraction_mode === 'single_pass'
                  ? '⚡ single-pass extraction'
                  : result.extraction_mode === 'rag'
                    ? '✨ RAG extraction'
                    : '🔀 RAG + coverage sweep'}
              </span>
            )}
          </div>

          <div className="p-6">
            <div className="flex flex-col gap-8 sm:flex-row sm:items-center">
              <ScoreRing score={result.provisional_score} size={120} />
              <div className="min-w-0 space-y-3">
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Company</p>
                  <p className={`text-lg font-bold ${scoreToneClasses}`}>{companyId || result.company_id}</p>
                  {result.reporting_period && (
                    <p className="text-[11px] font-medium text-slate-400">{result.reporting_period}</p>
                  )}
                </div>
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Report · pin</p>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-slate-500">#{result.report_id}</span>
                    <a
                      href={ipfsUrl(result.cid)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex max-w-full items-center gap-1 truncate rounded-lg bg-slate-50 px-2 py-1 font-mono text-xs text-emerald-700 ring-1 ring-inset ring-slate-200 transition-colors hover:text-emerald-600"
                      title={result.cid}
                    >
                      {result.cid}
                    </a>
                  </div>
                </div>
                {/* Pillar scores */}
                <div className="flex flex-wrap gap-2">
                  {Object.entries(result.score_breakdown?.pillar_scores || {}).map(([p, s]) =>
                    s == null ? null : (
                      <span
                        key={p}
                        className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-bold ${PILLAR_META[p].chip}`}
                      >
                        {p} {s}
                      </span>
                    ),
                  )}
                </div>
              </div>
            </div>

            {/* KPI grid — grouped by E/S/G pillar */}
            <p className="mt-8 mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-slate-400">
              <Layers className="h-3.5 w-3.5" /> Extracted KPIs · {metricKeys.length}
            </p>
            <div className="space-y-6">
              {resultGroups.map(({ pillar, meta: PMeta, keys }) => (
                <div key={pillar}>
                  <p className={`mb-2 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-bold ${PMeta.chip}`}>
                    <PMeta.icon className="h-3.5 w-3.5" /> {PMeta.label}
                  </p>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                    {keys.map((key) => {
                      const meta = kpiMeta(key);
                      const Icon = meta.icon;
                      const value = result.metrics?.[key];
                      return (
                        <div key={key} className="flex items-center gap-4 rounded-2xl border border-slate-200/80 bg-white p-4">
                          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconCls(meta)}`}>
                            <Icon className="h-5 w-5" />
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-xs font-medium text-slate-500">{meta.label}</p>
                            <p className="text-lg font-bold text-slate-900">
                              {typeof value === 'number' ? value.toLocaleString() : value}
                              <span className="ml-1 text-xs font-normal text-slate-400">{meta.unit}</span>
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>

            {/* CTA */}
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-slate-50 p-4 ring-1 ring-inset ring-slate-100">
              <p className="text-sm text-slate-600">
                Next step — an auditor reviews, signs with MetaMask and commits the verdict to Polygon.
              </p>
              <Link to="/" className="btn-primary">
                Back to overview <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}