import { useState } from 'react';
import client from '../api/client';

const LEVELS = ['', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'];

const LEVEL_DOT = {
  DEBUG: '#9ca3af', INFO: '#4ade80', WARNING: '#fbbf24', ERROR: '#f87171', CRITICAL: '#c084fc',
};

const EMPTY_FILTERS = { q: '', level: '', source: '', from: '', to: '', meta_key: '', meta_value: '' };

export default function LogSearch() {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [expanded, setExpanded] = useState(null);
  const [error, setError] = useState(null);

  const search = async (p = 1) => {
    setLoading(true);
    setError(null);
    try {
      const params = { page: p, page_size: 50 };
      if (filters.q) params.q = filters.q;
      if (filters.level) params.level = filters.level;
      if (filters.source) params.source = filters.source;
      if (filters.from) params.from = filters.from;
      if (filters.to) params.to = filters.to;
      if (filters.meta_key && filters.meta_value) {
        params.meta_key = filters.meta_key;
        params.meta_value = filters.meta_value;
      }
      const res = await client.get('/logs', { params });
      setResults(res.data);
      setPage(p);
      setExpanded(null);
    } catch (err) {
      console.error('Search failed:', err);
      setError(err.response?.data?.detail || err.message || 'Search failed');
    } finally {
      setLoading(false);
    }
  };

  const reset = () => {
    setFilters(EMPTY_FILTERS);
    setResults(null);
    setExpanded(null);
    setError(null);
    setPage(1);
  };

  const activeFilterCount = Object.values(filters).filter(Boolean).length;
  const inputClass = 'w-full px-3 py-2 rounded-lg text-sm bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] outline-none focus:ring-2 focus:ring-indigo-500/40 transition-all';
  const labelClass = 'block text-[11px] font-semibold uppercase tracking-wider mb-1.5 text-[var(--text-secondary)]';

  return (
    <div className="space-y-4">
      {/* Filteri */}
      <div className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">Filters</h3>
          {activeFilterCount > 0 && (
            <button
              onClick={reset}
              className="text-xs px-2.5 py-1 rounded-md bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:text-red-400 hover:border-red-500/30 transition-colors"
            >
              Reset ({activeFilterCount})
            </button>
          )}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className={labelClass}>Full-text Search</label>
            <input
              type="text" placeholder="Search messages…"
              value={filters.q}
              onChange={(e) => setFilters({ ...filters, q: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && search(1)}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Level</label>
            <select
              value={filters.level}
              onChange={(e) => setFilters({ ...filters, level: e.target.value })}
              className={inputClass}
            >
              {LEVELS.map((l) => <option key={l} value={l}>{l || 'All levels'}</option>)}
            </select>
          </div>
          <div>
            <label className={labelClass}>Source</label>
            <input
              type="text" placeholder="e.g. web-server"
              value={filters.source}
              onChange={(e) => setFilters({ ...filters, source: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && search(1)}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>From</label>
            <input
              type="datetime-local"
              value={filters.from}
              onChange={(e) => setFilters({ ...filters, from: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>To</label>
            <input
              type="datetime-local"
              value={filters.to}
              onChange={(e) => setFilters({ ...filters, to: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Metadata Kljuc</label>
            <input
              type="text" placeholder="npr. user"
              value={filters.meta_key}
              onChange={(e) => setFilters({ ...filters, meta_key: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && search(1)}
              className={inputClass}
            />
          </div>
          <div>
            <label className={labelClass}>Metadata Vrijednost</label>
            <input
              type="text" placeholder="npr. alice"
              value={filters.meta_value}
              onChange={(e) => setFilters({ ...filters, meta_value: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && search(1)}
              className={inputClass}
            />
          </div>
          <div className="flex items-end">
            <button
              onClick={() => search(1)}
              disabled={loading}
              className="w-full py-2 rounded-lg text-sm font-semibold text-white transition-all hover:opacity-90 disabled:opacity-50 bg-gradient-to-r from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20 flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <span className="w-4 h-4 rounded-full border-2 border-white/30 border-t-white animate-spin" />
                  Searching…
                </>
              ) : (
                <>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-4 h-4">
                    <circle cx="11" cy="11" r="8" />
                    <line x1="21" y1="21" x2="16.65" y2="16.65" />
                  </svg>
                  Search
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg text-sm text-red-300 border border-red-500/30 bg-red-500/10">
          {error}
        </div>
      )}

      {/* Rezultati */}
      {results && (
        <div className="rounded-xl overflow-hidden bg-[var(--bg-card)] border border-[var(--border)]">
          {/* Header sa info o korisniku i logout */}
          <div className="flex items-center justify-between px-5 py-3 border-b border-[var(--border)]">
            <div className="flex items-center gap-3">
              <span className="text-sm font-semibold text-[var(--text-primary)]">
                {results.total.toLocaleString()} results
              </span>
              <span className="text-xs text-[var(--text-secondary)]">
                Page {results.page} of {results.pages || 1}
              </span>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => search(page - 1)} disabled={page <= 1 || loading}
                className="px-3 py-1 rounded-md text-xs bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:bg-[var(--bg-card)] disabled:opacity-30 transition-colors"
              >← Prev</button>
              <button
                onClick={() => search(page + 1)} disabled={page >= (results.pages || 1) || loading}
                className="px-3 py-1 rounded-md text-xs bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:bg-[var(--bg-card)] disabled:opacity-30 transition-colors"
              >Next →</button>
            </div>
          </div>

          {/* Empty state - nema rezultata */}
          {results.entries.length === 0 ? (
            <div className="text-center py-16 text-[var(--text-secondary)]">
              <div className="w-12 h-12 mx-auto mb-3 rounded-full bg-[var(--bg-input)] flex items-center justify-center">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-6 h-6">
                  <circle cx="11" cy="11" r="8" />
                  <line x1="21" y1="21" x2="16.65" y2="16.65" />
                </svg>
              </div>
              <p className="text-sm font-medium mb-1">No logs match these filters</p>
              <p className="text-xs">Try widening the date range or removing some filters</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-[var(--bg-input)]">
                    {['Time', 'Level', 'Source', 'Message', 'Node'].map((h) => (
                      <th key={h} className="px-4 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {results.entries.map((e, i) => {
                    const isOpen = expanded === (e.id || i);
                    return (
                      <>
                        <tr
                          key={e.id || i}
                          onClick={() => setExpanded(isOpen ? null : (e.id || i))}
                          className="border-b border-[var(--border)] cursor-pointer hover:bg-[var(--bg-input)] transition-colors"
                        >
                          <td className="px-4 py-2 font-mono text-xs whitespace-nowrap text-[var(--text-secondary)] tabular-nums">
                            {new Date(e.timestamp).toLocaleString()}
                          </td>
                          <td className="px-4 py-2">
                            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase">
                              <span className="w-2 h-2 rounded-full" style={{ background: LEVEL_DOT[e.level] || '#6b7280' }} />
                              <span style={{ color: LEVEL_DOT[e.level] || '#6b7280' }}>{e.level}</span>
                            </span>
                          </td>
                          <td className="px-4 py-2 text-xs text-indigo-300 font-medium">{e.source}</td>
                          <td className="px-4 py-2 font-mono text-xs max-w-md truncate text-[var(--text-primary)]">{e.message}</td>
                          <td className="px-4 py-2 text-xs text-[var(--text-secondary)]">{e.node_id}</td>
                        </tr>
                        {isOpen && (
                          <tr key={`${e.id || i}-detail`} className="bg-[var(--bg-input)] border-b border-[var(--border)]">
                            <td colSpan={5} className="px-6 py-4">
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                                <div>
                                  <p className="font-semibold uppercase tracking-wider mb-2 text-[var(--text-secondary)]">Full Message</p>
                                  <pre className="font-mono whitespace-pre-wrap break-words text-[var(--text-primary)] bg-[var(--bg-card)] p-3 rounded-lg border border-[var(--border)]">{e.message}</pre>
                                </div>
                                <div className="space-y-2">
                                  <p className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">Metadata</p>
                                  <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                                    <span className="text-[var(--text-secondary)]">ID:</span>
                                    <span className="text-[var(--text-primary)] truncate" title={e.id}>{e.id || '-'}</span>
                                    <span className="text-[var(--text-secondary)]">Node:</span>
                                    <span className="text-[var(--text-primary)]">{e.node_id || '-'}</span>
                                    <span className="text-[var(--text-secondary)]">Source:</span>
                                    <span className="text-indigo-300">{e.source}</span>
                                    <span className="text-[var(--text-secondary)]">Level:</span>
                                    <span style={{ color: LEVEL_DOT[e.level] || '#6b7280' }}>{e.level}</span>
                                    <span className="text-[var(--text-secondary)]">Timestamp:</span>
                                    <span className="text-[var(--text-primary)]">{new Date(e.timestamp).toISOString()}</span>
                                  </div>
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Pocetno stanje pre prve pretrage */}
      {!results && !loading && (
        <div className="text-center py-16 text-[var(--text-secondary)] rounded-xl bg-[var(--bg-card)] border border-[var(--border)] border-dashed">
          <p className="text-sm font-medium mb-1">Set filters and click Search</p>
          <p className="text-xs">Tip: press Enter in any text field to run search</p>
        </div>
      )}
    </div>
  );
}
