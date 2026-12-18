import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Bell,
  Check,
  CheckCircle2,
  Copy,
  CreditCard,
  Globe,
  KeyRound,
  Loader2,
  LogOut,
  Moon,
  Plus,
  RefreshCw,
  ShieldCheck,
  Star,
  Store,
  Sun,
  Trash2,
  UserCheck,
  Zap,
} from 'lucide-react';
import { api, ApiError, PaymentListItem } from '../api/client';
import { RouteKey } from '../components/AppShell';
import { AddCardModal, CardBrandPill } from '../components/CardComponents';
import { AccountStatusBadge, KycBadge } from '../components/StatusBadges';
import {
  computeDailyUsedEgp,
  formatMoney,
  fromPiasters,
  getInitials,
  getSavedCards,
  saveCards,
  SavedCard,
  subscribeSavedCards,
  sumCardsBalancePiasters,
} from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { useTheme } from '../context/ThemeContext';

interface ProfilePageProps {
  onNavigate: (route: RouteKey) => void;
}

export const ProfilePage: React.FC<ProfilePageProps> = ({ onNavigate }) => {
  const {
    session,
    profile,
    refreshProfile,
    refreshAccessToken,
    updateSessionFromProfile,
    logout,
  } = useAuth();
  const { locale, setLocale, t } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const isAr = locale === 'ar';

  const [fullName, setFullName] = useState(profile?.full_name || session?.displayName || '');
  const [notifLocale, setNotifLocale] = useState<'en-US' | 'ar-EG'>(
    profile?.locale === 'ar-EG' ? 'ar-EG' : 'en-US'
  );
  const [payments, setPayments] = useState<PaymentListItem[]>([]);
  const [savedCards, setSavedCards] = useState<SavedCard[]>([]);
  const [addCardOpen, setAddCardOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refreshingTok, setRefreshingTok] = useState(false);
  const [copiedWallet, setCopiedWallet] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; msg: string } | null>(null);

  const syncCards = useCallback(() => {
    if (!session) return;
    setSavedCards(getSavedCards(session.userId));
  }, [session]);

  const loadAll = useCallback(async () => {
    if (!session) return;
    syncCards();
    const [p, pRes] = await Promise.all([
      refreshProfile(),
      api.listPayments(session.accessToken, 50).catch(() => ({ count: 0, payments: [] })),
    ]);
    if (p) {
      setFullName(p.full_name);
      setNotifLocale(p.locale === 'ar-EG' ? 'ar-EG' : 'en-US');
    }
    setPayments(pRes.payments);
  }, [session, refreshProfile, syncCards]);

  useEffect(() => {
    loadAll();
    return subscribeSavedCards(syncCards);
  }, [loadAll, syncCards]);

  const handleSetDefaultCard = (id: string) => {
    if (!session) return;
    const next = savedCards.map((c) => ({ ...c, isDefault: c.id === id }));
    saveCards(session.userId, next);
    setSavedCards(next);
  };

  const handleRemoveCard = (id: string) => {
    if (!session) return;
    let next = savedCards.filter((c) => c.id !== id);
    if (next.length > 0 && !next.some((c) => c.isDefault)) {
      next = next.map((c, i) => (i === 0 ? { ...c, isDefault: true } : c));
    }
    saveCards(session.userId, next);
    setSavedCards(next);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setBusy(true);
    setBanner(null);
    try {
      const updated = await api.updateMyProfile(session.accessToken, {
        full_name: fullName.trim(),
        locale: notifLocale,
      });
      updateSessionFromProfile(updated);
      setBanner({
        type: 'ok',
        msg: isAr
          ? 'تم حفظ بيانات ملفك الشخصي ولغة الإشعارات بنجاح وتسجيلها في سجل التدقيق.'
          : 'Profile details and notification language saved & logged to immutable audit_logs.',
      });
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Failed saving profile.',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleRefreshToken = async () => {
    setRefreshingTok(true);
    setBanner(null);
    try {
      const tok = await refreshAccessToken();
      if (tok) {
        setBanner({
          type: 'ok',
          msg: isAr
            ? 'تم تجديد رمز الدخول JWT بنجاح عبر POST /api/v1/auth/refresh.'
            : 'JWT access_token refreshed successfully via POST /api/v1/auth/refresh (US-32).',
        });
      }
    } catch (err) {
      setBanner({
        type: 'err',
        msg: err instanceof ApiError ? `${err.code}: ${err.message}` : 'Token refresh failed.',
      });
    } finally {
      setRefreshingTok(false);
    }
  };

  const tier = profile?.verification_level ?? session?.verificationLevel ?? 'BASIC';
  const status = profile?.status ?? session?.status ?? 'ACTIVE';
  const dailyCap = tier === 'VERIFIED' ? 30000 : 5000;
  const dailyUsed = computeDailyUsedEgp(payments);
  const dailyPct = Math.min(100, Math.round((dailyUsed / dailyCap) * 100));
  const walletId = profile?.wallet_id ?? session?.walletId ?? '';

  return (
    <div className="space-y-6">
      {/* Executive Profile Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-[#0C1524] via-[#12223A] to-[#0B4F3A] text-white p-6 sm:p-8 shadow-elevated border border-white/10 flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="h-16 w-16 rounded-2xl bg-nile-600/35 border-2 border-[#7CE5BE]/50 flex items-center justify-center text-xl font-extrabold text-white shrink-0">
            {getInitials(profile?.full_name || session?.displayName)}
          </div>
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl sm:text-2xl font-extrabold text-white">
                {profile?.full_name || session?.displayName || 'PayLink Member'}
              </h1>
              <span className="rounded-md bg-brass-500/25 border border-brass-500/50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#F1CC67]">
                {session?.role}
              </span>
            </div>
            <div className="text-xs text-[#B5C1D2] font-mono tabular-num">
              {profile?.email || session?.email ? `${profile?.email || session?.email} · ` : ''}
              {profile?.phone_number || session?.phoneNumber}
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <KycBadge level={tier} />
              <AccountStatusBadge status={status} />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {(session?.role === 'CUSTOMER' || session?.role === 'AGENT' || session?.role === 'ADMIN') && (
            <button
              type="button"
              onClick={() => onNavigate('cards')}
              className="rounded-lg border border-white/20 bg-white/10 hover:bg-white/15 px-3.5 py-2 text-xs font-semibold text-white inline-flex items-center gap-1.5"
            >
              <CreditCard className="h-3.5 w-3.5" />
              <span>{isAr ? 'البطاقات' : 'My Cards'}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onNavigate('notifications')}
            className="rounded-lg border border-white/20 bg-white/10 hover:bg-white/15 px-3.5 py-2 text-xs font-semibold text-white inline-flex items-center gap-1.5"
          >
            <Bell className="h-3.5 w-3.5" />
            <span>{isAr ? 'الإشعارات' : 'Alerts'}</span>
          </button>
          <button
            type="button"
            onClick={() => {
              logout();
              onNavigate('landing');
            }}
            className="rounded-lg border border-[#F97066]/40 bg-[#B42318]/30 hover:bg-[#B42318]/50 px-3.5 py-2 text-xs font-semibold text-[#FCA5A5] inline-flex items-center gap-1.5"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>{t.nav.signOut}</span>
          </button>
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-xl border p-3.5 text-xs flex items-center gap-2.5 ${
            banner.type === 'ok'
              ? 'border-nile-200 bg-nile-50 text-nile-900'
              : 'border-[#FECDCA] bg-[#FEF3F2] text-[#B42318]'
          }`}
        >
          {banner.type === 'ok' ? (
            <CheckCircle2 className="h-4 w-4 text-nile-600 shrink-0" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0" />
          )}
          <span>{banner.msg}</span>
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Left: Editable Personal Information & Linked Payment Cards */}
        <div className="lg:col-span-7 space-y-6">
        <form onSubmit={handleSaveProfile} className="nile-card p-6 space-y-5">
          <div className="flex items-center justify-between border-b border-[#EDF1F5] pb-4">
            <div>
              <h2 className="text-base font-bold text-[#0A1628]">
                {isAr ? 'البيانات الشخصية وتفضيلات الإشعارات' : 'Personal Details & Preferences'}
              </h2>
              <p className="text-xs text-[#667085] mt-0.5">
                {isAr
                  ? 'مرتبطة مباشرة بـ PostgreSQL عبر GET/PATCH /api/v1/accounts/me.'
                  : 'Synced live with PostgreSQL via GET/PATCH /api/v1/accounts/me.'}
              </p>
            </div>
            <button
              type="button"
              onClick={loadAll}
              className="nile-btn-secondary py-1.5 px-2.5 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                {isAr ? 'الاسم الكامل' : 'Full Legal Name'}
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                data-testid="profile-fullname-input"
                className="nile-input"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                {isAr ? 'البريد الإلكتروني' : 'Email Address'}
              </label>
              <input
                type="text"
                disabled
                value={profile?.email || session?.email || (isAr ? 'غير مسجل' : 'Not set')}
                className="nile-input"
                dir="ltr"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                {isAr ? 'رقم الهاتف المسجل' : 'Registered Phone Number'}
              </label>
              <input
                type="text"
                disabled
                value={profile?.phone_number || session?.phoneNumber || ''}
                className="nile-input tabular-num"
                dir="ltr"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                {isAr
                  ? 'لغة قوالب إشعارات SMS و Push (US-40)'
                  : 'SMS & Push Notification Template Language (US-40)'}
              </label>
              <select
                value={notifLocale}
                onChange={(e) => setNotifLocale(e.target.value as 'en-US' | 'ar-EG')}
                data-testid="profile-locale-select"
                className="nile-input text-xs font-medium"
              >
                <option value="en-US">English (en-US) — English receipt templates</option>
                <option value="ar-EG">العربية (ar-EG) — قوالب إيصالات باللغة العربية</option>
              </select>
            </div>

            {walletId && (
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-[#344054] mb-1.5">
                  {isAr ? 'معرف المحفظة (Wallet UUID)' : 'Wallet UUID'}
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    disabled
                    value={walletId}
                    className="nile-input font-mono text-xs flex-1"
                    dir="ltr"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(walletId);
                      setCopiedWallet(true);
                      setTimeout(() => setCopiedWallet(false), 1500);
                    }}
                    className="nile-btn-secondary py-2.5 px-3 text-xs shrink-0"
                  >
                    {copiedWallet ? (
                      <Check className="h-3.5 w-3.5 text-nile-600" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </div>
            )}

            {profile?.terminal_id && (
              <div className="sm:col-span-2 rounded-xl border border-nile-200 bg-nile-50/70 p-4 flex items-center gap-3">
                <Store className="h-5 w-5 text-nile-700 shrink-0" />
                <div className="text-xs">
                  <div className="font-bold text-nile-900">
                    {isAr ? 'بيانات ماكينة POS' : 'Assigned POS Terminal'}:{' '}
                    <span className="font-mono">{profile.terminal_id}</span>
                  </div>
                  <div className="text-nile-800">{profile.shop_name}</div>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center justify-between pt-2">
            <span className="text-[11px] text-[#667085] tabular-num">
              {profile?.created_at
                ? `${isAr ? 'تاريخ الإنشاء:' : 'Member since:'} ${new Date(profile.created_at).toLocaleDateString()}`
                : ''}
            </span>
            <button
              type="submit"
              disabled={busy}
              data-testid="save-profile-btn"
              className="nile-btn-primary py-2.5 px-5 text-xs"
            >
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>{isAr ? 'حفظ التغييرات' : 'Save Changes'}</span>
            </button>
          </div>
        </form>

        {/* Saved Payment Cards (synced with Wallet & Cards + Pay Bills recall) */}
        {(session?.role === 'CUSTOMER' || session?.role === 'AGENT' || session?.role === 'ADMIN') && (
          <div data-testid="profile-saved-cards" className="nile-card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#EDF1F5] pb-4">
              <div>
                <div className="flex items-center gap-2 text-base font-bold text-[#0A1628]">
                  <CreditCard className="h-4 w-4 text-nile-600" />
                  <span>
                    {isAr ? 'البطاقات البنكية المحفوظة' : 'Saved Payment Cards'}
                  </span>
                  <span className="rounded-full bg-[#EEF2F6] px-2 py-0.5 text-[11px] font-bold text-[#475467] tabular-num">
                    {savedCards.length}
                  </span>
                </div>
                <p className="text-xs text-[#667085] mt-0.5">
                  {isAr
                    ? 'لكل بطاقة رصيدها الخاص، وتظهر فوراً في الدفع والرصيد الكلي بدون إعادة إدخال.'
                    : 'Each linked card holds its own balance and sums into your Total Balance for direct one-click bill settlement.'}
                </p>
                {savedCards.length > 0 && (
                  <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-nile-50 border border-nile-200 px-2.5 py-0.5 text-[11px] font-bold text-nile-800 tabular-num">
                    <span>{isAr ? 'مجموع أرصدة البطاقات:' : 'Total Cards Balance:'}</span>
                    <span>
                      {formatMoney(fromPiasters(sumCardsBalancePiasters(savedCards)))} {t.common.egp}
                    </span>
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => onNavigate('cards')}
                  className="nile-btn-secondary py-1.5 px-3 text-xs whitespace-nowrap"
                >
                  {isAr ? 'إدارة الخزنة' : 'Open Vault'}
                </button>
                <button
                  type="button"
                  onClick={() => setAddCardOpen(true)}
                  data-testid="profile-add-card-btn"
                  className="nile-btn-primary py-1.5 px-3 text-xs whitespace-nowrap"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>{isAr ? 'إضافة بطاقة' : 'Add Card'}</span>
                </button>
              </div>
            </div>

            {savedCards.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#CBD4E1] bg-[#FAFBFD] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="text-xs text-[#556275]">
                  {isAr
                    ? 'لم تضف أي بطاقة بعد. أضف بطاقة ميزة أو فيزا أو ماستركارد لاستخدامها مباشرة عند سداد الفواتير.'
                    : 'No saved cards yet. Link a Meeza, Visa, or Mastercard once to fund and settle bills in one click.'}
                </div>
                <button
                  type="button"
                  onClick={() => setAddCardOpen(true)}
                  className="nile-btn-secondary py-1.5 px-3 text-xs shrink-0 whitespace-nowrap"
                >
                  <Plus className="h-3.5 w-3.5 text-nile-600" />
                  <span>{isAr ? 'ربط أول بطاقة' : 'Link First Card'}</span>
                </button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {savedCards.map((c) => (
                  <div
                    key={c.id}
                    data-testid={`profile-card-${c.last4}`}
                    className={`rounded-xl border p-3.5 flex flex-wrap items-center justify-between gap-3 ${
                      c.isDefault
                        ? 'border-nile-600/40 bg-nile-50/40'
                        : 'border-[#E4E8EE] bg-[#FAFBFD]'
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <CardBrandPill brand={c.brand} theme={c.theme} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 text-xs font-bold text-[#0A1628]">
                          <span className="truncate">{c.nickname}</span>
                          <span className="font-mono tabular-num text-[#475467] whitespace-nowrap" dir="ltr">
                            •••• {c.last4}
                          </span>
                          {c.isDefault && (
                            <span className="rounded bg-nile-600/15 px-1.5 py-0.5 text-[9px] font-extrabold uppercase tracking-wider text-nile-700">
                              {isAr ? 'افتراضية' : 'DEFAULT'}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#667085] tabular-num mt-0.5">
                          {c.holderName} · {isAr ? 'انتهاء' : 'Exp'} {c.expiry}
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 text-[11px] shrink-0">
                      <span
                        data-testid={`profile-card-balance-${c.last4}`}
                        className="rounded-lg bg-nile-50 border border-nile-200 px-2.5 py-1 text-xs font-extrabold text-nile-800 tabular-num"
                      >
                        {formatMoney(fromPiasters(c.balancePiasters))} EGP
                      </span>
                      {!c.isDefault && (
                        <button
                          type="button"
                          onClick={() => handleSetDefaultCard(c.id)}
                          className="inline-flex items-center gap-1 font-semibold text-nile-700 hover:underline"
                        >
                          <Star className="h-3 w-3" />
                          <span>{isAr ? 'تعيين كافتراضية' : 'Set Default'}</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleRemoveCard(c.id)}
                        className="inline-flex items-center gap-1 font-semibold text-[#B42318] hover:underline"
                      >
                        <Trash2 className="h-3 w-3" />
                        <span>{isAr ? 'حذف' : 'Remove'}</span>
                      </button>
                    </div>
                  </div>
                ))}
                {(session?.role === 'CUSTOMER' || session?.role === 'AGENT') && (
                  <div className="pt-1 flex justify-end">
                    <button
                      type="button"
                      onClick={() => onNavigate('pay')}
                      className="inline-flex items-center gap-1.5 text-xs font-bold text-nile-700 hover:underline"
                    >
                      <Zap className="h-3.5 w-3.5" />
                      <span>
                        {isAr ? 'ادفع فاتورة باستخدام بطاقاتك المحفوظة' : 'Pay a bill with your saved card →'}
                      </span>
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
        </div>

        {/* Right: KYC Tier, Velocity Guard & JWT Security */}
        <div className="lg:col-span-5 space-y-5">
          {/* KYC Verification Tier Card */}
          <div className="nile-card p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
                <UserCheck className="h-4 w-4 text-nile-600" />
                <span>{isAr ? 'مستوى التوثيق والحدود (US-02 / US-18)' : 'KYC Tier & Limits'}</span>
              </div>
              <KycBadge level={tier} />
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div
                className={`rounded-xl border p-3.5 ${
                  tier === 'BASIC'
                    ? 'border-brass-500 bg-brass-50/70'
                    : 'border-[#E4E8EE] bg-[#FAFBFD] opacity-75'
                }`}
              >
                <div className="font-bold text-[#0A1628]">BASIC</div>
                <div className="tabular-num text-sm font-extrabold text-[#0A1628] mt-1">
                  5,000 EGP
                </div>
                <div className="text-[11px] text-[#667085]">{isAr ? 'الحد اليومي' : 'Daily cap'}</div>
              </div>
              <div
                className={`rounded-xl border p-3.5 ${
                  tier === 'VERIFIED'
                    ? 'border-nile-600 bg-nile-50/70'
                    : 'border-[#E4E8EE] bg-[#FAFBFD]'
                }`}
              >
                <div className="font-bold text-nile-800">VERIFIED</div>
                <div className="tabular-num text-sm font-extrabold text-nile-700 mt-1">
                  30,000 EGP
                </div>
                <div className="text-[11px] text-[#667085]">{isAr ? 'الحد اليومي' : 'Daily cap'}</div>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between text-xs">
                <span className="text-[#556275]">
                  {isAr ? 'المستخدم اليوم' : 'Used today'}
                </span>
                <span className="tabular-num font-bold text-[#0A1628]">
                  {formatMoney(dailyUsed)} / {formatMoney(dailyCap)} EGP ({dailyPct}%)
                </span>
              </div>
              <div className="h-2.5 rounded-full bg-[#EEF2F6] overflow-hidden">
                <div
                  className="h-full rounded-full bg-nile-600 transition-all"
                  style={{ width: `${dailyPct}%` }}
                />
              </div>
            </div>

            {tier === 'BASIC' && (
              <p className="text-[11px] text-[#556275] rounded-lg bg-[#FAFBFD] border border-[#E4E8EE] p-3">
                {isAr
                  ? 'لترقية حسابك إلى VERIFIED (30,000 ج.م يومياً)، يقوم مسؤول الدعم بتوثيق الهوية من لوحة الدعم -> الحسابات والتوثيق.'
                  : 'To upgrade from BASIC to VERIFIED (30,000 EGP/day), a Support or Admin officer approves KYC in Support Ops → Accounts & KYC.'}
              </p>
            )}

            {profile?.blocked_until && new Date(profile.blocked_until) > new Date() && (
              <div className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] p-3 text-xs text-[#B42318]">
                <strong>{isAr ? 'حظر سرعة مؤقت (US-19):' : 'Velocity Freeze Active:'}</strong>{' '}
                {isAr ? 'مقيد حتى' : 'Until'}{' '}
                <span className="font-mono">{new Date(profile.blocked_until).toLocaleTimeString()}</span>
              </div>
            )}
          </div>

          {/* Security & JWT Session Card (US-32) */}
          <div className="nile-card p-6 space-y-4">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0A1628]">
              <ShieldCheck className="h-4 w-4 text-nile-600" />
              <span>{isAr ? 'الأمان وجلسة الدخول (US-32)' : 'Security & JWT Session'}</span>
            </div>

            <div className="space-y-2 text-xs text-[#475467]">
              {[
                isAr ? 'تشفير كلمة المرور: Argon2id (معيار OWASP)' : 'Password hashing: Argon2id (OWASP)',
                isAr ? 'توقيع الجلسة: HS256 JWT (رفض alg=none)' : 'Token signing: HS256 JWT (alg=none blocked)',
                isAr ? 'حماية Anti-IDOR على المحفظة والإيصالات' : 'Anti-IDOR ownership guard on wallet & receipts',
                isAr ? 'حماية السرعة: > 5 عمليات في 60 ثانية = حظر 10 دقائق' : 'Velocity guard: >5 payments / 60s → 10m block',
              ].map((line) => (
                <div key={line} className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-nile-600 shrink-0" />
                  <span>{line}</span>
                </div>
              ))}
            </div>

            <button
              type="button"
              disabled={refreshingTok}
              onClick={handleRefreshToken}
              data-testid="refresh-jwt-btn"
              className="w-full nile-btn-secondary py-2.5 text-xs"
            >
              {refreshingTok ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <KeyRound className="h-3.5 w-3.5 text-nile-600" />
              )}
              <span>
                {isAr
                  ? 'تجديد رمز الدخول (Refresh Token)'
                  : 'Refresh JWT Access Token'}
              </span>
            </button>
          </div>

          {/* Interface Display Preferences */}
          <div className="nile-card p-5 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-[#556275]">
              {isAr ? 'إعدادات الواجهة' : 'Display Preferences'}
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={toggleTheme}
                className="nile-btn-secondary py-2.5 text-xs"
              >
                {theme === 'dark' ? (
                  <>
                    <Sun className="h-3.5 w-3.5 text-[#E8BD4B]" />
                    <span>{t.nav.lightMode}</span>
                  </>
                ) : (
                  <>
                    <Moon className="h-3.5 w-3.5" />
                    <span>{t.nav.darkMode}</span>
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => setLocale(locale === 'en' ? 'ar' : 'en')}
                className="nile-btn-secondary py-2.5 text-xs"
              >
                <Globe className="h-3.5 w-3.5 text-nile-600" />
                <span>{locale === 'en' ? 'التبديل للعربية' : 'Switch to English'}</span>
              </button>
            </div>
          </div>
        </div>
      </div>

      {session && (
        <AddCardModal
          open={addCardOpen}
          userId={session.userId}
          defaultHolderName={profile?.full_name || session.displayName}
          isAr={isAr}
          cancelLabel={t.common.cancel}
          onClose={() => setAddCardOpen(false)}
          onCardAdded={(card) => {
            syncCards();
            setBanner({
              type: 'ok',
              msg: isAr
                ? `تم حفظ بطاقة ${card.brand} المنتهية بـ ${card.last4} في ملفك الشخصي — يمكنك استدعاؤها مباشرة في صفحة دفع الفواتير.`
                : `Saved ${card.brand} •••• ${card.last4} to your profile — ready for 1-click recall on Pay Bills.`,
            });
          }}
        />
      )}
    </div>
  );
};
