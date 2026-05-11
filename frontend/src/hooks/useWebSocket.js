import { useEffect, useRef, useState, useCallback } from 'react';

const CLUSTER_WS = [
  'ws://localhost:8001',
  'ws://localhost:8002',
  'ws://localhost:8003',
];

export function useWebSocket(token) {
  const [messages, setMessages] = useState([]);
  const [connected, setConnected] = useState(false);
  const [activeNode, setActiveNode] = useState(null);
  const wsRef = useRef(null);
  const retriesRef = useRef(0);
  const nodeIdxRef = useRef(0);
  const pausedRef = useRef(false);

  const connect = useCallback(() => {
    if (!token) return;

    const base = CLUSTER_WS[nodeIdxRef.current % CLUSTER_WS.length];
    const url = `${base}/logs/stream?token=${token}`;
    setActiveNode(base);

    let ws;
    try {
      ws = new WebSocket(url);
    } catch {
      // Try next node
      nodeIdxRef.current += 1;
      setTimeout(connect, 500);
      return;
    }
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      retriesRef.current = 0;
    };

    ws.onmessage = (event) => {
      if (pausedRef.current) return;
      try {
        const data = JSON.parse(event.data);
        const entries = Array.isArray(data) ? data : [data];
        setMessages((prev) => {
          // Same backend can broadcast a log twice if it received it
          // both via direct ingest and via replication. Keep first.
          const seen = new Set();
          const merged = [];
          for (const m of [...entries, ...prev]) {
            const key = m.id;
            if (key && seen.has(key)) continue;
            if (key) seen.add(key);
            merged.push(m);
            if (merged.length >= 200) break;
          }
          return merged;
        });
      } catch {
        // ignore malformed frames
      }
    };

    ws.onclose = () => {
      setConnected(false);
      // Try next node on reconnect, with backoff
      nodeIdxRef.current += 1;
      const attempt = retriesRef.current;
      retriesRef.current = Math.min(attempt + 1, 10);
      const delay = Math.min(1000 * 2 ** attempt, 30000);
      setTimeout(connect, delay);
    };

    ws.onerror = () => {
      try { ws.close(); } catch { /* ignore */ }
    };
  }, [token]);

  useEffect(() => {
    connect();
    return () => {
      if (wsRef.current) {
        try { wsRef.current.close(); } catch { /* ignore */ }
      }
    };
  }, [connect]);

  const pause = useCallback(() => { pausedRef.current = true; }, []);
  const resume = useCallback(() => { pausedRef.current = false; }, []);
  const clear = useCallback(() => setMessages([]), []);

  return { messages, connected, activeNode, pause, resume, clear };
}
