import { useState, useEffect } from 'react';
import { useAuth } from './hooks/useAuth';
import { useWebSocket } from './hooks/useWebSocket';
import Login from './components/Login';
import Layout from './components/Layout';
import LiveFeed from './components/LiveFeed';
import LogSearch from './components/LogSearch';
import Stats from './components/Stats';
import ClusterStatus from './components/ClusterStatus';
import AuditTrail from './components/AuditTrail';

const DEFAULT_VIEW = {
  admin: 'live',
  analyst: 'live',
  agent: 'cluster',
};

export default function App() {
  const { user, login, logout, loading, error, isAuthenticated } = useAuth();
  const [activeView, setActiveView] = useState('live');

  // Postavi defaultni view za trenutnu rolu
  useEffect(() => {
    if (user?.role) setActiveView(DEFAULT_VIEW[user.role] || 'cluster');
  }, [user?.role]);

  if (!isAuthenticated) {
    return <Login onLogin={login} loading={loading} error={error} />;
  }

  return <AuthenticatedApp user={user} logout={logout} activeView={activeView} setActiveView={setActiveView} />;
}

// WebSocket je ovde da buffer ostane dok korisnik prebacuje tabove.
// Agenti nemaju pristup stream-u pa za njih ni ne otvaramo konekciju.
function AuthenticatedApp({ user, logout, activeView, setActiveView }) {
  const token = localStorage.getItem('distlog_token');
  const wsToken = (user?.role === 'admin' || user?.role === 'analyst') ? token : null;
  const liveStream = useWebSocket(wsToken);

  const view = (() => {
    switch (activeView) {
      case 'live':    return <LiveFeed stream={liveStream} />;
      case 'search':  return <LogSearch />;
      case 'stats':   return <Stats />;
      case 'cluster': return <ClusterStatus />;
      case 'audit':   return <AuditTrail />;
      default:        return <ClusterStatus />;
    }
  })();

  // Agenti imaju samo ingest dozvolu; dashboard bi inace pokazivao samo 403 greske.
  if (user?.role === 'agent') {
    return (
      <Layout
        user={user}
        onLogout={logout}
        activeView={activeView}
        onNavigate={setActiveView}
        liveCount={0}
        liveConnected={false}
      >
        <AgentNotice user={user} />
      </Layout>
    );
  }

  return (
    <Layout
      user={user}
      onLogout={logout}
      activeView={activeView}
      onNavigate={setActiveView}
      liveCount={liveStream.messages.length}
      liveConnected={liveStream.connected}
    >
      {view}
    </Layout>
  );
}

function AgentNotice({ user }) {
  return (
    <div className="max-w-2xl mx-auto mt-12 p-6 rounded-xl bg-[var(--bg-card)] border border-amber-500/30">
      <div className="flex items-start gap-4">
        <div className="w-10 h-10 rounded-full flex items-center justify-center bg-amber-500/15 border border-amber-500/40 flex-shrink-0">
          <svg viewBox="0 0 24 24" fill="none" stroke="#fbbf24" strokeWidth="2" className="w-5 h-5">
            <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
            <line x1="12" y1="9" x2="12" y2="13" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
        </div>
        <div className="flex-1">
          <h3 className="text-lg font-semibold text-[var(--text-primary)] mb-1">
            Agent rola nema pristup dashboardu
          </h3>
          <p className="text-sm text-[var(--text-secondary)] mb-4 leading-relaxed">
            Korisnik <span className="font-mono text-amber-300">{user.username}</span> je agent.
            Agent rola moze samo da koristi <span className="font-mono">POST /logs</span> endpoint
            za slanje logova na klaster. Sve query operacije (Live Feed, Search, Stats, Audit)
            vracaju HTTP 403 Forbidden.
          </p>
          <div className="p-3 rounded-lg bg-[var(--bg-input)] border border-[var(--border)] text-xs font-mono text-[var(--text-secondary)] space-y-1">
            <p><span className="text-amber-300">role=agent</span> dozvoljeno:</p>
            <p className="ml-4">POST /logs (ingest)</p>
            <p className="text-red-400 mt-2">role=agent zabranjeno:</p>
            <p className="ml-4 text-red-400">GET /logs, /logs/stats, WS /logs/stream, /admin/*</p>
          </div>
          <p className="text-xs text-[var(--text-secondary)] mt-3">
            Da vidis dashboard, izloguj se i prijavi kao{' '}
            <span className="font-mono text-emerald-300">analyst</span> ili{' '}
            <span className="font-mono text-indigo-300">admin</span>.
          </p>
        </div>
      </div>
    </div>
  );
}
