import { useState, useEffect } from 'react';

const ICONS = {
  live: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-[18px] h-[18px]">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  ),
  search: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-[18px] h-[18px]">
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  ),
  stats: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-[18px] h-[18px]">
      <line x1="18" y1="20" x2="18" y2="10" />
      <line x1="12" y1="20" x2="12" y2="4" />
      <line x1="6" y1="20" x2="6" y2="14" />
    </svg>
  ),
  cluster: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-[18px] h-[18px]">
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  ),
  collapse: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-4 h-4">
      <polyline points="15 18 9 12 15 6" />
    </svg>
  ),
  expand: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-4 h-4">
      <polyline points="9 18 15 12 9 6" />
    </svg>
  ),
  logout: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-4 h-4">
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <polyline points="16 17 21 12 16 7" />
      <line x1="21" y1="12" x2="9" y2="12" />
    </svg>
  ),
  audit: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-[18px] h-[18px]">
      <path d="M9 11l3 3L22 4" />
      <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
    </svg>
  ),
};

const ROLE_BADGE = {
  admin:   'bg-indigo-500/15 text-indigo-300 border-indigo-500/40',
  analyst: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  agent:   'bg-amber-500/15 text-amber-300 border-amber-500/40',
};

// roles=null znaci dostupno svim ulogovanim korisnicima
const NAV_ITEMS = [
  { key: 'live',    label: 'Live Feed',      icon: ICONS.live,    roles: ['admin', 'analyst'] },
  { key: 'search',  label: 'Log Search',     icon: ICONS.search,  roles: ['admin', 'analyst'] },
  { key: 'stats',   label: 'Statistics',     icon: ICONS.stats,   roles: ['admin', 'analyst'] },
  { key: 'cluster', label: 'Cluster Status', icon: ICONS.cluster, roles: null },
  { key: 'audit',   label: 'Audit Trail',    icon: ICONS.audit,   roles: ['admin'] },
];

export default function Layout({ user, onLogout, activeView, onNavigate, children, liveCount = 0, liveConnected = false }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);

  // Cmd/Ctrl + B prebacuje sidebar
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        setSidebarOpen((s) => !s);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const activeLabel = NAV_ITEMS.find((n) => n.key === activeView)?.label || 'Dashboard';

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--bg-primary)]">
      {/* Lijevi sidebar sa navigacijom */}
      <aside
        className={`flex flex-col transition-[width] duration-200 ease-out border-r border-[var(--border)] bg-[var(--bg-secondary)] ${sidebarOpen ? 'w-60' : 'w-16'}`}
      >
        {/* Logo */}
        <div className="flex items-center gap-3 px-4 h-16 border-b border-[var(--border)]">
          <div className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20">
            <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="w-4 h-4">
              <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
            </svg>
          </div>
          {sidebarOpen && (
            <div className="overflow-hidden">
              <p className="text-base font-bold leading-tight text-[var(--text-primary)]">DistLog</p>
              <p className="text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">Cluster Console</p>
            </div>
          )}
        </div>

        {/* Navigacija po roli */}
        <nav className="flex-1 py-4 px-2 space-y-1">
          {NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(user?.role)).map((item) => {
            const isActive = activeView === item.key;
            return (
              <button
                key={item.key}
                onClick={() => onNavigate(item.key)}
                title={!sidebarOpen ? item.label : undefined}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors duration-150 ${
                  isActive
                    ? 'bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 shadow-inner'
                    : 'text-[var(--text-secondary)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)] border border-transparent'
                }`}
              >
                <span className="flex-shrink-0 relative">
                  {item.icon}
                  {item.key === 'live' && liveConnected && !isActive && sidebarOpen && (
                    <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                  )}
                </span>
                {sidebarOpen && <span className="whitespace-nowrap flex-1 text-left">{item.label}</span>}
                {sidebarOpen && item.key === 'live' && liveCount > 0 && (
                  <span className={`text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded ${isActive ? 'bg-indigo-400/30 text-indigo-100' : 'bg-[var(--bg-input)] text-[var(--text-secondary)]'} tabular-nums`}>
                    {liveCount > 999 ? '999+' : liveCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Collapse/expand dugme */}
        <button
          onClick={() => setSidebarOpen(!sidebarOpen)}
          title="Toggle sidebar (⌘B)"
          className="mx-2 mb-4 py-2 px-3 rounded-lg text-xs flex items-center justify-center gap-2 transition-colors hover:bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border)]"
        >
          {sidebarOpen ? ICONS.collapse : ICONS.expand}
          {sidebarOpen && <span>Collapse</span>}
        </button>
      </aside>

      {/* Glavni sadrzaj */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header sa info o korisniku i logout */}
        <header className="flex items-center justify-between px-6 h-16 flex-shrink-0 bg-[var(--bg-secondary)] border-b border-[var(--border)]">
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">{activeLabel}</h2>
            <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] px-2 py-0.5 rounded-full bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border)]">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              cluster online
            </span>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
              <div className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold text-white bg-gradient-to-br from-indigo-500 to-violet-600">
                {user?.username?.[0]?.toUpperCase() || '?'}
              </div>
              <div className="hidden sm:block leading-tight">
                <p className="text-xs font-medium text-[var(--text-primary)]">{user?.username}</p>
                <span className={`inline-block text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded border ${ROLE_BADGE[user?.role] || 'bg-gray-500/15 text-gray-300 border-gray-500/40'}`}>
                  {user?.role}
                </span>
              </div>
            </div>
            <button
              onClick={onLogout}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30"
            >
              {ICONS.logout}
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </header>

        {/* Trenutni view */}
        <main className="flex-1 overflow-y-auto p-6">{children}</main>
      </div>
    </div>
  );
}
