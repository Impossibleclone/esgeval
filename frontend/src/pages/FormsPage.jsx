import { useState } from 'react';
import axios from 'axios';
import { Link } from 'react-router-dom';
import {
  ClipboardCheck, Zap, Droplet, Users, Cloud, AlertCircle, Loader2, ArrowRight,
  FileText, Calculator, ShieldCheck, Sparkles,
} from 'lucide-react';
import { PageHeader, ScoreRing, scoreTone } from '../components/ui';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const PINATA_GATEWAY = 'https://gateway.pinata.cloud/ipfs';

const METRIC_META = {
  carbon_emissions: { icon: Cloud, label: 'Carbon Emissions', unit: 'tCO₂e', cls: 'bg-slate-100 text-slate-600', hint: 'Total scope 1+2 emissions' },
  energy_consumption: { icon: Zap, label: 'Energy Consumption', unit: 'MWh', cls: 'bg-amber-50 text-amber-600', hint: 'Total energy used last period' },
  water_usage: { icon: Droplet, label: 'Water Usage', unit: 'm³', cls: 'bg-sky-50 text-sky-600', hint: 'Total freshwater withdrawal' },
  board_diversity_percentage: { icon: Users, label: 'Board Diversity', unit: '%', cls: 'bg-violet-50 text-violet-600', hint: 'Share of diverse board members' },
};

const METRIC_ORDER = ['carbon_emissions', 'energy_consumption', 'water_usage', 'board_diversity_percentage'];

const STEPS = [
  { icon: FileText, title: 'Structured entry', desc: 'Enter KPIs directly in the form — no PDF, no large IT system needed. Built for SMEs.' },
  { icon: Cloud, title: 'Immutable pin', desc: 'Your payload is serialized to JSON and pinned to IPFS as proof-of-existence, exactly like a PDF.' },
  { icon: Calculator, title: 'Same scoring engine', desc: 'Values run through the identical deterministic benchmark engine that grades uploaded reports.' },
  { icon: ShieldCheck, title: 'Audit pipeline', desc: 'The submission enters the normal audit queue and awaits a signed, on-chain final verdict.' },
];

const EMPTY_METRICS = { carbon_emissions: '', energy_consumption: '', water_usage: '', board_diversity_percentage: '' };

export default function FormsPage() {
  const [companyId, setCompanyId] = useState('');
  const [period, setPeriod] = useState('');
  const [metrics, setMetrics] = useState(EMPTY_METRICS);
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);

  const setMetric = (key, value) => setMetrics((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!companyId) return;

    const payload = {
      company_id: companyId,
      reporting_period: period.trim() || null,
      metrics: Object.fromEntries(
        METRIC_ORDER.map((key) => [key, Number(metrics[key])]),
      ),
    };

    // Client-side bounds check before hitting the API.
    if (METRIC_ORDER.some((key) => !(payload.metrics[key] >= 0))) {
      setStatus('error');
      return;
    }
    if (!(payload.metrics.board_diversity_percentage <= 100)) {
      setStatus('error');
      return;
    }

    try {
      setStatus('submitting');
      setResult(null);
      const response = await axios.post(`${API_URL}/submit_form`, payload, {
        headers: { 'Content-Type': 'application/json' },
      });
      setResult(response.data);
      setStatus('success');
      setMetrics(EMPTY_METRICS);
      setPeriod('');
    } catch (error) {
      console.error(error);
      setStatus('error');
    }
  };

  const scoreToneClasses = result ? scoreTone(result.provisional_score).text : '';

  return (
    <div className="space-y-8">
      <PageHeader
        icon={ClipboardCheck}
        title="Structured Entry"
        description="Submit ESG KPIs directly through a form — pinned to IPFS, scored by the same engine, and audited like any report."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Left — form */}
        <div className="lg:col-span-3">
          <form onSubmit={handleSubmit} className="card overflow-hidden">
            <div className="border-b border-slate-100 px-6 py-4">
              <p className="text-sm font-semibold text-slate-900">Submit ESG Data</p>
              <p className="mt-0.5 text-xs text-slate-500">Structured form entry · no document required</p>
            </div>

            <div className="space-y-5 p-6">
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

              {/* Metrics */}
              <div>
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                  ESG key performance indicators
                </label>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {METRIC_ORDER.map((key) => {
                    const meta = METRIC_META[key];
                    const Icon = meta.icon;
                    return (
                      <div key={key} className="rounded-2xl border border-slate-200/80 bg-white p-4">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${meta.cls}`}>
                            <Icon className="h-4 w-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="text-xs font-semibold text-slate-700">{meta.label}</p>
                            <p className="truncate text-[11px] text-slate-400">{meta.hint}</p>
                          </div>
                        </div>
                        <div className="relative mt-3">
                          <input
                            type="number"
                            required
                            min="0"
                            max={key === 'board_diversity_percentage' ? 100 : undefined}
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
            </div>

            {/* Submit */}
            <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50/60 px-6 py-4">
              <p className="text-[11px] text-slate-400">Validated on submit · pinned to IPFS</p>
              <button
                type="submit"
                disabled={status === 'submitting' || !companyId}
                className="btn-primary"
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
                  Check every metric is a non-negative number (board diversity between 0–100%) and try again.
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
                <p className="text-xs text-slate-500">Scored via the benchmark engine · awaiting auditor sign-off</p>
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
              </div>
            </div>

            {/* Metrics */}
            <p className="mt-8 mb-3 text-[11px] font-semibold uppercase tracking-widest text-slate-400">
              Submitted KPIs
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {METRIC_ORDER.map((key) => {
                const meta = METRIC_META[key];
                const Icon = meta.icon;
                const value = result.metrics?.[key];
                return (
                  <div key={key} className="flex items-center gap-4 rounded-2xl border border-slate-200/80 bg-white p-4">
                    <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${meta.cls}`}>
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

            {/* CTA */}
            <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-slate-50 p-4 ring-1 ring-inset ring-slate-100">
              <p className="text-sm text-slate-600">
                Next step — an auditor reviews, signs with MetaMask and commits the verdict to Polygon.
              </p>
              <Link to="/audit" className="btn-primary">
                Review in audit dashboard <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}