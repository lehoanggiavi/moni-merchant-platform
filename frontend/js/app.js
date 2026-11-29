/* Pure MoMo Mobile App Scaffold Controller (Auth + Clean Role Views) */

const ADMIN_SLOTS = [
  { key: "casa", label: "📊 CASA & Vay Nhanh", desc: "Theo dõi số dư Túi Thần Tài giữ lại & Điểm Minh Bạch toàn mạng." },
  { key: "red_label", label: "🔴 Duyệt Nhãn Đỏ Toàn Mạng", desc: "Danh sách STK nghi vấn được đẩy lên từ Digital Pause B2B của các quán." },
  { key: "policy", label: "⚖️ Chính sách Thuế 2026", desc: "Điều chỉnh ngưỡng doanh thu 1 tỷ & trần chi tiền mặt không cần sửa code." },
];

const appState = {
  user: null,
  ownerTab: "home", // home | cfo | copilot | safety | tax
  safetySubTab: "b2b", // b2b | ml
  adminSlot: "casa",
  hideBalance: false,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toggleAuthMode(mode) {
  document.getElementById("loginForm").classList.toggle("hidden", mode !== "login");
  document.getElementById("registerForm").classList.toggle("hidden", mode !== "register");
  document.getElementById("tabBtnLogin").classList.toggle("active", mode === "login");
  document.getElementById("tabBtnReg").classList.toggle("active", mode === "register");
  document.getElementById("authFeedback").classList.add("hidden");
}

function showAuthFeedback(msg) {
  const el = document.getElementById("authFeedback");
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function quickLogin(email, password) {
  document.getElementById("loginEmail").value = email;
  document.getElementById("loginPassword").value = password;
  toggleAuthMode("login");
  await performLogin(email, password);
}

async function handleLogin(evt) {
  evt.preventDefault();
  await performLogin(
    document.getElementById("loginEmail").value,
    document.getElementById("loginPassword").value
  );
}

async function performLogin(email, password) {
  const { ok, data } = await apiRequest("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (!ok) return showAuthFeedback(data?.detail || "Đăng nhập thất bại.");
  setToken(data.access_token);
  appState.user = data.user;
  renderAuthenticatedView();
}

async function handleRegister(evt) {
  evt.preventDefault();
  const payload = {
    full_name: document.getElementById("regName").value,
    merchant_name: document.getElementById("regShop").value,
    industry: document.getElementById("regIndustry").value,
    city: document.getElementById("regCity").value,
    email: document.getElementById("regEmail").value,
    password: document.getElementById("regPassword").value,
  };
  const { ok, data } = await apiRequest("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showAuthFeedback(data?.detail || "Đăng ký thất bại.");
  setToken(data.access_token);
  appState.user = data.user;
  renderAuthenticatedView();
}

function logout() {
  setToken("");
  appState.user = null;
  document.getElementById("adminStage").classList.add("hidden");
  document.getElementById("mobileStage").classList.remove("hidden");
  document.getElementById("authView").classList.remove("hidden");
  document.getElementById("appPhoneView").classList.add("hidden");
}

function emptySlotCard(title, subtitle) {
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:8px">
        <h3 class="card-h">${esc(title)}</h3>
        <span class="badge badge-pink">Chờ lắp</span>
      </div>
      <div class="slot-empty">
        <div style="font-size:13px;font-weight:700;color:#374151">${esc(subtitle)}</div>
        <div class="muted-sm" style="margin-bottom:0">Giao diện &amp; dữ liệu thực tế sẽ được gắn khi bạn triển khai chức năng này.</div>
      </div>
    </div>
  `;
}

function renderOwnerPhone() {
  const user = appState.user;
  const tab = appState.ownerTab;
  const shopName = user.merchant_name || "Cửa hàng Đối Tác";
  const balDisplay = appState.hideBalance ? "•••.•••.••• đ" : "---.---.--- đ";
  const tttDisplay = appState.hideBalance ? "•••.••• đ" : "--.---.--- đ (+4,5%/năm)";

  let bodyHtml = "";
  if (tab === "home") {
    bodyHtml = `
      <div class="card balance-card">
        <div class="row-between">
          <span class="muted-sm" style="margin:0;font-weight:700">Ví Đối Tác MoMo</span>
          <button class="btn-outline-sm" type="button" onclick="appState.hideBalance=!appState.hideBalance;renderOwnerPhone()">
            ${appState.hideBalance ? "👁️ Hiện" : "🙈 Ẩn"}
          </button>
        </div>
        <div style="font-size:22px;font-weight:800;color:var(--momo-magenta);margin:6px 0">${balDisplay}</div>
        <div class="row-between" style="background:var(--momo-blush);padding:8px 10px;border-radius:12px">
          <span style="font-size:12px;font-weight:600">🌱 Túi Thần Tài</span>
          <strong style="font-size:12.5px;color:var(--emerald)">${tttDisplay}</strong>
        </div>
      </div>

      <button class="moni-pill" type="button" onclick="appState.ownerTab='copilot';renderOwnerPhone()">
        <div style="display:flex;align-items:center;gap:10px">
          <div class="moni-avatar">✨</div>
          <div>
            <div style="font-size:12.5px;font-weight:700">Hỏi Moni hoặc nói để ghi sổ...</div>
            <div class="muted-sm" style="margin:0;font-size:11px">Trợ lý tài chính &amp; thuế thông minh</div>
          </div>
        </div>
        <span style="font-size:16px">🎙️</span>
      </button>

      <div class="card">
        <div class="card-h" style="margin-bottom:10px">Tiện ích cửa hàng</div>
        <div class="momo-grid-4">
          <button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">🌱</div><div class="tile-label">Túi Thần Tài</div></button>
          <button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">📦</div><div class="tile-label">Hóa đơn NCC</div></button>
          <button class="tile-btn" type="button" onclick="appState.ownerTab='safety';appState.safetySubTab='b2b';renderOwnerPhone()"><div class="tile-icon">🛡️</div><div class="tile-label">Chống scam</div></button>
          <button class="tile-btn" type="button" onclick="appState.ownerTab='tax';renderOwnerPhone()"><div class="tile-icon">🧾</div><div class="tile-label">Thuế 2026</div></button>
        </div>
      </div>

      ${emptySlotCard("Hoạt động hôm nay", "Vùng hiển thị dòng tiền thu/chi & nhắc hạn NCC")}
    `;
  } else if (tab === "cfo") {
    bodyHtml = `
      ${emptySlotCard("AI Cashflow & Túi Thần Tài", "Quét tiền nhàn rỗi cuối ngày +4,5%/năm")}
      ${emptySlotCard("Dự báo dòng tiền 14 ngày", "Biểu đồ dòng tiền & lịch thanh toán công nợ NCC")}
      ${emptySlotCard("MoMo Vay Nhanh", "Chấm điểm Minh Bạch mở khóa hạn mức vốn")}
    `;
  } else if (tab === "safety") {
    bodyHtml = `
      <div class="card">
        <div class="seg-tabs" style="margin-bottom:0">
          <button class="seg-btn ${appState.safetySubTab === "b2b" ? "active" : ""}" type="button" onclick="appState.safetySubTab='b2b';renderOwnerPhone()">🛡️ Chống scam B2B</button>
          <button class="seg-btn ${appState.safetySubTab === "ml" ? "active" : ""}" type="button" onclick="appState.safetySubTab='ml';renderOwnerPhone()">🧠 Kiểm toán ML</button>
        </div>
      </div>
      ${
        appState.safetySubTab === "b2b"
          ? emptySlotCard("Digital Pause B2B", "Đối chiếu STK mối bỏ sỉ quen & phát hiện điểm mù Nhãn Xanh") +
            emptySlotCard("Soi tin nhắn giả Thuế / Ngân hàng", "Quét link .apk, tên miền lạ ngoài .gov.vn")
          : emptySlotCard("Kiểm toán Ca nhân viên (ML + SHAP)", "Phát hiện hoàn đơn đêm bất thường & Khóa hoàn tiền ca tối")
      }
    `;
  } else if (tab === "tax") {
    bodyHtml = `
      ${emptySlotCard("Thước đo Ngưỡng 1 tỷ (NĐ 141/2026)", "Tách tiền cá nhân/nạp vốn khỏi doanh thu tính thuế")}
      ${emptySlotCard("Đối chiếu & Tờ khai 01/CNKD", "Cảnh báo chi tiền mặt >= 5tr (NĐ 68) & xuất sổ sách")}
    `;
  } else if (tab === "copilot") {
    bodyHtml = `
      ${emptySlotCard("🎙️ Ghi sổ giọng nói tiếng Việt", "Nói 'Bán cà phê 1tr8 QR' để tự ghi sổ & cập nhật Ví")}
      ${emptySlotCard("💬 Hỏi đáp Moni AI", "Giải đáp số liệu dòng tiền, cảnh báo ML & luật thuế 2026")}
    `;
  }

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">Xin chào, ${esc(user.full_name)}</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(shopName)}</div>
        </div>
        <button class="head-logout" type="button" onclick="logout()">Thoát</button>
      </div>
    </div>
    <div class="phone-body">${bodyHtml}</div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn ${tab === "home" ? "active" : ""}" type="button" onclick="appState.ownerTab='home';renderOwnerPhone()">
      <span class="mnav-ico">🏠</span><span class="mnav-txt">Trang chủ</span>
    </button>
    <button class="mnav-btn ${tab === "cfo" ? "active" : ""}" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()">
      <span class="mnav-ico">💼</span><span class="mnav-txt">Dòng tiền</span>
    </button>
    <button class="mnav-center-wrap" type="button" onclick="appState.ownerTab='copilot';renderOwnerPhone()">
      <span class="mnav-center-circle">✨</span>
      <span class="mnav-txt" style="color:${tab === "copilot" ? "var(--momo-magenta)" : "var(--muted)"};font-weight:700;margin-top:2px">Moni</span>
    </button>
    <button class="mnav-btn ${tab === "safety" ? "active" : ""}" type="button" onclick="appState.ownerTab='safety';renderOwnerPhone()">
      <span class="mnav-ico">🛡️</span><span class="mnav-txt">An toàn</span>
    </button>
    <button class="mnav-btn ${tab === "tax" ? "active" : ""}" type="button" onclick="appState.ownerTab='tax';renderOwnerPhone()">
      <span class="mnav-ico">🧾</span><span class="mnav-txt">Thuế 2026</span>
    </button>
  `;
}

function renderStaffPhone() {
  const user = appState.user;
  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head staff-theme">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">Quầy Thu Ngân · ${esc(user.full_name)}</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(user.merchant_name || "Cửa hàng")}</div>
        </div>
        <button class="head-logout" type="button" onclick="logout()">Thoát</button>
      </div>
    </div>
    <div class="phone-body">
      <div class="card" style="border-color:#a7f3d0;background:#ecfdf5">
        <strong style="font-size:12.5px;color:#065f46">🔒 Chế độ Nhân viên</strong>
        <p class="muted-sm" style="color:#047857;margin-bottom:0">
          Chỉ hiển thị thao tác thu ngân tại quầy. Số dư Túi Thần Tài, Vay Nhanh và Sổ Thuế của Chủ quán được bảo mật.
        </p>
      </div>
      ${emptySlotCard("🔊 Thu tiền VietQR (Loa Thần Tài)", "Ghi nhận đơn hàng QR & Tiền mặt trong ca")}
      ${emptySlotCard("🚨 Yêu cầu Hoàn đơn / Hủy bill", "Kiểm tra Khóa hoàn tiền ca đêm từ Chủ quán")}
    </div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn active" type="button" style="grid-column:span 5">
      <span class="mnav-ico">🔊</span><span class="mnav-txt">Quầy thu ngân POS</span>
    </button>
  `;
}

function renderAdminPortal() {
  const slot = ADMIN_SLOTS.find((s) => s.key === appState.adminSlot) || ADMIN_SLOTS[0];
  document.getElementById("adminNavList").innerHTML = ADMIN_SLOTS
    .map(
      (s) => `<button class="anav-btn ${s.key === appState.adminSlot ? "active" : ""}" type="button" onclick="appState.adminSlot='${s.key}';renderAdminPortal()">${esc(s.label)}</button>`
    )
    .join("");

  document.getElementById("adminMainPanel").innerHTML = `
    <div class="card">
      <span class="badge badge-pink">MoMo M4B Operations</span>
      <h2 class="card-h" style="font-size:18px;margin-top:6px">${esc(slot.label)}</h2>
      <p class="muted-sm">${esc(slot.desc)}</p>
      <div class="kpi-3" style="margin-top:12px">
        <div class="slot-empty"><div class="muted-sm">Tổng CASA Túi TT</div><strong>-- tỷ</strong></div>
        <div class="slot-empty"><div class="muted-sm">Vay Nhanh mở khóa</div><strong>-- tỷ</strong></div>
        <div class="slot-empty"><div class="muted-sm">Nhãn Đỏ chờ duyệt</div><strong>-- hồ sơ</strong></div>
      </div>
    </div>
    ${emptySlotCard("Khu vực điều hành: " + slot.label, slot.desc)}
  `;
}

function renderAuthenticatedView() {
  const user = appState.user;
  if (!user) return;
  if (user.role === "admin") {
    document.getElementById("mobileStage").classList.add("hidden");
    document.getElementById("adminStage").classList.remove("hidden");
    renderAdminPortal();
    return;
  }

  document.getElementById("adminStage").classList.add("hidden");
  document.getElementById("mobileStage").classList.remove("hidden");
  document.getElementById("authView").classList.add("hidden");
  document.getElementById("appPhoneView").classList.remove("hidden");
  if (user.role === "staff") {
    renderStaffPhone();
  } else {
    renderOwnerPhone();
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  if (getToken()) {
    const { ok, data } = await apiRequest("/api/v1/auth/me");
    if (ok) {
      appState.user = data;
      renderAuthenticatedView();
      return;
    }
    setToken("");
  }
});
