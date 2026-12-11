import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  Globe,
  Headphones,
  LogOut,
  Menu,
  Moon,
  Shield,
  Store,
  Sun,
  Wallet,
  X,
  ExternalLink,
  Copy,
  Check,
} from 'lucide-react';
import { api, ApiTraceEntry, HealthResponse, subscribeApiTraces } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { useTheme } from '../context/ThemeContext';
import { NileLogoMark } from './StatusBadges';

export type RouteKey = 'landing' | 'auth' | 'customer' | 'agent' | 'support' | 'admin';

interface AppShellProps {
  activeRoute: RouteKey;
  onNavigate: (route: RouteKey) => void;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({ activeRoute, onNavigate, children }) => {
  const { session, logout } = useAuth();
  const { locale, t, toggleLocale } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const [health, setHealth] = useState<HealthResponse | null>(null);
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

  const navItems: Array<{
    key: RouteKey;
    label: string;
    icon: React.ReactNode;
    visible: boolean;
  }> = [
    {
      key: 'landing',
      label: t.nav.overview,
      icon: <BookOpen className="h-4 w-4" />,
      visible: true,
    },
    {
      key: 'customer',
      label: t.nav.customer,
      icon: <Wallet className="h-4 w-4" />,
      visible: !!session && (session.role === 'CUSTOMER' || session.role === 'ADMIN'),
    },
    {
      key: 'agent',
      label: t.nav.agent,
      icon: <Store className="h-4 w-4" />,
      visible: !!session && (session.role === 'AGENT' || session.role === 'ADMIN'),
    },
    {
      key: 'support',
      label: t.nav.support,
      icon: <Headphones className="h-4 w-4" />,
      visible: !!session && (session.role === 'SUPPORT' || session.role === 'ADMIN'),
    },
    {
      key: 'admin',
      label: t.nav.admin,
      icon: <BarChart3 className="h-4 w-4" />,
      visible: !!session && session.role === 'ADMIN',
    },
  ];

  const latestTrace = traces[0];
  const isHealthy = health?.database === 'connected';

  const copyCorrelation = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedId(val);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleLogout = () => {
    logout();
    onNavigate('landing');
  };

  return (
    <div className="min-h-screen bg-[#F7F8FA] text-[#0A1628] flex">
      {/* Desktop Obsidian Navigation Rail */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col lg:fixed lg:inset-y-0 bg-obsidian-900 text-white border-e border-white/10 z-30">
        <div className="flex items-center gap-3 px-5 h-16 border-b border-white/10">
          <NileLogoMark className="h-8 w-8 shrink-0" />
          <div className="min-w-0">
            <div className="text-sm font-bold tracking-tight text-white">{t.brand.name}</div>
            <div className="text-[11px] text-[#98A6BA] truncate">{t.brand.subtitle}</div>
          </div>
        </div>

        <nav className="flex-1 px-3 py-5 space-y-1 overflow-y-auto">
          {navItems
            .filter((item) => item.visible)
            .map((item) => {
              const active = activeRoute === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => onNavigate(item.key)}
                  className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all ${
                    active
                      ? 'bg-nile-600 text-white shadow-sm'
                      : 'text-[#B5C1D2] hover:bg-white/5 hover:text-white'
                  }`}
                >
                  {item.icon}
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}

          <div className="pt-4 mt-4 border-t border-white/10">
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
          </div>
        </nav>

        {/* Session footer inside Obsidian Rail */}
        <div className="p-4 border-t border-white/10 bg-obsidian-950/60">
          {session ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white truncate">
                    {session.displayName || t.roles[session.role]}
                  </div>
                  <div className="text-[11px] text-[#8B9BB2] tabular-num truncate">
                    {session.phoneNumber}
                  </div>
                </div>
                <span className="shrink-0 rounded-md bg-brass-500/20 border border-brass-500/40 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#F1CC67]">
                  {session.role}
                </span>
              </div>
              <button
                onClick={handleLogout}
                className="w-full flex items-center justify-center gap-2 rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-xs font-semibold text-[#D6DFEC] hover:bg-white/10 transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" />
                {t.nav.signOut}
              </button>
            </div>
          ) : (
            <button
              onClick={() => onNavigate('auth')}
              className="w-full nile-btn-primary text-xs py-2"
            >
              {t.nav.signIn}
            </button>
          )}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-obsidian-950/60 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] bg-obsidian-900 text-white flex flex-col h-full shadow-2xl">
            <div className="flex items-center justify-between px-4 h-16 border-b border-white/10">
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
            <div className="p-3 space-y-1 flex-1">
              {navItems
                .filter((i) => i.visible)
                .map((item) => (
                  <button
                    key={item.key}
                    onClick={() => {
                      onNavigate(item.key);
                      setMobileMenuOpen(false);
                    }}
                    className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium ${
                      activeRoute === item.key
                        ? 'bg-nile-600 text-white'
                        : 'text-[#B5C1D2] hover:bg-white/5'
                    }`}
                  >
                    {item.icon}
                    {item.label}
                  </button>
                ))}
            </div>
            {session && (
              <div className="p-4 border-t border-white/10">
                <button
                  onClick={() => {
                    handleLogout();
                    setMobileMenuOpen(false);
                  }}
                  className="w-full flex items-center justify-center gap-2 rounded-lg border border-white/15 py-2 text-xs font-semibold text-white"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  {t.nav.signOut}
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 lg:ps-64">
        {/* Top Utility Header */}
        <header className="sticky top-0 z-20 h-16 bg-white/90 backdrop-blur-md border-b border-[#E4E8EE] px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E4E8EE] text-[#344054] hover:bg-[#F3F5F8]"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="inline-flex items-center gap-2 rounded-full border border-[#E4E8EE] bg-[#F7F8FA] px-3 py-1 text-xs font-medium text-[#344054]">
              <span
                className={`h-2 w-2 rounded-full ${
                  isHealthy ? 'bg-nile-500 animate-pulse' : 'bg-[#D92D20]'
                }`}
              />
              <span>{isHealthy ? t.nav.systemHealthy : t.nav.systemDegraded}</span>
              {health?.version && (
                <span className="hidden sm:inline font-mono text-[11px] text-[#667085]">
                  v{health.version}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Live API Security & Trace Inspector Toggle */}
            <button
              onClick={() => setTraceOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-[#DCE2EB] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#1D2939] hover:border-nile-600/40 hover:bg-nile-50/40 transition-colors"
              title="Inspect live X-Correlation-ID, latency, and security headers"
            >
              <Activity className="h-3.5 w-3.5 text-nile-600" />
              <span className="hidden sm:inline">{t.nav.apiTrace}</span>
              {latestTrace && (
                <span className="tabular-num rounded bg-white border border-[#E4E8EE] px-1.5 py-0.5 text-[10px] font-bold text-nile-700">
                  {latestTrace.latencyMs}ms
                </span>
              )}
            </button>

            {/* Dark / Light Theme Toggle */}
            <button
              onClick={toggleTheme}
              data-testid="theme-toggle"
              aria-label={theme === 'dark' ? t.nav.lightMode : t.nav.darkMode}
              title={theme === 'dark' ? t.nav.lightMode : t.nav.darkMode}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE2EB] bg-white px-3 py-1.5 text-xs font-bold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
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
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE2EB] bg-white px-3 py-1.5 text-xs font-bold text-[#0A1628] hover:bg-[#F3F5F8] transition-colors"
            >
              <Globe className="h-3.5 w-3.5 text-nile-600" />
              <span>{locale === 'en' ? 'عربي' : 'EN'}</span>
            </button>

            {!session && (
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
          {children}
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
                          X-Correlation-ID: <strong className="text-[#0A1628]">{tr.correlationId}</strong>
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
