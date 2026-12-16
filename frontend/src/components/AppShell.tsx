import React, { useEffect, useState } from 'react';
import {
  Activity,
  Banknote,
  BarChart3,
  Bell,
  Building2,
  Check,
  Coins,
  Copy,
  CreditCard,
  ExternalLink,
  FileSpreadsheet,
  Flag,
  FlaskConical,
  GitCompare,
  Globe,
  Headphones,
  Home,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Receipt,
  Scale,
  ScrollText,
  Shield,
  Sliders,
  Store,
  Sun,
  UserCheck,
  UserCircle,
  Users,
  X,
  Zap,
} from 'lucide-react';
import { api, ApiTraceEntry, HealthResponse, subscribeApiTraces } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { useTheme } from '../context/ThemeContext';
import { NileLogoMark } from './StatusBadges';
import { getInitials } from './uiHelpers';

export type RouteKey =
  | 'landing'
  | 'billers'
  | 'use-cases'
  | 'auth'
  | 'dashboard'
  | 'pay'
  | 'cards'
  | 'transactions'
  | 'notifications'
  | 'profile'
  | 'agent'
  | 'agent-cash'
  | 'agent-commissions'
  | 'support'
  | 'support-accounts'
  | 'support-disputes'
  | 'support-discrepancies'
  | 'admin'
  | 'admin-billers'
  | 'admin-rules'
  | 'admin-settlement'
  | 'admin-agents'
  | 'admin-audit';

export const ROUTE_PATHS: Record<RouteKey, string> = {
  landing: '/',
  billers: '/billers',
  'use-cases': '/use-cases',
  auth: '/auth',
  dashboard: '/dashboard',
  pay: '/pay',
  cards: '/cards',
  transactions: '/transactions',
  notifications: '/notifications',
  profile: '/profile',
  agent: '/agent',
  'agent-cash': '/agent/cash',
  'agent-commissions': '/agent/commissions',
  support: '/support',
  'support-accounts': '/support/accounts',
  'support-disputes': '/support/disputes',
  'support-discrepancies': '/support/discrepancies',
  admin: '/admin',
  'admin-billers': '/admin/billers',
  'admin-rules': '/admin/rules',
  'admin-settlement': '/admin/settlement',
  'admin-agents': '/admin/agents',
  'admin-audit': '/admin/audit',
};

export function pathToRoute(pathname: string): RouteKey {
  const clean = pathname.replace(/\/+$/, '') || '/';
  const entry = (Object.entries(ROUTE_PATHS) as Array<[RouteKey, string]>).find(
    ([, path]) => path === clean
  );
  return entry ? entry[0] : 'landing';
}

export const PUBLIC_ROUTES = new Set<RouteKey>(['landing', 'billers', 'use-cases', 'auth']);

interface NavItem {
  key: RouteKey;
  label: string;
  icon: React.ReactNode;
  locked?: boolean;
  badge?: number;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

interface AppShellProps {
  activeRoute: RouteKey;
  onNavigate: (route: RouteKey, query?: Record<string, string>) => void;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({ activeRoute, onNavigate, children }) => {
  const { session, profile, logout } = useAuth();
  const { locale, t, toggleLocale } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [notifCount, setNotifCount] = useState<number>(0);
  const [traces, setTraces] = useState<ApiTraceEntry[]>([]);
  const [traceOpen, setTraceOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    const unsub = subscribeApiTraces(setTraces);
    api
      .health()
      .then(setHealth)
      .catch(() => setHealth(null));
    return unsub;
  }, []);

  useEffect(() => {
    if (!session) {
      setNotifCount(0);
      return;
    }
    api
      .listNotifications(session.accessToken, { limit: 25 })
      .then((res) => setNotifCount(res.count))
      .catch(() => setNotifCount(0));
  }, [session, activeRoute]);

  const role = session?.role;
  const isCustomer = role === 'CUSTOMER';
  const isAgent = role === 'AGENT';
  const isSupport = role === 'SUPPORT';
  const isAdmin = role === 'ADMIN';

  const navGroups: NavGroup[] = [
    {
      title: t.nav.groupDiscover,
      items: [
        { key: 'landing', label: t.nav.overview, icon: <Home className="h-4 w-4" /> },
        { key: 'billers', label: t.nav.billers, icon: <Building2 className="h-4 w-4" /> },
        { key: 'use-cases', label: t.nav.useCases, icon: <FlaskConical className="h-4 w-4" /> },
      ],
    },
  ];

  // Protected workspace pages appear ONLY after signing in, strictly scoped by RBAC role
  if (session && isCustomer) {
    navGroups.push({
      title: t.nav.groupWallet,
      items: [
        { key: 'dashboard', label: t.nav.dashboard, icon: <LayoutDashboard className="h-4 w-4" /> },
        { key: 'pay', label: t.nav.pay, icon: <Zap className="h-4 w-4" /> },
        { key: 'cards', label: t.nav.cards, icon: <CreditCard className="h-4 w-4" /> },
        { key: 'transactions', label: t.nav.transactions, icon: <Receipt className="h-4 w-4" /> },
      ],
    });
  }

  if (session && isAgent) {
    navGroups.push({
      title: t.nav.groupAgent,
      items: [
        { key: 'agent', label: t.nav.agent, icon: <Store className="h-4 w-4" /> },
        { key: 'agent-cash', label: t.nav.agentCash, icon: <Banknote className="h-4 w-4" /> },
        {
          key: 'agent-commissions',
          label: t.nav.agentCommissions,
          icon: <Coins className="h-4 w-4" />,
        },
        { key: 'cards', label: t.nav.cards, icon: <CreditCard className="h-4 w-4" /> },
        { key: 'transactions', label: t.nav.transactions, icon: <Receipt className="h-4 w-4" /> },
      ],
    });
  }

  if (session && isAdmin) {
    navGroups.push({
      title: t.nav.groupAdmin,
      items: [
        { key: 'admin', label: t.nav.admin, icon: <BarChart3 className="h-4 w-4" /> },
        {
          key: 'admin-billers',
          label: t.nav.adminBillers,
          icon: <GitCompare className="h-4 w-4" />,
        },
        { key: 'admin-rules', label: t.nav.adminRules, icon: <Sliders className="h-4 w-4" /> },
        {
          key: 'admin-settlement',
          label: t.nav.adminSettlement,
          icon: <FileSpreadsheet className="h-4 w-4" />,
        },
        {
          key: 'admin-agents',
          label: t.nav.adminAgents,
          icon: <UserCheck className="h-4 w-4" />,
        },
        { key: 'admin-audit', label: t.nav.adminAudit, icon: <ScrollText className="h-4 w-4" /> },
      ],
    });
  }

  if (session && (isSupport || isAdmin)) {
    navGroups.push({
      title: t.nav.groupSupport,
      items: [
        { key: 'support', label: t.nav.support, icon: <Headphones className="h-4 w-4" /> },
        {
          key: 'support-accounts',
          label: t.nav.supportAccounts,
          icon: <Users className="h-4 w-4" />,
        },
        {
          key: 'support-disputes',
          label: t.nav.supportDisputes,
          icon: <Flag className="h-4 w-4" />,
        },
        {
          key: 'support-discrepancies',
          label: t.nav.supportDiscrepancies,
          icon: <Scale className="h-4 w-4" />,
        },
      ],
    });
  }

  if (session) {
    navGroups.push({
      title: t.nav.groupAccount,
      items: [
        {
          key: 'notifications',
          label: t.nav.notifications,
          icon: <Bell className="h-4 w-4" />,
          badge: notifCount > 0 ? notifCount : undefined,
        },
        { key: 'profile', label: t.nav.profile, icon: <UserCircle className="h-4 w-4" /> },
      ],
    });
  }

  const latestTrace = traces[0];
  const isHealthy = health?.database === 'connected';
  const displayName = profile?.full_name || session?.displayName || (role ? t.roles[role] : '');

  const copyCorrelation = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedId(val);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleNavClick = (item: NavItem) => {
    if (item.locked && !session) {
      onNavigate('auth', { next: item.key });
    } else {
      onNavigate(item.key);
    }
    setMobileMenuOpen(false);
  };

  const handleLogout = () => {
    logout();
    onNavigate('landing');
    setMobileMenuOpen(false);
  };

  const renderNavGroups = () => (
    <div className="space-y-5">
      {navGroups.map((group) => (
        <div key={group.title} className="space-y-1">
          <div className="px-3.5 pb-1 text-[10px] font-bold uppercase tracking-widest text-[#70829C]">
            {group.title}
          </div>
          {group.items.map((item) => {
            const active = activeRoute === item.key;
            return (
              <button
                key={`${group.title}-${item.key}`}
                data-testid={`nav-${item.key}`}
                onClick={() => handleNavClick(item)}
                className={`w-full flex items-center justify-between gap-2 px-3.5 py-2 rounded-lg text-[13px] font-medium transition-colors duration-75 ${
                  active
                    ? 'bg-nile-600 text-white shadow-sm'
                    : item.locked
                      ? 'text-[#7F90A8] hover:bg-white/5 hover:text-[#CBD5E1]'
                      : 'text-[#B5C1D2] hover:bg-white/5 hover:text-white'
                }`}
              >
                <span className="flex items-center gap-3 min-w-0">
                  {item.icon}
                  <span className="truncate">{item.label}</span>
                </span>
                {item.badge !== undefined && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-num shrink-0 ${
                      active ? 'bg-white/20 text-white' : 'bg-nile-600/30 text-[#7CE5BE]'
                    }`}
                  >
                    {item.badge > 99 ? '99+' : item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      ))}

      {session && (
        <div className="pt-3 border-t border-white/10 space-y-1">
          <div className="px-3.5 pb-1 text-[10px] font-bold uppercase tracking-widest text-[#70829C]">
            {t.nav.groupDeveloper}
          </div>
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="w-full flex items-center justify-between px-3.5 py-2 rounded-lg text-xs font-medium text-[#8B9BB2] hover:bg-white/5 hover:text-white transition-colors"
          >
            <span className="flex items-center gap-2.5">
              <Shield className="h-3.5 w-3.5 text-brass-500" />
              {t.nav.docs}
            </span>
            <ExternalLink className="h-3 w-3 opacity-70" />
          </a>
          <a
            href="/catalog"
            target="_blank"
            rel="noreferrer"
            className="w-full flex items-center justify-between px-3.5 py-1.5 rounded-lg text-[11px] font-mono text-[#7F90A8] hover:bg-white/5 hover:text-white transition-colors"
          >
            <span>/catalog (JSON-LD)</span>
            <ExternalLink className="h-3 w-3 opacity-60" />
          </a>
        </div>
      )}
    </div>
  );

  const renderSessionFooter = () => (
    <div className="p-3.5 border-t border-white/10 bg-obsidian-950/70 shrink-0">
      {session ? (
        <div className="space-y-2.5">
          <button
            type="button"
            onClick={() => {
              onNavigate('profile');
              setMobileMenuOpen(false);
            }}
            className="w-full flex items-center gap-2.5 rounded-lg p-1.5 hover:bg-white/5 transition-colors text-start"
          >
            <div className="h-9 w-9 rounded-lg bg-nile-600/30 border border-nile-500/40 flex items-center justify-center text-xs font-extrabold text-[#7CE5BE] shrink-0">
              {getInitials(displayName)}
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-white truncate">{displayName}</div>
              <div className="text-[10px] text-[#8B9BB2] tabular-num truncate">
                {session.phoneNumber}
              </div>
            </div>
            <span className="shrink-0 rounded-md bg-brass-500/20 border border-brass-500/40 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-[#F1CC67]">
              {session.role}
            </span>
          </button>
          <button
            onClick={handleLogout}
            data-testid="logout-btn"
            className="w-full flex items-center justify-center gap-2 rounded-lg border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-semibold text-[#D6DFEC] hover:bg-white/10 transition-colors"
          >
            <LogOut className="h-3.5 w-3.5" />
            {t.nav.signOut}
          </button>
        </div>
      ) : (
        <button
          onClick={() => {
            onNavigate('auth');
            setMobileMenuOpen(false);
          }}
          className="w-full nile-btn-primary text-xs py-2.5"
        >
          {t.nav.signIn}
        </button>
      )}
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F7F8FA] text-[#0A1628] flex">
      {/* Desktop Obsidian Navigation Rail */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-obsidian-900 text-white border-e border-white/10 z-30">
        <button
          type="button"
          onClick={() =>
            onNavigate(
              !session
                ? 'landing'
                : role === 'ADMIN'
                  ? 'admin'
                  : role === 'SUPPORT'
                    ? 'support'
                    : role === 'AGENT'
                      ? 'agent'
                      : 'dashboard'
            )
          }
          className="flex items-center gap-3 px-5 h-16 border-b border-white/10 shrink-0 text-start hover:bg-white/[0.02] transition-colors"
        >
          <NileLogoMark className="h-8 w-8 shrink-0" />
          <div className="min-w-0">
            <div className="text-sm font-bold tracking-tight text-white">{t.brand.name}</div>
            <div className="text-[11px] text-[#98A6BA] truncate">{t.brand.subtitle}</div>
          </div>
        </button>

        <nav className="flex-1 px-3 py-4 overflow-y-auto">{renderNavGroups()}</nav>
        {renderSessionFooter()}
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-obsidian-950/60 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] bg-obsidian-900 text-white flex flex-col h-full shadow-2xl">
            <div className="flex items-center justify-between px-4 h-16 border-b border-white/10 shrink-0">
              <div className="flex items-center gap-2.5">
                <NileLogoMark className="h-7 w-7" />
                <span className="font-bold text-sm">{t.brand.name}</span>
              </div>
              <button
                onClick={() => setMobileMenuOpen(false)}
                className="p-1.5 rounded-lg text-[#B5C1D2] hover:bg-white/10"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="p-3 flex-1 overflow-y-auto">{renderNavGroups()}</div>
            {renderSessionFooter()}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 lg:ps-64">
        {/* Top Utility Header */}
        <header className="sticky top-0 z-20 h-16 bg-white/95 backdrop-blur-md border-b border-[#E4E8EE] px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E4E8EE] text-[#344054] hover:bg-[#F3F5F8]"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="inline-flex items-center gap-2 rounded-full border border-[#E4E8EE] bg-[#F7F8FA] px-3 py-1 text-xs font-medium text-[#344054] shrink-0">
              <span
                className={`h-2 w-2 rounded-full ${
                  isHealthy ? 'bg-nile-500 animate-pulse' : 'bg-[#D92D20]'
                }`}
              />
              <span>
                {isHealthy ? t.nav.systemHealthy : t.nav.systemDegraded}
              </span>
              {health?.version && (
                <span className="hidden sm:inline font-mono text-[11px] text-[#667085]">
                  v{health.version}
                </span>
              )}
            </div>
            <span className="hidden xl:inline-block font-mono text-[11px] text-[#8A96A8] truncate">
              {ROUTE_PATHS[activeRoute]}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* Live API Security & Trace Inspector Toggle */}
            <button
              onClick={() => setTraceOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-[#DCE2EB] bg-[#F8FAFC] px-2.5 sm:px-3 py-1.5 text-xs font-semibold text-[#1D2939] hover:border-nile-600/40 hover:bg-nile-50/40 transition-colors"
              title="Inspect live X-Correlation-ID, latency, and security headers"
            >
              <Activity className="h-3.5 w-3.5 text-nile-600" />
              <span className="hidden md:inline">{t.nav.apiTrace}</span>
              {latestTrace && (
                <span className="tabular-num rounded bg-white border border-[#E4E8EE] px-1.5 py-0.5 text-[10px] font-bold text-nile-700">
                  {latestTrace.latencyMs}ms
                </span>
              )}
            </button>

            {/* Notifications Bell */}
            {session && (
              <button
                onClick={() => onNavigate('notifications')}
                data-testid="header-notifications-btn"
                title={t.nav.notifications}
                aria-label={t.nav.notifications}
                className="relative inline-flex items-center justify-center rounded-lg border border-[#DCE2EB] bg-white p-1.5 sm:px-2.5 text-xs font-bold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
              >
                <Bell className="h-3.5 w-3.5" />
                {notifCount > 0 && (
                  <span className="ms-1.5 hidden sm:inline tabular-num rounded-full bg-nile-600 text-white px-1.5 py-0 text-[10px] leading-4">
                    {notifCount > 99 ? '99+' : notifCount}
                  </span>
                )}
              </button>
            )}

            {/* Dark / Light Theme Toggle */}
            <button
              onClick={toggleTheme}
              data-testid="theme-toggle"
              aria-label={theme === 'dark' ? t.nav.lightMode : t.nav.darkMode}
              title={theme === 'dark' ? t.nav.lightMode : t.nav.darkMode}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE2EB] bg-white px-2.5 sm:px-3 py-1.5 text-xs font-bold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
            >
              {theme === 'dark' ? (
                <Sun className="h-3.5 w-3.5 text-[#E8BD4B]" />
              ) : (
                <Moon className="h-3.5 w-3.5 text-obsidian-900" />
              )}
              <span className="hidden sm:inline">
                {theme === 'dark' ? t.nav.lightMode : t.nav.darkMode}
              </span>
            </button>

            {/* Bilingual AR/EN Toggle */}
            <button
              onClick={toggleLocale}
              data-testid="locale-toggle"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE2EB] bg-white px-2.5 sm:px-3 py-1.5 text-xs font-bold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
            >
              <Globe className="h-3.5 w-3.5 text-nile-600" />
              <span>{locale === 'en' ? 'عربي' : 'EN'}</span>
            </button>

            {session ? (
              <button
                onClick={() => onNavigate('profile')}
                data-testid="header-profile-btn"
                className="hidden sm:inline-flex items-center gap-2 rounded-lg border border-[#DCE2EB] bg-white ps-1.5 pe-2.5 py-1 text-xs font-semibold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
              >
                <span className="h-6 w-6 rounded-md bg-nile-600 text-white flex items-center justify-center text-[10px] font-extrabold">
                  {getInitials(displayName)}
                </span>
                <span className="max-w-[110px] truncate hidden md:inline">{displayName}</span>
              </button>
            ) : (
              <button
                onClick={() => onNavigate('auth')}
                className="nile-btn-primary py-1.5 px-3.5 text-xs"
              >
                {t.nav.signIn}
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          <div key={activeRoute} className="page-enter">
            {children}
          </div>
        </main>
      </div>

      {/* Live API Telemetry & Security Trace Slide-Over Drawer */}
      {traceOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-obsidian-950/40 backdrop-blur-[1px]"
            onClick={() => setTraceOpen(false)}
          />
          <div className="relative w-full max-w-lg bg-white h-full shadow-2xl border-s border-[#E4E8EE] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-[#E4E8EE] bg-obsidian-900 text-white">
              <div className="flex items-center gap-2.5">
                <Activity className="h-4 w-4 text-[#E8BD4B]" />
                <div>
                  <h3 className="text-sm font-bold">{t.nav.apiTrace}</h3>
                  <p className="text-[11px] text-[#98A6BA]">
                    Live X-Correlation-ID · X-Robots-Tag · Latency Telemetry
                  </p>
                </div>
              </div>
              <button
                onClick={() => setTraceOpen(false)}
                className="p-1.5 rounded-lg text-[#B5C1D2] hover:bg-white/10"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#F7F8FA]">
              {traces.length === 0 ? (
                <div className="nile-card p-6 text-center text-xs text-[#667085]">
                  {t.common.noTraceYet}
                </div>
              ) : (
                traces.map((tr) => (
                  <div key={tr.id} className="nile-card p-3.5 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="rounded bg-obsidian-900 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                          {tr.method}
                        </span>
                        <span className="font-mono text-[#0A1628] truncate font-medium">
                          {tr.path}
                        </span>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                          tr.status < 300
                            ? 'bg-[#ECF7F3] text-[#08573E]'
                            : tr.status < 500
                              ? 'bg-[#FDF8EA] text-[#9A6E09]'
                              : 'bg-[#FEF3F2] text-[#B42318]'
                        }`}
                      >
                        {tr.status}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#556275]">
                      <span className="tabular-num">
                        {t.common.latency}: <strong className="text-[#0A1628]">{tr.latencyMs}ms</strong>
                      </span>
                      <span className="tabular-num">{tr.timestamp}</span>
                      {tr.robotsTag && (
                        <span className="rounded bg-[#F2F4F7] px-1.5 py-0.5 font-mono text-[10px] text-[#475467]">
                          X-Robots-Tag: {tr.robotsTag}
                        </span>
                      )}
                      {tr.etag && (
                        <span className="rounded bg-nile-50 px-1.5 py-0.5 font-mono text-[10px] text-nile-700">
                          ETag: {tr.etag}
                        </span>
                      )}
                    </div>

                    {tr.correlationId && (
                      <div className="flex items-center justify-between gap-2 rounded-md bg-[#F7F8FA] border border-[#E4E8EE] px-2.5 py-1.5">
                        <span className="font-mono text-[10px] text-[#475467] truncate">
                          X-Correlation-ID:{' '}
                          <strong className="text-[#0A1628]">{tr.correlationId}</strong>
                        </span>
                        <button
                          onClick={() => copyCorrelation(tr.correlationId!)}
                          className="shrink-0 text-[#667085] hover:text-nile-600"
                          title={t.common.copy}
                        >
                          {copiedId === tr.correlationId ? (
                            <Check className="h-3.5 w-3.5 text-nile-600" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )}
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
