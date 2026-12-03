"""An owner-only production reset flag must not expose the Admin reset button."""
from pathlib import Path
import shutil
import subprocess


def test_admin_reset_button_follows_development_permission():
    node = shutil.which("node")
    assert node, "Node.js is required for frontend checks"
    script = r'''
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('frontend/js/admin.js', 'utf8');
(async () => {
  for (const [environment, enabled, expectedHidden] of [
    ['production', true, true], ['production', false, true],
    ['development', true, false], ['development', false, true],
  ]) {
    let ready, hidden;
    const ctx = {
      document: {
        addEventListener(event, callback) { if (event === 'DOMContentLoaded') ready = callback; },
        getElementById() { return {classList: {add() {}, remove() {}, toggle(name, value) {hidden = value;}}}; },
      },
      window: {addEventListener() {}},
      getToken: () => '',
      apiRequest: async () => ({ok:true, data:{app_env:environment, demo_reset_enabled:enabled}}),
    };
    vm.createContext(ctx);
    vm.runInContext(source, ctx);
    ctx.loadAdminOverview = async () => {};
    ctx.renderAdminPortal = () => {};
    ctx.startAdminPolling = () => {};
    await ready();
    await vm.runInContext('enterAdminPortal()', ctx);
    assert.strictEqual(hidden, expectedHidden, `${environment}, flag=${enabled}`);
  }
})().catch(error => {console.error(error); process.exit(1);});
'''
    result = subprocess.run([node, "-e", script], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
