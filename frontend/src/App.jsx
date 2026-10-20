import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import SidebarLayout from './layouts/SidebarLayout';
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
import { AuthProvider } from './context/AuthContext';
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
          <Route element={<RequireAuth />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/forms" element={<FormsPage />} />
            <Route path="/audit" element={<AuditPage />} />
            <Route path="/roles" element={<UsersRolesPage />} />
            <Route path="/auditors" element={<Navigate to="/roles" replace />} />
            <Route path="/submissions" element={<SubmissionsPage />} />
            <Route path="/kpis" element={<KpiRegistryPage />} />
            <Route path="/status" element={<SystemStatusPage />} />
            <Route path="/history" element={<PublicHistoryPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;