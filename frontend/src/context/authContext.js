// The auth context object and the `useAuth` hook.
//
// Split out of `AuthProvider.jsx` so that file only exports the provider
// component — keeping React Fast Refresh working when a component file also
// exports plain functions.

import { createContext, useContext } from 'react';

export const AuthContext = createContext(null);

export function useAuth() {
  return useContext(AuthContext);
}
