/**
 * Who is signed in, for the whole application.
 *
 * The token lives in local storage so a reload does not sign the user out.
 * On startup the stored token is checked against `/api/auth/me` rather than
 * trusted, so an expired or revoked token logs out cleanly instead of
 * producing a half-broken signed-in interface.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { api, getToken, setToken } from '../lib/api';
import type { User } from '../types';

interface AuthValue {
  user: User | null;
  /** True until the stored token has been checked. */
  initialising: boolean;
  isAdmin: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [initialising, setInitialising] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function restore() {
      if (!getToken()) {
        setInitialising(false);
        return;
      }

      try {
        const me = await api.me();
        if (!cancelled) setUser(me);
      } catch {
        // Expired, tampered with, or the account is gone.
        setToken(null);
      } finally {
        if (!cancelled) setInitialising(false);
      }
    }

    void restore();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const result = await api.login({ email, password });
    setToken(result.access_token);
    setUser(result.user);
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName: string) => {
      const result = await api.register({ email, password, full_name: fullName });
      setToken(result.access_token);
      setUser(result.user);
    },
    [],
  );

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo<AuthValue>(
    () => ({
      user,
      initialising,
      isAdmin: user?.role === 'ADMIN',
      login,
      register,
      logout,
    }),
    [user, initialising, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside an AuthProvider');
  return value;
}
