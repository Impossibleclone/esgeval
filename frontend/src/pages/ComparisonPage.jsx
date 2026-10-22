// Phase 2 — comparison & trends for investors/regulators.
//
// Two comparisons are shown separately and labelled honestly:
//   * peer cohort: other verified companies with the same reporting period;
//   * industry benchmark: the deterministic Refinitiv/LSEG percentile context.
// Only verified records are requested from the backend.

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  TrendingUp, TrendingDown, Minus, RefreshCw, Search, Users, Landmark, Loader2,
  AlertCircle, FileJson, BarChart3,
} from 'lucide-react';
import { PageHeader, ScorePill, StatCard } from '../components/ui';
import { api } from '../lib/auth';
import { toUserMessage } from '../lib/errors';

const PILLAR_LABEL = { E: 'Environmental', S: 'Social', G: 'Governance' };

export default function ComparisonPage() {
  const [companies, setCompanies] = useState([]);
  const [selected, setSelected] = useState(null);
  const [search, setSearch] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [detailToken, setDetailToken] = useState(0);

  const loadCompanies = useCallback(async () => {
    const res = await api.get('/comparison');
    return res.data.companies || [];
  }, []);

  useEffect(() => {
    let cancelled = false;
    loadCompanies()
      .then((rows) => {
        if (cancelled) return;
        setCompanies(rows);
        setSelected((current) => current || rows[0]?.company_id || null);
      })
      .catch((err) => !cancelled && setError(toUserMessage(err, 'Could not load verified companies.')))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [loadCompanies]);

  useEffect(() => {
    let cancelled = false;
    if (!selected) return undefined;
    api
      .get(`/comparison/${encodeURIComponent(selected)}`)
      .then((res) => !cancelled && setData(res.data))
      .catch((err) => !cancelled && setError(toUserMessage(err, 'Could not load the comparison.')));
    return () => {
      cancelled = true;
    };
  }, [selected, detailToken]);

  const filtered = useMemo(() => {
    const wanted = search.trim().toLowerCase();
    if (!wanted) return companies;
    return companies.filter((row) => row.company_id.toLowerCase().includes(wanted));
  }, [companies, search]);

  const refresh = () => {
    setLoading(true);
    setError('');
    loadCompanies()
      .then((rows) => {
        setCompanies(rows);
        if (selected && !rows.some((row) => row.company_id === selected)) {
          setData(null);
          setSelected(rows[0]?.company_id || null);
        }
      })
      .catch((err) => setError(toUserMessage(err, 'Could not refresh the comparison.')))
      .finally(() => setLoading(false));
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center gap-2 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading verified companies…
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon={BarChart3}
        title="Comparison & Trends"
        description="Period-over-period movements and industry context, built only from auditor-verified records."
        actions={
          <button onClick={refresh} className="btn-secondary">
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        }
      />

      {error && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-4">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-500" />
          <p className="text-sm font-medium text-red-700">{error}</p>
        </div>
      )}

      {!companies.length ? (
        error ? null : (
          <div className="card flex flex-col items-center px-6 py-14 text-center">
            <Landmark className="mb-3 h-9 w-9 text-slate-300" />
            <h3 className="text-base font-bold text-slate-900">Nothing verified yet</h3>
            <p className="mt-1 max-w-md text-sm text-slate-500">
              Comparison appears after an auditor verifies at least one reporting period.
            </p>
          </div>
        )
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <aside className="card h-fit p-4">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Find a company"
                className="input-field !pl-9 !text-xs"
              />
            </div>
            <div className="mt-3 max-h-[26rem] space-y-1 overflow-auto pr-1">
              {filtered.map((row) => (
                <button
                  key={row.company_id}
                  onClick={() => {
                    if (row.company_id === selected) {
                      if (!data) {
                        setError('');
                        setDetailToken((value) => value + 1);
                      }
                      return;
                    }
                    setData(null);
                    setError('');
                    setSelected(row.company_id);
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left transition-colors ${
                    selected === row.company_id ? 'bg-emerald-50 text-emerald-800 ring-1 ring-inset ring-emerald-200' : 'hover:bg-slate-50'
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-semibold">{row.company_id}</span>
                    <span className="block text-[10px] text-slate-400">
                      {row.periods} period{row.periods === 1 ? '' : 's'} · {row.latest_reporting_period || 'period unknown'}
                    </span>
                  </span>
                  <ScorePill score={row.latest_score} />
                </button>
              ))}
              {!filtered.length && <p className="px-3 py-4 text-xs text-slate-400">No company matches that search.</p>}
            </div>
          </aside>

          <div className="min-w-0 space-y-6">
            {data ? (
              <ComparisonDetail data={data} />
            ) : error ? null : (
              <div className="card flex h-48 items-center justify-center gap-2 text-sm text-slate-400">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading comparison…
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function ComparisonDetail({ data }) {
  const { summary, periods, kpi_trends: trends, peer, industry, limitations } = data;
  const latest = periods[periods.length - 1];

  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={BarChart3} label="Verified periods" value={summary.periods_tracked} sub={summary.latest_period || 'period unknown'} iconClass="bg-slate-100 text-slate-600" />
        <StatCard icon={TrendingUp} label="Latest score" value={summary.latest_score ?? '—'} sub="0 – 100 blended score" iconClass="bg-emerald-50 text-emerald-600" />
        <StatCard
          icon={trendIcon(summary.direction)}
          label="Score change"
          value={summary.score_change == null ? 'Baseline' : `${summary.score_change > 0 ? '+' : ''}${summary.score_change}`}
          sub={summary.direction === 'baseline' ? 'Need a second period' : summary.direction}
          iconClass={summary.direction === 'declined' ? 'bg-red-50 text-red-600' : 'bg-indigo-50 text-indigo-600'}
        />
        <StatCard
          icon={Users}
          label="Peer rank"
          value={peer.available ? `#${peer.rank} / ${peer.cohort_size}` : '—'}
          sub={peer.available ? `${peer.cohort_period} verified cohort` : 'No like-for-like cohort yet'}
          iconClass="bg-amber-50 text-amber-600"
        />
      </div>

      <section className="card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">Score trajectory</h3>
            <p className="text-[11px] text-slate-400">Verified score by reporting period, oldest first.</p>
          </div>
          {latest?.evidence_captured ? (
            <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[10px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200">
              Source evidence captured
            </span>
          ) : (
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-500">
              {latest?.source === 'form'
                ? 'Latest record is a form submission (no source PDF)'
                : 'Latest record has no source evidence'}
            </span>
          )}
        </div>
        <ScoreTrend periods={periods} />
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead>
              <tr className="text-left text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-4 font-semibold">Period</th>
                <th className="py-2 pr-4 font-semibold">Score</th>
                <th className="py-2 pr-4 font-semibold">E</th>
                <th className="py-2 pr-4 font-semibold">S</th>
                <th className="py-2 pr-4 font-semibold">G</th>
                <th className="py-2 pr-4 font-semibold">Verified</th>
                <th className="py-2 font-semibold">Record</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {periods.map((period) => (
                <tr key={period.id}>
                  <td className="py-2.5 pr-4 font-semibold text-slate-700">
                    {period.reporting_period || 'period unknown'}
                    {period.reporting_period && !period.period_known && <span className="ml-1 text-[10px] font-normal text-amber-600">approximate</span>}
                  </td>
                  <td className="py-2.5 pr-4"><ScorePill score={period.score} /></td>
                  <td className="py-2.5 pr-4 text-slate-600">{period.pillar_scores?.E ?? '—'}</td>
                  <td className="py-2.5 pr-4 text-slate-600">{period.pillar_scores?.S ?? '—'}</td>
                  <td className="py-2.5 pr-4 text-slate-600">{period.pillar_scores?.G ?? '—'}</td>
                  <td className="py-2.5 pr-4 text-slate-400">{period.verified_at ? new Date(period.verified_at).toLocaleDateString() : '—'}</td>
                  <td className="py-2.5">
                    <Link to={`/receipt/${period.id}`} className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:underline">
                      <FileJson className="h-3 w-3" /> receipt
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <Users className="h-4 w-4 text-amber-500" /> Peer cohort
          </h3>
          {peer.available ? (
            <>
              <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                {peer.cohort_size} verified companies report for <span className="font-semibold text-slate-600">{peer.cohort_period}</span>. Rank {peer.rank} is the {peer.percentile}th percentile.
              </p>
              <div className="mt-3 space-y-2">
                {peer.peers.map((company) => (
                  <div key={company.company_id} className="flex items-center justify-between rounded-xl border border-slate-100 px-3 py-2">
                    <span className="truncate text-xs font-semibold text-slate-700">{company.company_id}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-[10px] text-slate-400">{company.reporting_period}</span>
                      <ScorePill score={company.score} />
                    </span>
                  </div>
                ))}
              </div>
              {(peer.peers_total ?? peer.peers.length) > peer.peers.length && (
                <p className="mt-2 text-[10px] text-slate-400">
                  Showing the top {peer.peers.length} of {peer.peers_total} peers.
                </p>
              )}
            </>
          ) : (
            <p className="mt-2 rounded-xl border border-dashed border-slate-200 px-3 py-4 text-xs text-slate-500">{peer.reason}</p>
          )}
        </section>

        <section className="card p-5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <Landmark className="h-4 w-4 text-emerald-500" /> Industry benchmark
          </h3>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
            Deterministic Refinitiv/LSEG percentile context, not named competitors.
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Metric label="Industry index" value={industry.industry_index ?? '—'} />
            <Metric label="Benchmark records" value={industry.benchmark_records ?? '—'} />
            {['E', 'S', 'G'].map((pillar) => (
              <Metric
                key={pillar}
                label={`${PILLAR_LABEL[pillar]} KPI avg.`}
                value={industry.pillar_percentiles?.[pillar] != null ? `${industry.pillar_percentiles[pillar]}%` : '—'}
              />
            ))}
          </div>
          <p className="mt-3 text-[10px] text-slate-400">
            {industry.benchmark_used
              ? `Final score = ${Math.round((industry.blend?.implied_weight ?? 0.7) * 100)}% deterministic KPI quality + ${Math.round((industry.blend?.industry_weight ?? 0.3) * 100)}% industry-relative index.`
              : 'Benchmark workbook unavailable — implied-quality curve only.'}
          </p>
        </section>
      </div>

      <section className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">KPI trends</h3>
            <p className="text-[11px] text-slate-400">Only KPIs with a non-zero extracted value in at least one verified period.</p>
          </div>
          <span className="text-[10px] text-slate-400">{trends.length} KPIs with data</span>
        </div>
        {trends.length ? (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-xs">
              <thead>
                <tr className="text-left text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-4 font-semibold">KPI</th>
                  <th className="py-2 pr-4 font-semibold">First</th>
                  <th className="py-2 pr-4 font-semibold">Latest</th>
                  <th className="py-2 pr-4 font-semibold">Change</th>
                  <th className="py-2 font-semibold">Direction</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {trends.map((trend) => (
                  <tr key={trend.key}>
                    <td className="py-2.5 pr-4">
                      <span className="font-semibold text-slate-700">{trend.label}</span>
                      <span className="ml-1 text-[10px] text-slate-400">({trend.unit})</span>
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-slate-600">{fmt(trend.first_value)}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-700">{fmt(trend.latest_value)}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-600">
                      {trend.change > 0 ? '+' : ''}{fmt(trend.change)}
                      {trend.change_pct != null && <span className="ml-1 text-[10px] text-slate-400">({trend.change_pct > 0 ? '+' : ''}{trend.change_pct}%)</span>}
                    </td>
                    <td className="py-2.5"><Direction direction={trend.direction} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="mt-2 rounded-xl border border-dashed border-slate-200 px-3 py-4 text-xs text-slate-500">
            No non-zero KPIs across the verified periods yet.
          </p>
        )}
      </section>

      <section className="card p-5">
        <h3 className="text-sm font-bold text-slate-900">Read this comparison honestly</h3>
        <ul className="mt-2 space-y-1.5">
          {limitations.map((note) => (
            <li key={note} className="flex gap-2 text-[11px] leading-relaxed text-slate-500">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-300" />
              {note}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function ScoreTrend({ periods }) {
  if (!periods.length) {
    return <p className="text-xs text-slate-400">No verified periods.</p>;
  }
  const width = 720;
  const height = 190;
  const pad = 30;
  const innerW = width - pad * 2;
  const innerH = height - pad * 2;
  const pointFor = (period, index) => {
    const x = periods.length === 1 ? width / 2 : pad + (index * innerW) / (periods.length - 1);
    const score = Math.max(0, Math.min(100, Number(period.score) || 0));
    return { x, y: pad + innerH - (score / 100) * innerH, score: period.score };
  };
  const points = periods.map(pointFor);
  const path = points.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`).join(' ');

  return (
    <div className="w-full overflow-x-auto">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-48 w-full min-w-[28rem]" role="img" aria-label="Score by reporting period">
        {[0, 25, 50, 75, 100].map((tick) => {
          const y = pad + innerH - (tick / 100) * innerH;
          return (
            <g key={tick}>
              <line x1={pad} x2={width - pad} y1={y} y2={y} stroke="#e2e8f0" strokeDasharray="3 5" />
              <text x={4} y={y + 3} className="fill-slate-400 text-[10px]">{tick}</text>
            </g>
          );
        })}
        {points.length > 1 && <path d={path} fill="none" stroke="#059669" strokeWidth="2.5" strokeLinecap="round" />}
        {points.map((point, index) => (
          <g key={`${periods[index].id}-${index}`}>
            <circle cx={point.x} cy={point.y} r="4.5" fill="#059669" />
            <text x={point.x} y={point.y - 10} textAnchor="middle" className="fill-slate-700 text-[11px] font-semibold">{point.score}</text>
            <text x={point.x} y={height - 8} textAnchor="middle" className="fill-slate-400 text-[10px]">
              {periods[index].reporting_period || 'unknown'}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function Metric({ label, value }) {
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2.5">
      <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-0.5 text-lg font-bold text-slate-800">{value}</p>
    </div>
  );
}

function Direction({ direction }) {
  if (direction === 'improved') {
    return <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700"><TrendingUp className="h-3 w-3" /> improved</span>;
  }
  if (direction === 'declined') {
    return <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[10px] font-bold text-red-700"><TrendingDown className="h-3 w-3" /> declined</span>;
  }
  if (direction === 'baseline') {
    return <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500">baseline</span>;
  }
  return <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500"><Minus className="h-3 w-3" /> flat</span>;
}

function trendIcon(direction) {
  if (direction === 'declined') return TrendingDown;
  if (direction === 'improved') return TrendingUp;
  return Minus;
}

function fmt(value) {
  if (value == null) return '—';
  if (Math.abs(value) >= 1000) return Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 });
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });
}
