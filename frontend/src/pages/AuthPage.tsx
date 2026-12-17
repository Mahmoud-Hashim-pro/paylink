import React, { useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Eye,
  EyeOff,
  Headphones,
  Loader2,
  Lock,
  Mail,
  Phone,
  Shield,
  ShieldCheck,
  Store,
  UserPlus,
  Wallet,
} from 'lucide-react';
import { ApiError } from '../api/client';
import { RouteKey } from '../components/AppShell';
import { NileLogoMark } from '../components/StatusBadges';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

interface AuthPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
  nextRoute?: RouteKey;
}

export const AuthPage: React.FC<AuthPageProps> = ({ onNavigate, nextRoute }) => {
  const { locale, t } = useI18n();
  const isAr = locale === 'ar';
  const { loginWithCredentials, registerAndLogin } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');

  // Form states (never prefilled with staff credentials)
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const normalizedPhone = phone.trim().replace(/[\s-]/g, '');
  const phoneValid = /^(\+201|01)[0125]\d{8}$/.test(normalizedPhone);
  const emailValid = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim());

  const routeForRole = (role: string): RouteKey => {
    if (nextRoute && nextRoute !== 'auth' && nextRoute !== 'landing') {
      if (nextRoute.startsWith('admin') && role === 'ADMIN') return nextRoute;
      if (nextRoute.startsWith('support') && (role === 'SUPPORT' || role === 'ADMIN')) {
        return nextRoute;
      }
      if (nextRoute.startsWith('agent') && (role === 'AGENT' || role === 'ADMIN')) return nextRoute;
      if (nextRoute === 'dashboard' && role === 'CUSTOMER') return nextRoute;
      if ((nextRoute === 'pay' || nextRoute === 'cards') && (role === 'CUSTOMER' || role === 'AGENT')) {
        return nextRoute;
      }
      if (
        nextRoute === 'transactions' ||
        nextRoute === 'notifications' ||
        nextRoute === 'profile' ||
        nextRoute === 'billers' ||
        nextRoute === 'use-cases'
      ) {
        return nextRoute;
      }
    }
    if (role === 'ADMIN') return 'admin';
    if (role === 'SUPPORT') return 'support';
    if (role === 'AGENT') return 'agent';
    return 'dashboard';
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === 'login') {
        const s = await loginWithCredentials(identifier.trim(), password);
        onNavigate(routeForRole(s.role));
      } else {
        if (!emailValid) {
          setError(isAr ? 'يرجى إدخال بريد إلكتروني صحيح.' : 'Please enter a valid email address.');
          setBusy(false);
          return;
        }
        if (!phoneValid) {
          setError(
            isAr
              ? 'يرجى إدخال رقم موبايل مصري صحيح (مثل 01012345678 أو +201012345678).'
              : 'Please enter a valid Egyptian mobile number (e.g. 01012345678 or +201012345678).'
          );
          setBusy(false);
          return;
        }
        const e164Phone = normalizedPhone.startsWith('01')
          ? `+2${normalizedPhone}`
          : normalizedPhone;
        const s = await registerAndLogin({
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          phone_number: e164Phone,
          password,
          locale: locale === 'ar' ? 'ar-EG' : 'en-US',
        });
        onNavigate(routeForRole(s.role));
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError(
          isAr ? 'تعذر الاتصال بخادم PayLink API.' : 'Unable to reach PayLink API server.'
        );
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto py-1 space-y-4">
      <button
        onClick={() => onNavigate('landing')}
        className="inline-flex items-center gap-2 text-xs font-semibold text-[#556275] hover:text-[#0A1628]"
      >
        <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
        <span>{t.auth.backHome}</span>
      </button>

      <div className="grid lg:grid-cols-12 gap-6 items-stretch">
        {/* Left: Role-Based Access Security Panel (NO bypass buttons or exposed passwords) */}
        <div className="lg:col-span-5 rounded-2xl bg-gradient-to-br from-[#0C1524] via-[#102038] to-[#0B3B2E] text-white p-5 sm:p-6 flex flex-col justify-between gap-4 shadow-elevated border border-white/10">
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <NileLogoMark className="h-9 w-9" />
              <div>
                <div className="text-base font-bold">{t.brand.name}</div>
                <div className="text-xs text-[#98A6BA]">{t.brand.tagline}</div>
              </div>
            </div>

            <div className="space-y-2">
              <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#E8BD4B]">
                <Lock className="h-3.5 w-3.5" />
                <span>
                  {isAr ? 'بوابة دخول موحدة وآمنة (RBAC)' : 'Unified Role-Protected Access'}
                </span>
              </div>
              <p className="text-xs leading-relaxed text-[#C7D2E2]">
                {isAr
                  ? 'جميع لوحات الإدارة والدعم والوكلاء والمحفظة محمية بتسجيل دخول إلزامي بالبريد الإلكتروني أو رقم الهاتف وكلمة المرور. يتم توجيهك تلقائياً حسب صلاحية حسابك.'
                  : 'Admin, Support, Agent POS, and Customer wallets strictly require verified email or phone credentials. Your workspace opens automatically based on your assigned RBAC role.'}
              </p>
            </div>

            <div className="space-y-2.5">
              {[
                {
                  icon: <Wallet className="h-4 w-4 text-[#7CE5BE]" />,
                  role: isAr ? 'العميل (Customer)' : 'Customer Wallet',
                  desc: isAr
                    ? 'سجل حسابك بالاسم والإيميل ورقم الهاتف فقط — بدون رقم قومي.'
                    : 'Self-register with name, email & mobile — no National ID required.',
                },
                {
                  icon: <Store className="h-4 w-4 text-[#A7F3D0]" />,
                  role: isAr ? 'وكيل التجزئة (Agent POS)' : 'Retail Agent POS',
                  desc: isAr
                    ? 'دخول بحساب الوكيل المسجل من الإدارة (إيداع نقدي وعمولة 40%).'
                    : 'Sign in with admin-provisioned agent email/phone & password.',
                },
                {
                  icon: <Headphones className="h-4 w-4 text-[#7DD3FC]" />,
                  role: isAr ? 'فريق الدعم (Support)' : 'Support Operations',
                  desc: isAr
                    ? 'دخول مقيد لمراجعة المدفوعات وتوثيق KYC وحل النزاعات.'
                    : 'Restricted to authorized Support staff for forensics & KYC.',
                },
                {
                  icon: <BarChart3 className="h-4 w-4 text-[#E8BD4B]" />,
                  role: isAr ? 'مدير النظام (Admin)' : 'Platform Admin',
                  desc: isAr
                    ? 'دخول مقيد لإدارة الشركات والقواعد والتسوية وسجل التدقيق.'
                    : 'Restricted to authorized Admin accounts with full audit trails.',
                },
              ].map((item) => (
                <div
                  key={item.role}
                  className="rounded-xl border border-white/10 bg-white/[0.05] p-3 flex items-start gap-3"
                >
                  <div className="h-8 w-8 rounded-lg bg-obsidian-800/80 border border-white/10 flex items-center justify-center shrink-0 mt-0.5">
                    {item.icon}
                  </div>
                  <div>
                    <div className="text-xs font-bold text-white">{item.role}</div>
                    <div className="text-[11px] text-[#98A6BA] leading-snug mt-0.5">
                      {item.desc}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="pt-4 border-t border-white/10 flex items-center gap-2 text-[11px] text-[#98A6BA]">
            <Shield className="h-4 w-4 text-nile-500 shrink-0" />
            <span>{t.auth.securityNote}</span>
          </div>
        </div>

        {/* Right: Clean Login / Registration Form */}
        <div className="lg:col-span-7 nile-card p-6 sm:p-8 flex flex-col justify-between">
          <div className="space-y-6">
            {/* Mode Switcher */}
            <div className="inline-flex rounded-lg border border-[#E4E8EE] bg-[#F4F6F9] p-1">
              <button
                type="button"
                data-testid="auth-tab-login"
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
                data-testid="auth-tab-register"
                onClick={() => {
                  setMode('register');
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
                {mode === 'login'
                  ? isAr
                    ? 'سجّل الدخول بالبريد الإلكتروني أو رقم الهاتف وكلمة المرور.'
                    : 'Sign in with your email address or Egyptian mobile number and password.'
                  : isAr
                    ? 'أنشئ محفظتك بالجنيه المصري باستخدام اسمك وبريدك الإلكتروني ورقم موبايلك فقط.'
                    : 'Open your EGP wallet using your name, email address, and mobile number.'}
              </p>
            </div>

            {error && (
              <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] px-4 py-3 text-xs text-[#B42318] flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} autoComplete="off" className="space-y-4">
              {mode === 'login' ? (
                <div>
                  <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                    {isAr ? 'البريد الإلكتروني أو رقم الهاتف' : 'Email Address or Mobile Number'}
                  </label>
                  <div className="relative">
                    <Mail className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
                    <input
                      id="paylink-login-identifier"
                      name="paylink_login_identifier"
                      type="text"
                      required
                      autoComplete="off"
                      value={identifier}
                      onChange={(e) => setIdentifier(e.target.value)}
                      data-testid="login-identifier-input"
                      placeholder="name@example.com or 01012345678"
                      className="nile-input ps-10"
                      dir="ltr"
                    />
                  </div>
                </div>
              ) : (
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
                      data-testid="register-fullname-input"
                      placeholder={t.auth.fullNamePlaceholder}
                      className="nile-input"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-semibold text-[#344054]">
                        {isAr ? 'البريد الإلكتروني' : 'Email Address'}
                      </label>
                      {email && emailValid && (
                        <CheckCircle2 className="h-3.5 w-3.5 text-nile-600" />
                      )}
                    </div>
                    <div className="relative">
                      <Mail className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
                      <input
                        type="email"
                        required
                        autoComplete="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        data-testid="register-email-input"
                        placeholder="you@example.com"
                        className="nile-input ps-10"
                        dir="ltr"
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-semibold text-[#344054]">
                        {isAr ? 'رقم الموبايل المصري' : 'Egyptian Mobile Number'}
                      </label>
                      {phone && (
                        <span className="inline-flex items-center gap-1 text-[11px]">
                          {phoneValid ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-nile-600" />
                          ) : (
                            <span className="text-[#9A6E09] font-mono">01[0125]XXXXXXXX</span>
                          )}
                        </span>
                      )}
                    </div>
                    <div className="relative">
                      <Phone className="h-4 w-4 text-[#8A96A8] absolute top-3 start-3.5" />
                      <input
                        type="text"
                        required
                        autoComplete="tel"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        data-testid="register-phone-input"
                        placeholder="01012345678 or +201012345678"
                        className="nile-input ps-10 tabular-num"
                        dir="ltr"
                      />
                    </div>
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {t.auth.passwordLabel}
                </label>
                <div className="relative">
                  <input
                    id="paylink-auth-password"
                    name="paylink_auth_password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    minLength={8}
                    autoComplete={mode === 'login' ? 'off' : 'new-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    data-testid="auth-password-input"
                    placeholder={t.auth.passwordPlaceholder}
                    className="nile-input pe-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute top-2.5 end-3 p-0.5 text-[#667085] hover:text-[#0A1628]"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={busy}
                data-testid="auth-submit-btn"
                className="w-full nile-btn-primary py-3 text-sm mt-2"
              >
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{mode === 'login' ? t.auth.submitSignIn : t.auth.submitRegister}</span>
              </button>
            </form>
          </div>

          <div className="mt-6 pt-4 border-t border-[#EDF1F5] flex items-center gap-2 text-[11px] text-[#667085]">
            <ShieldCheck className="h-4 w-4 text-nile-600 shrink-0" />
            <span>
              {mode === 'register'
                ? isAr
                  ? 'لا يلزم إدخال الرقم القومي عند التسجيل — تبدأ بالحد الأساسي 5,000 ج.م يومياً.'
                  : 'No National ID required at signup — starts at BASIC tier (5,000 EGP/day).'
                : isAr
                  ? 'هل تبحث عن حساب جديد كعميل؟ اختر تبويب "إنشاء حساب عميل" بالأعلى.'
                  : 'New customer? Switch to the "Register Customer" tab above to create your wallet.'}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
