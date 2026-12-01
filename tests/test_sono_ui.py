"""Sổ Nợ hai phía được gắn vào app chính mà không thay luồng nợ một phía của partner."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SonoInMainAppTests(unittest.TestCase):
    def test_main_app_loads_component_and_has_twoway_tab(self):
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertLess(html.index("/static/js/sono-views.js"), html.index("/static/js/app.js"))
        self.assertIn("/static/css/sono-views.css", html)
        self.assertIn("appState.cfoDebtTab='twoway'", js)
        self.assertIn("mountSonoIfNeeded();", js)
        # Gỡ component (đóng WebSocket) mỗi lần vẽ lại và khi đăng xuất
        self.assertIn("function renderOwnerPhone() {\n  unmountSono();", js)
        self.assertIn("function logout() {\n  unmountSono();", js)
        # Luồng nợ một phía của partner vẫn còn
        self.assertIn("appState.cfoDebtTab='receivables'", js)
        self.assertIn("submitCustomerDebt()", js)

    def test_consumer_screen_mounts_two_way_wallet(self):
        js = (ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('<div id="sonoCustMount"></div>', js)
        self.assertIn("function renderConsumerPhone() {\n  unmountSono();", js)
        self.assertIn("  `;\n  mountSonoCustomerIfNeeded();\n}", js)
        # Luồng trả nợ một phía của partner vẫn còn
        self.assertIn("submitConsumerPayDebt", js)


if __name__ == "__main__":
    unittest.main()
