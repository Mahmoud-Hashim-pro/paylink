import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CreditCard,
  Plus,
  Receipt,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  UserCircle,
  Wallet,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  api,
  PaymentListItem,
  PaymentReceipt,
  WalletView,
} from '../api/client';
import { RouteKey } from '../components/AppShell';
import { ReceiptDrawer } from '../components/ReceiptDrawer';
import { KycBadge, PaymentStatusBadge } from '../components/StatusBadges';
import {
  billerIcon,
  cleanDisplayName,
  computeDailyUsedEgp,
  computeTotalBalancePiasters,
  formatMoney,
  fromPiasters,
  getSavedCards,
  getSavedMeters,
  SavedCard,
  SavedMeter,
  subscribeSavedCards,
  sumCardsBalancePiasters,
} from '../components/uiHelpers';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';

interface DashboardPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
}

const BAR_COLORS = ['#0B6E4F', '#C69214', '#0284C7', '#4F46E5', '#EA580C'];

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate }) => {
  const { session, profile, refreshProfile } = useAuth();
  const { locale, dir, t } = useI18n();
  const isAr = locale === 'ar';
  const ArrowIcon = dir === 'rtl' ? ArrowLeft : ArrowRight;

  const [wallet, setWallet] = useState<WalletView | null>(null);
  const [payments, setPayments] = useState<PaymentListItem[]>([]);
  const [notifCount, setNotifCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [selectedReceipt, setSelectedReceipt] = useState<PaymentReceipt | null>(null);
  const [savedCards, setSavedCards] = useState<SavedCard[]>([]);

  useEffect(() => {
    if (!session) {
      setSavedCards([]);
      return;
    }
    const sync = () => setSavedCards(getSavedCards(session.userId));
    sync();
    return subscribeSavedCards(sync);
  }, [session]);

  const loadData = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    try {
      const [wRes, pRes, nRes] = await Promise.all([
        session.walletId ? api.getWallet(session.accessToken, session.walletId) : Promise.resolve(null),
        api.listPayments(session.accessToken, 50),
        api.listNotifications(session.accessToken, { limit: 50 }).catch(() => ({ count: 0, notifications: [] })),
        refreshProfile(),
      ]);
      if (wRes) setWallet(wRes);
      setPayments(pRes.payments);
      setNotifCount(nRes.count);
    } finally {
      setLoading(false);
    }
  }, [session, refreshProfile]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const savedMeters: SavedMeter[] = useMemo(
    () => (session ? getSavedMeters(session.userId) : []),
    [session]
  );

  const tier = profile?.verification_level ?? session?.verificationLevel ?? 'BASIC';
  const dailyCap = tier === 'VERIFIED' ? 30000 : 5000;
  const dailyUsed = useMemo(() => computeDailyUsedEgp(payments), [payments]);
  const dailyPct = Math.min(100, Math.round((dailyUsed / dailyCap) * 100));

  const spendingByBiller = useMemo(() => {
    const map = new Map<string, number>();
    for (const p of payments) {
      if (p.status === 'Completed') {
        map.set(p.biller_code, (map.get(p.biller_code) ?? 0) + (parseFloat(p.total_amount) || 0));
      }
    }
    return Array.from(map.entries()).map(([name, total]) => ({
      name,
      total: Number(total.toFixed(2)),
    }));
  }, [payments]);

  const completedCount = payments.filter((p) => p.status === 'Completed').length;
  const pendingCount = payments.filter(
    (p) => p.status === 'Unknown' || p.status === 'SentToBiller' || p.status === 'FundsHeld'
  ).length;

  const openReceipt = async (p: PaymentListItem) => {
    if (!session) return;
    try {
      const full = await api.getPaymentReceipt(session.accessToken, p.reference_number);
      setSelectedReceipt({
        ...full,
        biller_code: full.biller_code || p.biller_code || p.biller_name,
        biller_reference: full.biller_reference ?? p.biller_reference,
        message: full.message || `${p.biller_name} — ${full.status || p.status}`,
      });
    } catch {
      setSelectedReceipt({
        payment_id: p.payment_id,
        reference_number: p.reference_number,
        status: p.status,
        biller_code: p.biller_code,
        biller_reference: p.biller_reference,
        bill_amount: p.bill_amount,
        service_fee: p.service_fee,
        total_amount: p.total_amount,
        agent_commission: p.agent_commission,
        failure_reason: p.failure_reason,
        message: `${p.biller_name} — ${p.status}`,
        wallet_available_balance: wallet?.available_balance ?? '0.00',
        wallet_held_balance: wallet?.held_balance ?? '0.00',
        correlation_id: p.correlation_id,
        elapsed_ms: 0,
      });
    }
  };

  const fullName = cleanDisplayName(
    profile?.full_name || session?.displayName,
    isAr ? 'مرحباً بك' : 'PayLink Member'
  );

  return (
    <div className="space-y-6">
      {/* Greeting Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1
              data-testid="dashboard-welcome-heading"
              className="text-2xl font-extrabold tracking-tight text-[#0A1628]"
            >
              {isAr ? `أهلاً بك، ${fullName}` : `Welcome, ${fullName}`}
            </h1>
            <KycBadge level={tier} />
          </div>
          <p className="text-sm text-[#556275] mt-1">
            {isAr
              ? 'ملخص محفظتك بالجنيه، حدك اليومي، البطاقات المحفوظة، وآخر الفواتير المسددة.'
              : 'Your EGP ledger balances, live daily quota, linked cards, and recent utility settlements.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button onClick={loadData} className="nile-btn-secondary py-2 px-3 text-xs whitespace-nowrap">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.customer.refreshBtn}</span>
          </button>
          <button
            onClick={() => onNavigate('cards')}
            className="nile-btn-secondary py-2 px-3.5 text-xs whitespace-nowrap"
          >
            <Plus className="h-3.5 w-3.5 text-nile-600" />
            <span>{isAr ? 'شحن المحفظة' : 'Top Up Wallet'}</span>
          </button>
          <button
            onClick={() => onNavigate('pay')}
            className="nile-btn-primary py-2 px-4 text-xs whitespace-nowrap"
          >
            <Zap className="h-3.5 w-3.5" />
            <span>{isAr ? 'ادفع فاتورة' : 'Pay a Bill'}</span>
          </button>
        </div>
      </div>

      {/* Hero Wallet Card + Daily Limit & Stats */}
      <div className="grid lg:grid-cols-12 gap-5 items-stretch">
        <div className="lg:col-span-7 rounded-2xl bg-gradient-to-br from-[#0C1524] via-[#102038] to-[#0B3B2E] text-white p-6 sm:p-7 shadow-elevated border border-white/10 flex flex-col justify-between gap-6 relative overflow-hidden">
          <div className="flex items-start justify-between gap-4 relative z-10">
            <div>
              <div className="inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-widest text-[#9BF0D0]">
                <Wallet className="h-3.5 w-3.5" />
                <span>
                  {isAr
                    ? 'الرصيد الكلي المتاح (البطاقات + المحفظة)'
                    : 'Total Available Balance (Cards + Wallet)'}
                </span>
              </div>
              <div className="mt-2.5 flex items-baseline gap-2.5">
                <span
                  data-testid="total-combined-balance"
                  className="tabular-num text-4xl sm:text-5xl font-extrabold tracking-tight text-white"
                >
                  {formatMoney(
                    fromPiasters(
                      computeTotalBalancePiasters(wallet?.available_balance, savedCards)
                    )
                  )}
                </span>
                <span className="text-sm font-bold text-[#9BF0D0]">{t.common.egp}</span>
              </div>
              <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#C7D3E3] tabular-num">
                <span>
                  {isAr ? 'بطاقاتك المربوطة' : 'Linked Cards'} ({savedCards.length}):{' '}
                  <strong data-testid="cards-total-balance" className="text-white">
                    {formatMoney(fromPiasters(sumCardsBalancePiasters(savedCards)))} {t.common.egp}
                  </strong>
                </span>
                <span className="text-white/30">·</span>
                <span>
                  {isAr ? 'محفظة PayLink:' : 'PayLink Wallet:'}{' '}
                  <strong data-testid="wallet-available-balance" className="text-[#7CE5BE]">
                    {formatMoney(wallet?.available_balance)}
                  </strong>{' '}
                  <span className="text-[#7CE5BE]">{t.common.egp}</span>
                </span>
              </div>
            </div>
            <span className="rounded-full bg-white/10 border border-white/15 px-3 py-1 text-[11px] font-mono text-[#E8BD4B]">
              NUMERIC(14,2)
            </span>
          </div>

          <div className="grid sm:grid-cols-3 gap-3 pt-4 border-t border-white/10 relative z-10">
            <div className="rounded-xl bg-white/[0.06] border border-white/10 p-3">
              <div className="text-[11px] text-[#B5C1D2]">
                {isAr ? 'الرصيد المحجوز (Held)' : 'Held in Transit'}
              </div>
              <div
                data-testid="wallet-held-balance"
                className="tabular-num text-base font-bold text-[#F1CC67] mt-1"
              >
                {formatMoney(wallet?.held_balance)} EGP
              </div>
            </div>
            <div className="rounded-xl bg-white/[0.06] border border-white/10 p-3">
              <div className="text-[11px] text-[#B5C1D2]">
                {isAr ? 'فواتير مكتملة' : 'Completed Bills'}
              </div>
              <div className="tabular-num text-base font-bold text-[#7CE5BE] mt-1">
                {completedCount}
                {pendingCount > 0 && (
                  <span className="text-[11px] font-normal text-[#F1CC67] ms-1.5">
                    (+{pendingCount} pending)
                  </span>
                )}
              </div>
            </div>
            <div className="rounded-xl bg-white/[0.06] border border-white/10 p-3">
              <div className="text-[11px] text-[#B5C1D2]">
                {isAr ? 'أرصدة البطاقات' : 'Saved Cards'}
              </div>
              <div className="tabular-num text-base font-bold text-white mt-1 flex items-center gap-1.5 flex-wrap">
                <span>
                  {savedCards.length > 0
                    ? `${formatMoney(fromPiasters(sumCardsBalancePiasters(savedCards)))} EGP`
                    : '0.00 EGP'}
                </span>
                <button
                  type="button"
                  onClick={() => onNavigate('cards')}
                  className="text-[11px] font-semibold text-[#7CE5BE] hover:underline ms-auto"
                >
                  {savedCards.length > 0
                    ? isAr
                      ? 'إدارة'
                      : 'Manage →'
                    : isAr
                      ? '+ إضافة'
                      : '+ Add →'}
                </button>
              </div>
              {savedCards.length > 0 && (
                <div className="text-[10px] text-[#B5C1D2] truncate mt-0.5 tabular-num">
                  {savedCards
                    .slice(0, 2)
                    .map((c) => `•••• ${c.last4}`)
                    .join(' · ')}
                  {savedCards.length > 2 ? ` +${savedCards.length - 2}` : ''}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Daily KYC Limit & Security Readiness */}
        <div className="lg:col-span-5 nile-card p-6 flex flex-col justify-between gap-5">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#556275]">
                {isAr ? 'استهلاك الحد اليومي (US-18)' : 'Daily KYC Quota Used (US-18)'}
              </span>
              <span className="tabular-num text-xs font-extrabold text-nile-700">{dailyPct}%</span>
            </div>
            <div className="h-3 w-full rounded-full bg-[#EEF2F6] overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  dailyPct > 85 ? 'bg-[#D92D20]' : dailyPct > 60 ? 'bg-brass-500' : 'bg-nile-600'
                }`}
                style={{ width: `${dailyPct}%` }}
              />
            </div>
            <div className="flex items-baseline justify-between text-xs">
              <span className="tabular-num font-bold text-[#0A1628]">
                {formatMoney(dailyUsed)} EGP{' '}
                <span className="font-normal text-[#667085]">{isAr ? 'اليوم' : 'used today'}</span>
              </span>
              <span className="tabular-num font-semibold text-[#556275]">
                / {formatMoney(dailyCap)} EGP
              </span>
            </div>
            <p className="text-[11px] text-[#667085] leading-relaxed">
              {isAr
                ? 'حد العملية الواحدة: 5.00 – 10,000.00 ج.م. يشمل المعاملات المكتملة والمبالغ المحجوزة حالياً.'
                : 'Single payment bounds: 5.00 – 10,000.00 EGP. Counts Completed plus active held in-flight bills.'}
            </p>
          </div>

          <div className="rounded-xl border border-[#E4E8EE] bg-[#FAFBFD] p-4 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="h-9 w-9 rounded-lg bg-nile-50 border border-nile-200 flex items-center justify-center shrink-0">
                <ShieldCheck className="h-4 w-4 text-nile-600" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-bold text-[#0A1628] truncate">
                  {tier === 'VERIFIED'
                    ? isAr
                      ? 'حسابك موثق بالكامل'
                      : 'Verified KYC Active'
                    : isAr
                      ? 'المستوى الأساسي (BASIC)'
                      : 'Basic Tier (5,000 EGP/day)'}
                </div>
                <div className="text-[11px] text-[#667085] truncate">
                  {isAr ? `${notifCount} إشعار SMS/Push` : `${notifCount} SMS/Push alerts recorded`}
                </div>
              </div>
            </div>
            <button
              onClick={() => onNavigate('profile')}
              className="nile-btn-secondary py-1.5 px-3 text-[11px] shrink-0"
            >
              {isAr ? 'الملف' : 'Profile'}
            </button>
          </div>
        </div>
      </div>

      {/* Quick Actions Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            route: 'pay' as RouteKey,
            icon: <Zap className="h-5 w-5 text-nile-600" />,
            title: isAr ? 'دفع فاتورة' : 'Pay Utility Bill',
            sub: isAr ? 'كهرباء، مياه، موبايل، إنترنت' : 'Electricity, water, mobile, net',
            accent: 'bg-nile-50 border-nile-200',
          },
          {
            route: 'cards' as RouteKey,
            icon: <CreditCard className="h-5 w-5 text-brass-600" />,
            title: isAr ? 'البطاقات والشحن' : 'Cards & Top-Up',
            sub: isAr ? 'أضف فيزا / ميزة / ماستركارد' : 'Add Visa, Mastercard, or Meeza',
            accent: 'bg-brass-50 border-brass-100',
          },
          {
            route: 'transactions' as RouteKey,
            icon: <Receipt className="h-5 w-5 text-[#0284C7]" />,
            title: isAr ? 'المعاملات والإيصالات' : 'Receipts & Ledger',
            sub: isAr ? 'سجل كامل، تصدير CSV، نزاعات' : 'Full history, CSV export, disputes',
            accent: 'bg-[#F0F7FF] border-[#BAE0FD]',
          },
          {
            route: 'billers' as RouteKey,
            icon: <Building2 className="h-5 w-5 text-[#4F46E5]" />,
            title: isAr ? 'دليل الشركات' : 'Biller Directory',
            sub: isAr ? 'استكشف الرسوم وحالة الاتصال' : 'Fees, schemas & live health',
            accent: 'bg-[#F5F3FF] border-[#DDD6FE]',
          },
        ].map((q) => (
          <button
            key={q.route}
            onClick={() => onNavigate(q.route)}
            className="nile-card-interactive p-4 sm:p-5 text-start flex flex-col justify-between gap-3 group"
          >
            <div className="flex items-center justify-between">
              <div className={`h-10 w-10 rounded-xl border flex items-center justify-center ${q.accent}`}>
                {q.icon}
              </div>
              <ArrowIcon className="h-4 w-4 text-[#8A96A8] group-hover:text-nile-600 transition-transform group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
            </div>
            <div>
              <div className="text-sm font-bold text-[#0A1628]">{q.title}</div>
              <div className="text-xs text-[#667085] mt-0.5">{q.sub}</div>
            </div>
          </button>
        ))}
      </div>

      {/* Saved Favorite Meters Strip */}
      {savedMeters.length > 0 && (
        <div className="nile-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#556275]">
              <Star className="h-3.5 w-3.5 text-brass-600 fill-brass-500" />
              <span>{isAr ? 'العدادات والحسابات المحفوظة' : 'Saved Quick-Pay Meters'}</span>
            </div>
            <button
              onClick={() => onNavigate('pay')}
              className="text-xs font-semibold text-nile-700 hover:underline"
            >
              {isAr ? 'إضافة جديد' : '+ Add in Pay Bills'}
            </button>
          </div>
          <div className="flex flex-wrap gap-2.5">
            {savedMeters.map((m) => (
              <button
                key={m.id}
                onClick={() => onNavigate('pay', { biller: m.billerCode, meter: m.id })}
                className="inline-flex items-center gap-2.5 rounded-xl border border-[#E4E8EE] bg-[#FAFBFD] hover:border-nile-600 px-3.5 py-2 text-xs transition-colors"
              >
                {billerIcon(
                  m.billerCode === 'ELECTROCO'
                    ? 'ELECTRICITY'
                    : m.billerCode === 'AQUACO'
                      ? 'WATER'
                      : m.billerCode === 'TOPUPNET'
                        ? 'MOBILE'
                        : 'INTERNET'
                )}
                <span className="font-bold text-[#0A1628]">{m.label}</span>
                <span className="font-mono text-[11px] text-[#667085]">
                  {Object.values(m.inputs)[0]}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Analytics + Recent Payments Split */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5 nile-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#0A1628]">
              {isAr ? 'إجمالي إنفاقك حسب الشركة' : 'Completed Spend by Biller'}
            </h2>
            <span className="text-[11px] font-mono text-[#667085]">EGP</span>
          </div>
          {spendingByBiller.length === 0 ? (
            <div className="h-56 flex flex-col items-center justify-center text-center gap-2 text-xs text-[#667085]">
              <Sparkles className="h-6 w-6 text-nile-600 opacity-60" />
              <p>
                {isAr
                  ? 'ادفع أول فاتورة لعرض رسم بياني فوري لمصروفاتك.'
                  : 'Complete your first bill payment to populate spend analytics.'}
              </p>
              <button onClick={() => onNavigate('pay')} className="nile-btn-primary py-1.5 px-3 text-xs mt-1">
                {isAr ? 'ادفع الآن' : 'Pay First Bill'}
              </button>
            </div>
          ) : (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={spendingByBiller}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E4E8EE" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475467' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#475467' }} />
                  <Tooltip />
                  <Bar dataKey="total" name="EGP" radius={[6, 6, 0, 0]}>
                    {spendingByBiller.map((_, i) => (
                      <Cell key={i} fill={BAR_COLORS[i % BAR_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-7 nile-card overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-[#E4E8EE] bg-[#FAFBFD]">
            <h2 className="text-sm font-bold text-[#0A1628]">
              {isAr ? 'آخر المدفوعات' : 'Recent Payments'}
            </h2>
            <button
              onClick={() => onNavigate('transactions')}
              className="inline-flex items-center gap-1 text-xs font-semibold text-nile-700 hover:underline"
            >
              <span>{isAr ? 'عرض الكل' : 'View All'}</span>
              <ArrowIcon className="h-3.5 w-3.5" />
            </button>
          </div>
          {payments.length === 0 ? (
            <div className="p-10 text-center space-y-2 text-xs text-[#667085]">
              <p>{t.customer.noPayments}</p>
            </div>
          ) : (
            <div className="divide-y divide-[#EDF1F5]">
              {payments.slice(0, 6).map((p) => (
                <button
                  key={p.payment_id}
                  onClick={() => openReceipt(p)}
                  className="w-full px-5 py-3.5 flex items-center justify-between gap-3 hover:bg-[#FAFBFD] transition-colors text-start"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="h-9 w-9 rounded-lg border border-[#E4E8EE] bg-[#F7F8FA] flex items-center justify-center shrink-0">
                      {billerIcon(
                        p.biller_code === 'ELECTROCO'
                          ? 'ELECTRICITY'
                          : p.biller_code === 'AQUACO'
                            ? 'WATER'
                            : p.biller_code === 'TOPUPNET'
                              ? 'MOBILE'
                              : 'INTERNET'
                      )}
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-[#0A1628] truncate">
                        {p.biller_name}
                      </div>
                      <div className="font-mono text-[11px] text-[#667085] truncate">
                        {p.reference_number} · {new Date(p.created_at).toLocaleDateString()}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <PaymentStatusBadge status={p.status} />
                    <span className="tabular-num text-xs font-extrabold text-[#0A1628] min-w-[78px] text-end">
                      {formatMoney(p.total_amount)} EGP
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Quick Profile / Use Cases Promo Footer */}
      <div className="nile-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-[#FAFBFD]">
        <div className="flex items-center gap-3">
          <UserCircle className="h-6 w-6 text-nile-600 shrink-0" />
          <div className="text-xs">
            <span className="font-bold text-[#0A1628]">
              {isAr ? 'عايز تختبر كل الـ 8 Hard Cases و 40 User Story؟' : 'Want to test all 8 Hard Cases & 40 SRS User Stories?'}
            </span>
            <span className="text-[#556275] ms-1.5">
              {isAr
                ? 'افتح مختبر حالات الاستخدام للتجربة الفورية.'
                : 'Jump into the interactive Use Cases & Lab workbench.'}
            </span>
          </div>
        </div>
        <button
          onClick={() => onNavigate('use-cases')}
          className="nile-btn-obsidian py-2 px-4 text-xs shrink-0"
        >
          {isAr ? 'افتح المختبر' : 'Open SRS Lab'}
          <ArrowIcon className="h-3.5 w-3.5" />
        </button>
      </div>

      <ReceiptDrawer
        receipt={selectedReceipt}
        onClose={() => setSelectedReceipt(null)}
        onDisputeCreated={loadData}
      />
    </div>
  );
};
