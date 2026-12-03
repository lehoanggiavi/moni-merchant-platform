"""The demo refresh button resets only the confirmed demo merchant."""
from pathlib import Path
import shutil
import subprocess
import unittest


class DemoRefreshTest(unittest.TestCase):
    def test_confirmation_scope_errors_and_session_changes(self):
        root = Path(__file__).resolve().parent.parent
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required for the frontend check")
        script = r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert');
let confirmed = true, confirmations = 0, reloads = 0, reads = 0;
let envEnabled = true, resetOk = true, throwNetwork = false, pendingEnv = null;
const posts = [], toasts = [];
const ctx = {
  document: { addEventListener() {} },
  window: { addEventListener() {}, confirm() { confirmations++; return confirmed; },
    location: { reload() { reloads++; } } },
  assert,
  async apiRequest(path, opts) {
    if (throwNetwork) throw Error('network');
    if (path.endsWith('/env')) {
      if (pendingEnv) await pendingEnv;
      return {ok:true, data:{demo_reset_enabled:envEnabled, demo_merchant_ids:['cafe_moc']}};
    }
    assert.strictEqual(path, '/api/v1/system/reset-demo');
    assert.strictEqual(opts.method, 'POST');
    posts.push(JSON.parse(opts.body));
    return {ok:resetOk, data: resetOk ? {ok:true} : {detail:'Reset refused'}};
  },
  showToast: msg => toasts.push(msg),
  refreshOwnerData: async () => { reads++; },
};
vm.createContext(ctx);
const src = fs.readFileSync('frontend/js/app.js','utf8');
vm.runInContext(src, ctx);
// Replace UI/network-independent collaborators after loading the actual app.
ctx.showToast = msg => toasts.push(msg);
ctx.refreshOwnerData = async () => { reads++; };
vm.runInContext("appState.user={role:'owner',merchant_id:'cafe_moc'};",ctx);
(async () => {
  await ctx.refreshOwnerDemo();
  assert.deepStrictEqual(posts, [{merchant_id:'cafe_moc'}]);
  assert.strictEqual(reloads,1);
  confirmed=false;
  await ctx.refreshOwnerDemo();
  assert.strictEqual(posts.length,1,'Cancel must not reset');
  assert.strictEqual(reloads,1);
  confirmed=true;
  vm.runInContext("appState.user.merchant_id='my_real_shop'",ctx);
  await ctx.refreshOwnerDemo();
  assert.strictEqual(posts.length,1,'User-created shops must not reset');
  assert.strictEqual(reads,1);
  vm.runInContext("appState.user.merchant_id='cafe_moc'",ctx);
  envEnabled=false;
  await ctx.refreshOwnerDemo();
  assert.strictEqual(posts.length,1,'Disabled reset must not post');
  envEnabled=true; resetOk=false;
  await ctx.refreshOwnerDemo();
  assert.strictEqual(reloads,1,'Failed reset must not reload');
  assert.strictEqual(toasts.at(-1),'Reset refused');
  resetOk=true; throwNetwork=true;
  await ctx.refreshOwnerDemo();
  assert.strictEqual(reloads,1);
  assert.strictEqual(vm.runInContext('appState.demoResetting',ctx),false);
  throwNetwork=false;
  let release;
  pendingEnv=new Promise(resolve => {release=resolve});
  const first=ctx.refreshOwnerDemo();
  await ctx.refreshOwnerDemo();
  vm.runInContext('appState.sessionEpoch++',ctx);
  const previousPosts=posts.length, previousConfirmations=confirmations;
  release(); await first;
  assert.strictEqual(posts.length,previousPosts,'Changed session must not reset');
  assert.strictEqual(confirmations,previousConfirmations,'Duplicate and stale calls must stop');
  assert.strictEqual(vm.runInContext('appState.demoResetting',ctx),false);
  pendingEnv=null;
  vm.runInContext("appState.user.role='staff'",ctx);
  await ctx.refreshOwnerDemo();
  assert.strictEqual(posts.length,previousPosts,'Staff cannot trigger owner demo reset');
})().catch(error=>{console.error(error);process.exit(1)});
'''
        result = subprocess.run([node, "-e", script], cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
