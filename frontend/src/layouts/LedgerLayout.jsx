// The ledger is public, but signed-in users should see it inside the normal
// workspace shell (sidebar, wallet panel, header) like every other page.
// Signed-out visitors keep the minimal regulator-tools shell so a regulator or
// journalist can still check a record without an account.

import { useAuth } from '../context/authContext';
import PublicLayout from './PublicLayout';
import SidebarLayout from './SidebarLayout';

export default function LedgerLayout() {
  const { checked, user } = useAuth();

  if (!checked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-emerald-600" />
      </div>
    );
  }

  return user ? <SidebarLayout /> : <PublicLayout />;
}
