import axios from 'axios';

// Lista cvorova klastera. Klijent rotira kroz njih ako trenutni padne.
const CLUSTER_NODES = [
  'http://localhost:8001',
  'http://localhost:8002',
  'http://localhost:8003',
];

// activeNode = poslednji cvor koji je odgovorio. Subsequent zahtjevi
// pocinju od njega umesto uvek od node-01.
let activeNode = CLUSTER_NODES[0];

// Memoize neuspjelih cvorova: kad neki cvor padne, oznacimo ga "failed"
// i izbjegavamo ga 15 sekundi. Tako u recovery scenariju ne tracimo
// vrijeme na cvor koji je sigurno mrtav.
const failedNodes = new Map();
const FAIL_COOLDOWN_MS = 15000;

function markFailed(node) {
  failedNodes.set(node, Date.now());
}

function isLikelyHealthy(node) {
  const failedAt = failedNodes.get(node);
  if (!failedAt) return true;
  if (Date.now() - failedAt > FAIL_COOLDOWN_MS) {
    failedNodes.delete(node);
    return true;
  }
  return false;
}

export function getActiveNode() {
  return activeNode;
}

export function getWebSocketUrl(token) {
  const wsBase = activeNode.replace(/^http/, 'ws');
  return `${wsBase}/logs/stream?token=${token}`;
}

const client = axios.create({
  headers: { 'Content-Type': 'application/json' },
  // Kratki timeout: ako cvor visi, brzo se prebacujemo dalje.
  timeout: 1500,
});

// Samo prikljuci JWT. NIKAD ne postavljaj baseURL ovde - to bi
// pregazilo eksplicitan override iz requestWithFailover-a.
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('distlog_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Na 401 izloguj korisnika
client.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('distlog_token');
      localStorage.removeItem('distlog_user');
      window.location.href = '/';
    }
    return Promise.reject(err);
  }
);

async function requestWithFailover(method, path, options = {}) {
  // Redoslijed: prvo activeNode (ako je zdrav), pa ostali zdravi, pa
  // tek na kraju "failed" cvorovi (mozda su se vec vratili)
  const allOrder = [activeNode, ...CLUSTER_NODES.filter((n) => n !== activeNode)];
  const healthy = allOrder.filter(isLikelyHealthy);
  const stale = allOrder.filter((n) => !isLikelyHealthy(n));
  const order = healthy.length > 0 ? [...healthy, ...stale] : allOrder;

  let lastError;
  for (const node of order) {
    try {
      const res = await client.request({
        method,
        url: path,
        baseURL: node,
        ...options,
      });
      // Uspjeh - cvor je zdrav
      failedNodes.delete(node);
      if (activeNode !== node) {
        activeNode = node;
        window.dispatchEvent(new CustomEvent('distlog:node-changed', { detail: node }));
      }
      return res;
    } catch (err) {
      lastError = err;
      const isNetwork = !err.response;
      if (!isNetwork) throw err;
      // Mreza/timeout - oznaci cvor kao failed i probaj sljedeci
      markFailed(node);
    }
  }
  throw lastError;
}

const api = {
  get: (path, options) => requestWithFailover('get', path, options),
  post: (path, data, options) => requestWithFailover('post', path, { ...options, data }),
  put: (path, data, options) => requestWithFailover('put', path, { ...options, data }),
  delete: (path, options) => requestWithFailover('delete', path, options),
  request: (config) => requestWithFailover(config.method || 'get', config.url, config),
};

export default api;
