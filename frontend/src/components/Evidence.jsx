// Per-KPI source evidence, shared by audit, submissions, receipt and verify.
//
// Evidence is page + quote + match type, captured deterministically at
// ingestion. Old reports have no evidence; they must say so rather than show
// an empty box that looks like "nothing was found".

import { FileSearch, Quote, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { kpiMeta } from '../data/kpis';

const MATCH_META = {
  exact: { label: 'value found', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
  context: { label: 'context only', cls: 'bg-amber-50 text-amber-700 ring-amber-200' },
};

export function EvidenceSummary({ evidence, captured, className = '' }) {
  if (captured === true && !evidence) {
    return (
      <span className={`inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200 ${className}`}>
        <CheckCircle2 className="h-3 w-3" /> Evidence captured
      </span>
    );
  }
  if (!evidence) {
    return (
      <span className={`inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-500 ${className}`}>
        <AlertTriangle className="h-3 w-3" /> Evidence not captured
      </span>
    );
  }
  if (!evidence.captured) {
    return (
      <span className={`inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-500 ${className}`} title={evidence.reason}>
        <AlertTriangle className="h-3 w-3" /> Evidence not captured
      </span>
    );
  }
  const matched = evidence.kpis_with_evidence ?? Object.keys(evidence.kpis || {}).length;
  const extracted = evidence.extracted_kpis ?? matched;
  if (!matched && !extracted) {
    return (
      <span className={`inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200 ${className}`}>
        <CheckCircle2 className="h-3 w-3" /> Evidence captured
      </span>
    );
  }
  return (
    <span className={`inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200 ${className}`}>
      <CheckCircle2 className="h-3 w-3" /> {matched}/{extracted} KPI sources
    </span>
  );
}

export function EvidenceList({ evidence, corrections = [], limit = null }) {
  if (!evidence) {
    return (
      <p className="rounded-xl border border-dashed border-slate-200 px-4 py-3 text-xs text-slate-500">
        Evidence not captured — this report was ingested before per-KPI page/quote evidence existed.
      </p>
    );
  }
  if (!evidence.captured) {
    return (
      <p className="rounded-xl border border-dashed border-slate-200 px-4 py-3 text-xs text-slate-500">
        {evidence.reason || 'No source evidence was captured for this submission.'}
      </p>
    );
  }

  const correctedKeys = new Set((corrections || []).map((entry) => entry.key));
  let rows = Object.entries(evidence.kpis || {})
    .map(([key, match]) => ({ key, match, meta: kpiMeta(key) }))
    .sort((a, b) => (a.match.page ?? 0) - (b.match.page ?? 0));
  const total = rows.length;
  if (limit) rows = rows.slice(0, limit);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
        <span className="inline-flex items-center gap-1 font-semibold uppercase tracking-widest">
          <FileSearch className="h-3 w-3" /> Source evidence
        </span>
        <span>{evidence.kpis_with_evidence ?? total} of {evidence.extracted_kpis ?? total} non-zero KPIs located</span>
        {evidence.pages ? <span>· {evidence.pages} pages scanned</span> : null}
        {(evidence.unmatched || []).length > 0 && (
          <span className="text-amber-600">· {evidence.unmatched.length} without a defensible match</span>
        )}
      </div>

      <div className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200/80 bg-white">
        {rows.map(({ key, match, meta }) => {
          const tone = MATCH_META[match.match] || MATCH_META.context;
          return (
            <div key={key} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-slate-700">{meta?.label || key}</span>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-600">p.{match.page}</span>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${tone.cls}`}>{tone.label}</span>
                {correctedKeys.has(key) && (
                  <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700 ring-1 ring-inset ring-indigo-200">
                    corrected by auditor
                  </span>
                )}
                <span className="ml-auto text-[10px] text-slate-400">{Math.round((match.confidence ?? 0) * 100)}% locator confidence</span>
              </div>
              <p className="mt-1.5 flex gap-1.5 text-[11px] leading-relaxed text-slate-600">
                <Quote className="mt-0.5 h-3 w-3 shrink-0 text-slate-300" />
                <span>{match.quote}</span>
              </p>
            </div>
          );
        })}
      </div>

      {limit && total > limit && (
        <p className="text-[11px] text-slate-400">Showing {limit} of {total} located KPIs. Open the regulator receipt for the full list.</p>
      )}
      {(evidence.unmatched || []).length > 0 && (
        <p className="text-[11px] leading-relaxed text-amber-700/80">
          {evidence.unmatched.length} extracted KPI{evidence.unmatched.length === 1 ? '' : 's'} had no defensible page/quote match. They remain in the score, but are not presented as sourced.
        </p>
      )}
    </div>
  );
}

export function EvidenceQuote({ evidence, kpiKey, corrected = false }) {
  if (!evidence?.captured) return null;
  const match = evidence.kpis?.[kpiKey];
  if (!match) return null;
  const tone = MATCH_META[match.match] || MATCH_META.context;
  return (
    <div className="mt-1 rounded-lg bg-slate-50 px-2.5 py-1.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="rounded bg-white px-1.5 py-0.5 text-[9px] font-bold text-slate-600 ring-1 ring-inset ring-slate-200">p.{match.page}</span>
        <span className={`rounded px-1.5 py-0.5 text-[9px] font-semibold ring-1 ring-inset ${tone.cls}`}>{tone.label}</span>
        {corrected && (
          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[9px] font-semibold text-indigo-700 ring-1 ring-inset ring-indigo-200">
            original extraction
          </span>
        )}
      </div>
      <p className="mt-1 text-[10px] leading-relaxed text-slate-500">{match.quote}</p>
    </div>
  );
}
