import { BrowserRouter, Routes, Route } from 'react-router-dom';
import SidebarLayout from './layouts/SidebarLayout';
import UploadPage from './pages/UploadPage';
import FormsPage from './pages/FormsPage';
import AuditPage from './pages/AuditPage';
import PublicHistoryPage from './pages/PublicHistoryPage';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<SidebarLayout />}>
          <Route index element={<UploadPage />} />
          <Route path="forms" element={<FormsPage />} />
          <Route path="audit" element={<AuditPage />} />
          <Route path="history" element={<PublicHistoryPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
