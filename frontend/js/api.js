/* HTTP & JWT Client Wrapper for Moni Merchant Platform */

const TOKEN_KEY = window.MONI_TOKEN_KEY || "moni_platform_jwt";
let _sessionBc = null;
if (typeof BroadcastChannel === "function") {
  try {
    _sessionBc = new BroadcastChannel(`moni_session_sync:${TOKEN_KEY}`);
  } catch {
    _sessionBc = null;
  }
}

function broadcastSessionChange(reason = "update") {
  if (!_sessionBc) return;
  try {
    _sessionBc.postMessage({ key: TOKEN_KEY, reason, ts: Date.now() });
  } catch {
    // Ignore closed or restricted BroadcastChannel errors
  }
}

function subscribeSessionChanges(handler) {
  if (!_sessionBc || typeof handler !== "function") return () => {};
  const listener = (evt) => {
    handler(evt?.data || { key: TOKEN_KEY, reason: "broadcast" });
  };
  _sessionBc.addEventListener("message", listener);
  return () => _sessionBc.removeEventListener("message", listener);
}

function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

function setToken(tok, reason = "update") {
  if (tok) localStorage.setItem(TOKEN_KEY, tok);
  else localStorage.removeItem(TOKEN_KEY);
  broadcastSessionChange(reason);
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
