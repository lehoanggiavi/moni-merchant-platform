"""Month selection uses the existing classified ledger, including signed refunds."""
from pathlib import Path
import shutil
import subprocess
import unittest


class RevenueMonthPickerTests(unittest.TestCase):
    def test_month_totals_empty_month_and_session_reset(self):
        root = Path(__file__).resolve().parent.parent
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required for the frontend check")
        script = r'''
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const ctx = { document: { addEventListener() {}, getElementById() { return null; } }, window: { addEventListener() {} }, assert };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync("frontend/js/app.js", "utf8"), ctx);
vm.runInContext(`
appState.taxSummary = { today: "2026-12-03" };
appState.cfo = { balances: { wallet_balance: 123456 } };
appState.taxCashflow = { year: 2026, rows: [
  { date: "2026-01-01", group: "Doanh thu", channel: "QR MoMo", amount: 100 },
  { date: "2026-01-02", group: "Doanh thu", channel: "Tiền mặt", amount: 50 },
  { date: "2026-01-03", group: "Giảm trừ doanh thu", channel: "QR MoMo", amount: -10 },
  { date: "2026-01-04", group: "Chi phí", channel: "QR MoMo", amount: -900 },
  { date: "2026-01-05", group: "Tiền vào không phải doanh thu", channel: "QR MoMo", amount: 800 },
  { date: "2025-01-01", group: "Doanh thu", channel: "QR MoMo", amount: 9999 },
  { date: "2026-12-01", group: "Doanh thu", channel: "QR MoMo", amount: 20 },
  { date: "2026-12-02", group: "Doanh thu", channel: "Tiền mặt", amount: 8 },
  { date: "2026-12-03", group: "Giảm trừ doanh thu", channel: "QR MoMo", amount: -3 }
] };
const unchanged = JSON.stringify(appState.taxCashflow);
let html = renderRevenueByChannelCard();
assert.ok(html.includes('value="2026-12" selected'), "Default to the current month");
assert.ok(html.includes(fmtVnd(25)), "Current-month net revenue");
appState.revenueMonth = "2026-01";
html = renderRevenueByChannelCard();
assert.ok(html.includes('value="2026-01" selected'));
assert.ok(html.includes(fmtVnd(140)), "January total excludes costs, loans and other years");
assert.ok(html.includes(fmtVnd(90)), "QR revenue includes its signed refund");
assert.ok(html.includes(fmtVnd(50)), "Cash revenue stays separate");
assert.strictEqual(appState.cfo.balances.wallet_balance, 123456);
assert.strictEqual(JSON.stringify(appState.taxCashflow), unchanged);
assert.strictEqual(renderRevenueByChannelCard(), html, "A rerender retains the selection");
appState.revenueMonth = "2026-02";
html = renderRevenueByChannelCard();
assert.ok(html.includes(fmtVnd(0)) && html.includes("Chưa có doanh thu"));
appState.revenueMonth = "2025-12";
assert.ok(renderRevenueByChannelCard().includes('value="2026-12" selected'));
appState.taxSummary.today = "2026-03-03";
html = renderRevenueByChannelCard();
assert.ok(!html.includes('value="2026-04"'), "No future-month choices");
resetAllSessionState();
assert.strictEqual(appState.revenueMonth, "", "Do not carry month selection across accounts");
`, ctx);
console.log("REVENUE_MONTH_PICKER_OK");
'''
        result = subprocess.run([node, "-e", script], cwd=root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REVENUE_MONTH_PICKER_OK", result.stdout)
