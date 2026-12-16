import React, { useCallback, useEffect, useState } from 'react';
import {
  AppShell,
  pathToRoute,
  PUBLIC_ROUTES,
  ROUTE_PATHS,
  RouteKey,
} from './components/AppShell';
import { AuthProvider, useAuth } from './context/AuthContext';
import { I18nProvider } from './context/I18nContext';
import { ThemeProvider } from './context/ThemeContext';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { AgentPosPage } from './pages/AgentPosPage';
import { AuthPage } from './pages/AuthPage';
import { BillerDirectoryPage } from './pages/BillerDirectoryPage';
import { CardsWalletPage } from './pages/CardsWalletPage';
import { DashboardPage } from './pages/DashboardPage';
import { LandingPage } from './pages/LandingPage';
import { NotificationsPage } from './pages/NotificationsPage';
import { PayBillsPage } from './pages/PayBillsPage';
import { ProfilePage } from './pages/ProfilePage';
import { SupportConsolePage } from './pages/SupportConsolePage';
import { TransactionsPage } from './pages/TransactionsPage';
import { UseCasesLabPage } from './pages/UseCasesLabPage';

function readLocation(): { route: RouteKey; params: Record<string, string> } {
  const route = pathToRoute(window.location.pathname);
  const sp = new URLSearchParams(window.location.search);
  const params: Record<string, string> = {};
  sp.forEach((v, k) => {
    params[k] = v;
  });
  return { route, params };
}

const PayLinkRouter: React.FC = () => {
  const { session, logout } = useAuth();
  const [loc, setLoc] = useState<{ route: RouteKey; params: Record<string, string> }>(() =>
    readLocation()
  );

  useEffect(() => {
    const onPop = () => setLoc(readLocation());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const navigate = useCallback((next: RouteKey, query?: Record<string, string>) => {
    const basePath = ROUTE_PATHS[next] ?? '/';
    const sp = new URLSearchParams();
    if (query) {
      Object.entries(query).forEach(([k, v]) => {
        if (v) sp.set(k, v);
      });
    }
    const qs = sp.toString();
    const url = qs ? `${basePath}?${qs}` : basePath;
    if (window.location.pathname + window.location.search !== url) {
      window.history.pushState({}, '', url);
    }
    setLoc({ route: next, params: query ?? {} });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  // Guard protected workspaces if user logs out or visits URL directly
  useEffect(() => {
    if (!session && !PUBLIC_ROUTES.has(loc.route)) {
      navigate('auth', { next: loc.route });
    }
  }, [session, loc.route, navigate]);

  const requireRole = (
    node: React.ReactNode,
    allowedRoles?: Array<'CUSTOMER' | 'AGENT' | 'SUPPORT' | 'ADMIN'>
  ) => {
    if (!session) {
      return <AuthPage onNavigate={navigate} nextRoute={loc.route} />;
    }
    if (allowedRoles && !allowedRoles.includes(session.role)) {
      const homeForRole: RouteKey =
        session.role === 'ADMIN'
          ? 'admin'
          : session.role === 'SUPPORT'
            ? 'support'
            : session.role === 'AGENT'
              ? 'agent'
              : 'dashboard';
      return (
        <div className="max-w-lg mx-auto my-12 nile-card p-8 text-center space-y-4 border-t-4 border-t-[#B42318]">
          <div className="font-mono text-xs font-bold uppercase tracking-widest text-[#B42318]">
            HTTP 403 · Access Restricted
          </div>
          <h1 className="text-xl font-extrabold text-[#0A1628]">
            Authorized Role Required
          </h1>
          <p className="text-xs text-[#556275] leading-relaxed">
            You are signed in as <strong className="font-mono">{session.role}</strong>. This
            section requires <strong className="font-mono">{allowedRoles.join(' / ')}</strong>{' '}
            credentials.
          </p>
          <div className="flex flex-wrap justify-center gap-2.5 pt-2">
            <button
              onClick={() => navigate(homeForRole)}
              className="nile-btn-primary py-2 px-4 text-xs"
            >
              Go to My Workspace
            </button>
            <button
              onClick={() => {
                logout();
                navigate('auth', { next: loc.route });
              }}
              className="nile-btn-secondary py-2 px-4 text-xs"
            >
              Sign In with Another Account
            </button>
          </div>
        </div>
      );
    }
    return node;
  };

  const renderPage = () => {
    switch (loc.route) {
      case 'auth':
        return (
          <AuthPage
            onNavigate={navigate}
            nextRoute={(loc.params.next as RouteKey | undefined) || undefined}
          />
        );
      case 'billers':
        return <BillerDirectoryPage onNavigate={navigate} />;
      case 'use-cases':
        return <UseCasesLabPage onNavigate={navigate} />;
      case 'dashboard':
        return requireRole(<DashboardPage onNavigate={navigate} />, ['CUSTOMER', 'ADMIN']);
      case 'pay':
        return requireRole(
          <PayBillsPage
            onNavigate={navigate}
            initialBiller={loc.params.biller}
            initialPreset={loc.params.preset}
            initialMeterId={loc.params.meter}
          />,
          ['CUSTOMER', 'AGENT', 'ADMIN']
        );
      case 'cards':
        return requireRole(
          <CardsWalletPage
            onNavigate={navigate}
            returnTo={(loc.params.return as RouteKey | undefined) || undefined}
          />,
          ['CUSTOMER', 'AGENT', 'ADMIN']
        );
      case 'transactions':
        return requireRole(<TransactionsPage />);
      case 'notifications':
        return requireRole(<NotificationsPage />);
      case 'profile':
        return requireRole(<ProfilePage onNavigate={navigate} />);
      case 'agent':
        return requireRole(<AgentPosPage section="assisted" />, ['AGENT', 'ADMIN']);
      case 'agent-cash':
        return requireRole(<AgentPosPage section="cash" />, ['AGENT', 'ADMIN']);
      case 'agent-commissions':
        return requireRole(<AgentPosPage section="commissions" />, ['AGENT', 'ADMIN']);
      case 'support':
        return requireRole(<SupportConsolePage section="forensics" />, ['SUPPORT', 'ADMIN']);
      case 'support-accounts':
        return requireRole(<SupportConsolePage section="accounts" />, ['SUPPORT', 'ADMIN']);
      case 'support-disputes':
        return requireRole(<SupportConsolePage section="refunds" />, ['SUPPORT', 'ADMIN']);
      case 'support-discrepancies':
        return requireRole(<SupportConsolePage section="discrepancies" />, ['SUPPORT', 'ADMIN']);
      case 'admin':
        return requireRole(<AdminDashboardPage section="overview" />, ['ADMIN']);
      case 'admin-billers':
        return requireRole(<AdminDashboardPage section="billers" />, ['ADMIN']);
      case 'admin-rules':
        return requireRole(<AdminDashboardPage section="rules" />, ['ADMIN']);
      case 'admin-settlement':
        return requireRole(<AdminDashboardPage section="recon" />, ['ADMIN']);
      case 'admin-agents':
        return requireRole(<AdminDashboardPage section="agents" />, ['ADMIN']);
      case 'admin-audit':
        return requireRole(<AdminDashboardPage section="audit" />, ['ADMIN']);
      case 'landing':
      default:
        return <LandingPage onNavigate={navigate} />;
    }
  };

  return (
    <AppShell activeRoute={loc.route} onNavigate={navigate}>
      {renderPage()}
    </AppShell>
  );
};

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <I18nProvider>
        <AuthProvider>
          <PayLinkRouter />
        </AuthProvider>
      </I18nProvider>
    </ThemeProvider>
  );
};

export default App;
