/* MoMo Mobile App Controller (4-Industry Adaptive CFO + 2-Way Consumer + Contextual Staff) */

const ADMIN_SLOTS = [
  { key: "casa", label: "📊 CASA & Vay Nhanh", desc: "Theo dõi số dư Túi Thần Tài giữ lại & Điểm Minh Bạch toàn mạng." },
  { key: "red_label", label: "🔴 Duyệt Nhãn Đỏ Toàn Mạng", desc: "Danh sách STK nghi vấn được đẩy lên từ Digital Pause B2B của các quán." },
  { key: "policy", label: "⚖️ Chính sách Thuế 2026", desc: "Điều chỉnh ngưỡng doanh thu 1 tỷ & trần chi tiền mặt không cần sửa code." },
];

const appState = {
  user: null,
  cfo: null,
  consumerHome: null,
  safetyOverview: null,
  mlAudit: null,
  staffShift: null,
  adminOverview: null,
  ownerTab: "home", // home | cfo | copilot | safety | tax
  consumerTab: "qr", // qr | debts | deposit
  safetySubTab: "b2b", // b2b | ml | msg
  selectedVendorInvoiceId: null,
  vendorCheckResult: null,
  messageCheckResult: null,
  staffRefundResult: null,
  showOfflineBench: false,
  cfoDebtTab: "payables", // payables | receivables (ban_le)
  selectedPayableGroup: "all",
  showAddPayableForm: false,
  showAddDebtForm: false,
  showAddDepositForm: false,
  showAddCodForm: false,
  adminSlot: "casa",
  hideBalance: false,
  demoResetEnabled: true,
  demoMerchantIds: ["cafe_moc", "taphoa_giahung", "spa_anyen", "shop_linhcod"],
  confirmSheet: null,
  copilotStatus: null,
  copilotPlanResult: null,
  copilotLoading: false,
  copilotQuestion: "Lập phương án xử lý dòng tiền 14 ngày tới và ưu tiên trả khoản nào trước?",
  cfoRagStatus: null,
  cfoRagResult: null,
  cfoRagLoading: false,
  cfoRagShowSources: false,
  cfoRagQuestion: "Dòng tiền 14 ngày tới có an toàn không và nên ưu tiên xử lý khoản nào?",
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtRichText(str) {
  return esc(str)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\n/g, "<br/>");
}

function fmtVnd(val) {
  const num = Math.round(Number(val) || 0);
  return num.toLocaleString("vi-VN") + "đ";
}

function fmtShort(val) {
  const num = Number(val) || 0;
  if (Math.abs(num) >= 1e9) return (num / 1e9).toFixed(2) + " tỷ";
  if (Math.abs(num) >= 1e6) return (num / 1e6).toFixed(1) + "tr";
  if (Math.abs(num) >= 1e3) return Math.round(num / 1e3) + "k";
  return String(Math.round(num));
}

function showToast(msg) {
  const el = document.getElementById("toastBanner");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._tid);
  showToast._tid = setTimeout(() => el.classList.add("hidden"), 3600);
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
  await enterAuthenticatedShell();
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
  await enterAuthenticatedShell();
}

function logout() {
  unmountSono();
  setToken("");
  appState.user = null;
  appState.cfo = null;
  appState.consumerHome = null;
  appState.safetyOverview = null;
  appState.mlAudit = null;
  appState.staffShift = null;
  appState.adminOverview = null;
  appState.vendorCheckResult = null;
  appState.messageCheckResult = null;
  appState.staffRefundResult = null;
  appState.copilotPlanResult = null;
  appState.copilotStatus = null;
  appState.cfoRagStatus = null;
  appState.cfoRagResult = null;
  appState.cfoRagLoading = false;
  appState.cfoRagShowSources = false;
  document.getElementById("adminStage").classList.add("hidden");
  document.getElementById("mobileStage").classList.remove("hidden");
  document.getElementById("authView").classList.remove("hidden");
  document.getElementById("appPhoneView").classList.add("hidden");
}

async function loadCfoDashboard() {
  const { ok, data } = await apiRequest("/api/v1/cfo/dashboard");
  if (ok) appState.cfo = data;
}

async function loadConsumerHome() {
  const { ok, data } = await apiRequest("/api/v1/consumer/home");
  if (ok) appState.consumerHome = data;
}

async function loadSafetyOverview() {
  const { ok, data } = await apiRequest("/api/v1/shield/overview");
  if (ok) appState.safetyOverview = data;
}

async function loadMlAudit() {
  const { ok, data } = await apiRequest("/api/v1/ml/audit");
  if (ok) appState.mlAudit = data;
}

async function loadStaffShift() {
  const { ok, data } = await apiRequest("/api/v1/staff/shift");
  if (ok) appState.staffShift = data;
}

async function loadAdminOverview() {
  const { ok, data } = await apiRequest("/api/v1/admin/overview");
  if (ok) appState.adminOverview = data;
}

async function loadCopilotStatus() {
  const { ok, data } = await apiRequest("/api/v1/copilot/status");
  if (ok) appState.copilotStatus = data;
}

async function loadCfoRagStatus() {
  const { ok, data } = await apiRequest("/api/v1/cfo/rag/status");
  if (ok) appState.cfoRagStatus = data;
}

async function switchOwnerTab(tab) {
  appState.ownerTab = tab;
  renderOwnerPhone();
  if (tab === "cfo") {
    await Promise.all([loadCfoDashboard(), loadCfoRagStatus()]);
    renderOwnerPhone();
  } else if (tab === "safety") {
    await Promise.all([loadSafetyOverview(), loadMlAudit()]);
    renderOwnerPhone();
  } else if (tab === "copilot") {
    await loadCopilotStatus();
    renderOwnerPhone();
  }
}

async function openSafetyForInvoice(invoiceId) {
  appState.selectedVendorInvoiceId = invoiceId;
  appState.vendorCheckResult = null;
  appState.safetySubTab = "b2b";
  await switchOwnerTab("safety");
}

async function switchOwnerToStaffMode() {
  const { ok, data } = await apiRequest("/api/v1/auth/switch-staff-mode", { method: "POST" });
  if (!ok) return showToast(data?.detail || "Ngành này chưa bật Chế độ Nhân viên.");
  setToken(data.access_token);
  appState.user = data.user;
  appState.cfo = null;
  appState.safetyOverview = null;
  appState.mlAudit = null;
  appState.staffRefundResult = null;
  await loadStaffShift();
  showToast("Đã khóa sang Chế độ Nhân viên (ẩn toàn bộ số dư & sổ thuế của Chủ quán)!");
  renderStaffPhone();
}

function emptySlotCard(title, subtitle) {
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:8px">
        <h3 class="card-h">${esc(title)}</h3>
        <span class="badge badge-pink">Bước sau</span>
      </div>
      <div class="slot-empty">
        <div style="font-size:13px;font-weight:700;color:#374151">${esc(subtitle)}</div>
        <div class="muted-sm" style="margin-bottom:0">Sẵn sàng lắp nối tiếp sau khi hoàn tất Bước #1 (CFO).</div>
      </div>
    </div>
  `;
}

function renderForecastSvg(days) {
  if (!days || !days.length) return "";
  const w = 340;
  const h = 115;
  const padX = 12;
  const padY = 14;
  const vals = days.map((d) => Number(d.projected_wallet));
  const minV = Math.min(0, ...vals);
  const maxV = Math.max(1000000, ...vals);
  const span = Math.max(1, maxV - minV);

  const pts = days.map((d, idx) => {
    const x = padX + (idx / (days.length - 1)) * (w - padX * 2);
    const y = h - padY - ((Number(d.projected_wallet) - minV) / span) * (h - padY * 2);
    return { x, y, d };
  });

  const zeroY = h - padY - ((0 - minV) / span) * (h - padY * 2);
  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const areaD = `${pathD} L${pts[pts.length - 1].x.toFixed(1)},${(h - padY).toFixed(1)} L${pts[0].x.toFixed(1)},${(h - padY).toFixed(1)} Z`;

  return `
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block">
      <defs>
        <linearGradient id="cfGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#059669" stop-opacity="0.26"/>
          <stop offset="100%" stop-color="#059669" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      <line x1="${padX}" y1="${zeroY.toFixed(1)}" x2="${w - padX}" y2="${zeroY.toFixed(1)}" stroke="#dc2626" stroke-dasharray="4 3" stroke-width="1"/>
      <path d="${areaD}" fill="url(#cfGrad)" />
      <path d="${pathD}" fill="none" stroke="#059669" stroke-width="2.4" stroke-linecap="round"/>
      <text x="${padX}" y="${h - 2}" font-size="9" fill="#6b7280">${esc(days[0].label)}</text>
      <text x="${w / 2 - 12}" y="${h - 2}" font-size="9" fill="#6b7280">${esc(days[6]?.label || "")}</text>
      <text x="${w - padX - 24}" y="${h - 2}" font-size="9" fill="#6b7280">${esc(days[days.length - 1].label)}</text>
    </svg>
  `;
}

function renderIndustrySpecialCards(cfo) {
  const feats = cfo.profile.features;
  const parts = [];

  // Service: Itemized Customer Deposits Escrow
  if (feats.deposit_escrow) {
    const addDepForm = appState.showAddDepositForm
      ? `
        <div style="background:#f8fafc;padding:10px;border-radius:12px;margin:8px 0">
          <div class="field"><label>Tên khách hàng</label><input id="depCust" class="input" placeholder="VD: Chị Lan"/></div>
          <div class="field"><label>Dịch vụ đặt cọc / Gói liệu trình</label><input id="depSvc" class="input" placeholder="VD: Gói chăm sóc da 5 buổi"/></div>
          <div class="field"><label>Số tiền cọc (đ)</label><input id="depAmt" type="number" class="input" value="2000000"/></div>
          <div class="btn-row">
            <button class="btn-sm-momo" type="button" onclick="submitDeposit()">Lưu &amp; Khóa tiền cọc</button>
            <button class="btn-outline-sm" type="button" onclick="appState.showAddDepositForm=false;renderOwnerPhone()">Hủy</button>
          </div>
        </div>
      `
      : "";

    const depList = (cfo.customer_deposits || [])
      .map((dp) => {
        const stBadge =
          dp.status === "completed"
            ? `<span class="badge badge-ok">Đã xong</span>`
            : dp.status === "refunded"
            ? `<span class="badge badge-danger">Đã hoàn</span>`
            : `<span class="badge badge-warn">Đang giữ cọc</span>`;
        const actions =
          dp.status === "holding"
            ? `<div class="btn-row" style="margin-top:6px">
                <button class="btn-sm-momo" type="button" onclick="settleDepositAction(${dp.id}, 'complete')">✓ Xong DV (Mở cọc)</button>
                <button class="btn-outline-sm" type="button" onclick="settleDepositAction(${dp.id}, 'refund')">↩ Hoàn cọc</button>
               </div>`
            : `<div class="muted-sm" style="margin:4px 0 0">Đã xử lý ngày ${esc(dp.settled_date)}</div>`;
        return `
          <div class="list-item">
            <div class="row-between">
              <div>
                <strong style="font-size:13px">${esc(dp.customer_name)}</strong>
                <div class="muted-sm" style="margin:2px 0">${esc(dp.service_name)} · Hẹn ${esc(dp.appt_date.split("-").reverse().join("/"))}</div>
              </div>
              ${stBadge}
            </div>
            <div class="row-between" style="margin-top:4px">
              <strong style="color:var(--amber)">${fmtVnd(dp.amount)}</strong>
            </div>
            ${actions}
          </div>
        `;
      })
      .join("");

    parts.push(`
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">🔒 Phiếu Cọc Khách (Khóa cứng)</h3>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddDepositForm=!appState.showAddDepositForm;renderOwnerPhone()">+ Nhận cọc</button>
        </div>
        <div style="font-size:19px;font-weight:800;color:var(--amber)">${fmtVnd(cfo.balances.escrow_deposit_balance)}</div>
        <div class="muted-sm">Hệ thống chặn quét Túi Thần Tài hoặc chi tiêu lạm vào phần tiền cọc đang giữ này.</div>
        ${addDepForm}
        ${depList || `<div class="muted-sm">Chưa có phiếu cọc nào.</div>`}
      </div>
    `);
  }

  // Online COD: Itemized COD Batches
  if (feats.cod_pending_bucket) {
    const addCodForm = appState.showAddCodForm
      ? `
        <div style="background:#f8fafc;padding:10px;border-radius:12px;margin:8px 0">
          <div class="row-2">
            <div class="field"><label>Sàn / ĐVVC</label><input id="codPlat" class="input" value="TikTok Shop"/></div>
            <div class="field"><label>Số đơn</label><input id="codCnt" type="number" class="input" value="12"/></div>
          </div>
          <div class="row-2">
            <div class="field"><label>Tổng thu hộ (Gross)</label><input id="codGross" type="number" class="input" value="4800000"/></div>
            <div class="field"><label>Phí sàn + Ship</label><input id="codFee" type="number" class="input" value="580000"/></div>
          </div>
          <div class="btn-row">
            <button class="btn-sm-momo" type="button" onclick="submitCodBatch()">Lưu lô COD chờ về</button>
            <button class="btn-outline-sm" type="button" onclick="appState.showAddCodForm=false;renderOwnerPhone()">Hủy</button>
          </div>
        </div>
      `
      : "";

    const codList = (cfo.cod_batches || [])
      .map((cb) => {
        const stBadge =
          cb.status === "settled"
            ? `<span class="badge badge-ok">Đã về Ví</span>`
            : cb.status === "returned"
            ? `<span class="badge badge-danger">Hoàn hàng</span>`
            : `<span class="badge badge-warn">Chờ đối soát</span>`;
        const actions =
          cb.status === "pending"
            ? `<div class="btn-row" style="margin-top:6px">
                <button class="btn-sm-momo" type="button" onclick="settleCodAction(${cb.id}, 'settle')">✓ Sàn giải ngân ${fmtShort(cb.net_amount)}</button>
                <button class="btn-outline-sm" type="button" onclick="settleCodAction(${cb.id}, 'return')">↩ Báo hoàn hàng</button>
               </div>`
            : `<div class="muted-sm" style="margin:4px 0 0">Xử lý ngày ${esc(cb.settled_date)}</div>`;
        return `
          <div class="list-item">
            <div class="row-between">
              <div>
                <strong style="font-size:13px">${esc(cb.platform_name)} (${cb.order_count} đơn)</strong>
                <div class="muted-sm" style="margin:2px 0">Thu hộ ${fmtShort(cb.gross_amount)} − Phí ${fmtShort(cb.fee_amount)} · Dự kiến ${esc(cb.expected_date.split("-").reverse().join("/"))}</div>
              </div>
              ${stBadge}
            </div>
            <div style="margin-top:4px"><strong style="color:var(--amber)">Thực nhận Net: ${fmtVnd(cb.net_amount)}</strong></div>
            ${actions}
          </div>
        `;
      })
      .join("");

    parts.push(`
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">🚚 Lô COD chờ sàn đối soát</h3>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddCodForm=!appState.showAddCodForm;renderOwnerPhone()">+ Tạo lô COD</button>
        </div>
        <div style="font-size:19px;font-weight:800;color:var(--amber)">${fmtVnd(cfo.balances.cod_pending_balance)}</div>
        <div class="muted-sm">Tiền COD chưa về Ví thật — đã tự động cộng dự kiến vào biểu đồ dòng tiền theo đúng ngày đối soát.</div>
        ${addCodForm}
        ${codList || `<div class="muted-sm">Chưa có lô COD nào.</div>`}
      </div>
    `);
  }

  return parts.join("");
}

function renderPayablesAndDebtsSection(cfo) {
  const feats = cfo.profile.features;
  const groups = cfo.payables_by_group || [];
  const activeTab = feats.customer_debt_book ? appState.cfoDebtTab : "payables";

  const twoWaySummary = feats.customer_debt_book && cfo.two_way_debt_summary
    ? `<div class="callout callout-blue" style="margin-bottom:10px">
         <strong>Cân đối 2 chiều:</strong> Khách nợ bạn <strong>${fmtShort(cfo.two_way_debt_summary.total_receivables)}</strong> vs. Bạn nợ mối sỉ <strong>${fmtShort(cfo.two_way_debt_summary.total_payables)}</strong>. (Nợ chưa thu chưa tính vào tiền thảnh thơi).
       </div>`
    : "";

  const twoWayTabs = feats.customer_debt_book
    ? `
      <div class="seg-tabs" style="margin-bottom:10px">
        <button class="seg-btn ${activeTab === "payables" ? "active" : ""}" type="button" onclick="appState.cfoDebtTab='payables';renderOwnerPhone()">📤 Phải trả NCC</button>
        <button class="seg-btn ${activeTab === "receivables" ? "active" : ""}" type="button" onclick="appState.cfoDebtTab='receivables';renderOwnerPhone()">📥 Khách mua chịu (${fmtShort(cfo.total_customer_receivables)})</button>
        <button class="seg-btn ${activeTab === "twoway" ? "active" : ""}" type="button" onclick="appState.cfoDebtTab='twoway';renderOwnerPhone()">🤝 Khách xác nhận</button>
      </div>
    `
    : "";

  if (activeTab === "twoway") {
    // Sổ Nợ hai phía: khách xác nhận khoản nợ trong ví của họ, nợ tự gạch khi khách quét QR.
    // Component nằm ở sono-views.js; được gắn sau khi render (mountSonoIfNeeded).
    return `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">📒 Công nợ 2 chiều (Tạp hóa)</h3>
          <a class="btn-outline-sm" href="/sono" target="_blank" rel="noopener" style="text-decoration:none">Xem hai phía ↗</a>
        </div>
        ${twoWaySummary}
        ${twoWayTabs}
        <div class="muted-sm" style="margin-bottom:8px">Khách xác nhận khoản nợ trong ví MoMo của họ. Nợ tự gạch khi khách quét QR mua hàng và chọn trả luôn nợ cũ.</div>
        <div id="sonoMount"></div>
      </div>
    `;
  }

  if (activeTab === "receivables") {
    const addDebtForm = appState.showAddDebtForm
      ? `
        <div style="background:#f8fafc;padding:10px;border-radius:12px;margin-bottom:10px">
          <div class="field"><label>Tên khách quen</label><input id="debtName" class="input" placeholder="VD: Cô Lan hàng nước"/></div>
          <div class="row-2">
            <div class="field"><label>Số tiền (đ)</label><input id="debtAmt" type="number" class="input" value="650000"/></div>
            <div class="field"><label>SĐT MoMo</label><input id="debtPhone" class="input" value="0909123456"/></div>
          </div>
          <div class="field"><label>Ghi chú hàng mua</label><input id="debtNote" class="input" value="Thùng mì + nước ngọt"/></div>
          <div class="btn-row">
            <button class="btn-sm-momo" type="button" onclick="submitCustomerDebt()">Lưu sổ nợ</button>
            <button class="btn-outline-sm" type="button" onclick="appState.showAddDebtForm=false;renderOwnerPhone()">Hủy</button>
          </div>
        </div>
      `
      : "";

    const debtsHtml = (cfo.customer_debts || [])
      .map((d) => {
        const isPaid = d.status === "paid";
        return `
          <div class="list-item">
            <div class="row-between">
              <div>
                <strong style="font-size:13px">${esc(d.customer_name)}</strong>
                <div class="muted-sm" style="margin:2px 0">${esc(d.note)} · Hạn ${esc(d.due_date.split("-").reverse().join("/"))}</div>
              </div>
              <span class="badge ${isPaid ? "badge-ok" : "badge-warn"}">${isPaid ? "Đã thu" : "Chưa trả"}</span>
            </div>
            <div style="margin-top:6px"><strong style="color:var(--momo-magenta)">${fmtVnd(d.amount)}</strong></div>
            ${
              isPaid
                ? `<div class="muted-sm" style="margin:4px 0 0">Đã gạch nợ ngày ${esc(d.paid_date)}</div>`
                : `<div class="btn-row" style="margin-top:6px">
                    <button class="btn-sm-momo" type="button" onclick="collectDebtAction(${d.id}, 'momo_qr')">📲 Khách trả MoMo</button>
                    <button class="btn-outline-sm" type="button" onclick="collectDebtAction(${d.id}, 'cash')">💵 Đã thu tiền mặt</button>
                   </div>`
            }
          </div>
        `;
      })
      .join("");

    return `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">📒 Công nợ 2 chiều (Tạp hóa)</h3>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddDebtForm=!appState.showAddDebtForm;renderOwnerPhone()">+ Ghi nợ khách</button>
        </div>
        ${twoWaySummary}
        ${twoWayTabs}
        ${addDebtForm}
        ${debtsHtml || `<div class="muted-sm">Chưa có khách nào mua chịu.</div>`}
      </div>
    `;
  }

  const groupButtons = `
    <div class="group-grid">
      ${groups
        .map(
          (g) => `
          <button class="group-chip ${appState.selectedPayableGroup === g.code ? "active" : ""}" type="button" onclick="togglePayableFilter('${g.code}')">
            <div class="row-between">
              <span style="font-size:11px;font-weight:700">${g.icon} ${esc(g.label)}</span>
              <span style="font-size:10.5px;color:var(--muted)">${g.share_pct}%</span>
            </div>
            <div style="font-size:13px;font-weight:800;color:var(--momo-magenta);margin-top:2px">${fmtVnd(g.pending_amount)}</div>
          </button>
        `
        )
        .join("")}
    </div>
  `;

  const groupOptions = groups.map((g) => `<option value="${esc(g.code)}">${esc(g.label)}</option>`).join("");
  const addPayableForm = appState.showAddPayableForm
    ? `
      <div style="background:#f8fafc;padding:10px;border-radius:12px;margin-bottom:10px">
        <div class="field"><label>Nhóm chi đặc thù (${esc(cfo.profile.short_label)})</label><select id="payGroup" class="input">${groupOptions}</select></div>
        <div class="field"><label>Tên đối tác / Khoản phải trả</label><input id="payName" class="input" placeholder="VD: Nhập sữa tuần mới"/></div>
        <div class="row-2">
          <div class="field"><label>Số tiền (đ)</label><input id="payAmt" type="number" class="input" value="4500000"/></div>
          <div class="field"><label>Ghi chú</label><input id="payNote" class="input" value="Công nợ định kỳ"/></div>
        </div>
        <div class="btn-row">
          <button class="btn-sm-momo" type="button" onclick="submitPayable()">Lưu khoản phải trả</button>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddPayableForm=false;renderOwnerPhone()">Hủy</button>
        </div>
      </div>
    `
    : "";

  const filteredPayables = (cfo.payables || []).filter(
    (p) => appState.selectedPayableGroup === "all" || p.expense_group === appState.selectedPayableGroup
  );

  const payablesListHtml = filteredPayables
    .map((p) => {
      const isPaid = p.status === "paid";
      const grpMeta = groups.find((g) => g.code === p.expense_group);
      const depositTag = p.expense_group === "coc_vo_ket" ? `<span class="badge badge-ok" style="margin-left:4px">Thu hồi được</span>` : "";
      return `
        <div class="list-item">
          <div class="row-between">
            <div>
              <strong style="font-size:13px">${esc(p.supplier_name)}</strong>${depositTag}
              <div class="muted-sm" style="margin:2px 0">${grpMeta ? grpMeta.icon + " " + esc(grpMeta.label) : esc(p.expense_group)} · Hạn ${esc(p.due_date.split("-").reverse().join("/"))}</div>
            </div>
            <span class="badge ${isPaid ? "badge-ok" : p.days_left <= 3 ? "badge-danger" : "badge-warn"}">
              ${isPaid ? "Đã trả" : `Còn ${p.days_left} ngày`}
            </span>
          </div>
          <div class="row-between" style="margin-top:6px">
            <strong>${fmtVnd(p.amount)}</strong>
            ${
              isPaid
                ? `<span class="muted-sm" style="margin:0">Đã trả ${esc(p.paid_date)}</span>`
                : `<div class="btn-row">
                    <button class="btn-outline-sm" type="button" onclick="openSafetyForInvoice(${p.id})">🛡️ Soi STK</button>
                    <button class="btn-sm-momo" type="button" onclick="openPayConfirmSheet(${p.id})">Thanh toán</button>
                   </div>`
            }
          </div>
        </div>
      `;
    })
    .join("");

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:8px">
        <h3 class="card-h">📦 Các khoản phải trả (${esc(cfo.profile.short_label)})</h3>
        <button class="btn-outline-sm" type="button" onclick="appState.showAddPayableForm=!appState.showAddPayableForm;renderOwnerPhone()">+ Thêm khoản chi</button>
      </div>
      ${twoWaySummary}
      ${twoWayTabs}
      ${groupButtons}
      ${addPayableForm}
      ${payablesListHtml || `<div class="muted-sm">Không có khoản phải trả nào trong nhóm này.</div>`}
    </div>
  `;
}

function decisionBadgeHtml(decision) {
  if (decision === "HOLD") return `<span class="badge badge-danger">HOLD · Tạm chặn</span>`;
  if (decision === "CAUTION") return `<span class="badge badge-warn">CAUTION · Đối chiếu</span>`;
  return `<span class="badge badge-ok">ALLOW · An toàn</span>`;
}

function decisionCalloutClass(decision) {
  if (decision === "HOLD") return "callout-danger";
  if (decision === "CAUTION") return "callout-warn";
  return "callout-ok";
}

function renderSafetyTab(cfo) {
  const ov = appState.safetyOverview;
  const ml = appState.mlAudit;
  const sub = appState.safetySubTab || "b2b";

  const subNav = `
    <div class="card">
      <div class="seg-tabs" style="margin-bottom:0">
        <button class="seg-btn ${sub === "b2b" ? "active" : ""}" type="button" onclick="appState.safetySubTab='b2b';renderOwnerPhone()">🏦 Đổi STK</button>
        <button class="seg-btn ${sub === "ml" ? "active" : ""}" type="button" onclick="appState.safetySubTab='ml';renderOwnerPhone()">🚨 Hoàn POS</button>
        <button class="seg-btn ${sub === "msg" ? "active" : ""}" type="button" onclick="appState.safetySubTab='msg';renderOwnerPhone()">📩 Tin nhắn</button>
      </div>
    </div>
  `;

  if (sub === "b2b") {
    const pendingInvs = ov?.pending_invoices || (cfo?.payables || []).filter((p) => p.status === "pending");
    const chosenInv =
      pendingInvs.find((i) => i.id === Number(appState.selectedVendorInvoiceId)) || pendingInvs[0] || null;
    if (chosenInv && !appState.selectedVendorInvoiceId) {
      appState.selectedVendorInvoiceId = chosenInv.id;
    }

    const invOpts = pendingInvs
      .map(
        (i) =>
          `<option value="${i.id}" ${chosenInv && i.id === chosenInv.id ? "selected" : ""}>${esc(i.supplier_name)} (${fmtShort(i.amount)})</option>`
      )
      .join("");

    const vRes = appState.vendorCheckResult;
    const vResHtml = vRes
      ? `
        <div class="card" style="border-color:${vRes.decision === "HOLD" ? "#fecaca" : vRes.decision === "CAUTION" ? "#fde68a" : "#a7f3d0"}">
          <div class="row-between" style="margin-bottom:6px">
            <h3 class="card-h">${esc(vRes.title)}</h3>
            ${decisionBadgeHtml(vRes.decision)}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
            <span class="badge badge-pink">Rủi ro: ${Math.round(vRes.risk_score)}/100</span>
            ${vRes.blind_spot_alert ? `<span class="badge badge-danger">Điểm mù Nhãn Xanh MoMo</span>` : ""}
            ${vRes.pause_seconds > 0 ? `<span class="badge badge-warn">⏸ Digital Pause ${vRes.pause_seconds}s</span>` : ""}
          </div>
          <div class="callout ${decisionCalloutClass(vRes.decision)}" style="margin-bottom:8px">
            ${(vRes.reasons || []).map((r) => `<div>• ${esc(r)}</div>`).join("")}
          </div>
          <div class="muted-sm">Trạng thái mạng lưới: <strong>${esc(vRes.network_label || "")}</strong></div>
          <div class="btn-row" style="margin-top:8px">
            ${
              vRes.can_report_red_label
                ? `<button class="btn-danger-sm" type="button" onclick="runVendorAction(${vRes.id}, 'report_red_label')">🚨 Báo MoMo gắn Nhãn Đỏ</button>`
                : ""
            }
            <button class="btn-sm-momo" type="button" onclick="runVendorAction(${vRes.id}, 'verify_and_pay')">✅ Xác minh &amp; Thanh toán CFO</button>
          </div>
        </div>
      `
      : "";

    const memList = (ov?.vendor_memory || [])
      .slice(0, 4)
      .map(
        (m) => `
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">${esc(m.supplier_name)}</strong>
            <span class="badge badge-ok">Đã xác thực</span>
          </div>
          <div class="muted-sm" style="margin:2px 0">STK: <strong>${esc(m.account_number)}</strong> · ${esc(m.account_holder)}</div>
        </div>
      `
      )
      .join("");

    return `
      ${subNav}
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">🛡️ Soi STK Nhà cung cấp (Vendor Memory)</h3>
          <span class="badge badge-pink">${ov?.network_protection?.approved_red_labels ?? 0} Nhãn Đỏ</span>
        </div>
        <div class="muted-sm">Đối chiếu STK chuyển tiền với lịch sử nội bộ của quán — bắt được STK trắng chưa ai tố cáo.</div>
        ${
          pendingInvs.length
            ? `<div class="field"><label>Chọn hóa đơn chờ trả từ Sổ CFO</label><select id="vInvId" class="input" onchange="onSelectSafetyInvoice(this.value)">${invOpts}</select></div>`
            : ""
        }
        <div class="quick-chips" style="margin-bottom:10px">
          <button class="qchip" type="button" onclick="presetVendorTest('known')">✓ Đúng STK quen</button>
          <button class="qchip" type="button" onclick="presetVendorTest('hard_neg')">⚖️ Đổi NH thật (Hard Neg)</button>
          <button class="qchip" type="button" onclick="presetVendorTest('scam')">🚨 Giả NCC (STK trắng)</button>
        </div>
        <div class="field"><label>Tên Nhà cung cấp</label><input id="vSup" class="input" value="${esc(chosenInv?.supplier_name || "Cà Phê Đà Lạt Roastery")}"/></div>
        <div class="row-2">
          <div class="field"><label>Số tài khoản nhận</label><input id="vAcct" class="input" value="${esc(chosenInv?.account_number || "190344556677")}"/></div>
          <div class="field"><label>Tên chủ TK nhận</label><input id="vHolder" class="input" value="${esc(chosenInv?.account_holder || "CONG TY CA PHE DA LAT")}"/></div>
        </div>
        <div class="row-2">
          <div class="field"><label>Ngân hàng</label><input id="vBank" class="input" value="${esc(chosenInv?.bank_name || "Techcombank")}"/></div>
          <div class="field"><label>Số tiền (đ)</label><input id="vAmt" type="number" class="input" value="${chosenInv?.amount || 12500000}"/></div>
        </div>
        <div class="field"><label>Tin nhắn / Yêu cầu đi kèm (nếu có)</label><textarea id="vMsg" class="input" rows="2" placeholder="VD: TK công ty đang bảo trì đối soát, chuyển gấp sang STK cá nhân..."></textarea></div>
        <button class="btn-momo btn-full" type="button" onclick="submitVendorCheck()">Kiểm tra trước khi chuyển tiền</button>
      </div>
      ${vResHtml}
      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">📒 Hồ sơ NCC đã xác thực tại quán</h3>
        ${memList || `<div class="muted-sm">Chưa có lịch sử giao dịch đã xác thực.</div>`}
      </div>
    `;
  }

  if (sub === "ml") {
    const locked = Boolean(ml?.merchant?.refund_lock ?? ov?.merchant?.refund_lock ?? false);
    const base = ml?.live_baseline || {};
    const events = ml?.refund_events || [];
    const bench = ml?.offline_benchmark || null;

    const evListHtml = events.length
      ? events
          .map((e) => {
            const shapBars = (e.context?.treeshap || [])
              .map(
                (s) => `
              <div class="shap-row">
                <div class="row-between" style="font-size:11px">
                  <span>${esc(s.label)}</span>
                  <strong>${s.impact === "increase" ? "+" : "-"}${s.share_pct}%</strong>
                </div>
                <div class="shap-bar-track"><div class="shap-bar-fill ${s.impact === "decrease" ? "safe" : ""}" style="width:${Math.min(100, s.share_pct)}%"></div></div>
              </div>
            `
              )
              .join("");
            const fbRow =
              e.owner_feedback === "pending"
                ? `<div class="btn-row" style="margin-top:8px">
                    <button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${e.id}, 'false_positive')">✅ Hợp lệ (Báo nhầm)</button>
                    <button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${e.id}, 'confirmed_fraud')">🚨 Xác nhận gian lận</button>
                   </div>`
                : `<div class="muted-sm" style="margin-top:6px">Phản hồi Chủ quán: <strong>${esc(e.owner_feedback)}</strong></div>`;
            return `
              <div class="list-item">
                <div class="row-between">
                  <strong style="font-size:12.5px">${esc(e.title)}</strong>
                  ${decisionBadgeHtml(e.decision)}
                </div>
                <div class="muted-sm">${esc(e.summary)} · Điểm ${Math.round(e.risk_score)}/100</div>
                ${shapBars}
                ${fbRow}
              </div>
            `;
          })
          .join("")
      : `<div class="muted-sm">Chưa có lệnh hoàn đơn bất thường. Thử bấm <strong>🧑‍🍳 Giao quầy</strong> để nhân viên thực hiện 1 lệnh hoàn tiền kiểm chứng!</div>`;

    const benchHtml =
      appState.showOfflineBench && bench
        ? `
          <div style="background:#f8fafc;padding:10px;border-radius:12px;margin-top:8px;font-size:11.5px">
            <div><strong>Time-Split (Ngày 61–90):</strong> PR-AUC ${bench.time_split.pr_auc} · Recall ${bench.time_split.recall_pct}% · Bỏ sót ${bench.time_split.miss_rate_fnr_pct}% · Báo nhầm Hard-Neg ${bench.time_split.hard_negative_fpr_pct}%</div>
            <div style="margin-top:4px"><strong>Merchant-Split (10 quán mới):</strong> PR-AUC ${bench.merchant_split.pr_auc} · Recall ${bench.merchant_split.recall_pct}% · Báo nhầm Hard-Neg ${bench.merchant_split.hard_negative_fpr_pct}%</div>
            <div class="muted-sm" style="margin-top:6px;font-size:11px">⚠️ <strong>Giới hạn FCA:</strong> ${esc(bench.fca_caveat)}</div>
          </div>
        `
        : "";

    return `
      ${subNav}
      <div class="card" style="border-color:${locked ? "#fecaca" : "#e5e7eb"}">
        <div class="row-between">
          <div>
            <h3 class="card-h">🔒 Khóa hoàn tiền quầy POS</h3>
            <div class="muted-sm">${locked ? "Đang KHÓA: Nhân viên bị chặn hoàn tiền (HTTP 403)." : "Đang MỞ: ML + Mule-Trap Guard tự động giám sát mọi lệnh hoàn."}</div>
          </div>
          <button class="${locked ? "btn-danger-sm" : "btn-sm-momo"}" type="button" onclick="toggleRefundLockAction()">
            ${locked ? "🔓 Mở khóa" : "🔒 Bật khóa"}
          </button>
        </div>
        <div class="kpi-3" style="margin-top:10px">
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Thu hôm nay</div><strong>${fmtShort(base.today_sales || 0)}</strong></div>
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Tỷ lệ hoàn</div><strong>${base.refund_rate_pct || 0}%</strong></div>
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Báo nhầm (FP)</div><strong>${base.owner_false_positive_count || 0} ca</strong></div>
        </div>
      </div>

      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">🧠 Nhật ký Kiểm toán ML &amp; TreeSHAP</h3>
          <span class="badge badge-pink">${events.length} sự kiện</span>
        </div>
        ${evListHtml}
      </div>

      <div class="card">
        <div class="row-between">
          <strong style="font-size:12.5px">📊 Đánh giá Time-Split &amp; Merchant-Split</strong>
          <button class="btn-outline-sm" type="button" onclick="appState.showOfflineBench=!appState.showOfflineBench;renderOwnerPhone()">
            ${appState.showOfflineBench ? "Thu gọn" : "Xem số liệu"}
          </button>
        </div>
        ${benchHtml}
      </div>
    `;
  }

  const mRes = appState.messageCheckResult;
  const liveFacts = ov?.context_facts || [];
  const mResHtml = mRes
    ? `
      <div class="card" style="border-color:${mRes.decision === "HOLD" ? "#fecaca" : mRes.decision === "CAUTION" ? "#fde68a" : "#a7f3d0"}">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">${esc(mRes.title)}</h3>
          ${decisionBadgeHtml(mRes.decision)}
        </div>
        <div class="callout ${decisionCalloutClass(mRes.decision)}" style="margin-bottom:8px">
          ${(mRes.reasons || []).map((r) => `<div>• ${esc(r)}</div>`).join("")}
        </div>
        <div class="callout callout-blue">
          <strong>🧾 Đối chiếu dữ liệu thật của quán:</strong>
          ${(mRes.context_facts || []).map((f) => `<div>• ${esc(f)}</div>`).join("")}
        </div>
        ${
          mRes.decision !== "ALLOW"
            ? `<div class="btn-row" style="margin-top:8px">
                <button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${mRes.id}, 'confirmed_fraud')">🚨 Báo cáo lên MoMo Ops</button>
               </div>`
            : ""
        }
      </div>
    `
    : "";

  return `
    ${subNav}
    <div class="card">
      <h3 class="card-h" style="margin-bottom:4px">📩 Soi tin nhắn Thuế / Ngân hàng giả mạo</h3>
      <div class="muted-sm">Kết hợp quét link `.apk`/tên miền ngoài `.gov.vn` và <strong>đối chiếu thẳng với Doanh thu &amp; Công nợ thật của quán</strong>.</div>
      <div class="quick-chips" style="margin-bottom:10px">
        <button class="qchip" type="button" onclick="presetScamMsg('tax_apk')">🚨 Giả Thuế + .apk</button>
        <button class="qchip" type="button" onclick="presetScamMsg('etax_real')">✓ eTax .gov.vn thật</button>
        <button class="qchip" type="button" onclick="presetScamMsg('bank_otp')">🚨 Giả Bank đòi OTP</button>
      </div>
      <div class="field"><label>Người gửi / Đầu số / Zalo</label><input id="scamSender" class="input" value="Zalo: Cán bộ Thuế KV"/></div>
      <div class="field"><label>Nội dung tin nhắn hoặc đường link nhận được</label><textarea id="scamText" class="input" rows="3" placeholder="Dán tin nhắn nghi ngờ vào đây..."></textarea></div>
      <button class="btn-momo btn-full" type="button" onclick="submitMessageScan()">Quét &amp; Đối chiếu sổ quán</button>
    </div>
    ${mResHtml}
    ${
      liveFacts.length && !mRes
        ? `<div class="card"><div class="callout callout-blue"><strong>Dữ liệu thật đang dùng để bảo vệ bạn:</strong>${liveFacts.map((f) => `<div>• ${esc(f)}</div>`).join("")}</div></div>`
        : ""
    }
  `;
}

function renderAgentActionBox(agent) {
  if (!agent) return "";
  const sev = agent.severity || (agent.mode === "withdraw_from_ttt" ? "warn" : "ok");
  const cls = sev === "danger" ? "callout-danger" : sev === "warn" ? "callout-warn" : "callout-ok";
  const ctaBtn =
    sev === "danger" || sev === "warn"
      ? `<button class="${sev === "danger" ? "btn-danger-sm" : "btn-sm-momo"}" style="margin-top:8px" type="button" onclick="openMoniDeficitPlanner()">✨ Lập kế hoạch xử lý với Moni AI</button>`
      : "";
  return `
    <div class="card" style="${sev === "danger" ? "border-color:#fecaca" : ""}">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">${sev === "danger" ? "🚨 Cảnh báo Rủi ro Dòng tiền" : "🤖 Nhận định Dòng tiền CFO"}</h3>
        ${sev === "danger" ? `<span class="badge badge-danger">Âm ${fmtShort(agent.deficit_amount || 0)}</span>` : ""}
      </div>
      <div class="callout ${cls}">
        <strong>${esc(agent.title)}</strong>
        <div style="margin-top:3px">${esc(agent.message)}</div>
        ${ctaBtn}
      </div>
    </div>
  `;
}

function renderCashflowRagSection(cfo) {
  const st = appState.cfoRagStatus;
  const res = appState.cfoRagResult;
  const hasKey = Boolean(st?.has_api_key);
  const modelName = st?.model || "gemini-3.5-flash";
  const corpusCnt = st?.corpus?.total_chunks ?? 0;

  let resultHtml = "";
  if (appState.cfoRagLoading) {
    resultHtml = `<div class="callout callout-blue" style="margin-top:10px">⏳ Đang truy xuất dữ liệu dòng tiền &amp; phân tích với ${esc(modelName)}...</div>`;
  } else if (res) {
    const isGemini = res.engine_mode === "gemini_rag";
    const stats = res.retrieval_stats || {};
    const metricsHtml = (res.key_metrics || []).length
      ? `<div class="rag-metrics">${res.key_metrics.map((m) => `<span class="rag-metric-pill">${esc(m)}</span>`).join("")}</div>`
      : "";
    const recsHtml = (res.action_recommendations || []).length
      ? `<div style="margin-top:8px;font-size:12px"><strong>Khuyến nghị hành động:</strong>${res.action_recommendations.map((r) => `<div style="margin-top:3px">• ${esc(r)}</div>`).join("")}</div>`
      : "";

    let planHtml = "";
    if (res.verified_plan) {
      const vp = res.verified_plan;
      const sim = vp.simulation || {};
      const bef = sim.before || {};
      const aft = sim.after || {};
      const solved = Boolean(sim.solves_deficit);
      planHtml = `
        <div class="formula-box" style="margin-top:10px;border-color:${solved ? "#a7f3d0" : "#fde68a"}">
          <div class="row-between" style="margin-bottom:4px">
            <strong style="font-size:12px">${esc(vp.title)}</strong>
            <span class="badge ${solved ? "badge-ok" : "badge-warn"}">${solved ? "✅ Hết âm quỹ" : "⚠️ Kiểm chứng mô phỏng"}</span>
          </div>
          <div class="formula-row"><span>Min dự báo trước</span><strong>${fmtVnd(bef.min_projected_wallet || 0)}</strong></div>
          <div class="formula-row formula-total" style="color:${solved ? "var(--emerald)" : "var(--amber)"}"><span>Min dự báo sau</span><strong>${fmtVnd(aft.min_projected_wallet || 0)}</strong></div>
          <button class="${solved ? "btn-emerald" : "btn-sm-momo"} btn-full" style="margin-top:8px" type="button" onclick="openRagPlanConfirmSheet()">✅ Duyệt &amp; Thực thi phương án</button>
        </div>
      `;
    }

    const sources = res.sources || [];
    const sourcesHtml = appState.cfoRagShowSources
      ? sources
          .map(
            (s) => `
            <div class="rag-source-item">
              <div class="row-between">
                <strong>[${esc(s.ref)}] ${esc(s.title)}</strong>
                <span class="badge badge-pink">${esc(s.source_type)} · ${s.score}</span>
              </div>
              <div class="muted-sm" style="margin:3px 0 0;font-size:11px">${esc(s.snippet)}</div>
            </div>
          `
          )
          .join("")
      : "";

    const followUpsHtml = (res.follow_up_questions || []).length
      ? `<div class="quick-chips" style="margin-top:8px">${res.follow_up_questions.map((fq) => `<button class="qchip" type="button" onclick="askCashflowRag(${esc(JSON.stringify(fq))})">↪ ${esc(fq)}</button>`).join("")}</div>`
      : "";

    resultHtml = `
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #e5e7eb">
        <div class="row-between" style="margin-bottom:6px">
          <span class="badge ${isGemini ? "badge-ok" : "badge-pink"}">${isGemini ? `✨ ${esc(res.model)} · RAG` : "🧮 RAG Nội bộ"}</span>
          <span class="muted-sm" style="margin:0;font-size:11px">Truy xuất ${stats.retrieved_count || sources.length}/${stats.total_chunks || "?"} nguồn · ${stats.vector_used ? "Gemini Embed + BM25" : "Lexical"} (${stats.latency_ms || 0}ms)</span>
        </div>
        <div class="callout callout-blue" style="margin-bottom:4px">${fmtRichText(res.answer)}</div>
        ${metricsHtml}
        ${recsHtml}
        ${planHtml}
        <div style="margin-top:8px">
          <button class="btn-outline-sm" type="button" onclick="appState.cfoRagShowSources=!appState.cfoRagShowSources;renderOwnerPhone()">
            📚 ${appState.cfoRagShowSources ? "Ẩn" : "Xem"} ${sources.length} nguồn RAG đã truy xuất
          </button>
          ${sourcesHtml}
        </div>
        ${followUpsHtml}
        <div class="muted-sm" style="font-size:10.5px;margin-top:6px">${esc(res.status_note || "")}</div>
      </div>
    `;
  }

  return `
    <div class="card rag-card">
      <div class="row-between" style="margin-bottom:4px">
        <h3 class="card-h">🤖 RAG Quản lý Dòng tiền</h3>
        <span class="badge ${hasKey ? "badge-ok" : "badge-pink"}">${hasKey ? `✨ ${esc(modelName)}` : "🧮 Offline RAG"}</span>
      </div>
      <div class="muted-sm" style="font-size:11.5px">
        ${esc(st?.notes || `Truy xuất thông minh ${corpusCnt ? corpusCnt + " nguồn" : "dữ liệu"}: số dư, dự báo 14 ngày, công nợ &amp; quy tắc dòng tiền.`)}
      </div>
      <div class="quick-chips" style="margin:8px 0">
        <button class="qchip" type="button" onclick="askCashflowRag('Tiền thảnh thơi hiện tại bao nhiêu và có nên quét Túi Thần Tài không?')">💧 Túi Thần Tài?</button>
        <button class="qchip" type="button" onclick="askCashflowRag('14 ngày tới có ngày nào âm quỹ không và vì khoản nào?')">📉 Rủi ro âm quỹ?</button>
        <button class="qchip" type="button" onclick="askCashflowRag('Công nợ khách mua chịu và Sổ Nợ hai phía ảnh hưởng dòng tiền thế nào?')">📒 Công nợ &amp; Sổ Nợ</button>
        <button class="qchip" type="button" onclick="askCashflowRag('Có khoản phải trả nào từ 5 triệu trở lên cần lưu ý chuyển khoản không?')">🧾 Hóa đơn ≥5tr</button>
      </div>
      <div class="field" style="margin-bottom:8px">
        <textarea id="cfoRagQuestionInput" class="input" rows="2" placeholder="Hỏi về dòng tiền, công nợ, Túi Thần Tài, lô COD...">${esc(appState.cfoRagQuestion)}</textarea>
      </div>
      <button class="btn-momo btn-full" type="button" onclick="askCashflowRag()">Phân tích dòng tiền bằng RAG</button>
      ${resultHtml}
    </div>
  `;
}

function renderCopilotTab(cfo) {
  const statusNote = appState.copilotStatus?.notes || "";
  const res = appState.copilotPlanResult;
  const fc = cfo?.forecast;
  const ag = cfo?.agent_action;

  const alertStrip =
    ag && (ag.severity === "danger" || ag.severity === "warn")
      ? `<div class="callout ${ag.severity === "danger" ? "callout-danger" : "callout-warn"}" style="margin-bottom:10px">
           <strong>${esc(ag.title)}</strong><br/>${esc(ag.message)}
         </div>`
      : "";

  const planCardsHtml = appState.copilotLoading
    ? `<div class="card"><div class="callout callout-blue">⏳ Đang phân tích số liệu thật và chạy mô phỏng lại từng phương án...</div></div>`
    : res
    ? `
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">💡 Phân tích từ Moni CFO</h3>
          <span class="badge ${res.engine_mode === "qwen_structured" || res.engine_mode === "gemini_structured" ? "badge-ok" : "badge-pink"}">
            ${res.engine_mode === "gemini_structured" ? "✨ Gemini Structured" : res.engine_mode === "qwen_structured" ? "🤖 Qwen Structured" : "🧮 Lập kế hoạch đối chiếu"}
          </span>
        </div>
        <div class="callout callout-blue" style="margin-bottom:6px">
          <strong>Trả lời trực tiếp:</strong> ${esc(res.direct_answer)}
        </div>
        <div class="muted-sm" style="margin-bottom:0"><strong>Căn cứ số liệu:</strong> ${esc(res.diagnosis)}</div>
        <div class="muted-sm" style="font-size:11px;margin-top:4px">${esc(res.llm_status_note || "")}</div>
      </div>

      ${(res.options || [])
        .map((opt, idx) => {
          const sim = opt.simulation || {};
          const bef = sim.before || {};
          const aft = sim.after || {};
          const solved = Boolean(sim.solves_deficit);
          const stepsHtml = (opt.steps || [])
            .map(
              (s) => `
            <div class="list-item" style="padding:6px 0">
              <div class="row-between">
                <strong style="font-size:12px">Bước ${s.priority}: ${esc(s.impact_note || s.action_type)}</strong>
                <span class="badge ${s.feasible ? "badge-ok" : "badge-warn"}">${s.feasible ? esc(s.deadline || "Khả thi") : "Hết nguồn"}</span>
              </div>
              <div class="muted-sm" style="margin:2px 0">${esc(s.why)}</div>
            </div>
          `
            )
            .join("");

          return `
            <div class="card" style="border-color:${solved ? "#a7f3d0" : "#fde68a"}">
              <div class="row-between" style="margin-bottom:4px">
                <h3 class="card-h">${esc(opt.title)}</h3>
                <span class="badge ${solved ? "badge-ok" : "badge-warn"}">
                  ${solved ? "✅ Hết âm quỹ" : `⚠️ Còn thiếu ${fmtShort(aft.remaining_gap || 0)}`}
                </span>
              </div>
              <div class="muted-sm">${esc(opt.summary)}</div>
              <div class="formula-box" style="margin:8px 0">
                <div class="formula-row"><span>Dự báo thấp nhất TRƯỚC kế hoạch</span><strong style="color:${(bef.min_projected_wallet || 0) < 0 ? "var(--crimson)" : "var(--ink)"}">${fmtVnd(bef.min_projected_wallet || 0)}</strong></div>
                <div class="formula-row formula-total" style="color:${solved ? "var(--emerald)" : "var(--amber)"}"><span>Kiểm chứng lại SAU kế hoạch</span><strong>${fmtVnd(aft.min_projected_wallet || 0)}</strong></div>
              </div>
              ${stepsHtml}
              <button class="${solved ? "btn-emerald" : "btn-sm-momo"} btn-full" style="margin-top:10px" type="button" onclick="openPlanConfirmSheet(${idx})">
                ✅ Duyệt &amp; Thực thi phương án này
              </button>
            </div>
          `;
        })
        .join("")}
    `
    : "";

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">✨ Trợ lý Lập kế hoạch Moni CFO</h3>
        <span class="badge badge-pink">${fc?.model_meta?.observed_days || 0} ngày lịch sử</span>
      </div>
      ${alertStrip}
      <div class="muted-sm">${esc(statusNote || "Hỏi theo tình huống kinh doanh thật — hệ thống tự lập phương án và chạy mô phỏng lại để kiểm chứng.")}</div>
      <div class="quick-chips" style="margin:8px 0 10px">
        <button class="qchip" type="button" onclick="askCopilotPlanner('Tuần tới trả lương thì còn đủ tiền nhập hàng không?')">💼 Lương &amp; nhập hàng?</button>
        <button class="qchip" type="button" onclick="askCopilotPlanner('Lập phương án xử lý thiếu hụt dòng tiền 14 ngày tới và xếp thứ tự ưu tiên')">🛟 Gỡ thiếu hụt 14 ngày</button>
        <button class="qchip" type="button" onclick="askCopilotPlanner('Nên thu nợ khách hay thương lượng giãn hóa đơn nào trước?')">⚖️ So sánh phương án</button>
      </div>
      <div class="field">
        <label>Câu hỏi tài chính của bạn</label>
        <textarea id="copilotQuestionInput" class="input" rows="2">${esc(appState.copilotQuestion)}</textarea>
      </div>
      <button class="btn-momo btn-full" type="button" onclick="askCopilotPlanner()">Phân tích số liệu &amp; Lập phương án</button>
    </div>

    ${planCardsHtml}

    <div class="card">
      <h3 class="card-h" style="margin-bottom:4px">🎙️ Ghi sổ nhanh (Văn bản / Giọng nói)</h3>
      <div class="muted-sm">Nhập câu tự nhiên để ghi nhận thu/chi thật vào sổ &amp; cập nhật Ví ngay.</div>
      <div class="quick-chips" style="margin-bottom:8px">
        <button class="qchip" type="button" onclick="document.getElementById('qcInput').value='Bán cà phê 1tr8 QR'">+ Bán 1tr8 QR</button>
        <button class="qchip" type="button" onclick="document.getElementById('qcInput').value='Chi mua sữa pha chế 650k'">− Chi mua sữa 650k</button>
      </div>
      <div class="row-between">
        <input id="qcInput" class="input" style="flex:1" placeholder="VD: Bán cà phê 1tr8 QR" value="Bán cà phê 1tr8 QR"/>
        <button class="btn-sm-momo" type="button" onclick="submitQuickCash()">Ghi sổ</button>
      </div>
    </div>
  `;
}

let sonoView = null;

function unmountSono() {
  if (sonoView) {
    sonoView.destroy(); // đóng WebSocket realtime của Sổ Nợ
    sonoView = null;
  }
}

function mountSonoIfNeeded() {
  const el = document.getElementById("sonoMount");
  if (!el || typeof Sono === "undefined") return;
  sonoView = new Sono.MerchantView(el, { getToken });
  sonoView.mount();
}

function renderOwnerPhone() {
  unmountSono();
  const user = appState.user;
  const cfo = appState.cfo;
  const tab = appState.ownerTab;
  const shopName = cfo?.merchant?.name || user.merchant_name || "Cửa hàng Đối Tác";
  const profileLabel = cfo?.profile?.short_label || "Hộ Kinh Doanh";
  const feats = cfo?.profile?.features || {};
  const wallet = cfo?.balances?.wallet_balance ?? 0;
  const ttt = cfo?.balances?.ttt_balance ?? 0;
  const balDisplay = appState.hideBalance ? "•••.•••.••• đ" : fmtVnd(wallet);
  const tttDisplay = appState.hideBalance ? "•••.••• đ" : fmtVnd(ttt) + " (+4,5%/năm)";

  let bodyHtml = "";
  if (tab === "home") {
    const agent = cfo?.agent_action;
    const quickActionCta =
      agent && agent.mode === "sweep_to_ttt"
        ? `<button class="btn-emerald btn-full" style="margin-top:10px" type="button" onclick="openSweepConfirmSheet('in_to_ttt', ${agent.recommended_amount}, ${agent.hold_days})">✨ Quét ${fmtShort(agent.recommended_amount)} sang Túi Thần Tài (+${fmtVnd(agent.est_yield_delta)})</button>`
        : "";

    let tile2 = `<button class="tile-btn" type="button" onclick="switchOwnerTab('cfo')"><div class="tile-icon">📦</div><div class="tile-label">Phải trả</div></button>`;
    if (feats.customer_debt_book) {
      tile2 = `<button class="tile-btn" type="button" onclick="appState.cfoDebtTab='receivables';switchOwnerTab('cfo')"><div class="tile-icon">📒</div><div class="tile-label">Sổ nợ khách</div></button>`;
    } else if (feats.deposit_escrow) {
      tile2 = `<button class="tile-btn" type="button" onclick="switchOwnerTab('cfo')"><div class="tile-icon">🔒</div><div class="tile-label">Tiền cọc giữ</div></button>`;
    } else if (feats.cod_pending_bucket) {
      tile2 = `<button class="tile-btn" type="button" onclick="switchOwnerTab('cfo')"><div class="tile-icon">🚚</div><div class="tile-label">Tiền COD chờ</div></button>`;
    } else if (cfo?.profile?.code === "an_uong") {
      tile2 = `<button class="tile-btn" type="button" onclick="switchOwnerTab('cfo')"><div class="tile-icon">☕</div><div class="tile-label">4 nhóm chi F&amp;B</div></button>`;
    }

    bodyHtml = `
      <div class="card balance-card">
        <div class="row-between">
          <span class="muted-sm" style="margin:0;font-weight:700">Ví Đối Tác · <span style="color:var(--momo-magenta)">${esc(profileLabel)}</span></span>
          <button class="btn-outline-sm" type="button" onclick="appState.hideBalance=!appState.hideBalance;renderOwnerPhone()">
            ${appState.hideBalance ? "👁️ Hiện" : "🙈 Ẩn"}
          </button>
        </div>
        <div style="font-size:22px;font-weight:800;color:var(--momo-magenta);margin:6px 0">${balDisplay}</div>
        <div class="row-between" style="background:var(--momo-blush);padding:8px 10px;border-radius:12px">
          <span style="font-size:12px;font-weight:600">🌱 Túi Thần Tài</span>
          <strong style="font-size:12.5px;color:var(--emerald)">${tttDisplay}</strong>
        </div>
        ${quickActionCta}
      </div>

      <button class="moni-pill" type="button" onclick="switchOwnerTab('copilot')">
        <div style="display:flex;align-items:center;gap:10px">
          <div class="moni-avatar">✨</div>
          <div>
            <div style="font-size:12.5px;font-weight:700">Hỏi Moni AI &amp; Lập kế hoạch...</div>
            <div class="muted-sm" style="margin:0;font-size:11px">${esc(cfo?.profile?.cashflow_note || "Trợ lý tài chính & thuế")}</div>
          </div>
        </div>
        <span style="font-size:16px">🎙️</span>
      </button>

      <div class="card">
        <div class="card-h" style="margin-bottom:10px">Tiện ích ${esc(profileLabel)}</div>
        <div class="momo-grid-4">
          <button class="tile-btn" type="button" onclick="switchOwnerTab('cfo')"><div class="tile-icon">💼</div><div class="tile-label">Dòng tiền</div></button>
          ${tile2}
          <button class="tile-btn" type="button" onclick="switchOwnerTab('safety')"><div class="tile-icon">🛡️</div><div class="tile-label">An toàn</div></button>
          <button class="tile-btn" type="button" onclick="switchOwnerTab('tax')"><div class="tile-icon">🧾</div><div class="tile-label">Thuế 2026</div></button>
        </div>
      </div>

      ${renderAgentActionBox(agent)}
    `;
  } else if (tab === "cfo") {
    if (!cfo) {
      bodyHtml = `<div class="card"><div class="muted-sm">Đang tải dữ liệu CFO...</div></div>`;
    } else {
      const f = cfo.formula;
      const agent = cfo.agent_action;
      const sweepBtn =
        agent.mode === "sweep_to_ttt"
          ? `<button class="btn-emerald btn-full" style="margin-top:8px" type="button" onclick="openSweepConfirmSheet('in_to_ttt', ${agent.recommended_amount}, ${agent.hold_days})">✨ Quét ${fmtVnd(agent.recommended_amount)} sang Túi Thần Tài (+4,5%/năm)</button>`
          : agent.mode === "withdraw_from_ttt"
          ? `<button class="btn-momo btn-full" style="margin-top:8px" type="button" onclick="openSweepConfirmSheet('out_to_wallet', ${agent.recommended_amount}, 7)">⚡ Rút ngay ${fmtVnd(agent.recommended_amount)} về Ví</button>`
          : "";

      const escrowRows =
        f.escrow_deposit_locked > 0
          ? `<div class="formula-row"><span>− Tiền cọc khách khóa cứng (Không được tiêu)</span><span style="color:var(--crimson)">-${fmtVnd(f.escrow_deposit_locked)}</span></div>
             <div class="formula-row" style="font-weight:700"><span>= Tiền khả dụng được phép dùng</span><span>${fmtVnd(f.spendable_wallet)}</span></div>`
          : "";

      const codNote =
        f.cod_pending_excluded > 0
          ? `<div class="muted-sm" style="margin-top:6px">ℹ️ Đang tách riêng <strong>${fmtVnd(f.cod_pending_excluded)}</strong> tiền COD chờ sàn trả (chưa cộng vào công thức).</div>`
          : "";

      const modMeta = cfo.forecast.model_meta || {};
      const forecastMetaTxt =
        modMeta.method === "historical_ewma_dow"
          ? `Học từ ${modMeta.observed_days} ngày lịch sử · TB ngày thường ${fmtShort(modMeta.weekday_avg)} / cuối tuần ${fmtShort(modMeta.weekend_avg)}`
          : `Trung bình ngày dự kiến ${fmtShort(modMeta.weekday_avg || 0)}`;

      bodyHtml = `
        ${agent.severity === "danger" || agent.severity === "warn" ? renderAgentActionBox(agent) : ""}
        <div class="card">
          <div class="row-between" style="margin-bottom:8px">
            <h3 class="card-h">📐 Tiền thảnh thơi &amp; Túi Thần Tài</h3>
            <span class="badge badge-ok">${esc(profileLabel)}</span>
          </div>
          <div class="formula-box">
            <div class="formula-row"><span>Tiền thực đang có (Ví Đối Tác)</span><strong>${fmtVnd(f.cash_on_hand)}</strong></div>
            ${escrowRows}
            <div class="formula-row"><span>− Các khoản phải trả (7 ngày tới)</span><span style="color:var(--crimson)">-${fmtVnd(f.upcoming_payables_7d)}</span></div>
            <div class="formula-row"><span>− Quỹ phòng thân vận hành</span><span style="color:var(--amber)">-${fmtVnd(f.safety_buffer)}</span></div>
            <div class="formula-row formula-total"><span>= Tiền thảnh thơi có thể quét</span><span>${fmtVnd(f.idle_cash_available)}</span></div>
          </div>
          ${codNote}
          ${sweepBtn}
          <div class="btn-row" style="margin-top:8px">
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="openSweepConfirmSheet('in_to_ttt', 5000000, 14)">+ Quét 5tr</button>
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="openSweepConfirmSheet('in_to_ttt', 10000000, 30)">+ Quét 10tr</button>
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="openSweepConfirmSheet('out_to_wallet', 5000000, 7)">↩ Rút 5tr về Ví</button>
          </div>
        </div>

        ${renderIndustrySpecialCards(cfo)}
        ${renderPayablesAndDebtsSection(cfo)}

        <div class="card">
          <div class="row-between" style="margin-bottom:4px">
            <h3 class="card-h">📈 Dự báo khả dụng 14 ngày tới</h3>
            <span class="badge ${cfo.forecast.negative_days > 0 ? "badge-danger" : "badge-ok"}">
              ${cfo.forecast.negative_days > 0 ? `${cfo.forecast.negative_days} ngày âm quỹ` : `Min ${fmtShort(cfo.forecast.min_projected_wallet)}`}
            </span>
          </div>
          <div class="muted-sm" style="font-size:11px;margin-bottom:4px">${esc(forecastMetaTxt)}</div>
          ${renderForecastSvg(cfo.forecast.days)}
        </div>

        ${renderCashflowRagSection(cfo)}

        <div class="card">
          <div class="row-between">
            <div>
              <h3 class="card-h">⚡ MoMo Vay Nhanh</h3>
              <div class="muted-sm" style="margin:2px 0">Điểm minh bạch ${cfo.vay_nhanh.transparency_score}/100 · QR ${cfo.vay_nhanh.momo_qr_ratio_pct}%</div>
            </div>
            <div style="text-align:right">
              <strong style="font-size:16px;color:var(--momo-magenta)">${fmtVnd(cfo.vay_nhanh.unlocked_limit)}</strong>
              <div class="muted-sm" style="margin:0">${cfo.vay_nhanh.apr_pct}%/năm</div>
            </div>
          </div>
        </div>
      `;
    }
  } else if (tab === "safety") {
    bodyHtml = renderSafetyTab(cfo);
  } else if (tab === "tax") {
    bodyHtml = `
      ${emptySlotCard("Thước đo Ngưỡng 1 tỷ (Bước #5)", "Tách tiền cá nhân/cọc khách khỏi doanh thu tính thuế 2026")}
      ${emptySlotCard("Đối chiếu & Tờ khai 01/CNKD", "Cảnh báo chi tiền mặt >= 5tr (NĐ 68) & xuất sổ sách")}
    `;
  } else if (tab === "copilot") {
    bodyHtml = renderCopilotTab(cfo);
  }

  const staffSwitchBtn = feats.staff_pos_enabled
    ? `<button class="head-logout" type="button" onclick="switchOwnerToStaffMode()" title="Giao máy sang Chế độ Nhân viên">🧑‍🍳 Giao quầy</button>`
    : "";
  const isDemoShop = appState.demoMerchantIds.includes(user.merchant_id || cfo?.merchant?.id || "");
  const resetBtn = appState.demoResetEnabled && isDemoShop
    ? `<button class="head-logout" type="button" onclick="resetDemoDataAction('${esc(user.merchant_id || "")}')" title="Khôi phục dữ liệu mẫu cho quán này">↺</button>`
    : "";

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">${esc(profileLabel)} · ${esc(user.full_name)}</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(shopName)}</div>
        </div>
        <div style="display:flex;gap:5px;align-items:center">
          ${resetBtn}
          ${staffSwitchBtn}
          <button class="head-logout" type="button" onclick="logout()">Thoát</button>
        </div>
      </div>
    </div>
    <div class="phone-body">${bodyHtml}</div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn ${tab === "home" ? "active" : ""}" type="button" onclick="appState.ownerTab='home';renderOwnerPhone()">
      <span class="mnav-ico">🏠</span><span class="mnav-txt">Trang chủ</span>
    </button>
    <button class="mnav-btn ${tab === "cfo" ? "active" : ""}" type="button" onclick="switchOwnerTab('cfo')">
      <span class="mnav-ico">💼</span><span class="mnav-txt">Dòng tiền</span>
    </button>
    <button class="mnav-center-wrap" type="button" onclick="switchOwnerTab('copilot')">
      <span class="mnav-center-circle">✨</span>
      <span class="mnav-txt" style="color:${tab === "copilot" ? "var(--momo-magenta)" : "var(--muted)"};font-weight:700;margin-top:2px">Moni</span>
    </button>
    <button class="mnav-btn ${tab === "safety" ? "active" : ""}" type="button" onclick="switchOwnerTab('safety')">
      <span class="mnav-ico">🛡️</span><span class="mnav-txt">An toàn</span>
    </button>
    <button class="mnav-btn ${tab === "tax" ? "active" : ""}" type="button" onclick="appState.ownerTab='tax';renderOwnerPhone()">
      <span class="mnav-ico">🧾</span><span class="mnav-txt">Thuế 2026</span>
    </button>
  `;
  mountSonoIfNeeded();
}

// Live CFO Actions
function togglePayableFilter(code) {
  appState.selectedPayableGroup = appState.selectedPayableGroup === code ? "all" : code;
  renderOwnerPhone();
}

async function runSweep(direction, amount, holdDays) {
  const { ok, data } = await apiRequest("/api/v1/cfo/sweep", {
    method: "POST",
    headers: { "X-Idempotency-Key": newIdempotencyKey("sweep") },
    body: JSON.stringify({ direction, amount, hold_days: holdDays }),
  });
  if (!ok) return showToast(data?.detail || "Không điều chuyển được tiền.");
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(
    direction === "in_to_ttt"
      ? `Đã quét ${fmtVnd(amount)} vào Túi Thần Tài (+4,5%/năm)!`
      : `Đã rút ${fmtVnd(amount)} về Ví Đối Tác.`
  );
}

async function submitPayable() {
  const payload = {
    expense_group: document.getElementById("payGroup").value,
    supplier_name: document.getElementById("payName").value,
    amount: Number(document.getElementById("payAmt").value || 0),
    note: document.getElementById("payNote").value,
  };
  const { ok, data } = await apiRequest("/api/v1/cfo/invoices", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Lỗi thêm khoản phải trả.");
  appState.showAddPayableForm = false;
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast("Đã thêm khoản phải trả & tự động cập nhật Tiền thảnh thơi!");
}

async function payInvoiceAction(iid) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/invoices/${iid}/pay`, {
    method: "POST",
    headers: { "X-Idempotency-Key": newIdempotencyKey("pay") },
  });
  if (!ok) return showToast(data?.detail || "Không thanh toán được.");
  appState.cfo = data.dashboard;
  await loadSafetyOverview();
  renderOwnerPhone();
  showToast("Đã thanh toán khoản phải trả thành công!");
}

function closeConfirmSheet() {
  appState.confirmSheet = null;
  const root = document.getElementById("confirmSheetRoot");
  if (root) {
    root.innerHTML = "";
    root.classList.add("hidden");
  }
}

function renderConfirmSheet() {
  const root = document.getElementById("confirmSheetRoot");
  const st = appState.confirmSheet;
  if (!root || !st) {
    if (root) {
      root.innerHTML = "";
      root.classList.add("hidden");
    }
    return;
  }

  let bodyHtml = "";
  if (st.type === "pay_invoice") {
    const inv = st.invoice;
    const sh = st.shieldResult;
    let shieldBox = `<div class="callout callout-blue">⏳ Đang quét B2B Shield &amp; Nhãn Đỏ cho STK <strong>${esc(inv.account_number || "N/A")}</strong>...</div>`;
    let primaryBtn = `<button class="btn-momo" style="flex:1;opacity:0.6" type="button" disabled>Đang kiểm tra...</button>`;

    if (!st.checking && sh) {
      const dec = sh.decision;
      shieldBox = `
        <div class="callout ${decisionCalloutClass(dec)}">
          <div class="row-between" style="margin-bottom:4px">
            <strong>${esc(sh.title)}</strong>
            ${decisionBadgeHtml(dec)}
          </div>
          ${(sh.reasons || []).slice(0, 2).map((r) => `<div>• ${esc(r)}</div>`).join("")}
        </div>
      `;
      if (dec === "HOLD") {
        primaryBtn = `<button class="btn-danger-sm" style="flex:1;min-height:42px" type="button" onclick="reportBlockedInvoiceRedLabel(${sh.id})">🚨 Báo MoMo gắn Nhãn Đỏ</button>`;
      } else if (dec === "CAUTION") {
        primaryBtn = `<button class="btn-momo" style="flex:1" type="button" onclick="confirmPayInvoiceExecution(${inv.id})">Tôi đã đối chiếu — Vẫn chuyển</button>`;
      } else {
        primaryBtn = `<button class="btn-emerald" style="flex:1" type="button" onclick="confirmPayInvoiceExecution(${inv.id})">✅ Xác nhận chuyển ${fmtShort(inv.amount)}</button>`;
      }
    }

    bodyHtml = `
      <div class="row-between">
        <h3 class="card-h" style="font-size:15px">🔐 Xác nhận thanh toán NCC</h3>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
      </div>
      <div class="sheet-summary-box">
        <div class="sheet-kv"><span>Nhà cung cấp</span><strong>${esc(inv.supplier_name)}</strong></div>
        <div class="sheet-kv"><span>Mã chứng từ</span><strong>${esc(inv.invoice_code)}</strong></div>
        <div class="sheet-kv"><span>Số tài khoản</span><strong>${esc(inv.account_number || "Chưa có")} · ${esc(inv.bank_name)}</strong></div>
        <div class="sheet-kv"><span>Chủ tài khoản</span><strong>${esc(inv.account_holder || "Chưa rõ")}</strong></div>
        <div class="sheet-kv"><span>Số tiền trả</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(inv.amount)}</strong></div>
      </div>
      ${shieldBox}
      <div class="btn-row" style="margin-top:12px">
        <button class="btn-outline-sm" style="min-height:42px;padding:0 14px" type="button" onclick="closeConfirmSheet()">Hủy</button>
        ${primaryBtn}
      </div>
    `;
  } else if (st.type === "sweep") {
    const isIn = st.direction === "in_to_ttt";
    const estYield = isIn ? Math.round(st.amount * 0.045 * st.holdDays / 365) : 0;
    bodyHtml = `
      <div class="row-between">
        <h3 class="card-h" style="font-size:15px">${isIn ? "🌱 Xác nhận quét Túi Thần Tài" : "↩️ Xác nhận rút về Ví Đối Tác"}</h3>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
      </div>
      <div class="sheet-summary-box">
        <div class="sheet-kv"><span>Thao tác</span><strong>${isIn ? "Ví Đối Tác → Túi Thần Tài" : "Túi Thần Tài → Ví Đối Tác"}</strong></div>
        <div class="sheet-kv"><span>Số tiền</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(st.amount)}</strong></div>
        ${isIn ? `<div class="sheet-kv"><span>Kỳ nắm giữ / Lãi dự kiến</span><strong style="color:var(--emerald)">${st.holdDays} ngày (+${fmtVnd(estYield)})</strong></div>` : ""}
      </div>
      <div class="callout callout-ok">Kiểm tra đúng số tiền trước khi thực hiện để tránh bấm nhầm thao tác lớn.</div>
      <div class="btn-row" style="margin-top:12px">
        <button class="btn-outline-sm" style="min-height:42px;padding:0 14px" type="button" onclick="closeConfirmSheet()">Hủy</button>
        <button class="${isIn ? "btn-emerald" : "btn-momo"}" style="flex:1" type="button" onclick="confirmSweepExecution()">✅ Xác nhận thực hiện</button>
      </div>
    `;
  } else if (st.type === "apply_plan") {
    const opt = st.option;
    const sim = opt.simulation || {};
    bodyHtml = `
      <div class="row-between">
        <h3 class="card-h" style="font-size:15px">✅ Duyệt &amp; Thực thi Phương án</h3>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
      </div>
      <div class="sheet-summary-box">
        <div style="font-weight:700;margin-bottom:6px">${esc(opt.title)}</div>
        ${(opt.steps || []).map((s) => `<div style="font-size:12px;margin:3px 0">• ${esc(s.impact_note || s.why)}</div>`).join("")}
      </div>
      <div class="callout ${sim.solves_deficit ? "callout-ok" : "callout-warn"}">
        Dự báo thấp nhất sau thực thi: <strong>${fmtVnd(sim.after?.min_projected_wallet || 0)}</strong>
      </div>
      <div class="btn-row" style="margin-top:12px">
        <button class="btn-outline-sm" style="min-height:42px;padding:0 14px" type="button" onclick="closeConfirmSheet()">Hủy</button>
        <button class="btn-emerald" style="flex:1" type="button" onclick="confirmApplyPlanExecution()">Xác nhận áp dụng</button>
      </div>
    `;
  }

  root.innerHTML = `
    <div class="sheet-backdrop" onclick="if(event.target===this) closeConfirmSheet()">
      <div class="bottom-sheet" role="dialog" aria-modal="true">
        <div class="sheet-handle"></div>
        ${bodyHtml}
      </div>
    </div>
  `;
  root.classList.remove("hidden");
}

async function openPayConfirmSheet(iid) {
  const inv = (appState.cfo?.payables || []).find((p) => p.id === iid);
  if (!inv) return;
  appState.confirmSheet = { type: "pay_invoice", invoice: inv, checking: true, shieldResult: null };
  renderConfirmSheet();

  const { ok, data } = await apiRequest("/api/v1/shield/vendor-check", {
    method: "POST",
    body: JSON.stringify({
      invoice_id: inv.id,
      supplier_name: inv.supplier_name,
      account_number: inv.account_number || "CHUA-CO-STK",
      account_holder: inv.account_holder || inv.supplier_name,
      bank_name: inv.bank_name || "",
      amount: inv.amount,
      request_message: "",
    }),
  });
  if (!appState.confirmSheet || appState.confirmSheet.type !== "pay_invoice" || appState.confirmSheet.invoice.id !== iid) {
    return;
  }
  appState.confirmSheet.checking = false;
  appState.confirmSheet.shieldResult = ok ? data : { decision: "CAUTION", title: "Cần tự đối chiếu lại STK", reasons: [data?.detail || "Không kết nối được B2B Shield."], id: null };
  renderConfirmSheet();
}

async function confirmPayInvoiceExecution(iid) {
  closeConfirmSheet();
  await payInvoiceAction(iid);
}

async function reportBlockedInvoiceRedLabel(eventId) {
  closeConfirmSheet();
  await runVendorAction(eventId, "report_red_label");
}

function openSweepConfirmSheet(direction, amount, holdDays) {
  appState.confirmSheet = { type: "sweep", direction, amount, holdDays };
  renderConfirmSheet();
}

async function confirmSweepExecution() {
  const st = appState.confirmSheet;
  if (!st || st.type !== "sweep") return;
  closeConfirmSheet();
  await runSweep(st.direction, st.amount, st.holdDays);
}

async function resetDemoDataAction(merchantId = null) {
  const { ok, status, data } = await apiRequest("/api/v1/system/reset-demo", {
    method: "POST",
    body: JSON.stringify({ merchant_id: merchantId }),
  });
  if (!ok) {
    if (status === 404) {
      return showToast("Server đang chạy bản cũ (404). Hãy tắt và mở lại CHAY_HE_THONG.bat rồi F5 trình duyệt!");
    }
    return showToast(data?.detail || "Không thể đặt lại dữ liệu mẫu.");
  }

  appState.vendorCheckResult = null;
  appState.messageCheckResult = null;
  appState.staffRefundResult = null;
  appState.copilotPlanResult = null;
  appState.cfoRagResult = null;
  appState.cfoRagShowSources = false;
  closeConfirmSheet();

  const u = appState.user;
  if (u) {
    if (u.role === "owner") {
      await Promise.all([loadCfoDashboard(), loadCfoRagStatus(), loadSafetyOverview(), loadMlAudit()]);
      renderOwnerPhone();
    } else if (u.role === "staff") {
      await loadStaffShift();
      renderStaffPhone();
    } else if (u.role === "consumer") {
      await loadConsumerHome();
      renderConsumerPhone();
    } else if (u.role === "admin") {
      await loadAdminOverview();
      renderAdminPortal();
    }
  }
  showToast(data.message || "Đã khôi phục dữ liệu mẫu!");
}

async function askCashflowRag(customQuestion = null) {
  const qEl = document.getElementById("cfoRagQuestionInput");
  const q = (customQuestion ?? (qEl ? qEl.value : appState.cfoRagQuestion) ?? "").trim();
  if (!q) return showToast("Vui lòng nhập câu hỏi dòng tiền.");
  appState.cfoRagQuestion = q;
  appState.cfoRagLoading = true;
  appState.cfoRagShowSources = false;
  renderOwnerPhone();

  const { ok, data } = await apiRequest("/api/v1/cfo/rag/ask", {
    method: "POST",
    body: JSON.stringify({ question: q, top_k: 6, include_plan_simulation: true }),
  });
  appState.cfoRagLoading = false;
  if (!ok) {
    renderOwnerPhone();
    return showToast(data?.detail || "Không truy xuất được RAG dòng tiền.");
  }
  appState.cfoRagResult = data;
  renderOwnerPhone();
}

function openRagPlanConfirmSheet() {
  const vp = appState.cfoRagResult?.verified_plan;
  if (!vp) return;
  appState.confirmSheet = { type: "apply_plan", option: vp };
  renderConfirmSheet();
}

async function openMoniDeficitPlanner() {
  const q = "Lập phương án xử lý thiếu hụt dòng tiền 14 ngày tới và xếp thứ tự ưu tiên trả nợ";
  appState.copilotQuestion = q;
  await switchOwnerTab("copilot");
  await askCopilotPlanner(q);
}

async function askCopilotPlanner(customQuestion = null) {
  const qEl = document.getElementById("copilotQuestionInput");
  const q = (customQuestion ?? (qEl ? qEl.value : appState.copilotQuestion) ?? "").trim();
  if (!q) return showToast("Vui lòng nhập câu hỏi tài chính.");
  appState.copilotQuestion = q;
  appState.copilotLoading = true;
  renderOwnerPhone();

  const { ok, data } = await apiRequest("/api/v1/copilot/ask", {
    method: "POST",
    body: JSON.stringify({ question: q, include_simulation: true }),
  });
  appState.copilotLoading = false;
  if (!ok) {
    renderOwnerPhone();
    return showToast(data?.detail || "Không phân tích được kế hoạch.");
  }
  appState.copilotPlanResult = data;
  renderOwnerPhone();
}

function openPlanConfirmSheet(optionIndex) {
  const opt = appState.copilotPlanResult?.options?.[optionIndex];
  if (!opt) return;
  appState.confirmSheet = { type: "apply_plan", option: opt };
  renderConfirmSheet();
}

async function confirmApplyPlanExecution() {
  const opt = appState.confirmSheet?.option;
  if (!opt) return;
  closeConfirmSheet();
  const payload = {
    option_title: opt.title,
    steps: (opt.steps || []).filter((s) => s.feasible !== false).map((s) => ({
      priority: s.priority || 1,
      action_type: s.action_type,
      target_id: s.target_id ?? null,
      amount: s.amount ?? null,
      defer_days: s.defer_days ?? null,
      deadline: s.deadline || "",
      why: s.why || "",
    })),
  };
  const { ok, data } = await apiRequest("/api/v1/copilot/apply-plan", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không thực thi được phương án.");
  appState.cfo = data.dashboard;
  appState.copilotPlanResult = null;
  appState.cfoRagResult = null;
  appState.cfoRagShowSources = false;
  await loadCfoRagStatus();
  renderOwnerPhone();
  showToast(data.message);
}

async function submitQuickCash() {
  const text = (document.getElementById("qcInput")?.value || "").trim();
  if (!text) return showToast("Nhập câu ghi sổ trước khi bấm.");
  const { ok, data } = await apiRequest("/api/v1/copilot/quick-cash", {
    method: "POST",
    body: JSON.stringify({ utterance: text }),
  });
  if (!ok) return showToast(data?.detail || "Không ghi nhận được giao dịch.");
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

async function submitCustomerDebt() {
  const payload = {
    customer_name: document.getElementById("debtName").value,
    customer_phone: document.getElementById("debtPhone").value,
    amount: Number(document.getElementById("debtAmt").value || 0),
    note: document.getElementById("debtNote").value,
  };
  const { ok, data } = await apiRequest("/api/v1/cfo/customer-debts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Lỗi ghi sổ nợ khách.");
  appState.showAddDebtForm = false;
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast("Đã ghi sổ khách mua chịu & tạo mã link MoMo nhắc nợ!");
}

async function collectDebtAction(debtId, method) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/customer-debts/${debtId}/collect`, {
    method: "POST",
    body: JSON.stringify({ payment_method: method }),
  });
  if (!ok) return showToast(data?.detail || "Lỗi thu nợ.");
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

async function submitDeposit() {
  const payload = {
    customer_name: document.getElementById("depCust").value,
    service_name: document.getElementById("depSvc").value,
    amount: Number(document.getElementById("depAmt").value || 0),
  };
  const { ok, data } = await apiRequest("/api/v1/cfo/deposits", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Lỗi tạo phiếu cọc.");
  appState.showAddDepositForm = false;
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

async function settleDepositAction(depId, action) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/deposits/${depId}/${action}`, { method: "POST" });
  if (!ok) return showToast(data?.detail || "Lỗi xử lý phiếu cọc.");
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

async function submitCodBatch() {
  const payload = {
    platform_name: document.getElementById("codPlat").value,
    order_count: Number(document.getElementById("codCnt").value || 1),
    gross_amount: Number(document.getElementById("codGross").value || 0),
    fee_amount: Number(document.getElementById("codFee").value || 0),
  };
  const { ok, data } = await apiRequest("/api/v1/cfo/cod-batches", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Lỗi tạo lô COD.");
  appState.showAddCodForm = false;
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

async function settleCodAction(batchId, action) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/cod-batches/${batchId}/${action}`, { method: "POST" });
  if (!ok) return showToast(data?.detail || "Lỗi đối soát COD.");
  appState.cfo = data.dashboard;
  renderOwnerPhone();
  showToast(data.message);
}

// Live Safety / B2B Shield / ML Audit Actions
function onSelectSafetyInvoice(invId) {
  appState.selectedVendorInvoiceId = Number(invId);
  appState.vendorCheckResult = null;
  const inv = (appState.safetyOverview?.pending_invoices || []).find((i) => i.id === Number(invId));
  if (inv) {
    document.getElementById("vSup").value = inv.supplier_name || "";
    document.getElementById("vAcct").value = inv.account_number || "";
    document.getElementById("vHolder").value = inv.account_holder || "";
    document.getElementById("vBank").value = inv.bank_name || "";
    document.getElementById("vAmt").value = inv.amount || 0;
    document.getElementById("vMsg").value = "";
  }
}

function presetVendorTest(mode) {
  const invs = appState.safetyOverview?.pending_invoices || [];
  const inv = invs.find((i) => i.id === Number(appState.selectedVendorInvoiceId)) || invs[0] || {};
  const baseHolder = inv.account_holder || "CONG TY CA PHE DA LAT";
  if (mode === "known") {
    document.getElementById("vSup").value = inv.supplier_name || "Cà Phê Đà Lạt Roastery";
    document.getElementById("vAcct").value = inv.account_number || "190344556677";
    document.getElementById("vHolder").value = baseHolder;
    document.getElementById("vBank").value = inv.bank_name || "Techcombank";
    document.getElementById("vAmt").value = inv.amount || 12500000;
    document.getElementById("vMsg").value = "";
  } else if (mode === "hard_neg") {
    document.getElementById("vSup").value = inv.supplier_name || "Cà Phê Đà Lạt Roastery";
    document.getElementById("vAcct").value = "102938475601";
    document.getElementById("vHolder").value = baseHolder;
    document.getElementById("vBank").value = "ACB";
    document.getElementById("vAmt").value = inv.amount || 12500000;
    document.getElementById("vMsg").value = "Công ty mới mở thêm tài khoản ACB, vẫn cùng pháp nhân trên hóa đơn.";
  } else {
    document.getElementById("vSup").value = inv.supplier_name || "Cà Phê Đà Lạt Roastery";
    document.getElementById("vAcct").value = "998811223344";
    document.getElementById("vHolder").value = "NGUYEN VAN BAO";
    document.getElementById("vBank").value = "MB Bank";
    document.getElementById("vAmt").value = inv.amount || 12500000;
    document.getElementById("vMsg").value = "Tài khoản công ty đang bảo trì đối soát, em chuyển gấp trong 15 phút sang STK cá nhân mới này nhé!";
  }
}

async function submitVendorCheck() {
  const invEl = document.getElementById("vInvId");
  const payload = {
    invoice_id: invEl ? Number(invEl.value) : appState.selectedVendorInvoiceId,
    supplier_name: document.getElementById("vSup").value,
    account_number: document.getElementById("vAcct").value,
    account_holder: document.getElementById("vHolder").value,
    bank_name: document.getElementById("vBank").value,
    amount: Number(document.getElementById("vAmt").value || 0),
    request_message: document.getElementById("vMsg").value,
  };
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không kiểm tra được STK.");
  appState.vendorCheckResult = data;
  await loadSafetyOverview();
  renderOwnerPhone();
  showToast(`Kết quả Soi STK: ${data.decision} (${Math.round(data.risk_score)}/100)`);
}

async function runVendorAction(eventId, action) {
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-action", {
    method: "POST",
    body: JSON.stringify({
      risk_event_id: eventId,
      action,
      idempotency_key: newIdempotencyKey("vact"),
    }),
  });
  if (!ok) return showToast(data?.detail || "Không xử lý được hành động B2B.");
  if (data.dashboard) appState.cfo = data.dashboard;
  appState.vendorCheckResult = null;
  await loadSafetyOverview();
  renderOwnerPhone();
  showToast(data.message);
}

function presetScamMsg(mode) {
  if (mode === "tax_apk") {
    document.getElementById("scamSender").value = "Zalo: Cán bộ Chi cục Thuế";
    document.getElementById("scamText").value =
      "Cục Thuế thông báo Hộ kinh doanh vượt ngưỡng phải nộp phạt trong 2 giờ. Truy cập thuedientu-2026.vip/etax.apk để cập nhật hoặc chuyển 2500000đ vào STK 999888777666.";
  } else if (mode === "etax_real") {
    document.getElementById("scamSender").value = "eTax Brandname";
    document.getElementById("scamText").value =
      "Tổng cục Thuế (eTax): Nhắc nhở kỳ kê khai Quý 4/2026 trên cổng chính thức thuedientu.gdt.gov.vn hoặc ứng dụng eTax Mobile trước 31/01/2027.";
  } else {
    document.getElementById("scamSender").value = "0981223344";
    document.getElementById("scamText").value =
      "MoMo Pro thông báo tài khoản Merchant sắp bị tạm khóa sinh trắc học. Bấm momo-verify.cc nhập mã OTP trong 15 phút để giữ ví.";
  }
}

async function submitMessageScan() {
  const payload = {
    sender_info: document.getElementById("scamSender").value,
    message_text: document.getElementById("scamText").value,
    channel: "zalo_sms",
  };
  const { ok, data } = await apiRequest("/api/v1/shield/message-check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không quét được tin nhắn.");
  appState.messageCheckResult = data;
  await loadSafetyOverview();
  renderOwnerPhone();
  showToast(`Phân tích tin nhắn: ${data.decision} (${Math.round(data.risk_score)}/100)`);
}

async function sendRiskFeedback(eventId, feedback) {
  const { ok, data } = await apiRequest(`/api/v1/shield/events/${eventId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ feedback }),
  });
  if (!ok) return showToast(data?.detail || "Không gửi được phản hồi.");
  await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  renderOwnerPhone();
  showToast(
    feedback === "confirmed_fraud"
      ? "Đã xác nhận gian lận & đẩy tín hiệu lên MoMo Ops!"
      : "Đã ghi nhận ca hợp lệ (False Positive) để cải thiện ngưỡng quán!"
  );
}

async function toggleRefundLockAction() {
  const { ok, data } = await apiRequest("/api/v1/ml/refund-lock", {
    method: "POST",
    body: JSON.stringify({}),
  });
  if (!ok) return showToast(data?.detail || "Không bật/tắt được khóa hoàn tiền.");
  await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  renderOwnerPhone();
  showToast(data.message);
}

function renderStaffPhone() {
  const user = appState.user;
  const shift = appState.staffShift;
  const orders = shift?.orders || [];
  const refunds = shift?.refunds || [];
  const locked = Boolean(shift?.merchant?.refund_lock);
  const sum = shift?.summary || { orders_count: 0, qr_total: 0, cash_total: 0, refund_total: 0 };

  const orderOpts = [
    ...orders.map(
      (o) =>
        `<option value="${o.id}">#${o.id} · ${esc(o.entry_time)} · ${fmtVnd(o.amount)} (${o.channel === "momo_qr" ? "QR" : "Tiền mặt"} · ${esc(o.counterparty)})</option>`
    ),
    `<option value="">⚠️ Không gắn đơn gốc (Thử hoàn lậu)</option>`,
  ].join("");

  const firstOrd = orders[0] || null;
  const rRes = appState.staffRefundResult;
  const rResHtml = rRes
    ? `
      <div class="callout ${rRes.blocked ? "callout-danger" : decisionCalloutClass(rRes.risk_event?.decision || "ALLOW")}" style="margin-top:8px">
        <strong>${esc(rRes.message)}</strong>
        ${(rRes.risk_event?.reasons || []).slice(0, 3).map((x) => `<div>• ${esc(x)}</div>`).join("")}
      </div>
    `
    : "";

  const ordersHtml = orders.length
    ? orders
        .slice(0, 5)
        .map(
          (o) => `
          <div class="list-item">
            <div class="row-between">
              <strong style="font-size:12.5px">#${o.id} · ${esc(o.counterparty)}</strong>
              <strong style="color:var(--emerald)">+${fmtVnd(o.amount)}</strong>
            </div>
            <div class="muted-sm" style="margin:2px 0">${esc(o.entry_time)} · ${o.channel === "momo_qr" ? "MoMo QR" : "Tiền mặt"} ${o.account_number ? "· " + esc(o.account_number) : ""} ${o.already_refunded ? "· [Đã hoàn]" : ""}</div>
          </div>
        `
        )
        .join("")
    : `<div class="muted-sm">Chưa có đơn hàng nào trong ca hôm nay.</div>`;

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head staff-theme">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">Quầy Thu Ngân · ${esc(user.full_name)}</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(shift?.merchant?.name || user.merchant_name || "Cửa hàng")}</div>
        </div>
        <button class="head-logout" type="button" onclick="logout()">Thoát</button>
      </div>
    </div>
    <div class="phone-body">
      <div class="card" style="border-color:${locked ? "#fecaca" : "#a7f3d0"};background:${locked ? "#fef2f2" : "#ecfdf5"}">
        <div class="row-between">
          <strong style="font-size:12.5px;color:${locked ? "#991b1b" : "#065f46"}">
            ${locked ? "🔒 Chủ quán đang KHÓA hoàn tiền POS" : "🟢 Quầy POS đang hoạt động"}
          </strong>
          <span class="badge ${locked ? "badge-danger" : "badge-ok"}">${sum.orders_count} đơn ca</span>
        </div>
        <div class="muted-sm" style="margin-bottom:0;color:${locked ? "#7f1d1d" : "#047857"}">
          Thu QR: <strong>${fmtShort(sum.qr_total)}</strong> · Tiền mặt: <strong>${fmtShort(sum.cash_total)}</strong> · Đã hoàn: <strong>${fmtShort(sum.refund_total)}</strong>
          (Số dư ví tổng &amp; Thuế của Chủ quán được ẩn).
        </div>
      </div>

      <div class="card">
        <h3 class="card-h" style="margin-bottom:8px">🔊 Thu tiền Quầy (VietQR / Tiền mặt)</h3>
        <div class="quick-chips" style="margin-bottom:8px">
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=65000">65k Cà phê</button>
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=185000">185k Combo</button>
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=450000">450k Bàn nhóm</button>
        </div>
        <div class="row-2">
          <div class="field"><label>Số tiền thu (đ)</label><input id="stSaleAmt" type="number" class="input" value="185000"/></div>
          <div class="field"><label>Kênh thu</label>
            <select id="stSaleCh" class="input">
              <option value="momo_qr">MoMo VietQR (Loa Thần Tài)</option>
              <option value="cash">Tiền mặt tại quầy</option>
            </select>
          </div>
        </div>
        <div class="row-2">
          <div class="field"><label>Khách hàng</label><input id="stSaleCust" class="input" value="Khách bàn 05"/></div>
          <div class="field"><label>Ghi chú đơn</label><input id="stSaleNote" class="input" value="2 Trà sữa + 1 Bánh"/></div>
        </div>
        <button class="btn-emerald btn-full" type="button" onclick="submitStaffSale()">Xác nhận thu tiền đơn</button>
      </div>

      <div class="card">
        <h3 class="card-h" style="margin-bottom:4px">↩️ Yêu cầu Hoàn đơn (Mule-Trap &amp; ML Guard)</h3>
        <div class="muted-sm">Kiểm tra nguyên tắc hoàn về đúng nguồn, đơn gốc &amp; thiết bị POS.</div>
        <div class="quick-chips" style="margin-bottom:8px">
          <button class="qchip" type="button" onclick="presetStaffRefund('valid')">✓ Hoàn đúng nguồn</button>
          <button class="qchip" type="button" onclick="presetStaffRefund('mule')">⚠️ Thử bẫy Mule-Trap (STK thứ 3)</button>
          <button class="qchip" type="button" onclick="presetStaffRefund('orphan')">🚨 Hoàn không đơn gốc (480k)</button>
        </div>
        <div class="field"><label>Chọn đơn gốc</label><select id="stRefOrd" class="input" onchange="onSelectStaffOrder(this.value)">${orderOpts}</select></div>
        <div class="row-2">
          <div class="field"><label>Tiền hoàn (đ)</label><input id="stRefAmt" type="number" class="input" value="${firstOrd ? firstOrd.amount : 185000}"/></div>
          <div class="field"><label>Kênh hoàn</label>
            <select id="stRefCh" class="input">
              <option value="momo_qr">MoMo QR</option>
              <option value="cash">Tiền mặt tại quầy</option>
              <option value="bank_transfer">Chuyển khoản STK</option>
            </select>
          </div>
        </div>
        <div class="row-2">
          <div class="field"><label>STK / Ví nhận hoàn</label><input id="stRefAcct" class="input" value="${esc(firstOrd?.account_number || "MOMO-0901234567")}"/></div>
          <div class="field"><label>Thiết bị / Ca</label>
            <select id="stRefDev" class="input">
              <option value="POS_CHINH_01">POS_CHINH_01</option>
              <option value="POS_LA_CA_DEM">POS_LA_CA_DEM (Thiết bị lạ)</option>
            </select>
          </div>
        </div>
        <div class="field"><label>Lý do hoàn</label><input id="stRefReason" class="input" value="Khách đổi món trước khi pha"/></div>
        <button class="btn-momo btn-full" type="button" onclick="submitStaffRefundAction()">Gửi lệnh hoàn tiền</button>
        ${rResHtml}
      </div>

      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">🧾 Đơn gần nhất trong ca (${refunds.length} hoàn)</h3>
        ${ordersHtml}
      </div>
    </div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn active" type="button" style="grid-column:span 5">
      <span class="mnav-ico">🔊</span><span class="mnav-txt">Quầy thu ngân POS</span>
    </button>
  `;
}

function onSelectStaffOrder(orderId) {
  const ord = (appState.staffShift?.orders || []).find((o) => String(o.id) === String(orderId));
  if (ord) {
    document.getElementById("stRefAmt").value = ord.amount;
    document.getElementById("stRefCh").value = ord.channel;
    document.getElementById("stRefAcct").value = ord.account_number || "";
  }
}

function presetStaffRefund(mode) {
  const orders = appState.staffShift?.orders || [];
  const qrOrd = orders.find((o) => o.channel === "momo_qr" && !o.already_refunded) || orders[0];
  if (mode === "valid" && qrOrd) {
    document.getElementById("stRefOrd").value = String(qrOrd.id);
    document.getElementById("stRefAmt").value = qrOrd.amount;
    document.getElementById("stRefCh").value = qrOrd.channel;
    document.getElementById("stRefAcct").value = qrOrd.account_number || "";
    document.getElementById("stRefDev").value = "POS_CHINH_01";
    document.getElementById("stRefReason").value = "Khách đổi món trước khi pha";
  } else if (mode === "mule" && qrOrd) {
    document.getElementById("stRefOrd").value = String(qrOrd.id);
    document.getElementById("stRefAmt").value = qrOrd.amount;
    document.getElementById("stRefCh").value = "bank_transfer";
    document.getElementById("stRefAcct").value = "998877665544";
    document.getElementById("stRefDev").value = "POS_LA_CA_DEM";
    document.getElementById("stRefReason").value = "Khách nhờ hoàn chéo sang STK người quen";
  } else {
    document.getElementById("stRefOrd").value = "";
    document.getElementById("stRefAmt").value = 480000;
    document.getElementById("stRefCh").value = "bank_transfer";
    document.getElementById("stRefAcct").value = "0909888777";
    document.getElementById("stRefDev").value = "POS_LA_CA_DEM";
    document.getElementById("stRefReason").value = "Hoàn đơn khuya dưới 500k";
  }
}

async function submitStaffSale() {
  const payload = {
    amount: Number(document.getElementById("stSaleAmt").value || 0),
    channel: document.getElementById("stSaleCh").value,
    counterparty: document.getElementById("stSaleCust").value,
    note: document.getElementById("stSaleNote").value,
    shift_name: "Ca tối",
    device_id: "POS_CHINH_01",
  };
  const { ok, data } = await apiRequest("/api/v1/staff/sales", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không ghi nhận được đơn.");
  appState.staffShift = data.shift;
  appState.staffRefundResult = null;
  renderStaffPhone();
  showToast(data.message);
}

async function submitStaffRefundAction() {
  const ordRaw = document.getElementById("stRefOrd").value;
  const payload = {
    original_entry_id: ordRaw ? Number(ordRaw) : null,
    amount: Number(document.getElementById("stRefAmt").value || 0),
    refund_channel: document.getElementById("stRefCh").value,
    dest_account_number: document.getElementById("stRefAcct").value,
    refund_reason: document.getElementById("stRefReason").value,
    shift_name: "Ca tối",
    device_id: document.getElementById("stRefDev").value,
    entry_time: "22:15",
  };
  const { ok, data } = await apiRequest("/api/v1/staff/refunds", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) {
    await loadStaffShift();
    renderStaffPhone();
    return showToast(data?.detail || "Lệnh hoàn tiền bị chặn!");
  }
  appState.staffShift = data.shift;
  appState.staffRefundResult = data;
  renderStaffPhone();
  showToast(data.message);
}

function renderConsumerPhone() {
  const home = appState.consumerHome;
  const user = appState.user;
  const tab = appState.consumerTab;
  const bal = home?.user?.personal_balance ?? 15000000;
  const balDisplay = appState.hideBalance ? "•••.•••.••• đ" : fmtVnd(bal);
  const shops = home?.shops || [];
  const debts = home?.unpaid_debts || [];
  const payments = home?.recent_payments || [];

  const serviceShops = shops.filter((s) => s.features?.deposit_escrow);
  const directShops = shops.filter((s) => !s.features?.cod_pending_bucket);
  const defaultServiceShop = serviceShops[0]?.id || "spa_anyen";

  let tabBody = "";
  if (tab === "qr") {
    const shopOpts = (directShops.length ? directShops : shops)
      .map((s) => `<option value="${esc(s.id)}">${esc(s.name)} (${esc(s.industry_label)})</option>`)
      .join("");
    tabBody = `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">📷 Quét QR trả tiền tại quán</h3>
          <span class="badge badge-pink">Tiền về Ví Chủ quán</span>
        </div>
        <div class="field"><label>Chọn quán đối tác MoMo</label><select id="cQrShop" class="input">${shopOpts}</select></div>
        <div class="quick-chips" style="margin-bottom:10px">
          <button class="qchip" type="button" onclick="document.getElementById('cQrAmt').value=65000;document.getElementById('cQrNote').value='1 ly Cà phê sữa đá'">65k Cà phê</button>
          <button class="qchip" type="button" onclick="document.getElementById('cQrAmt').value=185000;document.getElementById('cQrNote').value='Combo 3 ly + bánh'">185k Combo</button>
          <button class="qchip" type="button" onclick="document.getElementById('cQrAmt').value=450000;document.getElementById('cQrNote').value='Mua giỏ hàng tạp hóa'">450k Tạp hóa</button>
        </div>
        <div class="row-2">
          <div class="field"><label>Số tiền (đ)</label><input id="cQrAmt" type="number" class="input" value="185000"/></div>
          <div class="field"><label>Lời nhắn</label><input id="cQrNote" class="input" value="Combo 3 ly cà phê"/></div>
        </div>
        <button class="btn-momo btn-full" type="button" onclick="submitConsumerQrPay()">Thanh toán qua MoMo ngay</button>
      </div>
    `;
  } else if (tab === "debts") {
    const myDebts = debts.filter((d) => d.is_mine);
    const otherDebts = debts.filter((d) => !d.is_mine);

    const renderDebtRow = (d, btnLabel) => `
      <div class="list-item">
        <div class="row-between">
          <div>
            <strong style="font-size:13px">${esc(d.merchant_name)}</strong>
            <div class="muted-sm" style="margin:2px 0">Sổ ghi tên: <strong>${esc(d.customer_name)}</strong> · ${esc(d.note)}</div>
          </div>
          <span class="badge badge-warn">Hạn ${esc(d.due_date.split("-").reverse().join("/"))}</span>
        </div>
        <div class="row-between" style="margin-top:6px">
          <strong style="color:var(--momo-magenta)">${fmtVnd(d.amount)}</strong>
          <button class="btn-sm-momo" type="button" onclick="submitConsumerPayDebt(${d.id})">${esc(btnLabel)}</button>
        </div>
      </div>
    `;

    tabBody = `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">📒 Khoản ghi sổ của bạn</h3>
          <span class="badge badge-pink">${myDebts.length} khoản</span>
        </div>
        ${myDebts.length ? myDebts.map((d) => renderDebtRow(d, "Trả nợ của tôi")).join("") : `<div class="callout callout-ok">Bạn không còn khoản nợ nào tại tiệm quen!</div>`}
      </div>
      ${
        otherDebts.length
          ? `<div class="card">
              <h3 class="card-h" style="margin-bottom:6px">🤝 Trả hộ / Sổ nợ người quen khác</h3>
              ${otherDebts.map((d) => renderDebtRow(d, "Trả hộ qua MoMo")).join("")}
             </div>`
          : ""
      }
    `;
  } else {
    const srvOpts = (serviceShops.length ? serviceShops : shops)
      .map((s) => `<option value="${esc(s.id)}" ${s.id === defaultServiceShop ? "selected" : ""}>${esc(s.name)}</option>`)
      .join("");
    tabBody = `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">💇 Đặt lịch &amp; Chuyển cọc Dịch vụ</h3>
          <span class="badge badge-ok">Tạo phiếu cọc</span>
        </div>
        <div class="muted-sm">Tiền cọc chuyển cho Spa/Salon sẽ tự tạo Phiếu cọc khóa cứng bên Chủ tiệm để không bị tiêu lạm.</div>
        <div class="field"><label>Chọn cơ sở dịch vụ</label><select id="cDepShop" class="input">${srvOpts}</select></div>
        <div class="row-2">
          <div class="field"><label>Tiền cọc (đ)</label><input id="cDepAmt" type="number" class="input" value="1000000"/></div>
          <div class="field"><label>Dịch vụ đặt lịch</label><input id="cDepNote" class="input" value="Cọc gói uốn + dưỡng tóc"/></div>
        </div>
        <button class="btn-momo btn-full" type="button" onclick="submitConsumerDeposit()">Chuyển tiền cọc qua MoMo</button>
      </div>
    `;
  }

  const recentHtml = payments.length
    ? payments
        .slice(0, 4)
        .map(
          (p) => `
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">${esc(p.merchant_name)}</strong>
            <strong style="color:var(--crimson)">-${fmtVnd(p.amount)}</strong>
          </div>
          <div class="muted-sm" style="margin:2px 0">${esc(p.entry_date)} · ${esc(p.note)}</div>
        </div>
      `
        )
        .join("")
    : `<div class="muted-sm">Chưa có giao dịch thanh toán nào trong phiên này.</div>`;

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">Ví MoMo Cá Nhân · Khách hàng</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(user.full_name)}</div>
        </div>
        <div style="display:flex;gap:5px;align-items:center">
          ${appState.demoResetEnabled ? `<button class="head-logout" type="button" onclick="resetDemoDataAction(null)" title="Khôi phục dữ liệu mẫu ban đầu">↺ Reset mẫu</button>` : ""}
          <button class="head-logout" type="button" onclick="logout()">Thoát</button>
        </div>
      </div>
    </div>
    <div class="phone-body">
      <div class="card balance-card">
        <div class="row-between">
          <span class="muted-sm" style="margin:0;font-weight:700">Số dư Ví MoMo của bạn</span>
          <button class="btn-outline-sm" type="button" onclick="appState.hideBalance=!appState.hideBalance;renderConsumerPhone()">
            ${appState.hideBalance ? "👁️ Hiện" : "🙈 Ẩn"}
          </button>
        </div>
        <div style="font-size:22px;font-weight:800;color:var(--momo-magenta);margin:6px 0 0">${balDisplay}</div>
      </div>

      ${tabBody}

      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">🧾 Giao dịch bạn vừa thực hiện</h3>
        ${recentHtml}
      </div>
    </div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn ${tab === "qr" ? "active" : ""}" style="grid-column:span 2" type="button" onclick="appState.consumerTab='qr';renderConsumerPhone()">
      <span class="mnav-ico">📷</span><span class="mnav-txt">Quét QR mua hàng</span>
    </button>
    <button class="mnav-btn ${tab === "debts" ? "active" : ""}" style="grid-column:span 1" type="button" onclick="appState.consumerTab='debts';renderConsumerPhone()">
      <span class="mnav-ico">📒</span><span class="mnav-txt">Trả nợ (${debts.length})</span>
    </button>
    <button class="mnav-btn ${tab === "deposit" ? "active" : ""}" style="grid-column:span 2" type="button" onclick="appState.consumerTab='deposit';renderConsumerPhone()">
      <span class="mnav-ico">💇</span><span class="mnav-txt">Đặt cọc dịch vụ</span>
    </button>
  `;
}

async function submitConsumerQrPay() {
  const payload = {
    merchant_id: document.getElementById("cQrShop").value,
    amount: Number(document.getElementById("cQrAmt").value || 0),
    note: document.getElementById("cQrNote").value,
  };
  const { ok, data } = await apiRequest("/api/v1/consumer/qr-pay", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không thanh toán được.");
  appState.consumerHome = data.home;
  renderConsumerPhone();
  showToast(data.message);
}

async function submitConsumerPayDebt(debtId) {
  const { ok, data } = await apiRequest(`/api/v1/consumer/pay-debt/${debtId}`, { method: "POST" });
  if (!ok) return showToast(data?.detail || "Không trả nợ được.");
  appState.consumerHome = data.home;
  renderConsumerPhone();
  showToast(data.message);
}

async function submitConsumerDeposit() {
  const payload = {
    merchant_id: document.getElementById("cDepShop").value,
    amount: Number(document.getElementById("cDepAmt").value || 0),
    service_note: document.getElementById("cDepNote").value,
  };
  const { ok, data } = await apiRequest("/api/v1/consumer/deposit", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không chuyển cọc được.");
  appState.consumerHome = data.home;
  renderConsumerPhone();
  showToast(data.message);
}

function renderAdminPortal() {
  const slot = ADMIN_SLOTS.find((s) => s.key === appState.adminSlot) || ADMIN_SLOTS[0];
  const ov = appState.adminOverview;
  const k = ov?.kpis || {};
  const merchants = ov?.merchants || [];
  const redLabels = ov?.red_labels || [];
  const taxCfg = ov?.tax_config || { threshold: 1000000000, cash_expense_limit: 5000000 };

  document.getElementById("adminNavList").innerHTML = ADMIN_SLOTS
    .map(
      (s) => `<button class="anav-btn ${s.key === appState.adminSlot ? "active" : ""}" type="button" onclick="appState.adminSlot='${s.key}';renderAdminPortal()">${esc(s.label)}</button>`
    )
    .join("");

  let slotBody = "";
  if (appState.adminSlot === "casa") {
    slotBody = `
      <div class="card">
        <h3 class="card-h" style="margin-bottom:10px">🏪 Tình hình CASA Túi Thần Tài &amp; Điểm Minh Bạch Hộ kinh doanh</h3>
        <table class="admin-table">
          <thead><tr><th>Cửa hàng</th><th>Ngành</th><th>Ví Đối Tác</th><th>Túi Thần Tài</th><th>Điểm MB</th><th>Hạn mức Vay</th><th>POS Lock</th></tr></thead>
          <tbody>
            ${merchants
              .map(
                (m) => `
              <tr>
                <td><strong>${esc(m.name)}</strong><div class="muted-sm" style="margin:0">${esc(m.city)}</div></td>
                <td>${esc(m.industry_label)}</td>
                <td>${fmtShort(m.wallet_balance)}</td>
                <td style="color:var(--emerald);font-weight:700">${fmtShort(m.ttt_balance)}</td>
                <td><strong>${m.transparency_score}/100</strong></td>
                <td style="color:var(--momo-magenta);font-weight:700">${fmtShort(m.unlocked_limit)}</td>
                <td>${m.refund_lock ? `<span class="badge badge-danger">Đang khóa</span>` : `<span class="badge badge-ok">Mở</span>`}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  } else if (appState.adminSlot === "red_label") {
    slotBody = `
      <div class="card">
        <div class="row-between" style="margin-bottom:10px">
          <h3 class="card-h">🔴 Hàng đợi Nâng cấp Nhãn Đỏ Toàn Mạng MoMo</h3>
          <span class="badge badge-danger">${k.approved_red_labels || 0} đang chặn toàn mạng</span>
        </div>
        ${
          redLabels.length
            ? redLabels
                .map((r) => {
                  const stBadge =
                    r.status === "approved"
                      ? `<span class="badge badge-danger">ĐÃ DUYỆT · Chặn toàn mạng</span>`
                      : r.status === "rejected"
                      ? `<span class="badge badge-ok">Đã bác bỏ</span>`
                      : `<span class="badge badge-warn">Chờ Admin MoMo duyệt</span>`;
                  const actions =
                    r.status === "pending"
                      ? `<div class="btn-row" style="margin-top:8px">
                          <button class="btn-danger-sm" type="button" onclick="decideRedLabelAction(${r.id}, 'approve')">🔴 Duyệt Nhãn Đỏ Toàn Mạng</button>
                          <button class="btn-outline-sm" type="button" onclick="decideRedLabelAction(${r.id}, 'reject')">Bác bỏ</button>
                         </div>`
                      : "";
                  return `
                    <div class="list-item">
                      <div class="row-between">
                        <div>
                          <strong>STK: ${esc(r.account_number)}</strong> · ${esc(r.account_holder)}
                          <div class="muted-sm">Giả danh: <strong>${esc(r.impersonated_supplier)}</strong> · Báo từ: ${esc(r.reported_merchant_id)}</div>
                        </div>
                        ${stBadge}
                      </div>
                      <div class="muted-sm">${esc(r.reason)} (Risk ${Math.round(r.risk_score)}/100)</div>
                      ${actions}
                    </div>
                  `;
                })
                .join("")
            : `<div class="muted-sm">Chưa có hồ sơ Nhãn Đỏ nào.</div>`
        }
      </div>
    `;
  } else {
    slotBody = `
      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">⚖️ Cấu hình Chính sách Thuế 2026 Động (Không cần sửa code)</h3>
        <div class="muted-sm">Thay đổi tại đây cập nhật ngay ngữ cảnh đối chiếu của Khiên Tin nhắn &amp; Sổ Thuế.</div>
        <div class="row-2" style="margin-top:10px">
          <div class="field"><label>Ngưỡng miễn thuế NĐ 68/141 (đ)</label><input id="admTaxThresh" type="number" class="input" value="${taxCfg.threshold}"/></div>
          <div class="field"><label>Trần chi tiền mặt hợp lệ (đ)</label><input id="admCashLim" type="number" class="input" value="${taxCfg.cash_expense_limit}"/></div>
        </div>
        <button class="btn-momo" type="button" onclick="saveAdminTaxPolicy()">Lưu &amp; Áp dụng toàn mạng</button>
      </div>
    `;
  }

  document.getElementById("adminMainPanel").innerHTML = `
    <div class="card">
      <div class="row-between">
        <div>
          <span class="badge badge-pink">MoMo M4B Ecosystem Operations</span>
          <h2 class="card-h" style="font-size:18px;margin-top:6px">${esc(slot.label)}</h2>
          <p class="muted-sm">${esc(slot.desc)}</p>
        </div>
        <div class="btn-row">
          ${appState.demoResetEnabled ? `<button class="btn-outline-sm" type="button" onclick="resetDemoDataAction(null)">↺ Reset mẫu</button>` : ""}
          <button class="btn-outline-sm" type="button" onclick="loadAdminOverview().then(renderAdminPortal)">↻ Làm mới</button>
        </div>
      </div>
      <div class="kpi-3" style="margin-top:12px">
        <div class="formula-box"><div class="muted-sm" style="margin:0">Tổng CASA Túi TT</div><strong style="font-size:16px;color:var(--emerald)">${fmtShort(k.total_ttt_casa || 0)}</strong></div>
        <div class="formula-box"><div class="muted-sm" style="margin:0">Vay Nhanh mở khóa</div><strong style="font-size:16px;color:var(--momo-magenta)">${fmtShort(k.total_unlocked_vay_nhanh || 0)}</strong></div>
        <div class="formula-box"><div class="muted-sm" style="margin:0">Nhãn Đỏ chờ / đã duyệt</div><strong style="font-size:16px">${k.pending_red_labels || 0} chờ / ${k.approved_red_labels || 0} chặn</strong></div>
      </div>
    </div>
    ${slotBody}
  `;
}

async function decideRedLabelAction(cid, decision) {
  const { ok, data } = await apiRequest(`/api/v1/admin/red-labels/${cid}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision }),
  });
  if (!ok) return showToast(data?.detail || "Không duyệt được Nhãn Đỏ.");
  appState.adminOverview = data.overview;
  renderAdminPortal();
  showToast(data.message);
}

async function saveAdminTaxPolicy() {
  const payload = {
    threshold: Number(document.getElementById("admTaxThresh").value || 1000000000),
    cash_expense_limit: Number(document.getElementById("admCashLim").value || 5000000),
  };
  const { ok, data } = await apiRequest("/api/v1/admin/tax-config", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không lưu được chính sách thuế.");
  await loadAdminOverview();
  renderAdminPortal();
  showToast(data.message);
}

async function enterAuthenticatedShell() {
  const user = appState.user;
  if (!user) return;
  if (user.role === "admin") {
    document.getElementById("mobileStage").classList.add("hidden");
    document.getElementById("adminStage").classList.remove("hidden");
    await loadAdminOverview();
    renderAdminPortal();
    return;
  }

  document.getElementById("adminStage").classList.add("hidden");
  document.getElementById("mobileStage").classList.remove("hidden");
  document.getElementById("authView").classList.add("hidden");
  document.getElementById("appPhoneView").classList.remove("hidden");

  if (user.role === "staff") {
    await loadStaffShift();
    renderStaffPhone();
  } else if (user.role === "consumer") {
    appState.consumerTab = "qr";
    await loadConsumerHome();
    renderConsumerPhone();
  } else {
    appState.ownerTab = "cfo";
    appState.selectedPayableGroup = "all";
    appState.cfoDebtTab = "payables";
    await Promise.all([loadCfoDashboard(), loadCfoRagStatus(), loadSafetyOverview(), loadMlAudit()]);
    renderOwnerPhone();
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const envRes = await apiRequest("/api/v1/system/env");
  if (envRes.ok && envRes.data) {
    appState.demoResetEnabled = Boolean(envRes.data.demo_reset_enabled);
    if (Array.isArray(envRes.data.demo_merchant_ids)) {
      appState.demoMerchantIds = envRes.data.demo_merchant_ids;
    }
  }
  const loginResetBtn = document.getElementById("loginResetBtn");
  if (loginResetBtn && !appState.demoResetEnabled) {
    loginResetBtn.classList.add("hidden");
  }

  if (getToken()) {
    const { ok, data } = await apiRequest("/api/v1/auth/me");
    if (ok) {
      appState.user = data;
      await enterAuthenticatedShell();
      return;
    }
    setToken("");
  }
});
