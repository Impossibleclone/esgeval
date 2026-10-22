import { useEffect, useState } from 'react';
import { Outlet, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { Leaf, LayoutDashboard, UploadCloud, ClipboardCheck, ShieldCheck, Globe, UserCheck, Boxes, HardDrive, Wifi, WifiOff, Wallet, LogOut, Loader2, FileText, BookOpen, Activity, UserRound, TrendingUp } from 'lucide-react';
import axios from 'axios';
import { useAuth } from '../context/authContext';
import { toUserMessage } from '../lib/errors';
import { ShortAddress } from '../components/ui';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const DEFAULT_ETHERSCAN = 'https://amoy.polygonscan.com/address';

// Navigation grouped into sections. `roles` = null → visible to every signed-in
// role; otherwise only those roles (admins are a superset and see everything).
const navSections = [
  {
    title: 'Workspace',
    items: [
      { to: '/', icon: LayoutDashboard, label: 'Overview', roles: null },
      { to: '/upload', icon: UploadCloud, label: 'Report Ingestion', roles: null },
      { to: '/forms', icon: ClipboardCheck, label: 'Structured Entry', roles: null },
      { to: '/submissions', icon: FileText, label: 'Submissions', roles: null },
    ],
  },
  {
    title: 'Governance',
    items: [
      { to: '/audit', icon: ShieldCheck, label: 'Audit Dashboard', roles: ['auditor'] },
      { to: '/roles', icon: UserCheck, label: 'Users & Roles', roles: ['auditor'] },
    ],
  },
  {
    title: 'Explore',
    items: [
      { to: '/comparison', icon: TrendingUp, label: 'Comparison & Trends', roles: null },
      { to: '/history', icon: Globe, label: 'Public Ledger', roles: null },
      { to: '/kpis', icon: BookOpen, label: 'KPI Registry', roles: null },
      { to: '/status', icon: Activity, label: 'System Status', roles: null },
    ],
  },
];

function WalletPanel() {
  const { user, login, logout, roleMeta } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const handleLogin = async () => {
    setBusy(true);
    setError(null);
    try {
      await login();
      navigate('/');
    } catch (err) {
      setError(toUserMessage(err, 'Sign-in failed. Please try again.'));
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="m-3 rounded-2xl border border-slate-200 bg-white p-4">
      <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">Identity · RBAC</p>

      {user ? (
        <>
          <div className="mt-3 flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white">
              {user.wallet ? <Wallet className="h-4 w-4" /> : <UserRound className="h-4 w-4" />}
            </div>
            <div className="min-w-0">
              <p className={`truncate text-xs font-semibold text-slate-800 ${user.wallet ? 'font-mono' : ''}`}>
                {user.wallet ? <ShortAddress address={user.wallet} /> : user.username}
              </p>
              <span
                className={`mt-0.5 inline-flex rounded-full px-2 py-0.5 text-[10px] font-bold tracking-wide ${roleMeta?.cls || ''}`}
              >
                {(user.role || 'participant').toUpperCase()}
              </span>
            </div>
          </div>
          <div className="mt-3 flex items-center justify-between">
            {user.wallet ? (
              <a
                href={`${DEFAULT_ETHERSCAN}/${user.wallet}`}
                target="_blank"
                rel="noopener noreferrer"
                className="text-[10px] font-medium text-emerald-600 hover:text-emerald-500"
              >
                View on explorer
              </a>
            ) : (
              <span className="text-[10px] font-medium text-slate-400">Password account</span>
            )}
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[10px] font-semibold text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-700"
            >
              <LogOut className="h-3 w-3" /> Sign out
            </button>
          </div>
          <p className="mt-2 text-[10px] leading-relaxed text-slate-400">
            {user.isAdmin
              ? 'Admin — you manage users, roles and governance settings.'
              : user.isAuditor
                ? 'Allowlisted auditor — you can approve reports.'
                : 'Participant — you can upload reports and submit forms.'}
            {!user.wallet && ' Approving verdicts requires a MetaMask wallet sign-in.'}
          </p>
        </>
      ) : (
        <>
          <button
            onClick={handleLogin}
            disabled={busy}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-3 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-slate-700 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wallet className="h-4 w-4" />}
            {busy ? 'Signing…' : 'Connect & sign in'}
          </button>
          <p className="mt-2 text-[10px] leading-relaxed text-slate-400">
            Sign a nonce with MetaMask to prove your wallet. Auditors approve
            reports; admins manage users, roles and governance.
          </p>
          {error && <p className="mt-2 text-[10px] font-medium text-red-600">{error}</p>}
        </>
      )}
    </div>
  );
}

export default function SidebarLayout() {
  const [health, setHealth] = useState({ chain_configured: false, checked: false });
  const location = useLocation();
  const { user } = useAuth();

  useEffect(() => {
    let mounted = true;
    axios
      .get(`${API_URL}/health`)
      .then((res) => mounted && setHealth({ chain_configured: Boolean(res.data.chain_configured), checked: true }))
      .catch(() => mounted && setHealth({ chain_configured: false, checked: true }));
    return () => {
      mounted = false;
    };
  }, []);

  // Role-scoped navigation: auditors/admins (superset) see the governance
  // items; participants only see submission + public ledger + explore.
  const visibleSections = navSections
    .map((s) => ({
      ...s,
      items: s.items.filter((n) => !n.roles || n.roles.includes(user?.role) || user?.role === 'admin'),
    }))
    .filter((s) => s.items.length > 0);
  const visibleNav = visibleSections.flatMap((s) => s.items);

  const current =
    visibleNav.find((n) => (n.to === '/' ? location.pathname === '/' : location.pathname.startsWith(n.to))) ||
    visibleNav[0];

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-20 flex w-64 flex-col border-r border-slate-200 bg-white">
        {/* Brand */}
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-teal-600 shadow-lg shadow-emerald-500/30">
            <Leaf className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-base font-bold leading-none tracking-tight text-slate-900">
              ESG<span className="text-emerald-600">Eval</span>
            </p>
            <p className="mt-1 text-[10px] font-medium uppercase tracking-widest text-slate-400">Immutable ESG Suite</p>
          </div>
        </div>

        {/* Navigation */}
        <nav className="mt-2 flex-1 space-y-4 px-3">
          {visibleSections.map((section) => (
            <div key={section.title}>
              <p className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-400">{section.title}</p>
              <div className="space-y-1">
                {section.items.map(({ to, icon: Icon, label }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === '/'}
                    className={({ isActive }) =>
                      `group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all ${
                        isActive
                          ? 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-100'
                          : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors ${
                            isActive
                              ? 'bg-emerald-600 text-white shadow-sm shadow-emerald-500/40'
                              : 'bg-slate-100 text-slate-500 group-hover:bg-slate-200 group-hover:text-slate-700'
                          }`}
                        >
                          <Icon className="h-4 w-4" />
                        </span>
                        {label}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        {/* Wallet / RBAC */}
        <WalletPanel />

        {/* System status */}
        <div className="m-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">System status</p>
          <div className="mt-3 space-y-2.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <HardDrive className="h-3.5 w-3.5 text-slate-400" /> IPFS · Pinata
              </span>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-600">
                <Wifi className="h-3 w-3" /> Live
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <Boxes className="h-3.5 w-3.5 text-slate-400" /> Polygon Amoy
              </span>
              {health.checked ? (
                health.chain_configured ? (
                  <span className="inline-flex items-center gap-1 font-semibold text-emerald-600">
                    <Wifi className="h-3 w-3" /> Live
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 font-semibold text-amber-600">
                    <WifiOff className="h-3 w-3" /> Demo
                  </span>
                )
              ) : (
                <span className="h-3 w-3 animate-pulse rounded-full bg-slate-300" />
              )}
            </div>
          </div>
        </div>
      </aside>

      {/* Main column */}
      <div className="ml-64 flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white/80 px-8 backdrop-blur">
          <p className="text-sm font-medium text-slate-500">{current.label}</p>
          <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-500">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Polygon Amoy Testnet
          </span>
        </header>

        <main className="flex-1 overflow-x-hidden">
          <div className="mx-auto max-w-7xl animate-[fade-up_0.4s_ease-out] p-6 lg:p-10">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}