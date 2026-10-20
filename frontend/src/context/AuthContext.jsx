// Session state shared across the app.
//
// Two identity types, one role system:
//   wallet  → MetaMask login. Can sign, therefore can approve verdicts.
//   account → username + password. Cannot sign, therefore never approves.
// Roles: admin > auditor > participant (see docs/auth.md).

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, clearToken, connectSigner, getToken, isTokenExpired, setToken } from '../lib/auth';

const AuthContext = createContext(null);

const ROLE_META = {
  admin: { label: 'Admin', cls: 'bg-violet-100 text-violet-700' },
  auditor: { label: 'Auditor', cls: 'bg-indigo-100 text-indigo-700' },
  participant: { label: 'Participant', cls: 'bg-slate-100 text-slate-600' },
};

function claimsToUser(claims) {
  const role = claims.role || 'participant';
  const authType = claims.auth_type || 'wallet';
  return {
    wallet: authType === 'wallet' ? claims.sub : null,
    username: authType === 'password' ? claims.username || claims.sub : null,
    authType,
    role,
    isAuditor: role === 'auditor' || role === 'admin',
    isAdmin: role === 'admin',
    // Only a wallet session can produce a signature (and approve a verdict).
    canSign: authType === 'wallet',
  };
}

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
        .then((res) => mounted && setUser(sessionToUser(res.data)))
        .catch(() => mounted && setUser(null));
    }
    setChecked(true);
    return () => { mounted = false; };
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

function decodeStored(token) {
  // Minimal local decode (exp already checked); payload shape:
  // {sub, role, auth_type, username?, exp}
  const [, payload] = token.split('.');
  const b64 = payload.replace(/-/g, '+').replace(/_/g, '/');
  return JSON.parse(atob(b64));
}

export function useAuth() {
  return useContext(AuthContext);
}