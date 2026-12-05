import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import SidebarLayout from './layouts/SidebarLayout';
import PublicLayout from './layouts/PublicLayout';
import LedgerLayout from './layouts/LedgerLayout';
import HomePage from './pages/HomePage';
import LoginPage from './pages/LoginPage';
import UploadPage from './pages/UploadPage';
import FormsPage from './pages/FormsPage';
import AuditPage from './pages/AuditPage';
import UsersRolesPage from './pages/UsersRolesPage';
import SubmissionsPage from './pages/SubmissionsPage';
import KpiRegistryPage from './pages/KpiRegistryPage';
import SystemStatusPage from './pages/SystemStatusPage';
import PublicHistoryPage from './pages/PublicHistoryPage';
import ComparisonPage from './pages/ComparisonPage';
import VerifyPage from './pages/VerifyPage';
import ReceiptPage from './pages/ReceiptPage';
import { AuthProvider } from './context/AuthProvider';
import { useAuth } from './context/authContext';

// The app is login-first: every workspace route redirects to /login until a
// MetaMask session exists. Role *content* (which cards/actions are available)
// is decided by the pages themselves from useAuth().
function RequireAuth() {
  const { checked, user } = useAuth();
  const location = useLocation();

  if (!checked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-emerald-600" />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <SidebarLayout />;
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          {/* Regulator tools are public: a third party must be able to check a
              published verdict without an account. The endpoints behind them
              expose verified records only. */}
          <Route element={<PublicLayout />}>
            <Route path="/verify" element={<VerifyPage />} />
            <Route path="/verify/:reportId" element={<VerifyPage />} />
            <Route path="/receipt" element={<ReceiptPage />} />
            <Route path="/receipt/:reportId" element={<ReceiptPage />} />
          </Route>
          {/* The ledger stays readable without an account, but signed-in users
              get the normal workspace sidebar instead of the regulator shell. */}
          <Route element={<LedgerLayout />}>
            <Route path="/history" element={<PublicHistoryPage />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/forms" element={<FormsPage />} />
            <Route path="/audit" element={<AuditPage />} />
            <Route path="/roles" element={<UsersRolesPage />} />
            <Route path="/auditors" element={<Navigate to="/roles" replace />} />
            <Route path="/submissions" element={<SubmissionsPage />} />
            <Route path="/comparison" element={<ComparisonPage />} />
            <Route path="/kpis" element={<KpiRegistryPage />} />
            <Route path="/status" element={<SystemStatusPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;