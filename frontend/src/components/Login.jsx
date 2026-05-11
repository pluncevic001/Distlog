import { useState } from 'react';

const DEMO_ACCOUNTS = [
  {
    role: 'admin',
    username: 'admin',
    password: 'admin123',
    accent: 'text-indigo-300 bg-indigo-500/15 border-indigo-500/30 hover:bg-indigo-500/25',
    description: 'Sve - Live Feed, Search, Stats, Cluster, Audit Trail, Users',
  },
  {
    role: 'analyst',
    username: 'analyst',
    password: 'analyst123',
    accent: 'text-emerald-300 bg-emerald-500/15 border-emerald-500/30 hover:bg-emerald-500/25',
    description: 'Live Feed, Search, Stats, Cluster (bez Audit i Users)',
  },
  {
    role: 'agent',
    username: 'agent-01',
    password: 'agent-secret',
    accent: 'text-amber-300 bg-amber-500/15 border-amber-500/30 hover:bg-amber-500/25',
    description: 'Samo ingest API - dashboard ne radi (ocekivano: 403 na sve query-je)',
  },
];

export default function Login({ onLogin, loading, error }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showHint, setShowHint] = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    onLogin(username, password);
  };

  const fillCreds = (acc) => {
    setUsername(acc.username);
    setPassword(acc.password);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg-primary)] relative overflow-hidden p-4">
      <div className="absolute -top-32 -left-32 w-96 h-96 rounded-full bg-indigo-500/10 blur-3xl pointer-events-none" />
      <div className="absolute -bottom-32 -right-32 w-96 h-96 rounded-full bg-violet-500/10 blur-3xl pointer-events-none" />

      <div className="relative w-full max-w-md p-8 rounded-2xl shadow-2xl bg-[var(--bg-card)] border border-[var(--border)]">
        <div className="text-center mb-8">
          <div className="inline-flex items-center gap-3 mb-3">
            <div className="w-12 h-12 rounded-2xl flex items-center justify-center bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/30">
              <svg viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="w-6 h-6">
                <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
              </svg>
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-[var(--text-primary)]">DistLog</h1>
          </div>
          <p className="text-sm text-[var(--text-secondary)]">Distributed Log Cluster Console</p>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg text-sm text-red-300 border border-red-500/30 bg-red-500/10 flex items-start gap-2">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4 mt-0.5 flex-shrink-0">
              <circle cx="12" cy="12" r="10" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider mb-1.5 text-[var(--text-secondary)]">Username</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-4 py-2.5 rounded-lg text-sm outline-none transition-all focus:ring-2 focus:ring-indigo-500/50 bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]"
              placeholder="admin"
              autoComplete="username"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider mb-1.5 text-[var(--text-secondary)]">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-4 py-2.5 rounded-lg text-sm outline-none transition-all focus:ring-2 focus:ring-indigo-500/50 bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] placeholder:text-[var(--text-secondary)]"
              placeholder="••••••••"
              autoComplete="current-password"
              required
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 mt-2 rounded-lg text-sm font-semibold text-white transition-all hover:opacity-90 disabled:opacity-50 bg-gradient-to-r from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20"
          >
            {loading ? 'Signing in…' : 'Sign In'}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-[var(--border)]">
          <button
            onClick={() => setShowHint((s) => !s)}
            className="text-xs text-[var(--text-secondary)] hover:text-indigo-400 transition-colors"
          >
            {showHint ? 'v' : '>'} Demo credentials (3 role)
          </button>
          {showHint && (
            <div className="mt-3 space-y-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <div
                  key={acc.role}
                  className="p-3 rounded-lg bg-[var(--bg-input)] border border-[var(--border)]"
                >
                  <div className="flex items-start justify-between gap-3 mb-1.5">
                    <div className="text-xs font-mono leading-snug text-[var(--text-secondary)] flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className={`text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded border ${acc.accent}`}>
                          {acc.role}
                        </span>
                        <span className="text-[var(--text-primary)] font-semibold">{acc.username}</span>
                        <span className="text-[var(--text-secondary)] opacity-70">/</span>
                        <span className="text-[var(--text-primary)]">{acc.password}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => fillCreds(acc)}
                      className={`text-[11px] px-2 py-1 rounded border transition-colors flex-shrink-0 ${acc.accent}`}
                    >
                      Use
                    </button>
                  </div>
                  <p className="text-[11px] text-[var(--text-secondary)] leading-snug">
                    {acc.description}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
