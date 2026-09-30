// KPI Registry — the live 39-KPI E/S/G registry served by the backend.
// Single source of truth: the scoring engine and the AI extraction schema are
// generated from this same list, so what you see here is exactly what is scored.

import { useEffect, useState } from 'react';
import { BookOpen, Loader2, Leaf, Users, Scale, Info } from 'lucide-react';
import { api } from '../lib/auth';
import { PageHeader } from '../components/ui';

const PILLAR_STYLE = {
  E: { icon: Leaf, title: 'Environmental', cls: 'from-emerald-500 to-teal-600', dot: 'bg-emerald-500', text: 'text-emerald-700', chip: 'bg-emerald-50 text-emerald-700' },
  S: { icon: Users, title: 'Social', cls: 'from-sky-500 to-indigo-600', dot: 'bg-sky-500', text: 'text-sky-700', chip: 'bg-sky-50 text-sky-700' },
  G: { icon: Scale, title: 'Governance', cls: 'from-violet-500 to-fuchsia-600', dot: 'bg-violet-500', text: 'text-violet-700', chip: 'bg-violet-50 text-violet-700' },
};

export default function KpiRegistryPage() {
  const [data, setData] = useState(null);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [query, setQuery] = useState('');

  useEffect(() => {
    let mounted = true;
    api
      .get('/kpis')
      .then((r) => mounted && setData(r.data))
      .catch(() => mounted && setStatus('error'))
      .finally(() => mounted && setStatus((s) => (s === 'loading' ? 'ready' : s)));
    return () => {
      mounted = false;
    };
  }, []);

  if (status === 'loading') {
    return (
      <div className="card flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading registry…
      </div>
    );
  }
  if (status === 'error' || !data) {
    return <div className="card p-10 text-center text-sm text-red-600">Could not load the KPI registry.</div>;
  }

  const q = query.trim().toLowerCase();
  const kpis = (data.kpis || []).filter(
    (k) => !q || k.key.toLowerCase().includes(q) || k.label.toLowerCase().includes(q) || k.pillar_label.toLowerCase().includes(q),
  );

  return (
    <div>
      <PageHeader
        icon={BookOpen}
        title="KPI Registry"
        description={`The canonical ${data.count}-KPI framework. The AI extraction schema, structured form and scoring engine are all generated from this exact list — no drift possible.`}
        actions={
          <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-4 py-2">
            {Object.entries(data.pillar_weights || {}).map(([p, w]) => (
              <span key={p} className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${PILLAR_STYLE[p]?.chip || 'bg-slate-100 text-slate-600'}`}>
                {p} {Math.round(w * 100)}%
              </span>
            ))}
          </div>
        }
      />

      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search by metric, key or pillar… (e.g. emissions, gender, training)"
        className="input mb-6"
      />

      <div className="space-y-8">
        {['E', 'S', 'G'].map((pillar) => {
          const meta = PILLAR_STYLE[pillar];
          const group = kpis.filter((k) => k.pillar === pillar);
          if (!group.length) return null;
          const Icon = meta.icon;
          return (
            <section key={pillar} className="card overflow-hidden">
              <div className={`flex items-center gap-3 bg-gradient-to-r ${meta.cls} px-6 py-4`}>
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/20 text-white">
                  <Icon className="h-4.5 w-4.5" />
                </div>
                <div>
                  <p className="text-sm font-bold text-white">{meta.title}</p>
                  <p className="text-[11px] text-white/80">{group.length} KPIs · {Math.round((data.pillar_weights?.[pillar] || 0) * 100)}% of final score</p>
                </div>
              </div>
              <div className="divide-y divide-slate-100">
                {group.map((k) => (
                  <div key={k.key} className="px-6 py-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-800">{k.label}</p>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] text-slate-400">{k.key}</span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500">
                          {k.value_type === 'pct' ? '%' : (k.unit || 'abs')}
                        </span>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${meta.chip}`}>
                          {Math.round(k.weight * 100)}% wt
                        </span>
                      </div>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-500">{k.description}</p>
                    <p className="mt-1.5 text-[10px] font-medium text-slate-400">
                      {k.lower_is_better ? 'Lower is better' : 'Higher is better'}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          );
        })}

        {!kpis.length && (
          <div className="card flex flex-col items-center gap-2 p-10 text-center">
            <Info className="h-8 w-8 text-slate-300" />
            <p className="text-sm font-semibold text-slate-600">No KPIs match “{query}”</p>
          </div>
        )}
      </div>
    </div>
  );
}