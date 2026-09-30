// Auth helpers + axios instance with Bearer inheritance.
// The backend mints role-scoped JWTs after the MetaMask nonce challenge
// (see backend/app/services/auth.py). The token lives in localStorage and
// is attached as `Authorization: Bearer <token>` on every request.

import axios from 'axios';

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const TOKEN_KEY = 'esg_eval_token';

export const AUTH_EVENT = 'esg-auth-change';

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