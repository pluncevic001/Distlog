import { useState, useMemo, useRef } from 'react';

const LEVELS = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'];

const LEVEL_STYLES = {
  DEBUG:    { bar: '#6b7280', text: 'text-gray-300',    bg: 'bg-gray-500/15',    border: 'border-gray-500/40',    countBg: 'bg-gray-500/25' },
  INFO:     { bar: '#22c55e', text: 'text-emerald-300', bg: 'bg-emerald-500/15', border: 'border-emerald-500/40', countBg: 'bg-emerald-500/25' },
  WARNING:  { bar: '#f59e0b', text: 'text-amber-300',   bg: 'bg-amber-500/15',   border: 'border-amber-500/40',   countBg: 'bg-amber-500/25' },
  ERROR:    { bar: '#ef4444', text: 'text-red-300',     bg: 'bg-red-500/15',     border: 'border-red-500/40',     countBg: 'bg-red-500/25' },
  CRITICAL: { bar: '#a855f7', text: 'text-purple-300',  bg: 'bg-purple-500/15',  border: 'border-purple-500/40',  countBg: 'bg-purple-500/25' },
};

export default function LiveFeed({ stream }) {
  const { messages, connected, pause, resume, clear } = stream;
  const [isPaused, setIsPaused] = useState(false);
  const [enabledLevels, setEnabledLevels] = useState(new Set(LEVELS));
  const [search, setSearch] = useState('');
  const feedRef = useRef(null);

  const togglePause = () => {
    if (isPaused) resume(); else pause();
    setIsPaused(!isPaused);
  };

  const toggleLevel = (lvl) => {
    setEnabledLevels((prev) => {
      const next = new Set(prev);
      if (next.has(lvl)) next.delete(lvl); else next.add(lvl);
      return next;
    });
  };

  const allLevelsEnabled = enabledLevels.size === LEVELS.length;
  const setAllLevels = (on) => setEnabledLevels(on ? new Set(LEVELS) : new Set());

  // Brojaci po nivou - racunaju se na cijelom bufferu, ne na filtriranom
  const levelCounts = useMemo(() => {
    const counts = Object.fromEntries(LEVELS.map((l) => [l, 0]));
    for (const m of messages) if (counts[m.level] !== undefined) counts[m.level]++;
    return counts;
  }, [messages]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return messages.filter((m) => {
      if (!enabledLevels.has(m.level)) return false;
      if (!q) return true;
      return (
        m.message?.toLowerCase().includes(q) ||
        m.source?.toLowerCase().includes(q)
      );
    });
  }, [messages, enabledLevels, search]);

  return (
    <div className="space-y-4">
      {/* Gornji bar - konekcija i dugmici */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[var(--bg-card)] border border-[var(--border)]">
            <span className={`w-2 h-2 rounded-full ${connected ? 'bg-emerald-500 animate-pulse' : 'bg-red-500'}`} />
            <span className="text-xs font-medium text-[var(--text-secondary)]">
              {connected ? 'Connected' : 'Disconnected'}
            </span>
          </div>
          <span className="text-xs px-2.5 py-1.5 rounded-lg bg-[var(--bg-input)] text-[var(--text-secondary)] font-mono tabular-nums">
            <span className="text-[var(--text-primary)] font-semibold">{filtered.length}</span>
            <span className="opacity-50 mx-1">/</span>
            {messages.length}
          </span>
          {isPaused && (
            <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/40 font-bold">
              Paused
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={togglePause}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors border ${
              isPaused
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/25'
                : 'bg-amber-500/15 text-amber-300 border-amber-500/40 hover:bg-amber-500/25'
            }`}
          >
            {isPaused ? '▶ Resume' : '⏸ Pause'}
          </button>
          <button
            onClick={clear}
            className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)] transition-colors"
          >
            Clear
          </button>
        </div>
      </div>

      {/* Filter bar u dvije sekcije */}
      <div className="rounded-xl bg-[var(--bg-card)] border border-[var(--border)] divide-y divide-[var(--border)]">
        {/* Prvi red - search */}
        <div className="p-3">
          <div className="relative flex items-center">
            <span className="absolute left-3 flex items-center justify-center text-[var(--text-secondary)] pointer-events-none">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="w-4 h-4">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
            </span>
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by message or source…"
              style={{ paddingLeft: '2.5rem', paddingRight: search ? '2.5rem' : '0.875rem' }}
              className="w-full py-2.5 rounded-lg text-sm bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] outline-none focus:ring-2 focus:ring-indigo-500/40 placeholder:text-[var(--text-secondary)]"
            />
            {search && (
              <button
                onClick={() => setSearch('')}
                title="Clear"
                className="absolute right-2 w-6 h-6 rounded-md flex items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)] transition-colors"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-3.5 h-3.5">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            )}
          </div>
        </div>

        {/* Drugi red - level pills */}
        <div className="p-3 flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[10px] uppercase tracking-wider font-semibold text-[var(--text-secondary)] mr-1">Levels:</span>
            {LEVELS.map((lvl) => {
              const enabled = enabledLevels.has(lvl);
              const s = LEVEL_STYLES[lvl];
              return (
                <button
                  key={lvl}
                  onClick={() => toggleLevel(lvl)}
                  className={`group inline-flex items-center gap-2 text-[11px] font-bold px-2.5 py-1 rounded-md uppercase tracking-wider border transition-all ${
                    enabled
                      ? `${s.text} ${s.bg} ${s.border}`
                      : 'bg-transparent text-[var(--text-secondary)] border-[var(--border)] opacity-50 hover:opacity-80'
                  }`}
                >
                  <span>{lvl}</span>
                  <span className={`px-1.5 py-px rounded text-[10px] font-mono tabular-nums leading-none normal-case tracking-normal min-w-[20px] text-center ${enabled ? s.countBg : 'bg-[var(--bg-input)]'}`}>
                    {levelCounts[lvl]}
                  </span>
                </button>
              );
            })}
          </div>
          <button
            onClick={() => setAllLevels(!allLevelsEnabled)}
            className="text-[11px] px-2.5 py-1 rounded-md text-[var(--text-secondary)] hover:text-indigo-300 hover:bg-[var(--bg-input)] transition-colors"
          >
            {allLevelsEnabled ? 'Deselect all' : 'Select all'}
          </button>
        </div>
      </div>

      {/* Glavna lista logova */}
      <div
        ref={feedRef}
        className="rounded-xl overflow-y-auto bg-[var(--bg-card)] border border-[var(--border)] p-3 space-y-1"
        style={{ maxHeight: 'calc(100vh - 340px)' }}
      >
        {filtered.length === 0 && (
          <div className="text-center py-16 text-[var(--text-secondary)]">
            {messages.length === 0 ? (
              <>
                <div className="w-12 h-12 mx-auto mb-3 rounded-full bg-[var(--bg-input)] flex items-center justify-center">
                  <span className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse" />
                </div>
                <p className="text-sm font-medium mb-1">Waiting for logs…</p>
                <p className="text-xs">Logs will stream in real-time as they arrive</p>
              </>
            ) : (
              <p className="text-sm">No logs match the current filter</p>
            )}
          </div>
        )}
        {filtered.map((entry, i) => {
          const s = LEVEL_STYLES[entry.level] || LEVEL_STYLES.INFO;
          return (
            <div
              key={entry.id || `${entry.timestamp}-${i}`}
              className="group flex items-start gap-3 px-3 py-2 rounded-lg text-sm hover:bg-[var(--bg-input)] transition-colors"
              style={{ borderLeft: `3px solid ${s.bar}` }}
            >
              <span className="text-[11px] font-mono whitespace-nowrap pt-0.5 text-[var(--text-secondary)] tabular-nums">
                {entry.timestamp ? new Date(entry.timestamp).toLocaleTimeString() : '--:--:--'}
              </span>
              <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded uppercase tracking-wider flex-shrink-0 border ${s.text} ${s.bg} ${s.border}`}>
                {entry.level}
              </span>
              <span className="text-[10px] px-1.5 py-0.5 rounded flex-shrink-0 bg-indigo-500/15 text-indigo-300 font-medium">
                {entry.source}
              </span>
              <span className="flex-1 font-mono text-xs leading-relaxed text-[var(--text-primary)] break-words">
                {entry.message}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
