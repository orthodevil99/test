const fs = require('fs');

const TMP_FILE = '/tmp/sentineltrace_store.json';
const KV_URL = process.env.KV_REST_API_URL || process.env.UPSTASH_REDIS_REST_URL || '';
const KV_TOKEN = process.env.KV_REST_API_TOKEN || process.env.UPSTASH_REDIS_REST_TOKEN || '';
const USE_KV = Boolean(KV_URL && KV_TOKEN);

let memCache = { visits: [], blocklist: [] };

function readTmp() {
  try {
    if (fs.existsSync(TMP_FILE)) {
      return JSON.parse(fs.readFileSync(TMP_FILE, 'utf8'));
    }
  } catch (e) {}
  return memCache;
}

function writeTmp(data) {
  memCache = data;
  try {
    fs.writeFileSync(TMP_FILE, JSON.stringify(data));
  } catch (e) {}
}

async function kvCmd(...args) {
  const res = await fetch(KV_URL, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${KV_TOKEN}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(args),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`KV error ${res.status}: ${txt}`);
  }
  const json = await res.json();
  return json.result;
}

async function getVisits(limit = 250) {
  if (USE_KV) {
    const items = (await kvCmd('LRANGE', 'sentinel:visits', 0, limit - 1)) || [];
    return items.map((i) => (typeof i === 'string' ? JSON.parse(i) : i));
  }
  const store = readTmp();
  return (store.visits || []).slice(0, limit);
}

async function addVisit(record) {
  if (USE_KV) {
    await kvCmd('LPUSH', 'sentinel:visits', JSON.stringify(record));
    await kvCmd('LTRIM', 'sentinel:visits', 0, 499);
    return;
  }
  const store = readTmp();
  store.visits = [record, ...(store.visits || [])].slice(0, 500);
  writeTmp(store);
}

async function clearVisits() {
  if (USE_KV) {
    await kvCmd('DEL', 'sentinel:visits');
    return;
  }
  const store = readTmp();
  store.visits = [];
  writeTmp(store);
}

async function getBlocklist() {
  if (USE_KV) {
    const raw = await kvCmd('GET', 'sentinel:blocklist');
    return raw ? JSON.parse(raw) : [];
  }
  const store = readTmp();
  return store.blocklist || [];
}

async function saveBlocklist(rules) {
  if (USE_KV) {
    await kvCmd('SET', 'sentinel:blocklist', JSON.stringify(rules));
    return;
  }
  const store = readTmp();
  store.blocklist = rules;
  writeTmp(store);
}

function getClientIp(req) {
  const headers = req.headers || {};
  const candidates = [
    headers['x-vercel-forwarded-for'],
    headers['x-forwarded-for'],
    headers['x-real-ip'],
    headers['cf-connecting-ip'],
  ];
  for (const c of candidates) {
    if (c) return String(c).split(',')[0].trim();
  }
  return (req.socket && req.socket.remoteAddress) || '127.0.0.1';
}

function setCors(res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
}

module.exports = {
  USE_KV,
  getVisits,
  addVisit,
  clearVisits,
  getBlocklist,
  saveBlocklist,
  getClientIp,
  setCors,
};
