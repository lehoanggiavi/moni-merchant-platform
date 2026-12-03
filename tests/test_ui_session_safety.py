"""UI structure, accessibility, static asset, Node DOM session safety, and Staff RBAC tests."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

FRONTEND_DIR = ROOT_DIR / "frontend"


class UiSessionSafetyTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmpdir.name) / "ui_safety_test.db"
        os.environ["MONI_TODAY"] = "2026-11-26"

        import backend.core.database as db_mod
        from backend.services.bootstrap_service import ensure_dev_seed

        db_mod.reconfigure_database(f"sqlite:///{db_file.as_posix()}")
        db_mod.init_database()
        db = db_mod.SessionLocal()
        try:
            ensure_dev_seed(db)
        finally:
            db.close()

        from backend.main import create_app

        cls.app = create_app()
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls) -> None:
        import backend.core.database as db_mod

        db_mod.engine.dispose()
        cls._tmpdir.cleanup()

    def test_01_index_html_accessibility_and_cute_assets(self) -> None:
        html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("user-scalable=no", html)
        self.assertNotIn("maximum-scale=1", html)
        self.assertNotIn("moni-visual.css", html)
        self.assertNotIn("admin@momo.vn", html)

        self.assertIn("be-vietnam-pro.css", html)
        self.assertIn("moni-mascot.png", html)
        self.assertIn("skip-link", html)
        self.assertIn('name="theme-color"', html)

        # loginPassword must not hardcode a prefilled secret value="..."
        pw_match = re.search(r'<input[^>]*id="loginPassword"[^>]*>', html)
        self.assertIsNotNone(pw_match, "Missing #loginPassword input")
        self.assertNotIn('value="', pw_match.group(0))

        # All 6 register fields must have explicit <label for="...">
        for field_id in ("regName", "regShop", "regIndustry", "regCity", "regEmail", "regPassword"):
            self.assertRegex(html, rf'<label[^>]+for="{field_id}"')

    def test_02_static_preview_and_mascot_served_cleanly(self) -> None:
        r_preview = self.client.get("/static/design-preview.html")
        self.assertEqual(r_preview.status_code, 200)
        preview_html = r_preview.text
        self.assertIn("Dữ liệu mô phỏng", preview_html)
        self.assertNotIn("/api/v1/", preview_html)
        self.assertNotIn("localStorage", preview_html)

        r_mascot = self.client.get("/static/images/moni-mascot.png")
        self.assertEqual(r_mascot.status_code, 200)
        self.assertTrue(r_mascot.content.startswith(b"\x89PNG"))

        r_marlin = self.client.get("/static/images/marlin-mascot.png")
        self.assertEqual(r_marlin.status_code, 200)
        self.assertTrue(r_marlin.content.startswith(b"\x89PNG"))

        app_js = (FRONTEND_DIR / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("marlin-mascot.png", app_js)
        self.assertIn("Nemo", app_js)
        self.assertIn("Marlin", app_js)
        self.assertIn('onclick="refreshOwnerDemo()"', app_js)
        for removed in ("openHandoverConfirmSheet", "switchOwnerToStaffMode", "resetDemoDataAction", "RAG sổ quỹ"):
            self.assertNotIn(removed, app_js)
        self.assertNotIn("loginResetBtn", (FRONTEND_DIR / "index.html").read_text(encoding="utf-8"))

        r_root = self.client.get("/")
        self.assertEqual(r_root.status_code, 200)
        self.assertIn("Moni Merchant", r_root.text)

    def test_03_node_dom_harness_session_isolation_and_cross_tab_sync(self) -> None:
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Node.js is required for JS session harness test")

        harness_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const frontendDir = process.env.FRONTEND_DIR;
const apiSrc = fs.readFileSync(path.join(frontendDir, 'js', 'api.js'), 'utf8');
const iconsSrc = fs.readFileSync(path.join(frontendDir, 'js', 'icons.js'), 'utf8');
const appSrc = fs.readFileSync(path.join(frontendDir, 'js', 'app.js'), 'utf8');

function makeEl(id) {
  return {
    id,
    value: '',
    textContent: '',
    innerHTML: '',
    disabled: false,
    scrollTop: 0,
    scrollHeight: 0,
    style: {},
    dataset: {},
    attributes: {},
    classList: {
      _set: new Set(),
      add(...xs) { xs.forEach((x) => this._set.add(x)); },
      remove(...xs) { xs.forEach((x) => this._set.delete(x)); },
      toggle(x, force) {
        if (force === undefined) {
          if (this._set.has(x)) { this._set.delete(x); return false; }
          this._set.add(x); return true;
        }
        if (force) this._set.add(x); else this._set.delete(x);
        return !!force;
      },
      contains(x) { return this._set.has(x); },
    },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    getAttribute(k) { return this.attributes[k] ?? null; },
    addEventListener() {},
    focus() {},
    closest() { return null; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
  };
}

const elements = new Map();
function getEl(id) {
  if (!elements.has(id)) elements.set(id, makeEl(id));
  return elements.get(id);
}

const store = new Map();
const localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => { store.set(k, String(v)); },
  removeItem: (k) => { store.delete(k); },
  clear: () => { store.clear(); },
};

const listeners = new Map();
const docListeners = new Map();
const windowObj = {
  MONI_TOKEN_KEY: 'moni_user_jwt',
  localStorage,
  location: { hash: '', pathname: '/', search: '' },
  history: { replaceState() {}, pushState() {} },
  addEventListener(ev, fn) {
    if (!listeners.has(ev)) listeners.set(ev, []);
    listeners.get(ev).push(fn);
  },
  scrollTo() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
};

const documentObj = {
  visibilityState: 'visible',
  activeElement: null,
  body: makeEl('body'),
  getElementById: (id) => getEl(id),
  querySelector: () => null,
  querySelectorAll: () => [],
  createElement: (tag) => makeEl(tag),
  addEventListener(ev, fn) {
    if (!docListeners.has(ev)) docListeners.set(ev, []);
    docListeners.get(ev).push(fn);
  },
};

class FakeBroadcastChannel {
  constructor() { this.onmessage = null; this._listeners = []; }
  addEventListener(ev, fn) { if (ev === 'message') this._listeners.push(fn); }
  removeEventListener(ev, fn) { this._listeners = this._listeners.filter((f) => f !== fn); }
  postMessage() {}
  close() {}
}

let meOverride = null;

async function fakeFetch(url, options = {}) {
  const body = options.body ? JSON.parse(options.body) : {};
  let payload = {};
  if (url === '/api/v1/auth/login') {
    const email = body.email || 'owner@moc.vn';
    const isStaff = email === 'staff@moc.vn';
    payload = {
      access_token: isStaff ? 'jwt-moc-staff' : email.includes('giahung') ? 'jwt-giahung-owner' : 'jwt-moc-owner',
      user: {
        id: 1,
        full_name: 'Thảo',
        role: isStaff ? 'staff' : 'owner',
        email,
        merchant_id: 1,
        merchant_name: email.includes('giahung') ? 'Tạp hóa Gia Hưng' : 'Mộc Café',
        industry: 'an_uong',
      },
    };
  } else if (url === '/api/v1/auth/me') {
    payload = meOverride || {
      id: 1,
      full_name: 'Thảo',
      role: 'owner',
      email: 'owner@moc.vn',
      merchant_id: 1,
      merchant_name: 'Mộc Café',
      industry: 'an_uong',
    };
  } else if (url === '/api/v1/cfo/dashboard') {
    payload = {
      wallet_balance: 68500000,
      free_cash_available: 35000000,
      alerts: [],
      recent_transactions: [],
      obligations: [],
      forecast_7d: [],
      merchant: { id: 1, name: 'Mộc Café', industry: 'an_uong', owner_name: 'Thảo' },
      health_flags: {},
    };
  } else if (url === '/api/v1/staff/shift') {
    payload = {
      total_amount: 1200000,
      payment_count: 20,
      refund_count: 12,
      items: [],
      orders: [],
      recent_orders: [],
      merchant: { id: 1, name: 'Mộc Café' },
    };
  }
  return {
    ok: true,
    status: 200,
    headers: { get: () => 'application/json' },
    json: async () => payload,
    text: async () => JSON.stringify(payload),
  };
}

const ctx = {
  assert,
  console,
  Math,
  Date,
  JSON,
  Set,
  Map,
  Array,
  Object,
  String,
  Number,
  Boolean,
  Promise,
  Error,
  RegExp,
  Intl,
  setTimeout: () => 0,
  clearTimeout: () => {},
  setInterval: () => 0,
  clearInterval: () => {},
  encodeURIComponent,
  decodeURIComponent,
  localStorage,
  BroadcastChannel: FakeBroadcastChannel,
  window: windowObj,
  document: documentObj,
  location: windowObj.location,
  history: windowObj.history,
  navigator: { clipboard: { writeText: async () => {} } },
  fetch: fakeFetch,
  setMeOverride: (v) => { meOverride = v; },
};
windowObj.window = windowObj;
windowObj.document = documentObj;
vm.createContext(ctx);

vm.runInContext(iconsSrc, ctx);
vm.runInContext(apiSrc, ctx);
vm.runInContext(appSrc, ctx);

(async () => {
  await vm.runInContext(`(async () => {
    // Seed login form secrets to verify performLogin clears them
    document.getElementById('loginEmail').value = 'owner@moc.vn';
    document.getElementById('loginPassword').value = 'secret-pass';

    await performLogin('owner@moc.vn', 'Moni@2026');
    assert.strictEqual(appState.user.role, 'owner');
    assert.strictEqual(localStorage.getItem('moni_user_jwt'), 'jwt-moc-owner');
    assert.strictEqual(document.getElementById('loginPassword').value, '');

    // Staff sign in with their own account after the owner signs out.
    logout();
    assert.strictEqual(appState.cfo, null);
    await performLogin('staff@moc.vn', 'Moni@2026');
    assert.strictEqual(appState.user.role, 'staff');
    assert.strictEqual(localStorage.getItem('moni_user_jwt'), 'jwt-moc-staff');
    assert.strictEqual(appState.cfo, null);

    logout();
    assert.strictEqual(appState.user, null);
    assert.strictEqual(localStorage.getItem('moni_user_jwt'), null);

    // Simulate cross-tab token change from another tab
    await performLogin('owner@moc.vn', 'Moni@2026');
    localStorage.setItem('moni_user_jwt', 'jwt-another-tab');
    setMeOverride({
      id: 2,
      full_name: 'Linh',
      role: 'owner',
      email: 'linh@cod.vn',
      merchant_id: 4,
      merchant_name: 'Linh COD Shop',
      industry: 'online_cod',
    });
    await syncSessionFromStorage('storage');
    assert.strictEqual(appState.user.email, 'linh@cod.vn');
    assert.strictEqual(appState.user.merchant_name, 'Linh COD Shop');
  })()`, ctx);
  console.log('NODE_HARNESS_OK');
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        env = dict(os.environ)
        env["FRONTEND_DIR"] = str(FRONTEND_DIR)
        proc = subprocess.run(
            [node_bin, "-e", harness_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=30,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"Node DOM harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        self.assertIn("NODE_HARNESS_OK", proc.stdout)

    def test_04_staff_jwt_rbac_denies_owner_only_endpoints(self) -> None:
        r_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "owner@moc.vn", "password": "Moni@2026"},
        )
        self.assertEqual(r_login.status_code, 200)
        owner_token = r_login.json()["access_token"]

        r_switch = self.client.post(
            "/api/v1/auth/switch-staff-mode",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        self.assertEqual(r_switch.status_code, 200)
        staff_token = r_switch.json()["access_token"]
        staff_headers = {"Authorization": f"Bearer {staff_token}"}

        for owner_only_path in (
            "/api/v1/cfo/dashboard",
            "/api/v1/tax/summary",
            "/api/v1/moni/conversations",
        ):
            r_denied = self.client.get(owner_only_path, headers=staff_headers)
            self.assertEqual(
                r_denied.status_code,
                403,
                f"Expected 403 for staff token on {owner_only_path}, got {r_denied.status_code}: {r_denied.text}",
            )


if __name__ == "__main__":
    unittest.main()
