import React, { createContext, useCallback, useContext, useState } from 'react';
import { api, LoginResponse } from '../api/client';

export interface AuthSession {
  accessToken: string;
  refreshToken: string;
  userId: string;
  walletId: string | null;
  role: 'CUSTOMER' | 'AGENT' | 'SUPPORT' | 'ADMIN';
  verificationLevel: 'BASIC' | 'VERIFIED';
  terminalId: string | null;
  phoneNumber: string;
  displayName?: string;
}

interface AuthContextValue {
  session: AuthSession | null;
  loginWithCredentials: (phone: string, password: string, displayName?: string) => Promise<AuthSession>;
  registerAndLogin: (payload: {
    national_id: string;
    full_name: string;
    phone_number: string;
    password: string;
    locale: string;
  }) => Promise<AuthSession>;
  logout: () => void;
}

const STORAGE_KEY = 'paylink_auth_session_v1';

const AuthContext = createContext<AuthContextValue | null>(null);

function toSession(res: LoginResponse, phoneNumber: string, displayName?: string): AuthSession {
  return {
    accessToken: res.access_token,
    refreshToken: res.refresh_token,
    userId: res.user_id,
    walletId: res.wallet_id,
    role: res.role,
    verificationLevel: res.verification_level,
    terminalId: res.terminal_id,
    phoneNumber,
    displayName,
  };
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<AuthSession | null>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? (JSON.parse(raw) as AuthSession) : null;
    } catch {
      return null;
    }
  });

  const persist = useCallback((next: AuthSession | null) => {
    setSession(next);
    if (next) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  }, []);

  const loginWithCredentials = useCallback(
    async (phone: string, password: string, displayName?: string) => {
      const res = await api.login(phone, password);
      const next = toSession(res, phone, displayName);
      persist(next);
      return next;
    },
    [persist]
  );

  const registerAndLogin = useCallback(
    async (payload: {
      national_id: string;
      full_name: string;
      phone_number: string;
      password: string;
      locale: string;
    }) => {
      await api.register(payload);
      const res = await api.login(payload.phone_number, payload.password);
      const next = toSession(res, payload.phone_number, payload.full_name);
      persist(next);
      return next;
    },
    [persist]
  );

  const logout = useCallback(() => persist(null), [persist]);

  return (
    <AuthContext.Provider value={{ session, loginWithCredentials, registerAndLogin, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
