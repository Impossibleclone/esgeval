import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ClipboardCheck, Cloud, AlertCircle, Loader2, ArrowRight, Lock,
  FileText, Calculator, ShieldCheck, Sparkles, Layers,
} from 'lucide-react';
import { PageHeader, ScoreRing } from '../components/ui';
import { scoreTone } from '../lib/score';
import { PILLAR_META, kpiMeta, kpiGroups, ALL_KEYS } from '../data/kpis';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';
import { useAuth } from '../context/authContext';

const PINATA_GATEWAY = 'https://gateway.pinata.cloud/ipfs';

const STEPS = [
  { icon: FileText, title: 'Structured entry', desc: 'Enter the 39 ESG KPIs directly in the form — no PDF, no large IT system needed. Built for SMEs.' },
  { icon: Cloud, title: 'Immutable pin', desc: 'Your payload is serialized to JSON and pinned to IPFS as proof-of-existence, exactly like a PDF.' },
  { icon: Calculator, title: 'Same scoring engine', desc: 'Values run through the identical deterministic E/S/G benchmark engine that grades uploaded reports.' },
  { icon: ShieldCheck, title: 'Audit pipeline', desc: 'The submission enters the normal audit queue and awaits a signed, on-chain final verdict.' },
];

const EMPTY_METRICS = Object.fromEntries(ALL_KEYS.map((k) => [k, '']));

export default function FormsPage() {
  const { user } = useAuth();
  const [companyId, setCompanyId] = useState('');
  const [period, setPeriod] = useState('');
  const [metrics, setMetrics] = useState(EMPTY_METRICS);
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const setMetric = (key, value) => setMetrics((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!companyId) return;
    if (!user) {
      setStatus('error');
      return;
    }

    const numeric = Object.fromEntries(
      ALL_KEYS.map((key) => [key, metrics[key] === '' ? 0 : Number(metrics[key])]),
    );

    // Client-side bounds: non-negative everywhere, percentages ≤ 100.
    if (ALL_KEYS.some((key) => !(numeric[key] >= 0))) {
      setStatus('error');
      return;
    }
    if (ALL_KEYS.some((key) => kpiMeta(key).unit === '%' && numeric[key] > 100)) {
      setStatus('error');
      return;
    }

    try {
      setStatus('submitting');
      setResult(null);
      setErrorMsg('');
      // The api instance attaches the MetaMask session token (Bearer).
      const response = await api.post(
        '/submit_form',
        { company_id: companyId, reporting_period: period.trim() || null, metrics: numeric },
        { headers: { 'Content-Type': 'application/json' } },
      );
      setResult(response.data);
      setStatus('success');
      setMetrics(EMPTY_METRICS);
      setPeriod('');
    } catch (error) {
      console.error(error);
      setErrorMsg(toUserMessage(error, 'Submission failed. Please check the values and try again.'));
      setStatus('error');
    }
  };

  const scoreToneClasses = result ? scoreTone(result.provisional_score).text : '';
  const metricKeys = result ? Object.keys(result.metrics || {}) : [];
  const resultGroups = result ? kpiGroups(metricKeys) : [];

  return (
    <div className="space-y-8">
      <PageHeader
        icon={ClipboardCheck}
        title="Structured Entry"
        description="Submit all 39 ESG KPIs directly through a form — pinned to IPFS, scored by the same E/S/G engine, and audited like any report."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Left — form */}
        <div className="lg:col-span-3">
          <form onSubmit={handleSubmit} className="card overflow-hidden">
            <div className="border-b border-slate-100 px-6 py-4">
              <p className="text-sm font-semibold text-slate-900">Submit ESG Data</p>
              <p className="mt-0.5 text-xs text-slate-500">
                Structured form entry · 39 KPIs across E · S · G — leave blank where unknown (treated as 0)
              </p>
            </div>

            <div className="space-y-6 p-6">
              {/* Company + period */}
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
                    placeholder="e.g. NOVA, TRKCO"
                    value={companyId}
                    onChange={(e) => setCompanyId(e.target.value.toUpperCase())}
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Reporting period <span className="font-normal normal-case text-slate-400">· optional</span>
                  </label>
                  <input
                    type="text"
                    className="input-field"
                    placeholder="e.g. FY2024, Q1 2025"
                    value={period}
                    onChange={(e) => setPeriod(e.target.value)}
                  />
                </div>
              </div>

              {/* Metrics grouped by pillar */}
              <div>
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                  ESG key performance indicators
                </label>
                <div className="space-y-6">
                  {kpiGroups(ALL_KEYS).map(({ pillar, meta: PMeta, keys }) => (
                    <div key={pillar}>
                      <p className={`mb-2.5 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-bold ${PMeta.chip}`}>
                        <PMeta.icon className="h-3.5 w-3.5" /> {PMeta.label}
                      </p>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {keys.map((key) => {
                          const meta = kpiMeta(key);
                          const Icon = meta.icon;
                          const isPct = meta.unit === '%';
                          return (
                            <div key={key} className="rounded-2xl border border-slate-200/80 bg-white p-4">
                              <div className="flex items-center gap-3">
                                <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${PILLAR_META[meta.pillar].cls}`}>
                                  <Icon className="h-4 w-4" />
                                </div>
                                <div className="min-w-0 flex-1">
                                  <p className="text-xs font-semibold text-slate-700">{meta.label}</p>
                                  <p className="truncate text-[11px] text-slate-400">{meta.unit}</p>
                                </div>
                              </div>
                              <div className="relative mt-3">
                                <input
                                  type="number"
                                  min="0"
                                  max={isPct ? 100 : undefined}
                                  step="any"
                                  className="input-field pr-14"
                                  placeholder="0"
                                  value={metrics[key]}
                                  onChange={(e) => setMetric(key, e.target.value)}
                                />
                                <span className="pointer-events-none absolute inset-y-0 right-4 flex items-center text-xs font-semibold text-slate-400">
                                  {meta.unit}
                                </span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Submit */}
            <div className="flex items-center justify-between gap-3 border-t border-slate-100 bg-slate-50/60 px-6 py-4">
              {user ? (
                <p className="text-[11px] text-slate-400">Validated on submit · pinned to IPFS</p>
              ) : (
                <p className="flex items-center gap-1.5 text-[11px] font-medium text-amber-600">
                  <Lock className="h-3 w-3" /> Sign in with MetaMask (sidebar) to submit
                </p>
              )}
              <button
                type="submit"
                disabled={status === 'submitting' || !companyId || !user}
                className="btn-primary disabled:opacity-60"
              >
                {status === 'submitting' ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" /> Submitting…
                  </>
                ) : (
                  <>
                    Score submission <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </div>
          </form>

          {/* Error */}
          {status === 'error' && !result && (
            <div className="mt-6 flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
              <div>
                <p className="text-sm font-semibold text-red-800">Submission failed</p>
                <p className="mt-0.5 text-sm text-red-600">
                  {errorMsg || 'Check every metric is a non-negative number (percentages between 0–100%) and try again.'}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Right — explainer */}
        <div className="lg:col-span-2">
          <div className="card p-6">
            <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">How form entry works</p>
            <ol className="mt-5 space-y-5">
              {STEPS.map(({ icon: Icon, title, desc }, i) => (
                <li key={title} className="relative flex gap-4">
                  <div className="flex flex-col items-center">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-500 ring-1 ring-inset ring-slate-200">
                      <Icon className="h-4 w-4" />
                    </div>
                    {i < STEPS.length - 1 && <span className="mt-2 w-px flex-1 bg-slate-200" aria-hidden />}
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

            <div className="mt-6 flex items-start gap-3 rounded-2xl bg-emerald-50/60 p-4 ring-1 ring-inset ring-emerald-100">
              <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <p className="text-xs leading-relaxed text-emerald-800">
                Form submissions skip LLM extraction but never the audit — an oracle still verifies and signs the score on-chain.
              </p>
            </div>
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
                <p className="text-sm font-bold text-slate-900">Submission accepted</p>
                <p className="text-xs text-slate-500">
                  {metricKeys.length} KPIs scored via the benchmark engine · awaiting auditor sign-off
                </p>
              </div>
            </div>
            <span className="inline-flex items-center rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-700 ring-1 ring-inset ring-amber-200">
              AWAITING AUDIT
            </span>
          </div>

          <div className="p-6">
            <div className="flex flex-col gap-8 sm:flex-row sm:items-center">
              <ScoreRing score={result.provisional_score} size={120} />
              <div className="min-w-0 space-y-3">
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Company</p>
                  <p className={`text-lg font-bold ${scoreToneClasses}`}>{companyId}</p>
                </div>
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Submission · pin</p>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-slate-500">#{result.report_id}</span>
                    <a
                      href={`${PINATA_GATEWAY}/${result.cid}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex max-w-full items-center gap-1 truncate rounded-lg bg-slate-50 px-2 py-1 font-mono text-xs text-emerald-700 ring-1 ring-inset ring-slate-200 transition-colors hover:text-emerald-600"
                      title={result.cid}
                    >
                      {result.cid}
                    </a>
                  </div>
                </div>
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

            {/* KPI grid — grouped by pillar */}
            <p className="mt-8 mb-3 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-widest text-slate-400">
              <Layers className="h-3.5 w-3.5" /> Submitted KPIs · {metricKeys.length}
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
                      const value = result.metrics?.[key];
                      const Icon = meta.icon;
                      return (
                        <div key={key} className="flex items-center gap-4 rounded-2xl border border-slate-200/80 bg-white p-4">
                          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${PILLAR_META[meta.pillar].cls}`}>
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