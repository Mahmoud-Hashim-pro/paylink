import React, { useEffect, useState } from 'react';
import { AppShell, RouteKey } from './components/AppShell';
import { AuthProvider, useAuth } from './context/AuthContext';
import { I18nProvider } from './context/I18nContext';
import { ThemeProvider } from './context/ThemeContext';
import { AdminDashboardPage } from './pages/AdminDashboardPage';
import { AgentPosPage } from './pages/AgentPosPage';
import { AuthPage } from './pages/AuthPage';
import { CustomerWorkspacePage } from './pages/CustomerWorkspacePage';
import { LandingPage } from './pages/LandingPage';
import { SupportConsolePage } from './pages/SupportConsolePage';

const PayLinkRouter: React.FC = () => {
  const { session } = useAuth();
  const [route, setRoute] = useState<RouteKey>('landing');

  // Guard protected workspaces if user logs out
  useEffect(() => {
    if (!session && route !== 'landing' && route !== 'auth') {
      setRoute('auth');
    }
  }, [session, route]);

  const navigate = (next: RouteKey) => {
    setRoute(next);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const renderPage = () => {
    switch (route) {
      case 'auth':
        return <AuthPage onNavigate={navigate} />;
      case 'customer':
        return session ? <CustomerWorkspacePage /> : <AuthPage onNavigate={navigate} />;
      case 'agent':
        return session ? <AgentPosPage /> : <AuthPage onNavigate={navigate} />;
      case 'support':
        return session ? <SupportConsolePage /> : <AuthPage onNavigate={navigate} />;
      case 'admin':
        return session ? <AdminDashboardPage /> : <AuthPage onNavigate={navigate} />;
      case 'landing':
      default:
        return <LandingPage onNavigate={navigate} />;
    }
  };

  return (
    <AppShell activeRoute={route} onNavigate={navigate}>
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
