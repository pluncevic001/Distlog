import { useEffect, useState, useRef } from 'react';
import client from '../api/client';

const STATUS_CONFIG = {
  healthy:     { color: '#22c55e', cls: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30', dot: 'bg-emerald-500', label: 'Healthy' },
  active:      { color: '#22c55e', cls: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30', dot: 'bg-emerald-500', label: 'Active' },
  degraded:    { color: '#f59e0b', cls: 'text-amber-400 bg-amber-500/10 border-amber-500/30', dot: 'bg-amber-500', label: 'Degraded' },
  unreachable: { color: '#ef4444', cls: 'text-red-400 bg-red-500/10 border-red-500/30', dot: 'bg-red-500', label: 'Unreachable' },
  inactive:    { color: '#ef4444', cls: 'text-red-400 bg-red-500/10 border-red-500/30', dot: 'bg-red-500', label: 'Inactive' },
  unknown:     { color: '#6b7280', cls: 'text-gray-400 bg-gray-500/10 border-gray-500/30', dot: 'bg-gray-500', label: 'Unknown' },
};

const REFRESH_MS = 5000;

export default function ClusterStatus() {
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [lastFetch, setLastFetch] = useState(null);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(Date.now());
  // Guard: ne dozvoli paralelne fetch-eve. Ako interval okine dok je
  // prethodni jos u toku, samo ga preskoci - inace se gomilaju pending
  // promises i browser ode na koljena.
  const inFlightRef = useRef(false);

  useEffect(() => {
    fetchHealth();
    const id = setInterval(fetchHealth, REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const fetchHealth = async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    setRefreshing(true);
    try {
      const res = await client.get('/health');
      setHealth(res.data);
      setLastFetch(Date.now());
      setError(null);
    } catch (err) {
      console.error('Health check pao:', err);
      setError(err.message || 'Nedostupan klaster');
    } finally {
      setLoading(false);
      setRefreshing(false);
      inFlightRef.current = false;
    }
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-32 rounded-xl bg-[var(--bg-card)] border border-[var(--border)] animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-28 rounded-xl bg-[var(--bg-card)] border border-[var(--border)] animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  // Ako prvi fetch padne i nemamo nista da pokazemo, prikazi gresku
  if (!health) {
    return (
      <div className="rounded-xl p-6 bg-[var(--bg-card)] border border-red-500/30">
        <p className="text-sm font-semibold text-red-300 mb-1">Klaster nije dostupan</p>
        <p className="text-xs text-[var(--text-secondary)]">{error || 'Nijedan cvor ne odgovara.'}</p>
        <button
          onClick={fetchHealth}
          disabled={refreshing}
          className="mt-3 text-xs px-3 py-1.5 rounded-md bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:text-indigo-300 transition-colors disabled:opacity-50"
        >
          {refreshing ? 'Pokusavam...' : 'Pokusaj ponovo'}
        </button>
      </div>
    );
  }

  const selfConfig = STATUS_CONFIG[health.status] || STATUS_CONFIG.unknown;
  const peers = Object.entries(health.cluster || {});
  const healthyPeers = peers.filter(([, info]) => info.status === 'active' || info.status === 'healthy').length;
  const secondsAgo = lastFetch ? Math.floor((now - lastFetch) / 1000) : null;

  const formatUptime = (s) => {
    if (!s && s !== 0) return '-';
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = Math.floor(s % 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    if (m > 0) return `${m}m ${sec}s`;
    return `${sec}s`;
  };

  const formatLastSeen = (ts) => {
    if (!ts) return 'Never';
    const ago = Math.floor((Date.now() - ts * 1000) / 1000);
    if (ago < 5) return 'just now';
    if (ago < 60) return `${ago}s ago`;
    if (ago < 3600) return `${Math.floor(ago / 60)}m ago`;
    return new Date(ts * 1000).toLocaleTimeString();
  };

  return (
    <div className="space-y-6">
      {/* Gornji bar sa refresh dugmetom */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="text-xs text-[var(--text-secondary)]">
            {secondsAgo !== null ? `Updated ${secondsAgo}s ago` : '-'} · auto-refresh every 5s
          </div>
          <div className="flex items-center gap-2 px-2.5 py-1 rounded-md bg-[var(--bg-card)] border border-[var(--border)]">
            <span className="text-xs text-[var(--text-secondary)]">Cluster:</span>
            <span className="text-xs font-mono font-semibold text-emerald-400">
              {healthyPeers + 1}/{peers.length + 1} online
            </span>
          </div>
        </div>
        <button
          onClick={fetchHealth}
          disabled={refreshing}
          className="text-xs px-3 py-1.5 rounded-md bg-[var(--bg-card)] text-[var(--text-secondary)] border border-[var(--border)] hover:text-indigo-300 hover:border-indigo-500/30 transition-colors disabled:opacity-50 flex items-center gap-1.5"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`}>
            <polyline points="23 4 23 10 17 10" />
            <polyline points="1 20 1 14 7 14" />
            <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
          </svg>
          Refresh
        </button>
      </div>

      {/* Ovaj cvor */}
      <div>
        <h3 className="text-[11px] font-semibold uppercase tracking-wider mb-3 text-[var(--text-secondary)]">This Node</h3>
        <div
          className="p-6 rounded-xl bg-gradient-to-br from-[var(--bg-card)] to-[var(--bg-secondary)]"
          style={{ borderLeft: `4px solid ${selfConfig.color}`, border: `1px solid ${selfConfig.color}30` }}
        >
          <div className="flex items-start justify-between flex-wrap gap-4">
            <div>
              <div className="flex items-center gap-3 mb-3">
                <span className={`w-3 h-3 rounded-full ${selfConfig.dot} animate-pulse`} />
                <h4 className="text-xl font-bold text-[var(--text-primary)]">{health.node_id}</h4>
                <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border ${selfConfig.cls}`}>
                  {selfConfig.label}
                </span>
              </div>
              <div className="flex items-center gap-6 text-sm">
                <Stat label="Uptime" value={formatUptime(health.uptime_seconds)} />
                <Stat label="Peers" value={`${healthyPeers}/${peers.length}`} />
                {health.version && <Stat label="Version" value={health.version} mono />}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Peer cvorovi */}
      <div>
        <h3 className="text-[11px] font-semibold uppercase tracking-wider mb-3 text-[var(--text-secondary)]">
          Peer Nodes ({peers.length})
        </h3>
        {peers.length === 0 ? (
          <div className="text-center py-12 rounded-xl bg-[var(--bg-card)] border border-[var(--border)] border-dashed">
            <p className="text-sm text-[var(--text-secondary)]">No peer nodes configured</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {peers.map(([url, info]) => {
              const cfg = STATUS_CONFIG[info.status] || STATUS_CONFIG.unknown;
              const failures = info.failures || 0;
              const cleanUrl = url.replace(/^https?:\/\//, '');
              return (
                <div
                  key={url}
                  className="p-5 rounded-xl bg-[var(--bg-card)] hover:bg-[var(--bg-input)] transition-colors"
                  style={{ borderLeft: `3px solid ${cfg.color}`, border: `1px solid ${cfg.color}30` }}
                >
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`w-2 h-2 rounded-full ${cfg.dot} flex-shrink-0`} />
                      <span className="text-sm font-mono font-semibold truncate text-[var(--text-primary)]" title={url}>
                        {cleanUrl}
                      </span>
                    </div>
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full uppercase tracking-wider border ${cfg.cls} flex-shrink-0`}>
                      {cfg.label}
                    </span>
                  </div>
                  <div className="space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-[var(--text-secondary)]">Last seen</span>
                      <span className="font-mono text-[var(--text-primary)]">{formatLastSeen(info.last_seen)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[var(--text-secondary)]">Failures</span>
                      <span className={`font-mono font-semibold ${failures > 0 ? 'text-red-400' : 'text-[var(--text-primary)]'}`}>
                        {failures}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

function Stat({ label, value, mono }) {
  return (
    <div>
      <p className="text-[10px] uppercase tracking-wider text-[var(--text-secondary)] mb-0.5">{label}</p>
      <p className={`text-sm font-semibold text-[var(--text-primary)] ${mono ? 'font-mono' : ''}`}>{value}</p>
    </div>
  );
}
