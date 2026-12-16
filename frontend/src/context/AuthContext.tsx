import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, LoginResponse, UserProfile } from '../api/client';

export interface AuthSession {
  accessToken: string;
  refreshToken: string;
  userId: string;
  walletId: string | null;
  role: 'CUSTOMER' | 'AGENT' | 'SUPPORT' | 'ADMIN';
  verificationLevel: 'BASIC' | 'VERIFIED';
  terminalId: string | null;
  phoneNumber: string;
  email?: string | null;
  displayName?: string;
  locale?: string;
  status?: string;
}

interface AuthContextValue {
  session: AuthSession | null;
  profile: UserProfile | null;
  loginWithCredentials: (
    identifier: string,
    password: string,
    displayName?: string
  ) => Promise<AuthSession>;
  registerAndLogin: (payload: {
    national_id?: string;
    full_name: string;
    email?: string;
    phone_number: string;
    password: string;
    locale: string;
  }) => Promise<AuthSession>;
  refreshProfile: () => Promise<UserProfile | null>;
  refreshAccessToken: () => Promise<string | null>;
  updateSessionFromProfile: (p: UserProfile) => void;
  logout: () => void;
}

const STORAGE_KEY = 'paylink_auth_session_v1';

const AuthContext = createContext<AuthContextValue | null>(null);

function toSession(res: LoginResponse, fallbackId: string, displayName?: string): AuthSession {
  return {
    accessToken: res.access_token,
    refreshToken: res.refresh_token,
    userId: res.user_id,
    walletId: res.wallet_id,
    role: res.role,
    verificationLevel: res.verification_level,
    terminalId: res.terminal_id,
    phoneNumber: res.phone_number || fallbackId,
    email: res.email ?? null,
    displayName: displayName || res.full_name,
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
  const [profile, setProfile] = useState<UserProfile | null>(null);

  const persist = useCallback((next: AuthSession | null) => {
    setSession(next);
    if (next) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } else {
      localStorage.removeItem(STORAGE_KEY);
      setProfile(null);
    }
  }, []);

  const updateSessionFromProfile = useCallback(
    (p: UserProfile) => {
      setProfile(p);
      setSession((prev) => {
        if (!prev || prev.userId !== p.user_id) return prev;
        const merged: AuthSession = {
          ...prev,
          displayName: p.full_name,
          email: p.email ?? prev.email,
          verificationLevel: p.verification_level,
          terminalId: p.terminal_id,
          walletId: p.wallet_id ?? prev.walletId,
          locale: p.locale,
          status: p.status,
        };
        localStorage.setItem(STORAGE_KEY, JSON.stringify(merged));
        return merged;
      });
    },
    []
  );

  const refreshProfile = useCallback(async () => {
    if (!session) return null;
    try {
      const p = await api.getMyProfile(session.accessToken);
      updateSessionFromProfile(p);
      return p;
    } catch {
      return null;
    }
  }, [session, updateSessionFromProfile]);

  const refreshAccessToken = useCallback(async () => {
    if (!session?.refreshToken) return null;
    const res = await api.refresh(session.refreshToken);
    const updated: AuthSession = { ...session, accessToken: res.access_token };
    persist(updated);
    return res.access_token;
  }, [session, persist]);

  useEffect(() => {
    if (!session) return;
    let active = true;
    api
      .getMyProfile(session.accessToken)
      .then((p) => {
        if (active) updateSessionFromProfile(p);
      })
      .catch(() => {
        // leave existing session intact; user can refresh token or sign in again
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.userId, session?.accessToken]);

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
      national_id?: string;
      full_name: string;
      email?: string;
      phone_number: string;
      password: string;
      locale: string;
    }) => {
      await api.register(payload);
      const res = await api.login(payload.email || payload.phone_number, payload.password);
      const next = toSession(res, payload.phone_number, payload.full_name);
      persist(next);
      return next;
    },
    [persist]
  );

  const logout = useCallback(() => persist(null), [persist]);

  return (
    <AuthContext.Provider
      value={{
        session,
        profile,
        loginWithCredentials,
        registerAndLogin,
        refreshProfile,
        refreshAccessToken,
        updateSessionFromProfile,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
