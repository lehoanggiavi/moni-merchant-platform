/* Trang demo chia đôi /sono: mỗi người xem có một phiên demo riêng (quán + nhân viên + 3 khách).
 * Phiên lưu ở localStorage (dùng chung với nút "Phiên demo riêng" ở app chính). "Làm lại từ đầu" = phiên mới. */
"use strict";

const SESSION_KEY = "sono_demo_session";
let session = null;
let merchantView = null;
let customerView = null;

function feed(side, m) {
  const li = document.createElement("li");
  li.textContent = `${new Date().toLocaleTimeString("vi-VN")}  ${side} ← ${m.event}${m.debt_id ? " #" + m.debt_id : ""}${m.match_code ? "  mã " + m.match_code : ""}`;
  const ol = document.getElementById("feed");
  ol.prepend(li);
  while (ol.children.length > 4) ol.lastChild.remove();
}

async function newSession() {
  const res = await fetch("/api/v1/sono/demo/sessions", { method: "POST" });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Không tạo được phiên demo");
  localStorage.setItem(SESSION_KEY, JSON.stringify(data));
  return data;
}

async function tokenOk(tok) {
  const r = await fetch("/api/v1/auth/me", { headers: { Authorization: `Bearer ${tok}` } });
  return r.ok;
}

async function loadSession(forceNew = false) {
  if (!forceNew) {
    try {
      const s = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
      if (s && (await tokenOk(s.accounts.owner.token))) return s;
    } catch (_) { /* bỏ qua, tạo mới */ }
  }
  return newSession();
}

function mountCustomer(role) {
  if (customerView) customerView.destroy();
  const acc = session.accounts[role];
  customerView = new Sono.CustomerView(document.getElementById("custBody"), {
    getToken: () => acc.token,
    onEvent: (m) => feed("VÍ", m),
    onPaid: (r) => merchantView && merchantView.fillClaim(r.wallet_txn_ref, r.amount),
  });
  return customerView.mount();
}

function mountMerchant() {
  if (merchantView) merchantView.destroy();
  merchantView = new Sono.MerchantView(document.getElementById("merBody"), {
    getToken: () => session.accounts.owner.token,
    onEvent: (m) => feed("QUẦY", m),
    onLinkCode: (code) => customerView && customerView.setLinkCode(code),
  });
  return merchantView.mount();
}

async function start(forceNew) {
  const btn = document.getElementById("resetBtn");
  btn.disabled = true;
  try {
    session = await loadSession(forceNew);
    document.getElementById("sessionTag").textContent = `Phiên ${session.session_id}`;
    document.getElementById("feed").innerHTML = "";
    await mountMerchant();
    await mountCustomer(document.getElementById("custSelect").value);
    if (forceNew) Sono.toast("Đã tạo phiên mới: dữ liệu mẫu tính theo hôm nay.");
  } catch (e) {
    Sono.toast("Không kết nối được máy chủ: " + e.message, true);
  } finally {
    btn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".role-switch button").forEach((b) => (b.onclick = () => {
    document.querySelectorAll(".role-switch button").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".phone").forEach((p) => (p.dataset.hidden = p.dataset.pane === b.dataset.show ? "0" : "1"));
  }));
  document.querySelector('.phone[data-pane="merchant"]').dataset.hidden = "1";
  document.getElementById("custSelect").onchange = (e) => mountCustomer(e.target.value).catch((err) => Sono.toast(err.message, true));
  document.getElementById("resetBtn").onclick = () => {
    if (confirm("Làm lại từ đầu? Phiên hiện tại sẽ được thay bằng một quán mới với dữ liệu mẫu.")) start(true);
  };
  start(false);
});
