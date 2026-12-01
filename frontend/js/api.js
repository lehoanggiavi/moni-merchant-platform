/* HTTP & JWT Client Wrapper for Moni Merchant Platform */

const TOKEN_KEY = window.MONI_TOKEN_KEY || "moni_platform_jwt";

function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

function setToken(tok) {
  if (tok) localStorage.setItem(TOKEN_KEY, tok);
  else localStorage.removeItem(TOKEN_KEY);
}

function newIdempotencyKey(prefix = "moni") {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

async function apiRequest(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(path, { ...options, headers });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { ok: res.ok, status: res.status, data };
}
