import { BrowserRouter, Routes, Route } from 'react-router-dom';
import SidebarLayout from './layouts/SidebarLayout';
import UploadPage from './pages/UploadPage';
import FormsPage from './pages/FormsPage';
import AuditPage from './pages/AuditPage';
import AuditorsPage from './pages/AuditorsPage';
import PublicHistoryPage from './pages/PublicHistoryPage';
import { AuthProvider } from './context/AuthContext';

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<SidebarLayout />}>
            <Route index element={<UploadPage />} />
            <Route path="forms" element={<FormsPage />} />
            <Route path="audit" element={<AuditPage />} />
            <Route path="auditors" element={<AuditorsPage />} />
            <Route path="history" element={<PublicHistoryPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;