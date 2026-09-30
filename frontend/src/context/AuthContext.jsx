// MetaMask login state shared across the app.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { BrowserProvider } from 'ethers';
import { api, clearToken, getToken, isTokenExpired, setToken } from '../lib/auth';

const AuthContext = createContext(null);

const ROLE_META = {
  admin: { label: 'Admin', cls: 'bg-violet-100 text-violet-700' },
  auditor: { label: 'Auditor', cls: 'bg-indigo-100 text-indigo-700' },
  participant: { label: 'Participant', cls: 'bg-slate-100 text-slate-600' },
};

function claimsToUser(claims) {
  const role = claims.role || 'participant';
  return {
    wallet: claims.sub,
    role,
    isAuditor: role === 'auditor' || role === 'admin',
    isAdmin: role === 'admin',
  };
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checked, setChecked] = useState(false);

  // Restore a valid session from localStorage on mount and refresh role info
  // from the backend (a wallet may have been allowlisted meanwhile).
  useEffect(() => {
    let mounted = true;
    const token = getToken();
    if (token && !isTokenExpired(token)) {
      setUser(claimsToUser(decodeStored(token)));
      api
        .get('/auth/me')
        .then((res) => mounted && setUser({ wallet: res.data.wallet, role: res.data.role, isAuditor: res.data.is_auditor, isAdmin: res.data.is_admin }))
        .catch(() => mounted && setUser(null));
    }
    setChecked(true);
    return () => { mounted = false; };
  }, []);

  const login = useCallback(async () => {
    if (!window.ethereum) {
      throw new Error('MetaMask is not installed. Install the MetaMask extension and try again.');
    }
    const provider = new BrowserProvider(window.ethereum);
    const signer = await provider.getSigner();
    const address = await signer.getAddress();

    // 1. One-time challenge from the server.
    const { data: challenge } = await api.post('/auth/nonce', { address });
    // 2. Sign the exact message with MetaMask (EIP-191 personal_sign).
    const signature = await signer.signMessage(challenge.message);
    // 3. Exchange the signature for a role-scoped JWT.
    const { data: session } = await api.post('/auth/verify', { address, signature });
    setToken(session.token);
    setUser({ wallet: session.wallet, role: session.role, isAuditor: session.is_auditor, isAdmin: session.is_admin });
    return session;
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, checked, login, logout, roleMeta: user ? ROLE_META[user.role] || ROLE_META.participant : null }),
    [user, checked, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function decodeStored(token) {
  // Minimal local decode (exp already checked); payload shape: {sub, role, exp}
  const [, payload] = token.split('.');
  const b64 = payload.replace(/-/g, '+').replace(/_/g, '/');
  return JSON.parse(atob(b64));
}

export function useAuth() {
  return useContext(AuthContext);
}