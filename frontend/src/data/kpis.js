// KPI presentation registry for the frontend.
// Labels/units/descriptions come from the backend GET /kpis (single source of
// truth: backend/app/services/kpi_registry.py). This file only supplies the
// presentational bits (icon + color chip) and pillar grouping, keyed by the
// same `key` strings.

import {
  Cloud, Zap, Wind, Droplet, Recycle, Leaf, MapPin, Coins, TrendingDown,
  Users, HeartHandshake, BookOpen, Heart, Briefcase, HandCoins, ShieldPlus,
  GraduationCap, Scale, ShieldCheck, Landmark, Target, ClipboardList, FileCheck,
  Eye, Lock, Globe,
} from 'lucide-react';

export const PILLAR_META = {
  E: { label: 'Environmental', icon: Leaf, cls: 'bg-emerald-50 text-emerald-600', chip: 'bg-emerald-100 text-emerald-700' },
  S: { label: 'Social', icon: HeartHandshake, cls: 'bg-sky-50 text-sky-600', chip: 'bg-sky-100 text-sky-700' },
  G: { label: 'Governance', icon: Scale, cls: 'bg-violet-50 text-violet-600', chip: 'bg-violet-100 text-violet-700' },
};

export const PILLAR_ORDER = ['E', 'S', 'G'];

// key -> { label, unit, icon, pillar }  (unit overridden by /kpis when fetched)
const _K = (label, unit, pillar, icon) => ({ label, unit, pillar, icon });

const KPI_MAP = {
  // Environmental
  ghg_emissions_total: _K('GHG Emissions (Total)', 'tCO₂e', 'E', Cloud),
  energy_consumption_total: _K('Energy Consumption (Total)', 'MWh', 'E', Zap),
  renewable_energy_wind_produced: _K('Renewable Energy Produced (Wind)', 'MWh', 'E', Wind),
  renewable_energy_pct_produced: _K('Renewable Energy Share (Produced)', '%', 'E', Wind),
  renewable_energy_pct_consumed: _K('Renewable Energy Share (Consumed)', '%', 'E', Wind),
  nox_sox_emissions: _K('NOₓ & SOₓ Emissions', 't', 'E', Cloud),
  renewable_investment_pct: _K('Investments in Renewable Generation', '%', 'E', Coins),
  water_consumption: _K('Water Consumption', 'm³', 'E', Droplet),
  water_recycled: _K('Water Recycled', 'm³', 'E', Droplet),
  waste_produced: _K('Waste Produced', 't', 'E', Recycle),
  waste_recycled_pct: _K('Waste Recycled', '%', 'E', Recycle),
  land_used: _K('Land Used (Operations)', 'm²', 'E', MapPin),
  carbon_footprint_reduction_pct: _K('Carbon Footprint Reduction', '%', 'E', TrendingDown),
  sustainable_tech_investments: _K('Investments in Sustainable Tech', '$', 'E', Leaf),
  energy_reduction_pct: _K('Energy Consumption Reduction', '%', 'E', TrendingDown),
  // Social
  training_hours_total: _K('Employee Training Hours', 'hrs', 'S', BookOpen),
  employee_satisfaction_rate: _K('Employee Satisfaction', '%', 'S', Heart),
  women_in_leadership_pct: _K('Women in Leadership', '%', 'S', Users),
  community_outreach_programs: _K('Community Outreach Programs', 'count', 'S', HeartHandshake),
  charitable_donations: _K('Charitable Donations', '$', 'S', HandCoins),
  health_safety_incidents: _K('Health & Safety Incidents', 'count', 'S', ShieldPlus),
  health_insurance_coverage_pct: _K('Health Insurance Coverage', '%', 'S', Heart),
  employee_turnover_rate: _K('Employee Turnover', '%', 'S', Briefcase),
  discrimination_complaints: _K('Discrimination Complaints', 'count', 'S', ShieldPlus),
  wellbeing_initiatives: _K('Well-being Initiatives', 'count', 'S', HeartHandshake),
  employee_development_investments: _K('Employee Development Investment', '$', 'S', GraduationCap),
  diversity_initiatives: _K('Diversity & Inclusion Initiatives', 'count', 'S', Users),
  // Governance
  independent_board_pct: _K('Independent Board Members', '%', 'G', Landmark),
  governance_training_sessions: _K('Governance Training Sessions', 'count', 'G', GraduationCap),
  board_industry_expertise_pct: _K('Board Industry Expertise', '%', 'G', Landmark),
  ethical_violations: _K('Ethical Violations Reported', 'count', 'G', Scale),
  governance_policies_implemented: _K('Governance Policies Implemented', 'count', 'G', ClipboardList),
  compliance_audited_pct: _K('Operations Audited for Compliance', '%', 'G', FileCheck),
  risk_assessments: _K('Risk Assessments Conducted', 'count', 'G', Target),
  data_breaches: _K('Data Breaches', 'count', 'G', Lock),
  business_continuity_pct: _K('Business Continuity Plans', '%', 'G', ShieldCheck),
  stakeholder_engagement_initiatives: _K('Stakeholder Engagement Initiatives', 'count', 'G', Globe),
  whistleblower_policy_pct: _K('Whistleblower Policies', '%', 'G', Eye),
  conflicts_of_interest_managed: _K('Conflicts of Interest Managed', 'count', 'G', Scale),
};

// Legacy keys stored by older reports — still rendered for historical rows.
const LEGACY_MAP = {
  carbon_emissions: _K('Carbon Emissions (legacy)', 'tCO₂e', 'E', Cloud),
  energy_consumption: _K('Energy Consumption (legacy)', 'MWh', 'E', Zap),
  water_usage: _K('Water Usage (legacy)', 'm³', 'E', Droplet),
  board_diversity_percentage: _K('Board Diversity (legacy)', '%', 'G', Users),
};

export const ALL_KEYS = Object.keys(KPI_MAP);

export function kpiMeta(key, fallback = null) {
  if (KPI_MAP[key]) return { ...KPI_MAP[key], legacy: false };
  if (LEGACY_MAP[key]) return { ...LEGACY_MAP[key], legacy: true };
  return fallback;
}

// Ordered pillar groups with only keys that exist in this browser view.
export function kpiGroups(keys = ALL_KEYS) {
  return PILLAR_ORDER
    .filter((p) => keys.some((k) => (kpiMeta(k))?.pillar === p))
    .map((p) => ({ pillar: p, meta: PILLAR_META[p], keys: keys.filter((k) => kpiMeta(k)?.pillar === p) }));
}

export function iconCls(meta) {
  return meta ? PILLAR_META[meta.pillar].cls : 'bg-slate-100 text-slate-600';
}