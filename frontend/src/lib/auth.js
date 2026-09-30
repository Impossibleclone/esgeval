// Auth helpers + axios instance with Bearer inheritance.
// The backend mints role-scoped JWTs after the MetaMask nonce challenge
// (see backend/app/services/auth.py). The token lives in localStorage and
// is attached as `Authorization: Bearer <token>` on every request.

import axios from 'axios';
import { BrowserProvider } from 'ethers';

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const TOKEN_KEY = 'esg_eval_token';

export const AUTH_EVENT = 'esg-auth-change';

// ---------------------------------------------------------------------------
// MetaMask connection.
//
// ethers' BrowserProvider.getSigner() issues eth_requestAccounts implicitly,
// and MetaMask rejects a *second* concurrent request with RPC code -32002
// ("a request is already pending") — the classic "sign in with MetaMask does
// nothing" failure. It usually comes from a leftover pending popup (dismissed
// but never resolved) colliding with a new click, but a fast double click or a
// second tab can also trigger it. We drive the prompt explicitly and exactly
// once per attempt, serialize concurrent attempts, and map the failure to
// actionable copy. Ethers wraps the MetaMask error as "could not coalesce
// error (… code=UNKNOWN_ERROR …)", hiding the numeric RPC code — dig it out.
// ---------------------------------------------------------------------------

let connectInFlight = false;

function rpcCode(error) {
  if (typeof error?.code === 'number') return error.code;
  const nested =
    error?.info?.error?.code ?? error?.info?.errorCode ?? error?.error?.code ?? null;
  if (typeof nested === 'number') return nested;
  // Last resort: the serialized wrapper text embeds the code.
  const text = String(error?.message ?? '') + String(error?.info?.error?.message ?? '');
  if (text.includes('-32002')) return -32002;
  if (text.includes('4001')) return 4001;
  return null;
}

// Resolve a signer for the connected MetaMask account. Returns
// { provider, signer, address } with `address` lowercased.
export async function connectSigner() {
  if (!window.ethereum) {
    throw new Error('MetaMask is not installed. Install the MetaMask extension and try again.');
  }
  if (connectInFlight) {
    throw new Error('A MetaMask request is already in progress — approve or dismiss the open MetaMask popup, then try again.');
  }
  connectInFlight = true;
  try {
    const provider = new BrowserProvider(window.ethereum);
    try {
      await provider.send('eth_requestAccounts', []);
    } catch (err) {
      const code = rpcCode(err);
      if (code === -32002) {
        throw new Error('MetaMask already has a connection request pending — approve or dismiss the open popup. If none is visible, refresh the page to clear the stale request, then click again.');
      }
      if (code === 4001 || err?.code === 'ACTION_REJECTED') {
        throw new Error('The connection request was rejected in MetaMask. Click "Connect & sign in" to try again.');
      }
      throw err;
    }
    const signer = await provider.getSigner();
    return { provider, signer, address: (await signer.getAddress()).toLowerCase() };
  } finally {
    connectInFlight = false;
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY);

export const setToken = (token) => {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  window.dispatchEvent(new Event(AUTH_EVENT));
};

export const clearToken = () => {
  localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(AUTH_EVENT));
};

// Decode a JWT payload without verifying (verification is server-side; we
// only use this to read exp/sub for local UI state).
export const decodeJwt = (token) => {
  const [, payload] = token.split('.');
  const b64 = payload.replace(/-/g, '+').replace(/_/g, '/');
  return JSON.parse(atob(b64));
};

export const isTokenExpired = (token) => {
  try {
    return decodeJwt(token).exp * 1000 <= Date.now();
  } catch {
    return true;
  }
};

// Axios instance with the Bearer header attached automatically.
export const api = axios.create({ baseURL: API_URL });

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// A 401 means the session expired or was revoked → drop the stored token so
// the UI can prompt for a fresh sign-in.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && getToken()) {
      clearToken();
    }
    return Promise.reject(error);
  },
);