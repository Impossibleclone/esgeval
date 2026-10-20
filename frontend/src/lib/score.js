/**
 * Score colour helpers.
 *
 * Kept out of `components/ui.jsx` so that file only exports React components
 * (fast-refresh friendly) and so pages can import the helper directly.
 */

export function scoreTone(score) {
  if (score === null || score === undefined) {
    return {
      text: 'text-slate-500',
      pill: 'bg-slate-100 text-slate-600',
      ring: 'ring-slate-200',
    };
  }
  if (score >= 70) {
    return { text: 'text-emerald-600', pill: 'bg-emerald-50 text-emerald-700', ring: 'ring-emerald-200' };
  }
  if (score >= 40) {
    return { text: 'text-amber-600', pill: 'bg-amber-50 text-amber-700', ring: 'ring-amber-200' };
  }
  return { text: 'text-red-600', pill: 'bg-red-50 text-red-700', ring: 'ring-red-200' };
}
