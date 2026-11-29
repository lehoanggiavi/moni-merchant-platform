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
  ownerTab: "home", // home | cfo | copilot | safety | tax
  consumerTab: "qr", // qr | debts | deposit
  safetySubTab: "b2b", // b2b | ml
  cfoDebtTab: "payables", // payables | receivables (ban_le)
  selectedPayableGroup: "all",
  showAddPayableForm: false,
  showAddDebtForm: false,
  showAddDepositForm: false,
  showAddCodForm: false,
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
  setToken("");
  appState.user = null;
  appState.cfo = null;
  appState.consumerHome = null;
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

async function switchOwnerToStaffMode() {
  const { ok, data } = await apiRequest("/api/v1/auth/switch-staff-mode", { method: "POST" });
  if (!ok) return showToast(data?.detail || "Ngành này chưa bật Chế độ Nhân viên.");
  setToken(data.access_token);
  appState.user = data.user;
  appState.cfo = null;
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
      </div>
    `
    : "";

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
                : `<button class="btn-sm-momo" type="button" onclick="payInvoiceAction(${p.id})">Thanh toán ngay</button>`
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

function renderOwnerPhone() {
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
        ? `<button class="btn-emerald btn-full" style="margin-top:10px" type="button" onclick="runSweep('in_to_ttt', ${agent.recommended_amount}, ${agent.hold_days})">✨ Quét ${fmtShort(agent.recommended_amount)} sang Túi Thần Tài (+${fmtVnd(agent.est_yield_delta)})</button>`
        : "";

    let tile2 = `<button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">📦</div><div class="tile-label">Phải trả</div></button>`;
    if (feats.customer_debt_book) {
      tile2 = `<button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';appState.cfoDebtTab='receivables';renderOwnerPhone()"><div class="tile-icon">📒</div><div class="tile-label">Sổ nợ khách</div></button>`;
    } else if (feats.deposit_escrow) {
      tile2 = `<button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">🔒</div><div class="tile-label">Tiền cọc giữ</div></button>`;
    } else if (feats.cod_pending_bucket) {
      tile2 = `<button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">🚚</div><div class="tile-label">Tiền COD chờ</div></button>`;
    } else if (cfo?.profile?.code === "an_uong") {
      tile2 = `<button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">☕</div><div class="tile-label">4 nhóm chi F&amp;B</div></button>`;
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

      <button class="moni-pill" type="button" onclick="appState.ownerTab='copilot';renderOwnerPhone()">
        <div style="display:flex;align-items:center;gap:10px">
          <div class="moni-avatar">✨</div>
          <div>
            <div style="font-size:12.5px;font-weight:700">Hỏi Moni hoặc nói để ghi sổ...</div>
            <div class="muted-sm" style="margin:0;font-size:11px">${esc(cfo?.profile?.cashflow_note || "Trợ lý tài chính & thuế")}</div>
          </div>
        </div>
        <span style="font-size:16px">🎙️</span>
      </button>

      <div class="card">
        <div class="card-h" style="margin-bottom:10px">Tiện ích ${esc(profileLabel)}</div>
        <div class="momo-grid-4">
          <button class="tile-btn" type="button" onclick="appState.ownerTab='cfo';renderOwnerPhone()"><div class="tile-icon">💼</div><div class="tile-label">Dòng tiền</div></button>
          ${tile2}
          <button class="tile-btn" type="button" onclick="appState.ownerTab='safety';renderOwnerPhone()"><div class="tile-icon">🛡️</div><div class="tile-label">An toàn</div></button>
          <button class="tile-btn" type="button" onclick="appState.ownerTab='tax';renderOwnerPhone()"><div class="tile-icon">🧾</div><div class="tile-label">Thuế 2026</div></button>
        </div>
      </div>

      ${
        agent
          ? `<div class="card">
              <div class="card-h" style="margin-bottom:6px">🤖 Nhận định AI Dòng tiền</div>
              <div class="callout ${agent.mode === "withdraw_from_ttt" ? "callout-warn" : "callout-ok"}">
                <strong>${esc(agent.title)}:</strong> ${esc(agent.message)}
              </div>
             </div>`
          : ""
      }
    `;
  } else if (tab === "cfo") {
    if (!cfo) {
      bodyHtml = `<div class="card"><div class="muted-sm">Đang tải dữ liệu CFO...</div></div>`;
    } else {
      const f = cfo.formula;
      const agent = cfo.agent_action;
      const sweepBtn =
        agent.mode === "sweep_to_ttt"
          ? `<button class="btn-emerald btn-full" style="margin-top:8px" type="button" onclick="runSweep('in_to_ttt', ${agent.recommended_amount}, ${agent.hold_days})">✨ Quét ${fmtVnd(agent.recommended_amount)} sang Túi Thần Tài (+4,5%/năm)</button>`
          : agent.mode === "withdraw_from_ttt"
          ? `<button class="btn-momo btn-full" style="margin-top:8px" type="button" onclick="runSweep('out_to_wallet', ${agent.recommended_amount}, 7)">⚡ Rút ngay ${fmtVnd(agent.recommended_amount)} về Ví</button>`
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

      bodyHtml = `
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
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="runSweep('in_to_ttt', 5000000, 14)">+ Quét 5tr</button>
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="runSweep('in_to_ttt', 10000000, 30)">+ Quét 10tr</button>
            <button class="btn-outline-sm" style="flex:1" type="button" onclick="runSweep('out_to_wallet', 5000000, 7)">↩ Rút 5tr về Ví</button>
          </div>
        </div>

        ${renderIndustrySpecialCards(cfo)}
        ${renderPayablesAndDebtsSection(cfo)}

        <div class="card">
          <div class="row-between" style="margin-bottom:6px">
            <h3 class="card-h">📈 Dự báo khả dụng 14 ngày tới</h3>
            <span class="badge ${cfo.forecast.negative_days > 0 ? "badge-danger" : "badge-ok"}">
              ${cfo.forecast.negative_days > 0 ? `${cfo.forecast.negative_days} ngày âm quỹ` : `Min ${fmtShort(cfo.forecast.min_projected_wallet)}`}
            </span>
          </div>
          ${renderForecastSvg(cfo.forecast.days)}
        </div>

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
    bodyHtml = `
      <div class="card">
        <div class="seg-tabs" style="margin-bottom:0">
          <button class="seg-btn ${appState.safetySubTab === "b2b" ? "active" : ""}" type="button" onclick="appState.safetySubTab='b2b';renderOwnerPhone()">🛡️ Chống scam B2B</button>
          <button class="seg-btn ${appState.safetySubTab === "ml" ? "active" : ""}" type="button" onclick="appState.safetySubTab='ml';renderOwnerPhone()">🧠 Kiểm toán ML</button>
        </div>
      </div>
      ${
        appState.safetySubTab === "b2b"
          ? emptySlotCard("Digital Pause B2B (Bước #3)", "Đối chiếu STK mối bỏ sỉ quen & phát hiện điểm mù Nhãn Xanh") +
            emptySlotCard("Soi tin nhắn giả Thuế / Ngân hàng", "Quét link .apk, tên miền lạ ngoài .gov.vn")
          : emptySlotCard("Kiểm toán Ca nhân viên (Bước #4)", "Phát hiện hoàn đơn đêm bất thường & Khóa hoàn tiền ca tối")
      }
    `;
  } else if (tab === "tax") {
    bodyHtml = `
      ${emptySlotCard("Thước đo Ngưỡng 1 tỷ (Bước #5)", "Tách tiền cá nhân/cọc khách khỏi doanh thu tính thuế 2026")}
      ${emptySlotCard("Đối chiếu & Tờ khai 01/CNKD", "Cảnh báo chi tiền mặt >= 5tr (NĐ 68) & xuất sổ sách")}
    `;
  } else if (tab === "copilot") {
    bodyHtml = `
      ${emptySlotCard("🎙️ Ghi sổ giọng nói tiếng Việt (Bước #7)", "Nói 'Bán cà phê 1tr8 QR' để tự ghi sổ & cập nhật Ví")}
      ${emptySlotCard("💬 Hỏi đáp Moni AI", "Giải đáp số liệu dòng tiền, cảnh báo ML & luật thuế 2026")}
    `;
  }

  const staffSwitchBtn = feats.staff_pos_enabled
    ? `<button class="head-logout" type="button" onclick="switchOwnerToStaffMode()" title="Giao máy sang Chế độ Nhân viên">🧑‍🍳 Giao quầy</button>`
    : "";

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head">
      <div class="row-between">
        <div>
          <div style="font-size:11px;opacity:0.88">${esc(profileLabel)} · ${esc(user.full_name)}</div>
          <div style="font-size:16px;font-weight:800;margin-top:2px">${esc(shopName)}</div>
        </div>
        <div style="display:flex;gap:5px;align-items:center">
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
  renderOwnerPhone();
  showToast("Đã thanh toán khoản phải trả thành công!");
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
      ${emptySlotCard("🔊 Thu tiền VietQR (Bước #2)", "Ghi nhận đơn hàng QR & Tiền mặt trong ca")}
      ${emptySlotCard("🚨 Yêu cầu Hoàn đơn / Hủy bill", "Kiểm tra Khóa hoàn tiền ca đêm từ Chủ quán")}
    </div>
  `;

  document.getElementById("phoneBottomNav").innerHTML = `
    <button class="mnav-btn active" type="button" style="grid-column:span 5">
      <span class="mnav-ico">🔊</span><span class="mnav-txt">Quầy thu ngân POS</span>
    </button>
  `;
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
        <button class="head-logout" type="button" onclick="logout()">Thoát</button>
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

async function enterAuthenticatedShell() {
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
  } else if (user.role === "consumer") {
    appState.consumerTab = "qr";
    await loadConsumerHome();
    renderConsumerPhone();
  } else {
    appState.ownerTab = "cfo";
    appState.selectedPayableGroup = "all";
    appState.cfoDebtTab = "payables";
    await loadCfoDashboard();
    renderOwnerPhone();
  }
}

document.addEventListener("DOMContentLoaded", async () => {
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
