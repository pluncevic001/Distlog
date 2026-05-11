import axios from 'axios';

// Lista cvorova klastera na koje dashboard moze da komunicira.
// Ako je prvi down, klijent pogodi sledeci.
const CLUSTER_NODES = [
  'http://localhost:8001',
  'http://localhost:8002',
  'http://localhost:8003',
];

// Zapamti koji cvor je posljednji odgovorio, tako da subseqentne zahteve
// ostaju na njemu umesto da uvek krecu od node-01.
let activeNode = CLUSTER_NODES[0];

export function getActiveNode() {
  return activeNode;
}

export function getWebSocketUrl(token) {
  const httpBase = activeNode;
  const wsBase = httpBase.replace(/^http/, 'ws');
  return `${wsBase}/logs/stream?token=${token}`;
}

const client = axios.create({
  headers: { 'Content-Type': 'application/json' },
  // Kratki timeout: failover treba da bude osetljiv na cvorove koji vise
  timeout: 3000,
});

// Prikljuci JWT na svaki zahtev. Vazno: baseURL NE smemo da fiksiramo
// ovdje, inace bi interceptor pregazio override iz requestWithFailover-a
// i sve pokusaje slao na isti (mrtav) cvor.
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('distlog_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Ako je status 401, izloguj korisnika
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

// Wrapper koji rotira kroz cvorove na mreznim greskama
async function requestWithFailover(method, path, options = {}) {
  // Pocni od trenutno aktivnog cvora, pa probaj ostale
  const order = [
    activeNode,
    ...CLUSTER_NODES.filter((n) => n !== activeNode),
  ];

  let lastError;
  for (const node of order) {
    try {
      const res = await client.request({
        method,
        url: path,
        baseURL: node,
        ...options,
      });
      // Cvor je odgovorio - zapamti ga kao aktivnog
      if (activeNode !== node) {
        activeNode = node;
        window.dispatchEvent(new CustomEvent('distlog:node-changed', { detail: node }));
      }
      return res;
    } catch (err) {
      lastError = err;
      // Samo failoveruj ako je network/connection greska. Na HTTP 4xx/5xx
      // server je odgovorio, samo sa greskom - to je legitiman rezultat.
      const isNetwork = !err.response;
      if (!isNetwork) throw err;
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
