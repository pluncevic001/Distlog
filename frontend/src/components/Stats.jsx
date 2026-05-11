import { useEffect, useState, useRef } from 'react';
import {
  BarChart, Bar, Cell, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, LineChart, Line, Area, AreaChart,
} from 'recharts';
import client from '../api/client';

const LEVEL_COLORS = {
  DEBUG: '#6b7280', INFO: '#22c55e', WARNING: '#f59e0b', ERROR: '#ef4444', CRITICAL: '#a855f7',
};

const REFRESH_MS = 30000;

export default function Stats() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [lastFetch, setLastFetch] = useState(null);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(Date.now());
  // Guard protiv paralelnih fetch-eva
  const inFlightRef = useRef(false);

  useEffect(() => {
    fetchStats();
    const id = setInterval(fetchStats, REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  // Sat za prikaz "Updated Xs ago"
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const fetchStats = async () => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    setRefreshing(true);
    try {
      const res = await client.get('/logs/stats');
      setStats(res.data);
      setLastFetch(Date.now());
      setError(null);
    } catch (err) {
      console.error('Stats fetch pao:', err);
      setError(err.message || 'Nedostupan klaster');
    } finally {
      setLoading(false);
      setRefreshing(false);
      inFlightRef.current = false;
    }
  };

  if (loading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)] animate-pulse">
            <div className="h-3 w-24 rounded bg-[var(--bg-input)] mb-3" />
            <div className="h-8 w-32 rounded bg-[var(--bg-input)]" />
          </div>
        ))}
      </div>
    );
  }

  if (!stats) {
    return (
      <div className="rounded-xl p-6 bg-[var(--bg-card)] border border-red-500/30">
        <p className="text-sm font-semibold text-red-300 mb-1">Statistika nedostupna</p>
        <p className="text-xs text-[var(--text-secondary)]">{error || 'Nijedan cvor ne odgovara.'}</p>
        <button
          onClick={fetchStats}
          disabled={refreshing}
          className="mt-3 text-xs px-3 py-1.5 rounded-md bg-[var(--bg-input)] text-[var(--text-secondary)] border border-[var(--border)] hover:text-indigo-300 transition-colors disabled:opacity-50"
        >
          {refreshing ? 'Pokusavam...' : 'Pokusaj ponovo'}
        </button>
      </div>
    );
  }

  const levelData = Object.entries(stats.levels || {}).map(([level, count]) => ({
    name: level, count, fill: LEVEL_COLORS[level] || '#6b7280',
  }));

  // Sastavi 24-satnu seriju, popuni prazne sate nulom
  const hourly = (stats.hourly || []).reduce((acc, h) => {
    const key = new Date(h.hour).getTime();
    acc[key] = h.count;
    return acc;
  }, {});
  const series = [];
  const nowH = new Date();
  nowH.setMinutes(0, 0, 0);
  for (let i = 23; i >= 0; i--) {
    const t = new Date(nowH.getTime() - i * 3600 * 1000);
    series.push({
      hour: t.getTime(),
      label: t.getHours().toString().padStart(2, '0') + ':00',
      count: hourly[t.getTime()] || 0,
    });
  }

  const totalAll = Object.values(stats.levels || {}).reduce((s, n) => s + n, 0);
  const errorCount = stats.levels?.ERROR || 0;
  const errorRate = totalAll > 0 ? ((errorCount / totalAll) * 100).toFixed(1) : '0.0';
  const secondsAgo = lastFetch ? Math.floor((now - lastFetch) / 1000) : null;

  const CustomTooltip = ({ active, payload, label }) => {
    if (!active || !payload?.length) return null;
    return (
      <div className="px-3 py-2 rounded-lg text-xs shadow-xl bg-[var(--bg-card)] border border-[var(--border)]">
        <p className="font-semibold text-[var(--text-primary)] mb-0.5">{label}</p>
        <p style={{ color: payload[0].color || payload[0].payload?.fill || '#6366f1' }}>
          {payload[0].value.toLocaleString()} logs
        </p>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Indikator zadnjeg refresh-a */}
      <div className="flex items-center justify-between">
        <p className="text-xs text-[var(--text-secondary)]">
          {secondsAgo !== null ? `Updated ${secondsAgo}s ago` : '-'} · auto-refresh every 30s
        </p>
        <button
          onClick={fetchStats}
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

      {/* Kartice sa ukupnim brojevima */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <SummaryCard label="Total Today" value={(stats.total_today || 0).toLocaleString()} accent="indigo" />
        <SummaryCard label="Last 24h" value={totalAll.toLocaleString()} accent="violet" />
        <SummaryCard label="Errors (24h)" value={errorCount.toLocaleString()} accent="red" />
        <SummaryCard label="Error Rate" value={`${errorRate}%`} accent="amber" />
      </div>

      {/* Line chart sa logovima po satu */}
      <div className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">Logs per Hour (last 24h)</h3>
          <span className="text-xs text-[var(--text-secondary)]">
            Peak: {Math.max(...series.map((s) => s.count)).toLocaleString()} logs/h
          </span>
        </div>
        <ResponsiveContainer width="100%" height={240}>
          <AreaChart data={series} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="hourlyFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#6366f1" stopOpacity={0.5} />
                <stop offset="100%" stopColor="#6366f1" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey="label" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} interval={2} />
            <YAxis tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} allowDecimals={false} />
            <Tooltip content={<CustomTooltip />} />
            <Area
              type="monotone"
              dataKey="count"
              stroke="#818cf8"
              strokeWidth={2}
              fill="url(#hourlyFill)"
              activeDot={{ r: 4, fill: '#a5b4fc' }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Bar chart po nivou */}
        <div className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)]">
          <h3 className="text-sm font-semibold mb-4 text-[var(--text-primary)]">Logs by Level (24h)</h3>
          {levelData.length === 0 ? (
            <p className="text-sm py-12 text-center text-[var(--text-secondary)]">No data yet</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={levelData} barSize={48}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} />
                <YAxis tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} allowDecimals={false} />
                <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {levelData.map((entry, i) => (
                    <Cell key={i} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Top 5 izvora po broju gresaka */}
        <div className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)]">
          <h3 className="text-sm font-semibold mb-4 text-[var(--text-primary)]">Top 5 ERROR Sources (24h)</h3>
          <div className="space-y-3">
            {(stats.top_error_sources || []).length === 0 && (
              <div className="text-center py-12">
                <div className="w-10 h-10 mx-auto mb-2 rounded-full bg-emerald-500/10 flex items-center justify-center">
                  <svg viewBox="0 0 24 24" fill="none" stroke="#22c55e" strokeWidth="2.5" className="w-5 h-5">
                    <polyline points="20 6 9 17 4 12" />
                  </svg>
                </div>
                <p className="text-sm text-[var(--text-secondary)]">No errors recorded</p>
              </div>
            )}
            {(stats.top_error_sources || []).map((src, i) => {
              const maxCount = stats.top_error_sources[0]?.count || 1;
              const pct = (src.count / maxCount) * 100;
              return (
                <div key={src.source} className="space-y-1">
                  <div className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2">
                      <span className="text-xs font-bold w-5 text-[var(--text-secondary)]">#{i + 1}</span>
                      <span className="text-indigo-300 font-medium">{src.source}</span>
                    </span>
                    <span className="font-mono text-xs text-red-400 tabular-nums">{src.count.toLocaleString()}</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden bg-[var(--bg-input)]">
                    <div
                      className="h-full rounded-full transition-all duration-500 bg-gradient-to-r from-red-500 to-rose-500"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

function SummaryCard({ label, value, accent }) {
  const accentMap = {
    indigo: 'text-indigo-400',
    violet: 'text-violet-400',
    red: 'text-red-400',
    amber: 'text-amber-400',
  };
  return (
    <div className="p-5 rounded-xl bg-[var(--bg-card)] border border-[var(--border)] hover:border-indigo-500/30 transition-colors">
      <p className="text-[11px] font-semibold uppercase tracking-wider mb-1.5 text-[var(--text-secondary)]">{label}</p>
      <p className={`text-3xl font-bold tabular-nums ${accentMap[accent] || 'text-[var(--text-primary)]'}`}>{value}</p>
    </div>
  );
}
