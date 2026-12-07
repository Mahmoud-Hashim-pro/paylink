import React, { useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Headphones,
  Loader2,
  Shield,
  Sparkles,
  Store,
  UserPlus,
  Wallet,
} from 'lucide-react';
import { api, ApiError, generateIdempotencyKey } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { RouteKey } from '../components/AppShell';
import { NileLogoMark } from '../components/StatusBadges';

interface AuthPageProps {
  onNavigate: (route: RouteKey) => void;
}

export const AuthPage: React.FC<AuthPageProps> = ({ onNavigate }) => {
  const { locale, t } = useI18n();
  const { loginWithCredentials, registerAndLogin } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');

  // Form states
  const [phone, setPhone] = useState('+201000000001');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [nationalId, setNationalId] = useState('');

  const [busy, setBusy] = useState(false);
  const [busyDemo, setBusyDemo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const phoneValid = /^\+201[0125]\d{8}$/.test(phone.trim());
  const nidValid = /^\d{14}$/.test(nationalId.trim());

  const routeForRole = (role: string): RouteKey => {
    if (role === 'ADMIN') return 'admin';
    if (role === 'SUPPORT') return 'support';
    if (role === 'AGENT') return 'agent';
    return 'customer';
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === 'login') {
        const s = await loginWithCredentials(phone.trim(), password);
        onNavigate(routeForRole(s.role));
      } else {
        const s = await registerAndLogin({
          national_id: nationalId.trim(),
          full_name: fullName.trim(),
          phone_number: phone.trim(),
          password,
          locale: locale === 'ar' ? 'ar-EG' : 'en-US',
        });
        onNavigate(routeForRole(s.role));
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError('Unable to reach PayLink API server.');
      }
    } finally {
      setBusy(false);
    }
  };

  const handleDemoSeedLogin = async (
    key: string,
    demoPhone: string,
    demoPass: string,
    label: string
  ) => {
    setError(null);
    setBusyDemo(key);
    try {
      const s = await loginWithCredentials(demoPhone, demoPass, label);
      onNavigate(routeForRole(s.role));
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : 'Demo login failed.');
    } finally {
      setBusyDemo(null);
    }
  };

  const handleInstantDemoCustomer = async () => {
    setError(null);
    setBusyDemo('customer');
    try {
      const rand8 = String(Math.floor(10000000 + Math.random() * 89999999));
      const demoPhone = `+2010${rand8}`;
      const demoNid = `299051${rand8}`;
      const s = await registerAndLogin({
        national_id: demoNid,
        full_name: locale === 'ar' ? 'كريم السيد (حساب تجريبي)' : 'Karim El-Sayed (Demo)',
        phone_number: demoPhone,
        password: 'DemoUser#2026',
        locale: locale === 'ar' ? 'ar-EG' : 'en-US',
      });
      if (s.walletId) {
        await api.topUpWallet(
          s.accessToken,
          s.walletId,
          '2500.00',
          'SIMULATED_CARD',
          generateIdempotencyKey('DEMO-TOPUP')
        );
      }
      onNavigate('customer');
    } catch (err) {
      setError(
        err instanceof ApiError ? `${err.code}: ${err.message}` : 'Instant customer setup failed.'
      );
    } finally {
      setBusyDemo(null);
    }
  };

  return (
    <div className="max-w-5xl mx-auto py-4 space-y-6">
      <button
        onClick={() => onNavigate('landing')}
        className="inline-flex items-center gap-2 text-xs font-semibold text-[#556275] hover:text-[#0A1628]"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>{t.auth.backHome}</span>
      </button>

      <div className="grid lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: Instant Commercial Demo Switcher (Obsidian Institutional Card) */}
        <div className="lg:col-span-5 rounded-2xl bg-obsidian-900 text-white p-6 sm:p-8 flex flex-col justify-between gap-6 shadow-elevated">
          <div className="space-y-5">
            <div className="flex items-center gap-3">
              <NileLogoMark className="h-9 w-9" />
              <div>
                <div className="text-base font-bold">{t.brand.name}</div>
                <div className="text-xs text-[#98A6BA]">{t.brand.tagline}</div>
              </div>
            </div>

            <div className="space-y-2 pt-2">
              <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#E8BD4B]">
                <Sparkles className="h-3.5 w-3.5" />
                <span>{t.auth.demoHeading}</span>
              </div>
              <p className="text-xs leading-relaxed text-[#B5C1D2]">{t.auth.demoSub}</p>
            </div>

            <div className="space-y-2.5">
              {/* Instant Demo Customer */}
              <button
                type="button"
                disabled={busyDemo !== null}
                onClick={handleInstantDemoCustomer}
                data-testid="demo-customer-btn"
                className="w-full rounded-xl border border-nile-500/40 bg-nile-600/20 hover:bg-nile-600/30 p-3.5 text-start transition-all flex items-center justify-between gap-3"
              >
                <div className="flex items-center gap-3">
                  <div className="h-9 w-9 rounded-lg bg-nile-600 flex items-center justify-center shrink-0">
                    <Wallet className="h-4 w-4 text-white" />
                  </div>
                  <div>
                    <div className="text-xs font-bold text-white">{t.auth.demoCustomer}</div>
                    <div className="text-[11px] text-[#9BF0D0]">{t.auth.demoCustomerDesc}</div>
                  </div>
                </div>
                {busyDemo === 'customer' && <Loader2 className="h-4 w-4 animate-spin text-white" />}
              </button>

              {/* Seeded Operational Personas */}
              {[
                {
                  key: 'admin',
                  title: t.auth.demoAdmin,
                  phone: '+201000000001',
                  pass: 'PayLinkAdmin#2026',
                  sub: '+201000000001 · Analytics & v1↔v2',
                  icon: <BarChart3 className="h-4 w-4 text-[#E8BD4B]" />,
                },
                {
                  key: 'support',
                  title: t.auth.demoSupport,
                  phone: '+201000000002',
                  pass: 'PayLinkSupport#2026',
                  sub: '+201000000002 · Forensics & KYC',
                  icon: <Headphones className="h-4 w-4 text-[#7DD3FC]" />,
                },
                {
                  key: 'agent',
                  title: t.auth.demoAgent,
                  phone: '+201000000003',
                  pass: 'PayLinkAgent#2026',
                  sub: 'TERM-CAIRO-001 · 40% Commission',
                  icon: <Store className="h-4 w-4 text-[#A7F3D0]" />,
                },
              ].map((d) => (
                <button
                  key={d.key}
                  type="button"
                  disabled={busyDemo !== null}
                  data-testid={`demo-${d.key}-btn`}
                  onClick={() => handleDemoSeedLogin(d.key, d.phone, d.pass, d.title)}
                  className="w-full rounded-xl border border-white/10 bg-white/5 hover:bg-white/10 p-3.5 text-start transition-all flex items-center justify-between gap-3"
                >
                  <div className="flex items-center gap-3">
                    <div className="h-9 w-9 rounded-lg bg-obsidian-800 border border-white/10 flex items-center justify-center shrink-0">
                      {d.icon}
                    </div>
                    <div>
                      <div className="text-xs font-bold text-white">{d.title}</div>
                      <div className="text-[11px] text-[#98A6BA] tabular-num">{d.sub}</div>
                    </div>
                  </div>
                  {busyDemo === d.key && <Loader2 className="h-4 w-4 animate-spin text-white" />}
                </button>
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-white/10 flex items-center gap-2 text-[11px] text-[#8B9BB2]">
            <Shield className="h-4 w-4 text-nile-500 shrink-0" />
            <span>{t.auth.securityNote}</span>
          </div>
        </div>

        {/* Right: Clean Institutional Login / Registration Form */}
        <div className="lg:col-span-7 nile-card p-6 sm:p-8 flex flex-col justify-between">
          <div className="space-y-6">
            {/* Mode Switcher */}
            <div className="inline-flex rounded-lg border border-[#E4E8EE] bg-[#F4F6F9] p-1">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`rounded-md px-4 py-2 text-xs font-bold transition-all ${
                  mode === 'login'
                    ? 'bg-white text-[#0A1628] shadow-xs'
                    : 'text-[#667085] hover:text-[#0A1628]'
                }`}
              >
                {t.auth.tabSignIn}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setPhone('+2010');
                  setError(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-md px-4 py-2 text-xs font-bold transition-all ${
                  mode === 'register'
                    ? 'bg-white text-[#0A1628] shadow-xs'
                    : 'text-[#667085] hover:text-[#0A1628]'
                }`}
              >
                <UserPlus className="h-3.5 w-3.5" />
                {t.auth.tabRegister}
              </button>
            </div>

            <div>
              <h1 className="text-2xl font-extrabold tracking-tight text-[#0A1628]">
                {mode === 'login' ? t.auth.titleSignIn : t.auth.titleRegister}
              </h1>
              <p className="text-sm text-[#556275] mt-1">
                {mode === 'login' ? t.auth.subtitleSignIn : t.auth.subtitleRegister}
              </p>
            </div>

            {error && (
              <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] px-4 py-3 text-xs text-[#B42318] flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                      {t.auth.fullNameLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder={t.auth.fullNamePlaceholder}
                      className="nile-input"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-semibold text-[#344054]">
                        {t.auth.nationalIdLabel}
                      </label>
                      {nationalId && (
                        <span
                          className={`text-[11px] font-mono ${
                            nidValid ? 'text-nile-700' : 'text-[#B42318]'
                          }`}
                        >
                          {nationalId.length}/14
                        </span>
                      )}
                    </div>
                    <input
                      type="text"
                      required
                      maxLength={14}
                      value={nationalId}
                      onChange={(e) => setNationalId(e.target.value.replace(/\D/g, ''))}
                      placeholder={t.auth.nationalIdPlaceholder}
                      className="nile-input tabular-num"
                    />
                  </div>
                </>
              )}

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs font-semibold text-[#344054]">
                    {t.auth.phoneLabel}
                  </label>
                  {phone && (
                    <span className="inline-flex items-center gap-1 text-[11px]">
                      {phoneValid ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-nile-600" />
                      ) : (
                        <span className="text-[#9A6E09] font-mono">+201[0125]XXXXXXXX</span>
                      )}
                    </span>
                  )}
                </div>
                <input
                  type="text"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder={t.auth.phonePlaceholder}
                  className="nile-input tabular-num"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {t.auth.passwordLabel}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t.auth.passwordPlaceholder}
                  className="nile-input"
                />
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full nile-btn-primary py-3 text-sm mt-2"
              >
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{mode === 'login' ? t.auth.submitSignIn : t.auth.submitRegister}</span>
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
