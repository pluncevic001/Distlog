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
  timeout: 8000,
});

// Prikljuci JWT na svaki zahtev
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('distlog_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  // Uvek postavi baseURL na novu vrednost ako se activeNode promenio
  config.baseURL = activeNode;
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

// Wrapper koji ponavlja zahteve na mreznim greskama tako sto prebacuje na sledeci cvor.
async function requestWithFailover(method, path, options = {}) {
  // Prvo probaj trenutni aktivan cvor, a zatim ostale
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
      // Nadjen je funkcionalan cvor - zapamti ga
      if (activeNode !== node) {
        activeNode = node;
        // Obavesti sve listener-e (Cluster Status, Live Feed, itd.)
        window.dispatchEvent(new CustomEvent('distlog:node-changed', { detail: node }));
      }
      return res;
    } catch (err) {
      lastError = err;
      // Samo preskoci na sledeci cvor ako je greska mrezna/konekciona, ne na 4xx/5xx HTTP greske
      const isNetwork = !err.response;
      if (!isNetwork) throw err;
    }
  }
  throw lastError;
}

// Javni API koji se koristi od strane komponenti
const api = {
  get: (path, options) => requestWithFailover('get', path, options),
  post: (path, data, options) => requestWithFailover('post', path, { ...options, data }),
  put: (path, data, options) => requestWithFailover('put', path, { ...options, data }),
  delete: (path, options) => requestWithFailover('delete', path, options),
  // Za login takodje treba da probamo svaki cvor, ali je signatura zahteva ista
  request: (config) => requestWithFailover(config.method || 'get', config.url, config),
};

export default api;
