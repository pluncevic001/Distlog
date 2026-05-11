import { useEffect, useState } from 'react';
import client from '../api/client';

const STATUS_STYLES = {
  success: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30',
  failure: 'text-red-300 bg-red-500/10 border-red-500/30',
};

const ACTION_COLORS = {
  login: '#22c55e',
  ingest_logs: '#6366f1',
  query_logs: '#a78bfa',
  query_stats: '#a78bfa',
  unhandled_exception: '#ef4444',
};

export default function AuditTrail() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState({ actor: '', action: '' });

  const fetchAudit = async () => {
    setLoading(true);
    setError(null);
    try {
      const params = { limit: 100 };
      if (filter.actor) params.actor = filter.actor;
      if (filter.action) params.action = filter.action;
      const res = await client.get('/admin/audit', { params });
      setData(res.data);
    } catch (err) {
      if (err.response?.status === 403) {
        setError('Tvoja rola nema pristup audit logu (samo admin moze).');
      } else {
        setError(err.response?.data?.detail || err.message || 'Greska');
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchAudit(); }, []);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text-primary)]">Audit Trail</h2>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Sve API operacije, immutable kroz Postgres RULES
          </p>
        </div>
        <button
          onClick={fetchAudit}
          disabled={loading}
          className="text-xs px-3 py-1.5 rounded-md bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border)] hover:text-indigo-300 hover:border-indigo-500/30 transition-colors disabled:opacity-50"
        >
          {loading ? 'Loading...' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg text-sm text-red-300 border border-red-500/30 bg-red-500/10">
          {error}
        </div>
      )}

      {!error && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-4 rounded-xl bg-[var(--bg-card)] border border-[var(--border)]">
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider mb-1 text-[var(--text-secondary)]">Filter actor</label>
              <input
                type="text"
                value={filter.actor}
                onChange={(e) => setFilter({ ...filter, actor: e.target.value })}
                onKeyDown={(e) => e.key === 'Enter' && fetchAudit()}
                placeholder="npr. admin"
                className="w-full px-3 py-2 rounded-lg text-sm bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] outline-none focus:ring-2 focus:ring-indigo-500/40"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold uppercase tracking-wider mb-1 text-[var(--text-secondary)]">Filter action</label>
              <input
                type="text"
                value={filter.action}
                onChange={(e) => setFilter({ ...filter, action: e.target.value })}
                onKeyDown={(e) => e.key === 'Enter' && fetchAudit()}
                placeholder="npr. login, query_logs"
                className="w-full px-3 py-2 rounded-lg text-sm bg-[var(--bg-input)] border border-[var(--border)] text-[var(--text-primary)] outline-none focus:ring-2 focus:ring-indigo-500/40"
              />
            </div>
          </div>

          {data && (
            <div className="rounded-xl overflow-hidden bg-[var(--bg-card)] border border-[var(--border)]">
              <div className="px-5 py-3 border-b border-[var(--border)] flex items-center justify-between">
                <span className="text-sm font-semibold text-[var(--text-primary)]">
                  {data.count} zapis(a)
                </span>
                <span className="text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  ORDER BY timestamp DESC
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="bg-[var(--bg-input)]">
                      {['Time', 'Actor', 'Action', 'Resource', 'IP', 'Status'].map((h) => (
                        <th key={h} className="px-4 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.entries.map((e, i) => (
                      <tr key={i} className="border-b border-[var(--border)] hover:bg-[var(--bg-input)] transition-colors">
                        <td className="px-4 py-2 font-mono text-xs whitespace-nowrap text-[var(--text-secondary)]">
                          {new Date(e.timestamp).toLocaleString()}
                        </td>
                        <td className="px-4 py-2 text-xs font-semibold text-indigo-300">{e.actor}</td>
                        <td className="px-4 py-2 text-xs">
                          <span style={{ color: ACTION_COLORS[e.action] || '#9ca3af' }}>{e.action}</span>
                        </td>
                        <td className="px-4 py-2 font-mono text-xs text-[var(--text-secondary)]">{e.resource || '-'}</td>
                        <td className="px-4 py-2 font-mono text-xs text-[var(--text-secondary)]">{e.ip_address || '-'}</td>
                        <td className="px-4 py-2">
                          <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${STATUS_STYLES[e.status] || 'text-gray-400 bg-gray-500/10 border-gray-500/30'}`}>
                            {e.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
