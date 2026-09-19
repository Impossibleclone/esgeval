import { ShieldCheck } from 'lucide-react';

/**
 * Shared UI primitives so every page shares one clean design language.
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

export function PageHeader({ icon: Icon, title, description, actions }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-center gap-4">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500 to-teal-600 text-white shadow-lg shadow-emerald-500/25">
          <Icon className="h-6 w-6" />
        </div>
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h2>
          <p className="mt-1 text-sm text-slate-500">{description}</p>
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ScoreRing({ score, size = 104 }) {
  const stroke = 9;
  const radius = (size - stroke) / 2;
  const centre = size / 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, score));
  const offset = circumference - (clamped / 100) * circumference;
  const color = score >= 70 ? '#059669' : score >= 40 ? '#d97706' : '#dc2626';
  const { text } = scoreTone(score);

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={centre} cy={centre} r={radius} stroke="#e2e8f0" strokeWidth={stroke} fill="none" />
        <circle
          cx={centre} cy={centre} r={radius}
          stroke={color} strokeWidth={stroke} fill="none"
          strokeDasharray={circumference} strokeDashoffset={offset}
          strokeLinecap="round"
          className="transition-all duration-1000 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className={`text-3xl font-bold ${text}`}>{score}</span>
        <span className="text-[9px] font-semibold uppercase tracking-widest text-slate-400">Score</span>
      </div>
    </div>
  );
}

export function ScorePill({ score }) {
  const tone = scoreTone(score);
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-bold ring-1 ring-inset ${tone.pill} ${tone.ring}`}>
      {score === null || score === undefined ? '—' : score}
    </span>
  );
}

export function StatCard({ icon: Icon, label, value, sub, iconClass = 'bg-emerald-50 text-emerald-600' }) {
  return (
    <div className="card flex items-center gap-4 p-5">
      <div className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${iconClass}`}>
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="truncate text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
        <p className="text-xl font-bold text-slate-900">{value}</p>
        {sub && <p className="truncate text-xs text-slate-400">{sub}</p>}
      </div>
    </div>
  );
}

export function ShortAddress({ address, className = '' }) {
  if (!address) return <span className="text-slate-400">—</span>;
  const short = address.length > 16 ? `${address.slice(0, 6)}…${address.slice(-4)}` : address;
  return <span className={`font-mono ${className}`}>{short}</span>;
}

export function OnChainBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-bold text-violet-700 ring-1 ring-inset ring-violet-200">
      <ShieldCheck className="h-3 w-3" /> On-chain
    </span>
  );
}