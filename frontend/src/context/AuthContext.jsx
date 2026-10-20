// Session state shared across the app.
//
// Two identity types, one role system:
//   wallet  → MetaMask login. Can sign, therefore can approve verdicts.
//   account → username + password. Cannot sign, therefore never approves.
// Roles: admin > auditor > participant (see docs/auth.md).

import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, clearToken, connectSigner, getToken, isTokenExpired, setToken } from '../lib/auth';
import { AuthContext } from './authContext';

const ROLE_META = {
  admin: { label: 'Admin', cls: 'bg-violet-100 text-violet-700' },
  auditor: { label: 'Auditor', cls: 'bg-indigo-100 text-indigo-700' },
  participant: { label: 'Participant', cls: 'bg-slate-100 text-slate-600' },
};

function sessionToUser(data) {
  return {
    wallet: data.wallet ?? null,
    username: data.username ?? null,
    authType: data.auth_type || 'wallet',
    role: data.role,
    isAuditor: data.is_auditor ?? (data.role === 'auditor' || data.role === 'admin'),
    isAdmin: data.is_admin ?? data.role === 'admin',
    canSign: (data.auth_type || 'wallet') === 'wallet',
  };
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  // A stored token still has to be confirmed by the backend, so "checked"
  // starts false whenever a usable token exists.
  const [checked, setChecked] = useState(() => {
    const token = getToken();
    return !(token && !isTokenExpired(token));
  });

  // Restore a valid session from localStorage on mount and refresh role info
  // from the backend (a wallet may have been allowlisted meanwhile).
  useEffect(() => {
    let mounted = true;
    const token = getToken();
    if (!token) return undefined;
    if (isTokenExpired(token)) {
      clearToken();
      return undefined;
    }
    api
      .get('/auth/me')
      .then((res) => mounted && setUser(sessionToUser(res.data)))
      .catch(() => {
        if (!mounted) return;
        clearToken();
        setUser(null);
      })
      .finally(() => mounted && setChecked(true));
    return () => {
      mounted = false;
    };
  }, []);

  const login = useCallback(async () => {
    // Exactly one eth_requestAccounts prompt, guarded against MetaMask's
    // "-32002 already pending" collision (see connectSigner in lib/auth.js).
    const { signer, address } = await connectSigner();

    // 1. One-time challenge from the server.
    const { data: challenge } = await api.post('/auth/nonce', { address });
    // 2. Sign the exact message with MetaMask (EIP-191 personal_sign).
    const signature = await signer.signMessage(challenge.message);
    // 3. Exchange the signature for a role-scoped JWT.
    const { data: session } = await api.post('/auth/verify', { address, signature });
    setToken(session.token);
    setUser(sessionToUser({ ...session, auth_type: 'wallet' }));
    return session;
  }, []);

  // Username + password sign-in (non-signing users).
  const loginWithPassword = useCallback(async (username, password) => {
    const { data } = await api.post('/auth/login', { username, password });
    setToken(data.token);
    setUser(sessionToUser(data));
    return data;
  }, []);

  // Self-service account creation (participant role).
  const registerAccount = useCallback(async (username, password, email) => {
    const { data } = await api.post('/auth/register', {
      username,
      password,
      email: email || undefined,
    });
    setToken(data.token);
    setUser(sessionToUser(data));
    return data;
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, checked, login, loginWithPassword, registerAccount, logout, roleMeta: user ? ROLE_META[user.role] || ROLE_META.participant : null }),
    [user, checked, login, loginWithPassword, registerAccount, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
