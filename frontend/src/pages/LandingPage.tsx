import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  ArrowLeft,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  Globe,
  Headphones,
  Layers,
  Lock,
  Radio,
  ShieldCheck,
  Store,
  Wallet,
  Zap,
  Droplets,
  Smartphone,
  Wifi,
  BarChart3,
} from 'lucide-react';
import { api, BillerItem } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { RouteKey } from '../components/AppShell';
import { PaymentStatusBadge, ProtocolBadge } from '../components/StatusBadges';
import { cleanDisplayName, getInitials } from '../components/uiHelpers';

interface LandingPageProps {
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
}

const FSM_STATES: Array<{
  key: string;
  enDesc: string;
  arDesc: string;
}> = [
  {
    key: 'Initiated',
    enDesc: 'Payment intent registered under SHA-256 Idempotency-Key before fraud & balance evaluation.',
    arDesc: 'تسجيل نية الدفع تحت مفتاح منع التكرار SHA-256 قبل فحص الاحتيال والرصيد.',
  },
  {
    key: 'Validated',
    enDesc: 'Passed Chain of Responsibility checks: Account Active, KYC daily cap, amount bounds, velocity guard.',
    arDesc: 'اجتاز سلسلة فحص الاحتيال: الحساب نشط، الحد اليومي للتحقق، حدود المبلغ وحماية السرعة.',
  },
  {
    key: 'FundsHeld',
    enDesc: 'Atomic double-bucket hold placed under SELECT FOR UPDATE: AVAILABLE debited, HELD credited.',
    arDesc: 'حجز ذري للمبلغ تحت قفل الصفوف: خصم من المتاح وإضافة في رصيد المحجوز.',
  },
  {
    key: 'SentToBiller',
    enDesc: 'Dispatched via protocol adapter (REST v1/v2, SOAP XML, Async Webhook, or Batch CSV queue).',
    arDesc: 'إرسال الطلب لمحول الجهة المختار (REST v1/v2 أو SOAP XML أو Webhook أو دفعة CSV).',
  },
  {
    key: 'Completed',
    enDesc: 'Biller confirmed settlement: HELD captured, PayLink fee revenue & 40% agent commission booked.',
    arDesc: 'تأكيد الجهة: تحصيل الحجز وقيد إيراد الرسوم وعمولة الوكيل 40% وإرسال SMS/Push.',
  },
  {
    key: 'Failed',
    enDesc: 'Explicit biller refusal (e.g., overpay or invalid meter): triggers immediate atomic hold release.',
    arDesc: 'رفض صريح من الجهة (مثل دفع مبلغ أكبر من المستحق): يفعّل فك الحجز الفوري.',
  },
  {
    key: 'Refunded',
    enDesc: 'Hold released back to AVAILABLE bucket via paired immutable ledger entries with zero drift.',
    arDesc: 'إرجاع المبلغ للرصيد المتاح عبر قيود دفتر محاسبي مزدوجة غير قابلة للتعديل.',
  },
  {
    key: 'Unknown',
    enDesc: 'Biller timeout: NEVER auto-refunded. Funds stay safely HELD until re-query or nightly CSV settlement.',
    arDesc: 'انقطاع اتصال الجهة: لا يُرد المبلغ تلقائياً بل يبقى محجوزاً بأمان لحين التحقق أو التسوية.',
  },
];

function categoryIcon(category: string) {
  switch (category.toUpperCase()) {
    case 'ELECTRICITY':
      return <Zap className="h-5 w-5 text-brass-600" />;
    case 'WATER':
      return <Droplets className="h-5 w-5 text-[#0284C7]" />;
    case 'MOBILE':
      return <Smartphone className="h-5 w-5 text-nile-600" />;
    case 'INTERNET':
      return <Wifi className="h-5 w-5 text-[#4F46E5]" />;
    default:
      return <Layers className="h-5 w-5 text-[#475467]" />;
  }
}

export const LandingPage: React.FC<LandingPageProps> = ({ onNavigate }) => {
  const { locale, dir, t } = useI18n();
  const { session, profile } = useAuth();
  const isAr = locale === 'ar';
  const welcomeName = cleanDisplayName(
    profile?.full_name || session?.displayName,
    session?.email?.split('@')[0] || ''
  );
  const [billers, setBillers] = useState<BillerItem[]>([]);
  const [billerHealth, setBillerHealth] = useState<Record<string, string>>({});
  const [selectedState, setSelectedState] = useState<string>('FundsHeld');
  const [loadingCatalog, setLoadingCatalog] = useState(true);

  useEffect(() => {
    Promise.all([
      api.publicCatalog().catch(() => null),
      api.billersHealth().catch(() => null),
    ]).then(([cat, bh]) => {
      if (cat?.billers) setBillers(cat.billers);
      if (bh?.billers) setBillerHealth(bh.billers);
      setLoadingCatalog(false);
    });
  }, []);

  const ArrowIcon = dir === 'rtl' ? ArrowLeft : ArrowRight;
  const activeFsm = FSM_STATES.find((s) => s.key === selectedState) ?? FSM_STATES[2];

  const handleLaunchConsole = () => {
    if (!session) {
      onNavigate('auth');
      return;
    }
    const target: RouteKey =
      session.role === 'ADMIN'
        ? 'admin'
        : session.role === 'SUPPORT'
          ? 'support'
          : session.role === 'AGENT'
            ? 'agent'
            : 'dashboard';
    onNavigate(target);
  };

  return (
    <div className="space-y-12 pb-12">
      {/* Personalized Welcome Banner for Signed-In Users */}
      {session && welcomeName && (
        <section
          data-testid="home-welcome-banner"
          className="rounded-2xl bg-gradient-to-r from-[#0C1524] via-[#102038] to-[#0B4F3A] text-white px-5 py-4 sm:px-7 sm:py-5 shadow-elevated border border-white/10 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="h-11 w-11 rounded-xl bg-nile-600/35 border border-[#7CE5BE]/50 flex items-center justify-center text-sm font-extrabold text-[#9BF0D0] shrink-0">
              {getInitials(welcomeName)}
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base sm:text-lg font-extrabold tracking-tight text-white truncate">
                  {isAr ? `أهلاً بك، ${welcomeName}` : `Welcome, ${welcomeName}`}
                </h2>
                <span className="rounded-md bg-brass-500/25 border border-brass-500/50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#F1CC67]">
                  {session.role}
                </span>
              </div>
              <p className="text-xs text-[#C7D2E2] truncate mt-0.5">
                {profile?.email || session.email || session.phoneNumber} ·{' '}
                {isAr ? 'تم تسجيل دخولك بنجاح ومساحة عملك جاهزة.' : 'Signed in successfully — your workspace is ready.'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLaunchConsole}
            className="nile-btn-primary py-2 px-4 text-xs whitespace-nowrap shrink-0"
          >
            <span>
              {session.role === 'ADMIN'
                ? isAr
                  ? 'افتح لوحة الأدمن'
                  : 'Open Admin Command'
                : session.role === 'SUPPORT'
                  ? isAr
                    ? 'افتح لوحة الدعم'
                    : 'Open Support Ops'
                  : session.role === 'AGENT'
                    ? isAr
                      ? 'افتح نقطة البيع'
                      : 'Open Agent POS'
                    : isAr
                      ? 'افتح لوحة التحكم'
                      : 'Open My Dashboard'}
            </span>
            <ArrowIcon className="h-3.5 w-3.5" />
          </button>
        </section>
      )}

      {/* Editorial Commercial Hero */}
      <section className="relative overflow-hidden rounded-2xl border border-[#DCE3EC] bg-white shadow-card subtle-grid-bg">
        <div className="grid lg:grid-cols-12 gap-8 p-6 sm:p-10 lg:p-12 items-center">
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-nile-200 bg-nile-50 px-3.5 py-1 text-[11px] font-bold tracking-wider text-nile-700 uppercase">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>{t.landing.eyebrow}</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-extrabold tracking-tight text-[#0A1628] leading-[1.15]">
              {t.landing.heroTitle}
            </h1>

            <p className="text-base text-[#475467] leading-relaxed max-w-2xl">
              {t.landing.heroDesc}
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button onClick={handleLaunchConsole} className="nile-btn-primary px-5 py-3">
                <span>{session ? t.nav.openConsole : t.landing.ctaPrimary}</span>
                <ArrowIcon className="h-4 w-4" />
              </button>
              <button onClick={() => onNavigate('billers')} className="nile-btn-secondary px-5 py-3">
                <Globe className="h-4 w-4 text-nile-600" />
                <span>{t.landing.ctaSecondary}</span>
              </button>
              <button onClick={() => onNavigate('use-cases')} className="nile-btn-secondary px-5 py-3">
                <Layers className="h-4 w-4 text-brass-600" />
                <span>{locale === 'ar' ? 'مختبر الـ 40 حالة استخدام' : '40 Use Cases & Lab'}</span>
              </button>
            </div>
          </div>

          {/* Live Ledger Settlement Specimen Panel (Mercury / Stripe style) */}
          <div className="lg:col-span-5">
            <div className="rounded-xl bg-obsidian-900 text-white p-5 sm:p-6 shadow-elevated border border-white/10 space-y-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-3.5">
                <div>
                  <div className="text-[11px] font-mono uppercase tracking-wider text-[#98A6BA]">
                    Double-Bucket Ledger Engine
                  </div>
                  <div className="text-sm font-bold text-white mt-0.5">
                    PAY-EG-2026-88412 · ElectroCo
                  </div>
                </div>
                <span className="rounded-full bg-nile-600/25 border border-nile-500/40 px-2.5 py-0.5 text-[11px] font-semibold text-[#7CE5BE]">
                  0.00 EGP Drift
                </span>
              </div>

              <div className="space-y-2.5 text-xs">
                <div className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2.5 border border-white/5">
                  <div className="flex items-center gap-2.5">
                    <span className="rounded bg-[#1E2F47] px-1.5 py-0.5 font-mono text-[10px] text-[#B5C1D2]">
                      AVAILABLE
                    </span>
                    <span className="text-[#D6DFEC]">HOLD_DEBIT</span>
                  </div>
                  <span className="tabular-num font-bold text-[#FCA5A5]">-202.50 EGP</span>
                </div>

                <div className="flex items-center justify-between rounded-lg bg-white/5 px-3 py-2.5 border border-white/5">
                  <div className="flex items-center gap-2.5">
                    <span className="rounded bg-[#3A2F13] px-1.5 py-0.5 font-mono text-[10px] text-[#F1CC67]">
                      HELD
                    </span>
                    <span className="text-[#D6DFEC]">CAPTURE_HOLD</span>
                  </div>
                  <span className="tabular-num font-bold text-[#F1CC67]">±202.50 EGP</span>
                </div>

                <div className="flex items-center justify-between rounded-lg bg-nile-900/60 px-3 py-2.5 border border-nile-500/30">
                  <div className="flex items-center gap-2.5">
                    <span className="rounded bg-nile-600/40 px-1.5 py-0.5 font-mono text-[10px] text-[#9BF0D0]">
                      REVENUE
                    </span>
                    <span className="text-white font-medium">FEE_INCOME (60%) + AGENT (40%)</span>
                  </div>
                  <span className="tabular-num font-bold text-[#7CE5BE]">+2.50 EGP</span>
                </div>
              </div>

              <div className="pt-2 border-t border-white/10 flex items-center justify-between text-[11px] text-[#98A6BA] font-mono">
                <span>HMAC-SHA256 · Piasters (×100)</span>
                <span className="text-[#E8BD4B]">Immutable DB Trigger</span>
              </div>
            </div>
          </div>
        </div>

        {/* Architectural Verdict Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 border-t border-[#E4E8EE] bg-[#FAFBFD] divide-y sm:divide-y-0 sm:divide-x rtl:sm:divide-x-reverse divide-[#E4E8EE]">
          {[
            {
              label: t.landing.metric1Label,
              val: t.landing.metric1Val,
              sub: t.landing.metric1Sub,
            },
            {
              label: t.landing.metric2Label,
              val: t.landing.metric2Val,
              sub: t.landing.metric2Sub,
            },
            {
              label: t.landing.metric3Label,
              val: t.landing.metric3Val,
              sub: t.landing.metric3Sub,
            },
            {
              label: t.landing.metric4Label,
              val: t.landing.metric4Val,
              sub: t.landing.metric4Sub,
            },
          ].map((m) => (
            <div key={m.label} className="p-5">
              <div className="text-xs font-medium text-[#667085]">{m.label}</div>
              <div className="tabular-num text-base font-bold text-[#0A1628] mt-1">{m.val}</div>
              <div className="text-[11px] text-[#556275] mt-1">{m.sub}</div>
            </div>
          ))}
        </div>
      </section>

      {/* Interactive 8-State Payment Lifecycle Explorer */}
      <section className="nile-card p-6 sm:p-8 space-y-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="space-y-1.5 max-w-3xl">
            <h2 className="text-xl font-bold tracking-tight text-[#0A1628]">
              {t.landing.fsmHeading}
            </h2>
            <p className="text-sm text-[#556275]">{t.landing.fsmSub}</p>
          </div>
          <span className="text-xs font-mono text-[#667085]">
            GoF State Pattern · Click any state
          </span>
        </div>

        <div className="flex flex-wrap gap-2">
          {FSM_STATES.map((st, idx) => {
            const active = st.key === selectedState;
            return (
              <button
                key={st.key}
                onClick={() => setSelectedState(st.key)}
                className={`group flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-semibold transition-all ${
                  active
                    ? 'border-nile-600 bg-nile-50 text-nile-900 shadow-xs'
                    : 'border-[#E4E8EE] bg-white text-[#344054] hover:border-[#BCC7D6] hover:bg-[#F7F8FA]'
                }`}
              >
                <span className="tabular-num text-[10px] font-bold text-[#8A96A8]">
                  0{idx + 1}
                </span>
                <span>{st.key}</span>
              </button>
            );
          })}
        </div>

        <div className="rounded-xl border border-[#DCE3EC] bg-[#F8FAFC] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2.5">
              <PaymentStatusBadge status={activeFsm.key} />
              <span className="text-xs font-mono text-[#667085]">
                payment_state_transitions
              </span>
            </div>
            <p className="text-sm text-[#1D2939] font-medium">
              {locale === 'ar' ? activeFsm.arDesc : activeFsm.enDesc}
            </p>
          </div>
          <CheckCircle2 className="h-5 w-5 text-nile-600 shrink-0 hidden sm:block" />
        </div>
      </section>

      {/* Live Public Biller Catalog (/catalog JSON-LD) */}
      <section id="live-catalog" className="space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold tracking-tight text-[#0A1628]">
              {t.landing.catalogHeading}
            </h2>
            <p className="text-sm text-[#556275] mt-1">{t.landing.catalogSub}</p>
          </div>
          <div className="flex items-center gap-4">
            <button
              onClick={() => onNavigate('billers')}
              className="text-xs font-semibold text-nile-700 hover:underline"
            >
              {locale === 'ar' ? 'عرض الدليل الكامل ←' : 'Open Full Directory →'}
            </button>
            <a
              href="/catalog"
              target="_blank"
              rel="noreferrer"
              className="text-xs font-mono font-semibold text-[#667085] hover:text-nile-700 hover:underline"
            >
              GET /catalog (JSON-LD) ↗
            </a>
          </div>
        </div>

        {loadingCatalog ? (
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="nile-card p-5 h-44 animate-pulse bg-white" />
            ))}
          </div>
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {billers.map((b) => {
              const svc = b.services[0];
              const liveStatus = billerHealth[b.code] || 'up';
              return (
                <div key={b.id} className="nile-card-interactive p-5 flex flex-col justify-between gap-4">
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="h-10 w-10 rounded-lg border border-[#E4E8EE] bg-[#F7F8FA] flex items-center justify-center">
                        {categoryIcon(b.category)}
                      </div>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          liveStatus === 'up' || liveStatus === 'batch_ready'
                            ? 'bg-nile-50 text-nile-700 border border-nile-200'
                            : 'bg-[#FDF8EA] text-[#9A6E09] border border-[#F2DBA1]'
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            liveStatus === 'up' || liveStatus === 'batch_ready'
                              ? 'bg-nile-600'
                              : 'bg-brass-500'
                          }`}
                        />
                        {liveStatus}
                      </span>
                    </div>

                    <div>
                      <div className="text-sm font-bold text-[#0A1628]">{b.name}</div>
                      <div className="text-xs text-[#667085] mt-0.5">
                        {svc?.display_name ?? b.category}
                      </div>
                    </div>
                  </div>

                  <div className="space-y-2.5 pt-3 border-t border-[#EDF1F5]">
                    <ProtocolBadge protocol={b.protocol_type} version={b.active_api_version} />
                    {svc && (
                      <div className="flex items-center justify-between text-[11px] text-[#556275]">
                        <span>Range</span>
                        <span className="tabular-num font-semibold text-[#0A1628]">
                          {svc.min_amount} – {svc.max_amount} EGP
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Institutional Engineering Guarantees */}
      <section className="space-y-5">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#0A1628]">
            {t.landing.pillarsHeading}
          </h2>
          <p className="text-sm text-[#556275] mt-1">{t.landing.pillarsSub}</p>
        </div>

        <div className="grid md:grid-cols-2 gap-4">
          {[
            {
              icon: <Database className="h-5 w-5 text-nile-600" />,
              title: t.landing.pillar1Title,
              desc: t.landing.pillar1Desc,
            },
            {
              icon: <FileSpreadsheet className="h-5 w-5 text-brass-600" />,
              title: t.landing.pillar2Title,
              desc: t.landing.pillar2Desc,
            },
            {
              icon: <Lock className="h-5 w-5 text-[#0A1628]" />,
              title: t.landing.pillar3Title,
              desc: t.landing.pillar3Desc,
            },
            {
              icon: <Radio className="h-5 w-5 text-nile-600" />,
              title: t.landing.pillar4Title,
              desc: t.landing.pillar4Desc,
            },
          ].map((p) => (
            <div key={p.title} className="nile-card p-6 flex items-start gap-4">
              <div className="h-10 w-10 rounded-lg bg-[#F4F7FA] border border-[#E4E8EE] flex items-center justify-center shrink-0">
                {p.icon}
              </div>
              <div className="space-y-1.5">
                <h3 className="text-sm font-bold text-[#0A1628]">{p.title}</h3>
                <p className="text-xs leading-relaxed text-[#556275]">{p.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 4 Commercial Workspaces Showcase */}
      <section className="space-y-5">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#0A1628]">
            {t.landing.rolesHeading}
          </h2>
          <p className="text-sm text-[#556275] mt-1">{t.landing.rolesSub}</p>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            {
              icon: <Wallet className="h-5 w-5 text-nile-600" />,
              title: t.roles.CUSTOMER,
              desc: t.landing.roleCardCustomer,
              badge: 'CUSTOMER',
            },
            {
              icon: <Store className="h-5 w-5 text-brass-600" />,
              title: t.roles.AGENT,
              desc: t.landing.roleCardAgent,
              badge: 'AGENT POS',
            },
            {
              icon: <Headphones className="h-5 w-5 text-[#0369A1]" />,
              title: t.roles.SUPPORT,
              desc: t.landing.roleCardSupport,
              badge: 'SUPPORT',
            },
            {
              icon: <BarChart3 className="h-5 w-5 text-obsidian-900" />,
              title: t.roles.ADMIN,
              desc: t.landing.roleCardAdmin,
              badge: 'ADMIN',
            },
          ].map((card) => (
            <button
              key={card.badge}
              onClick={() => onNavigate('auth')}
              className="nile-card-interactive p-5 text-start flex flex-col justify-between gap-4 group"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="h-9 w-9 rounded-lg bg-[#F4F7FA] border border-[#E4E8EE] flex items-center justify-center">
                    {card.icon}
                  </div>
                  <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-[#667085] group-hover:text-nile-600">
                    {card.badge}
                  </span>
                </div>
                <div className="text-sm font-bold text-[#0A1628]">{card.title}</div>
                <p className="text-xs leading-relaxed text-[#556275]">{card.desc}</p>
              </div>
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-nile-700">
                <span>{t.nav.signIn}</span>
                <ArrowIcon className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
              </div>
            </button>
          ))}
        </div>
      </section>

      <footer className="pt-6 border-t border-[#E4E8EE] flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[#667085]">
        <span>{t.landing.footerTeam}</span>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px]">
          <a href="/docs" target="_blank" rel="noreferrer" className="hover:text-nile-700 hover:underline">
            /docs
          </a>
          <a href="/catalog" target="_blank" rel="noreferrer" className="hover:text-nile-700 hover:underline">
            /catalog
          </a>
          <a href="/sitemap.xml" target="_blank" rel="noreferrer" className="hover:text-nile-700 hover:underline">
            /sitemap.xml
          </a>
          <a href="/robots.txt" target="_blank" rel="noreferrer" className="hover:text-nile-700 hover:underline">
            /robots.txt
          </a>
        </div>
        <span className="font-mono">
          Mahmoud Hashim (20246155) · John Sameh (20246040) · Mohamed Tamer (20246094)
        </span>
      </footer>
    </div>
  );
};
