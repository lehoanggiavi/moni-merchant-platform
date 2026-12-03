/* MoMo Mobile App Controller (4-Industry Adaptive CFO + 2-Way Consumer + Contextual Staff) */

const appState = {
  sessionEpoch: 0,
  activeSessionToken: "",
  user: null,
  cfo: null,
  consumerHome: null,
  safetyOverview: null,
  mlAudit: null,
  taxSummary: null,
  taxCashflow: null,
  revenueMonth: "",
  recurring: null,
  staffShift: null,
  posImportResult: null,
  ownerTab: "home", // home | cfo | copilot | safety | tax
  staffTab: "collect", // collect | orders | refund
  consumerTab: "qr", // qr | debts | deposit
  safetySubTab: "inbox", // inbox | pos | msg
  showManualCheck: false,
  manualEditRecipient: false,
  manualEditAmount: false,
  selectedVendorInvoiceId: null,
  vendorCheckResult: null,
  vendorCheckDraft: null,
  messageCheckResult: null,
  scamSender: "Zalo: Cán bộ Chi cục Thuế",
  scamText: "",
  staffSaleStep: "form", // form | review
  staffSaleDraft: null,
  staffSaleSubmitting: false,
  staffRefundResult: null,
  staffRefundSubmitting: false,
  staffRefundState: {
    step: "form", // form | review | receipt
    orderId: "",
    amount: "",
    reason: "",
    reviewPayload: null,
    receipt: null,
    blockedError: null,
    testOverride: null,
  },
  cfoDebtTab: "payables", // payables | receivables (ban_le)
  selectedPayableGroup: "all",
  showAddPayableForm: false,
  showAddDebtForm: false,
  showAddDepositForm: false,
  showAddCodForm: false,
  showAllPayables: false,
  homeShowAllTx: false,
  showQuickCashBox: false,
  hideBalance: false,
  demoResetEnabled: true,
  demoMerchantIds: ["cafe_moc", "taphoa_giahung", "spa_anyen", "shop_linhcod"],
  confirmSheet: null,
  _confirmReturnFocusEl: null,
  copilotStatus: null,
  copilotPlanResult: null,
  copilotAdvice: null,
  copilotLoading: false,
  copilotQuestion: "Lập phương án xử lý dòng tiền 14 ngày tới và ưu tiên trả khoản nào trước?",
  lastUpdatedAt: null,
  lastSyncMs: 0,
  cfoRagStatus: null,
  cfoRagResult: null,
  cfoRagLoading: false,
  cfoRagShowSources: false,
  cfoRagStale: false,
  cfoRagQuestion: "Dòng tiền 14 ngày tới có an toàn không và nên ưu tiên xử lý khoản nào?",
  moniSubTab: "chat", // chat | planner
  moniConversations: [],
  moniConversationId: null,
  moniMessages: [],
  moniDrafts: [],
  moniLoading: false,
  moniDraftBusyId: null,
  moniInput: "",
  moniModeNote: "",
  moniShowSources: {},
  moniSuggestedPrompts: [],
};

function hydrateCuteIcons(root = document) {
  if (!window.MoniIcons || typeof MoniIcons.cuteTile !== "function" || typeof root?.querySelectorAll !== "function") return;
  root.querySelectorAll("[data-cute]").forEach((el) => {
    const kind = el.getAttribute("data-cute");
    if (kind && el.dataset.cuteDone !== kind) {
      el.innerHTML = MoniIcons.cuteTile(kind);
      el.dataset.cuteDone = kind;
    }
  });
}

function togglePasswordVisibility(inputId, btn) {
  const el = document.getElementById(inputId);
  if (!el) return;
  const show = el.type === "password";
  el.type = show ? "text" : "password";
  if (btn) {
    btn.setAttribute("aria-pressed", String(show));
    btn.setAttribute("aria-label", show ? "Ẩn mật khẩu" : "Hiện mật khẩu");
  }
}

function clearAuthFormSecrets() {
  for (const id of ["loginEmail", "loginPassword", "regPassword"]) {
    const el = document.getElementById(id);
    if (el) {
      el.value = "";
      el.defaultValue = "";
      if (id !== "loginEmail") el.type = "password";
    }
  }
  const fb = document.getElementById("authFeedback");
  if (fb) {
    fb.textContent = "";
    fb.classList.add("hidden");
  }
}

function resetAllSessionState() {
  appState.sessionEpoch += 1;
  appState.activeSessionToken = "";
  appState.user = null;
  appState.cfo = null;
  appState.consumerHome = null;
  appState.safetyOverview = null;
  appState.mlAudit = null;
  appState.taxSummary = null;
  appState.taxCashflow = null;
  appState.revenueMonth = "";
  appState.recurring = null;
  appState.staffShift = null;
  appState.posImportResult = null;
  appState.ownerTab = "home";
  appState.staffTab = "collect";
  appState.consumerTab = "qr";
  appState.safetySubTab = "inbox";
  appState.showManualCheck = false;
  appState.manualEditRecipient = false;
  appState.manualEditAmount = false;
  appState.vendorCheckResult = null;
  appState.vendorCheckDraft = null;
  appState.selectedVendorInvoiceId = null;
  appState.messageCheckResult = null;
  appState.scamSender = "Zalo: Cán bộ Chi cục Thuế";
  appState.scamText = "";
  appState.staffSaleStep = "form";
  appState.staffSaleDraft = null;
  appState.staffSaleSubmitting = false;
  appState.staffRefundResult = null;
  appState.staffRefundSubmitting = false;
  appState.staffRefundState = {
    step: "form",
    orderId: "",
    amount: "",
    reason: "",
    reviewPayload: null,
    receipt: null,
    blockedError: null,
    testOverride: null,
  };
  appState.showAllPayables = false;
  appState.homeShowAllTx = false;
  appState.showQuickCashBox = false;
  appState.showAddPayableForm = false;
  appState.showAddDebtForm = false;
  appState.showAddDepositForm = false;
  appState.showAddCodForm = false;
  appState.taxOpenSource = null;
  appState.taxOpeningOpen = false;
  appState.recurringFormOpen = false;
  appState.copilotPlanResult = null;
  appState.copilotAdvice = null;
  appState.copilotStatus = null;
  appState.copilotLoading = false;
  appState.lastUpdatedAt = null;
  appState.lastSyncMs = 0;
  appState.cfoRagStatus = null;
  appState.cfoRagResult = null;
  appState.cfoRagLoading = false;
  appState.cfoRagShowSources = false;
  appState.cfoRagStale = false;
  appState.moniSubTab = "chat";
  appState.moniConversations = [];
  appState.moniConversationId = null;
  appState.moniMessages = [];
  appState.moniDrafts = [];
  appState.moniLoading = false;
  appState.moniDraftBusyId = null;
  appState.moniInput = "";
  appState.moniModeNote = "";
  appState.moniShowSources = {};
  appState.moniSuggestedPrompts = [];
  closeConfirmSheet();
  const vp = document.getElementById("phoneViewport");
  if (vp) vp.innerHTML = "";
  const nav = document.getElementById("phoneBottomNav");
  if (nav) {
    nav.innerHTML = "";
    nav.className = "momo-bottom-nav";
  }
}

function showAuthShell() {
  document.getElementById("mobileStage")?.classList.remove("hidden");
  document.getElementById("authView")?.classList.remove("hidden");
  document.getElementById("appPhoneView")?.classList.add("hidden");
  if (typeof window !== "undefined" && window.location.hash && window.history?.replaceState) {
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
}

function syncHashForRole() {
  if (typeof window === "undefined" || !appState.user || !window.history?.replaceState) return;
  const role = appState.user.role;
  const target =
    role === "owner"
      ? `#owner/${appState.ownerTab || "home"}`
      : role === "staff"
      ? `#staff/${appState.staffTab || "collect"}`
      : role === "consumer"
      ? `#consumer/${appState.consumerTab || "qr"}`
      : "";
  if (target && window.location.hash !== target) {
    window.history.replaceState(null, "", target);
  }
}

function applyHashToState(role) {
  if (typeof window === "undefined") return;
  const h = String(window.location.hash || "").replace(/^#/, "");
  const [prefix, sub] = h.split("/");
  if (role === "owner" && prefix === "owner" && ["home", "cfo", "copilot", "safety", "tax"].includes(sub)) {
    appState.ownerTab = sub;
  } else if (role === "staff" && prefix === "staff" && ["collect", "orders", "refund"].includes(sub)) {
    appState.staffTab = sub;
  } else if (role === "consumer" && prefix === "consumer" && ["qr", "debts", "deposit"].includes(sub)) {
    appState.consumerTab = sub;
  }
}

function formatLastUpdated(dateObj) {
  if (!dateObj) return "vừa xong";
  const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
  if (Number.isNaN(d.getTime())) return "vừa xong";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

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

// Hiển thị câu trả lời AI kiểu markdown (tiêu đề, danh sách, bảng, in đậm, code, trích dẫn, link) một cách AN TOÀN:
// escape toàn bộ HTML trước, sau đó mới dựng thẻ từ cú pháp markdown; link chỉ nhận http(s).
function mdInline(text) {
  let t = esc(text);
  const codes = [];
  t = t.replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  t = t
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/\*\*([^*]+?)\*\*/g, "<strong>$1</strong>")
    .replace(/__([^_]+?)__/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,:;!?]|$)/g, "$1<em>$2</em>")
    .replace(/(^|[\s(])_([^_\s][^_]*?)_(?=[\s).,:;!?]|$)/g, "$1<em>$2</em>");
  return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[Number(i)]}</code>`);
}

function renderMarkdown(src) {
  const lines = String(src || "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  let i = 0;
  const isTableSep = (l) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(l);
  const cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const isNum = (c) => /^[-+−]?[\d.,]+\s*(đ|%|tr|tỷ|k|VNĐ|VND)?$/i.test(c.replace(/<[^>]+>/g, "").trim());
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    // Bảng: dòng tiêu đề + dòng phân cách
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = cells(line); i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(cells(lines[i])); i++; }
      const numCol = head.map((_, c) => rows.length > 0 && rows.every((r) => !r[c] || isNum(r[c])));
      out.push(`<div class="md-table"><table><thead><tr>${head.map((h, c) => `<th${numCol[c] ? ' class="num"' : ""}>${mdInline(h)}</th>`).join("")}</tr></thead><tbody>${
        rows.map((r) => `<tr>${head.map((_, c) => `<td${numCol[c] ? ' class="num"' : ""}>${mdInline(r[c] || "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    const h = line.match(/^\s*(#{1,4})\s+(.*)$/);
    if (h) { out.push(`<div class="md-h md-h${h[1].length}">${mdInline(h[2].replace(/\s*#+\s*$/, ""))}</div>`); i++; continue; }
    if (/^\s*([-*_])\1{2,}\s*$/.test(line)) { out.push('<hr class="md-hr"/>'); i++; continue; }
    if (/^\s*>/.test(line)) {
      const q = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) { q.push(lines[i].replace(/^\s*>\s?/, "")); i++; }
      out.push(`<blockquote class="md-quote">${q.map(mdInline).join("<br/>")}</blockquote>`);
      continue;
    }
    if (/^\s*([-*•+]|\d+[.)])\s+/.test(line)) {
      // Danh sách (2 cấp theo thụt lề), giữ đúng loại có số / không số
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const items = [];
      while (i < lines.length && (/^\s*([-*•+]|\d+[.)])\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        const l = lines[i];
        const m = l.match(/^(\s*)([-*•+]|\d+[.)])\s+(.*)$/);
        // Đổi loại danh sách ở cấp ngoài cùng (gạch đầu dòng <-> có số) thì mở danh sách mới
        if (m && items.length && m[1].length < 2 && /^\d/.test(m[2]) !== ordered) break;
        if (m) items.push({ lvl: m[1].replace(/\t/g, "  ").length >= 2 ? 1 : 0, text: m[3], num: /^\d/.test(m[2]) ? parseInt(m[2], 10) : null });
        else items[items.length - 1].text += " " + l.trim();
        i++;
      }
      let html = "", open = 0;
      const tag = ordered ? "ol" : "ul";
      items.forEach((it) => {
        if (it.lvl > open) { html += "<ul>"; open = 1; }
        else if (it.lvl < open) { html += "</ul>"; open = 0; }
        // Giữ đúng số AI đã viết (danh sách bị tách bởi đoạn/danh sách con vẫn đánh 1, 2, 3...)
        html += `<li${ordered && it.lvl === 0 && it.num ? ` value="${it.num}"` : ""}>${mdInline(it.text)}</li>`;
      });
      if (open) html += "</ul>";
      out.push(`<${tag} class="md-list">${html}</${tag}>`);
      continue;
    }
    // Đoạn văn: gộp các dòng liền nhau, xuống dòng đơn giữ <br>
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^\s*(#{1,4}\s|>|([-*•+]|\d+[.)])\s+)/.test(lines[i])
           && !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) { para.push(lines[i]); i++; }
    out.push(`<p>${para.map(mdInline).join("<br/>")}</p>`);
  }
  return `<div class="md">${out.join("")}</div>`;
}

function fmtVnd(val) {
  const num = Math.round(Number(val) || 0);
  return num.toLocaleString("vi-VN") + "đ";
}

function fmtShort(val) {
  // Số rút gọn kiểu Việt: 20tr, 12,5tr, 1,02 tỷ, 850k (bỏ ",0" thừa, dấu phẩy thập phân)
  const num = Number(val) || 0;
  const vi = (x, d) => x.toFixed(d).replace(/\.?0+$/, "").replace(".", ",");
  if (Math.abs(num) >= 1e9) return vi(num / 1e9, 2) + " tỷ";
  if (Math.abs(num) >= 1e6) return vi(num / 1e6, 1) + "tr";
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
  document.getElementById("loginForm")?.classList.toggle("hidden", mode !== "login");
  document.getElementById("registerForm")?.classList.toggle("hidden", mode !== "register");
  const btnLogin = document.getElementById("tabBtnLogin");
  const btnReg = document.getElementById("tabBtnReg");
  btnLogin?.classList.toggle("active", mode === "login");
  btnReg?.classList.toggle("active", mode === "register");
  btnLogin?.setAttribute("aria-selected", String(mode === "login"));
  btnReg?.setAttribute("aria-selected", String(mode === "register"));
  document.getElementById("authFeedback")?.classList.add("hidden");
}

function showAuthFeedback(msg) {
  const el = document.getElementById("authFeedback");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function quickLogin(email, password) {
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
  if (data?.user?.role === "admin") {
    setToken("", "admin_rejected");
    resetAllSessionState();
    clearAuthFormSecrets();
    return showAuthFeedback("Tài khoản Quản trị MoMo vui lòng đăng nhập tại cổng hệ thống /admin.");
  }
  resetAllSessionState();
  setToken(data.access_token, "login");
  appState.activeSessionToken = data.access_token;
  appState.user = data.user;
  clearAuthFormSecrets();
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
  resetAllSessionState();
  setToken(data.access_token, "register");
  appState.activeSessionToken = data.access_token;
  appState.user = data.user;
  clearAuthFormSecrets();
  await enterAuthenticatedShell();
}

function logout() {
  setToken("", "logout");
  resetAllSessionState();
  clearAuthFormSecrets();
  showAuthShell();
}

async function loadCfoDashboard() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/cfo/dashboard");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.cfo = data;
}

async function loadConsumerHome() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/consumer/home");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "consumer") return;
  if (ok) appState.consumerHome = data;
}

async function loadSafetyOverview() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/shield/overview");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.safetyOverview = data;
}

async function loadMlAudit() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/ml/audit");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.mlAudit = data;
}

async function loadStaffShift() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/staff/shift");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
  if (ok) appState.staffShift = data;
}

async function loadCopilotStatus() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/copilot/status");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.copilotStatus = data;
}

async function loadCfoRagStatus() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/cfo/rag/status");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.cfoRagStatus = data;
}

async function loadTaxSummary() {
  const epoch = appState.sessionEpoch;
  const [sum, flow] = await Promise.all([apiRequest("/api/v1/tax/summary"), apiRequest("/api/v1/tax/cashflow")]);
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (sum.ok) appState.taxSummary = sum.data;
  if (flow.ok) appState.taxCashflow = flow.data;
}

function markCashflowRagStale() {
  if (appState.cfoRagResult) {
    appState.cfoRagStale = true;
  }
}

async function refreshOwnerData(silent = false) {
  const epoch = appState.sessionEpoch;
  const uid = appState.user?.id;
  if (!uid || appState.user.role !== "owner") return;
  const now = Date.now();
  if (silent && now - appState.lastSyncMs < 500) return;
  await Promise.all([loadCfoDashboard(), loadCfoRagStatus(), loadSafetyOverview(), loadMlAudit(), loadTaxSummary(), loadRecurring()]);
  if (epoch !== appState.sessionEpoch || !appState.user || appState.user.id !== uid || appState.user.role !== "owner") return;
  appState.lastUpdatedAt = new Date();
  appState.lastSyncMs = Date.now();
  const activeEl = document.activeElement;
  const isEditingInPhone =
    activeEl &&
    document.getElementById("phoneViewport")?.contains(activeEl) &&
    ["INPUT", "TEXTAREA", "SELECT"].includes(activeEl.tagName);
  if (!appState.confirmSheet && !isEditingInPhone) {
    renderOwnerPhone();
  }
}

async function switchOwnerTab(tab) {
  appState.ownerTab = tab;
  syncHashForRole();
  renderOwnerPhone();
  const vp = document.getElementById("phoneViewport");
  if (vp) vp.scrollTop = 0;
  if (tab === "copilot") {
    await Promise.all([loadCopilotStatus(), loadMoniConversations(), refreshOwnerData(false)]);
  } else {
    await refreshOwnerData(false);
  }
}

async function openSafetyForInvoice(invoiceId) {
  await openPayConfirmSheet(invoiceId);
}

function openOwnerAccountSheet() {
  if (!appState.user || appState.user.role !== "owner") return;
  appState.confirmSheet = { type: "owner_menu" };
  renderConfirmSheet();
}

function openHandoverConfirmSheet() {
  if (!appState.user || appState.user.role !== "owner") return;
  appState.confirmSheet = { type: "handover_staff" };
  renderConfirmSheet();
}

async function switchOwnerToStaffMode() {
  const { ok, data } = await apiRequest("/api/v1/auth/switch-staff-mode", { method: "POST" });
  if (!ok) return showToast(data?.detail || "Ngành này chưa bật Chế độ Nhân viên.");
  resetAllSessionState();
  setToken(data.access_token, "handover");
  appState.activeSessionToken = data.access_token;
  appState.user = data.user;
  appState.staffTab = "collect";
  clearAuthFormSecrets();
  syncHashForRole();
  await loadStaffShift();
  if (appState.user?.role !== "staff") return;
  showToast("Đã chuyển sang Quầy nhân viên. Dữ liệu chủ và mật khẩu đã được xóa.");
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
          <stop offset="0%" stop-color="var(--emerald)" stop-opacity="0.26"/>
          <stop offset="100%" stop-color="var(--emerald)" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      <line x1="${padX}" y1="${zeroY.toFixed(1)}" x2="${w - padX}" y2="${zeroY.toFixed(1)}" stroke="#dc2626" stroke-dasharray="4 3" stroke-width="1"/>
      <path d="${areaD}" fill="url(#cfGrad)" />
      <path d="${pathD}" fill="none" stroke="var(--emerald)" stroke-width="2.4" stroke-linecap="round"/>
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
  const activeTab = feats.customer_debt_book && appState.cfoDebtTab === "receivables" ? "receivables" : "payables";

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
          <div class="field"><label>Hạn thanh toán</label><input id="payDueDate" type="date" class="input"/></div>
        </div>
        <div class="row-2">
          <div class="field"><label>Mã hóa đơn (tùy chọn)</label><input id="payInvCode" class="input" placeholder="VD: NL-2610"/></div>
          <div class="field"><label>Kỳ thanh toán (tùy chọn)</label><input id="payPeriod" class="input" placeholder="VD: 2026-12"/></div>
        </div>
        <div class="row-2">
          <div class="field"><label>Số TK nhận (tùy chọn)</label><input id="payAcct" class="input" placeholder="Để trống nếu chưa có"/></div>
          <div class="field"><label>Tên chủ TK nhận (tùy chọn)</label><input id="payHolder" class="input" placeholder="VD: NGUYEN VAN BAO"/></div>
        </div>
        <div class="row-2">
          <div class="field"><label>Ngân hàng (tùy chọn)</label><input id="payBank" class="input" placeholder="VD: Techcombank"/></div>
          <div class="field"><label>Ghi chú</label><input id="payNote" class="input" value="Công nợ định kỳ"/></div>
        </div>
        <div class="btn-row">
          <button class="btn-sm-momo" type="button" onclick="submitPayable()">Lưu khoản phải trả</button>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddPayableForm=false;renderOwnerPhone()">Hủy</button>
        </div>
      </div>
    `
    : "";

  // Gọn: khoản chưa trả lên trước (gần hạn nhất trước), khoản đã trả xuống cuối; chỉ hiện 3 khoản đầu.
  const filteredPayables = (cfo.payables || [])
    .filter((p) => appState.selectedPayableGroup === "all" || p.expense_group === appState.selectedPayableGroup)
    .slice()
    .sort((a, b) => (a.status === "paid") - (b.status === "paid") || Number(a.days_left ?? 999) - Number(b.days_left ?? 999));
  const PAYABLES_VISIBLE = 3;
  const pendingReviewInvIds = new Set(
    (appState.safetyOverview?.recent_events || [])
      .filter((e) => e.owner_feedback === "pending" && (e.decision === "HOLD" || e.decision === "CAUTION") && e.context?.invoice_id)
      .map((e) => Number(e.context.invoice_id))
  );

  const payablesListHtml = (appState.showAllPayables ? filteredPayables : filteredPayables.slice(0, PAYABLES_VISIBLE))
    .map((p) => {
      const isPaid = p.status === "paid";
      const isHold = p.status === "on_hold_verification";
      const needsSafetyReview = !isPaid && !isHold && pendingReviewInvIds.has(Number(p.id));
      const isPartial = p.status === "partial" || (Number(p.paid_amount || 0) > 0 && !isPaid);
      const remAmt = p.remaining_amount != null ? Number(p.remaining_amount) : Math.max(0, Number(p.amount || 0) - Number(p.paid_amount || 0));
      const grpMeta = groups.find((g) => g.code === p.expense_group);
      const depositTag = p.expense_group === "coc_vo_ket" ? `<span class="badge badge-ok" style="margin-left:4px">Thu hồi được</span>` : "";
      const holdTag = isHold ? `<span class="badge badge-danger" style="margin-left:4px">⏸ Giữ xác minh</span>` : "";
      const reviewTag = needsSafetyReview ? `<span class="badge badge-warn" style="margin-left:4px">Cần xác minh</span>` : "";
      const disputeTag = Number(p.disputed_amount || 0) > 0 ? `<span class="badge badge-warn" style="margin-left:4px">⚠️ Tranh chấp +${fmtShort(p.disputed_amount)}</span>` : "";
      const periodText = p.billing_period ? ` · Kỳ ${esc(p.billing_period)}` : "";
      const codeText = p.invoice_code ? ` · ${esc(p.invoice_code)}` : "";
      return `
        <div class="list-item" style="${isHold ? "border-color:#fecaca;background:#fffafa" : ""}">
          <div class="row-between">
            <div>
              <strong style="font-size:13px">${esc(p.supplier_name)}</strong>${depositTag}${holdTag}${reviewTag}${disputeTag}
              <div class="muted-sm" style="margin:2px 0">${grpMeta ? grpMeta.icon + " " + esc(grpMeta.label) : esc(p.expense_group)}${codeText}${periodText} · Hạn ${esc(p.due_date.split("-").reverse().join("/"))}</div>
              ${isPartial ? `<div class="muted-sm" style="margin:2px 0;color:var(--emerald)">Đã trả ${fmtShort(p.paid_amount)} / ${fmtShort(p.amount)} · Còn lại ${fmtShort(remAmt)}</div>` : ""}
            </div>
            <span class="badge ${isPaid ? "badge-ok" : isHold || p.days_left <= 3 ? "badge-danger" : "badge-warn"}">
              ${isPaid ? "Đã trả" : isHold ? "Đang xác minh" : p.days_left < 0 ? `Quá hạn ${-p.days_left} ngày` : p.days_left === 0 ? "Đến hạn hôm nay" : `Còn ${p.days_left} ngày`}
            </span>
          </div>
          <div class="row-between" style="margin-top:6px">
            <strong>${fmtVnd(isPaid ? p.amount : remAmt)}</strong>
            ${
              isPaid
                ? `<span class="muted-sm" style="margin:0">Đã trả ${esc(p.paid_date)}</span>`
                : `<button class="btn-sm-momo" type="button" onclick="openPayConfirmSheet(${p.id})">${isHold ? "Xem &amp; xác minh" : "Thanh toán"}</button>`
            }
          </div>
        </div>
      `;
    })
    .join("");

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:8px">
        <h3 class="card-h">📦 Phải trả</h3>
        <button class="btn-outline-sm" type="button" onclick="appState.showAddPayableForm=!appState.showAddPayableForm;renderOwnerPhone()">+ Thêm khoản chi</button>
      </div>
      ${twoWaySummary}
      ${twoWayTabs}
      ${groupButtons}
      ${addPayableForm}
      ${payablesListHtml || `<div class="muted-sm">Không có khoản phải trả nào trong nhóm này.</div>`}
      ${filteredPayables.length > PAYABLES_VISIBLE ? `<button class="btn-outline-sm" type="button" style="width:100%;justify-content:center;margin-top:8px" onclick="appState.showAllPayables=!appState.showAllPayables;renderOwnerPhone()">${appState.showAllPayables ? "Thu gọn" : `Xem thêm ${filteredPayables.length - PAYABLES_VISIBLE} khoản (gồm khoản đã trả)`}</button>` : ""}
    </div>
  `;
}

function decisionBadgeHtml(decision) {
  if (decision === "HOLD") return `<span class="badge badge-danger">Đã tạm giữ</span>`;
  if (decision === "CAUTION") return `<span class="badge badge-warn">Cần xác minh</span>`;
  return `<span class="badge badge-ok">Khớp hồ sơ</span>`;
}

function decisionCalloutClass(decision) {
  if (decision === "HOLD") return "callout-danger";
  if (decision === "CAUTION") return "callout-warn";
  return "callout-ok";
}

function channelLabelVi(ch) {
  if (ch === "momo_wallet") return "Ví MoMo";
  if (ch === "momo_qr") return "MoMo QR";
  if (ch === "cash") return "Tiền mặt";
  return "Chuyển khoản ngân hàng";
}

function plainVendorAlert(res, amountOverride = null) {
  if (!res) return { tone: "warn", headline: "Đang kiểm tra giao dịch", body: "Vui lòng chờ trong giây lát." };
  const sc = res.scenario_code || res.context?.scenario_code || "";
  const amt = Number(amountOverride ?? res.context?.amount ?? 0);
  const prior = res.matched_prior_invoice || res.context?.matched_prior_invoice || null;
  const confirmedAmt = Number(res.confirmed_amount ?? res.context?.confirmed_amount ?? 0);
  const disputedAmt = Number(res.disputed_amount ?? res.context?.disputed_amount ?? 0);

  if (sc === "scenario_5_b2b_impersonation" || sc === "new_vendor_urgent_scam") {
    return {
      tone: "danger",
      headline: "Người nhận đã thay đổi",
      body: `Khoản trả ${fmtVnd(amt)} đang dùng tài khoản khác với lịch sử của nhà cung cấp. Tiền chưa chuyển. Khoản phải trả vẫn được giữ.`,
    };
  }
  if (sc === "red_label_blocked") {
    return {
      tone: "danger",
      headline: "Tài khoản nhận có cảnh báo lừa đảo",
      body: `Tài khoản cho khoản trả ${fmtVnd(amt)} đã bị chặn trên hệ thống MoMo. Tiền chưa chuyển.`,
    };
  }
  if (sc === "scenario_1_exact_duplicate_paid") {
    return {
      tone: "danger",
      headline: "Hóa đơn này đã được thanh toán",
      body: `Hóa đơn ${prior?.invoice_code || ""} (${fmtVnd(amt)}) đã trả ngày ${prior?.paid_date || "trước đó"}. Tiền chưa chuyển để tránh trả trùng.`,
    };
  }
  if (sc === "scenario_2_fuzzy_duplicate") {
    return {
      tone: "warn",
      headline: "Khoản trả giống hóa đơn đã thanh toán",
      body: `Có hóa đơn ${prior?.invoice_code || ""} cùng nhà cung cấp với số tiền ${fmtVnd(amt)} đã trả ngày ${prior?.paid_date || "trước đó"}. Cần xác nhận đây là đợt nhập mới hay gửi trùng.`,
    };
  }
  if (sc === "scenario_6_valid_bank_switch") {
    return {
      tone: "warn",
      headline: "Nhà cung cấp dùng tài khoản ngân hàng mới",
      body: `Khoản trả ${fmtVnd(amt)} dùng số tài khoản mới nhưng cùng tên đơn vị. Hãy xác minh qua kênh liên hệ cũ trước khi chuyển.`,
    };
  }
  if (sc === "scenario_7_over_invoiced_dispute") {
    return {
      tone: "warn",
      headline: "Số tiền yêu cầu vượt giá trị hóa đơn",
      body: `Hóa đơn chỉ xác nhận còn ${fmtVnd(confirmedAmt)}, nhưng yêu cầu trả ${fmtVnd(amt)} (chênh ${fmtVnd(disputedAmt)}). Bạn có thể trả đúng phần đã xác nhận.`,
    };
  }
  if (sc === "scenario_3_valid_partial_installment") {
    return {
      tone: "ok",
      headline: "Thanh toán một phần hợp lệ",
      body: `Đợt trả ${fmtVnd(amt)} khớp tài khoản nhà cung cấp. Phần còn lại vẫn được theo dõi trên cùng hóa đơn.`,
    };
  }
  if (sc === "scenario_4_valid_recurring") {
    return {
      tone: "ok",
      headline: "Khoản chi định kỳ kỳ mới",
      body: `Thông tin người nhận (${fmtVnd(amt)}) khớp với kỳ thanh toán mới của nhà cung cấp.`,
    };
  }
  if (sc === "new_payable_needs_verification") {
    const missingAcct = Boolean(res.context?.missing_account || !(res.context?.account_number || "").trim());
    return {
      tone: "warn",
      headline: missingAcct ? "Khoản phải trả mới chưa có tài khoản nhận" : "Khoản phải trả mới giá trị lớn",
      body: `Khoản trả ${fmtVnd(amt)} vừa thêm ở mục Dòng tiền${missingAcct ? " chưa gắn tài khoản người nhận" : " cho đối tác mới"}. Hãy bổ sung và xác minh trước khi chi tiền.`,
    };
  }
  if (sc === "amount_spike_verified_stk") {
    return {
      tone: "warn",
      headline: "Khoản phải trả cao hơn thông thường",
      body: `Khoản trả ${fmtVnd(amt)} cao hơn mức chi trước đây với nhà cung cấp này. Nên kiểm tra lại hóa đơn trước khi thanh toán.`,
    };
  }
  if (sc === "high_value_quick_expense") {
    return {
      tone: "warn",
      headline: "Khoản chi nhanh giá trị lớn",
      body: `Khoản chi ${fmtVnd(amt)} được ghi nhanh ở mục Dòng tiền nhưng chưa có hóa đơn đối chiếu. Hãy xác nhận hoặc bổ sung chứng từ.`,
    };
  }
  if (res.decision === "ALLOW") {
    return {
      tone: "ok",
      headline: "Thông tin người nhận khớp hồ sơ",
      body: `Sẵn sàng thanh toán ${fmtVnd(amt)} cho nhà cung cấp này.`,
    };
  }
  return {
    tone: res.decision === "HOLD" ? "danger" : "warn",
    headline: res.decision === "HOLD" ? "Giao dịch cần tạm giữ" : "Cần xác minh trước khi chuyển",
    body: `Khoản trả ${fmtVnd(amt)} có điểm khác so với lịch sử trước đây. Tiền chưa chuyển.`,
  };
}

function plainPosAlert(ev) {
  const sc = ev.context?.scenario_code || "";
  const amt = Number(ev.context?.amount || 0);
  if (sc === "scenario_8_refund_exceeds_remaining") {
    return {
      tone: "danger",
      headline: "Yêu cầu hoàn vượt quá số tiền còn lại",
      body: `Lệnh hoàn ${fmtVnd(amt)} vượt phần chưa hoàn của đơn hàng. Hệ thống đã chặn.`,
    };
  }
  if (sc === "mule_trap_wrong_dest") {
    return {
      tone: "danger",
      headline: "Hoàn tiền khác nguồn khách đã trả",
      body: `Lệnh hoàn ${fmtVnd(amt)} đang trỏ sang tài khoản khác với đơn gốc. Hệ thống đã chặn.`,
    };
  }
  if (sc === "orphan_refund") {
    return {
      tone: "danger",
      headline: "Lệnh hoàn tiền không gắn đơn gốc",
      body: `Không tìm thấy đơn gốc cho khoản hoàn ${fmtVnd(amt)}. Hệ thống đã chặn.`,
    };
  }
  if (sc === "scenario_9_suspicious_sequence") {
    return {
      tone: ev.decision === "HOLD" ? "danger" : "warn",
      headline: "Chuỗi hoàn tiền gần 500.000đ đáng nghi",
      body: `Có nhiều lệnh hoàn liên tiếp gần ngưỡng 500.000đ (lệnh này ${fmtVnd(amt)}). Chủ quán nên kiểm tra lại.`,
    };
  }
  if (sc === "refund_pos_locked") {
    return {
      tone: "danger",
      headline: "Nhân viên thử hoàn tiền khi quầy đang khóa",
      body: `Lệnh hoàn ${fmtVnd(amt)} đã bị chặn theo cài đặt khóa của chủ quán.`,
    };
  }
  return {
    tone: ev.decision === "HOLD" ? "danger" : "warn",
    headline: `Hoàn tiền tại quầy (${fmtVnd(amt)})`,
    body: "Cần chủ quán kiểm tra lại lệnh hoàn này.",
  };
}

function plainScamMsgAlert(ev) {
  const ctx = ev.context || {};
  const sender = ctx.sender_info || "Chưa rõ người gửi";
  const topReason = (ev.reasons || [])[0] || ev.summary || "Chứa đường dẫn hoặc yêu cầu đáng nghi.";
  if (ev.decision === "ALLOW") {
    return {
      tone: "ok",
      headline: "Tin nhắn hợp lệ từ kênh chính thống",
      body: `Người gửi: ${sender}. ${topReason}`,
    };
  }
  return {
    tone: ev.decision === "HOLD" ? "danger" : "warn",
    headline: ev.decision === "HOLD" ? "Tin nhắn nghi lừa đảo / giả mạo" : "Tin nhắn đáng ngờ cần kiểm tra",
    body: `Người gửi: ${sender}. ${topReason}`,
  };
}

function getPlainAlertForEvent(ev) {
  if (ev.scenario === "refund_audit") return plainPosAlert(ev);
  if (ev.scenario === "scam_message") return plainScamMsgAlert(ev);
  return plainVendorAlert(ev);
}

function renderTaxPostNotice(taxDocStatus) {
  if (taxDocStatus === "cash_over_5m_warn") {
    return "Cần lưu ý ở mục Thuế: khoản chi tiền mặt từ 5.000.000đ trở lên cần thanh toán không dùng tiền mặt để đủ điều kiện chứng từ (NĐ 68/2026).";
  }
  if (taxDocStatus === "missing_doc") {
    return "Cần lưu ý ở mục Thuế: giao dịch chưa gắn mã hóa đơn — hãy bổ sung chứng từ trước khi ghi sổ Thuế.";
  }
  return "Đã ghi nhận chứng từ chuyển khoản để đối chiếu riêng ở mục Thuế.";
}

function getSafetyActionCount(cfo = appState.cfo) {
  const ov = appState.safetyOverview;
  const pendingInvs = ov?.pending_invoices || (cfo?.payables || []).filter((p) => p.status !== "paid");
  const holdOnlyInvs = pendingInvs.filter((i) => i.status === "on_hold_verification");
  const disputedInvs = ov?.disputed_invoices || (cfo?.payables || []).filter((p) => Number(p.disputed_amount || 0) > 0);
  const disputedOnlyInvs = disputedInvs.filter((i) => i.status !== "on_hold_verification");
  const actionInvIds = new Set([...holdOnlyInvs.map((i) => i.id), ...disputedOnlyInvs.map((i) => i.id)]);
  const recentEvents = ov?.recent_events || [];
  const pendingEvents = recentEvents.filter(
    (e) =>
      e.owner_feedback === "pending" &&
      (e.decision === "HOLD" || e.decision === "CAUTION") &&
      !(e.context?.invoice_id && actionInvIds.has(Number(e.context.invoice_id)))
  );
  return holdOnlyInvs.length + disputedOnlyInvs.length + pendingEvents.length;
}

function renderSafetyTab(cfo) {
  const ov = appState.safetyOverview;
  const ml = appState.mlAudit;
  const sub = appState.safetySubTab === "ml" ? "pos" : appState.safetySubTab === "b2b" ? "inbox" : (appState.safetySubTab || "inbox");

  const pendingInvs = ov?.pending_invoices || (cfo?.payables || []).filter((p) => p.status !== "paid");
  const holdInvs = pendingInvs.filter((i) => i.status === "on_hold_verification");
  const disputedInvs = ov?.disputed_invoices || (cfo?.payables || []).filter((p) => Number(p.disputed_amount || 0) > 0);
  const disputedOnlyInvs = disputedInvs.filter((i) => i.status !== "on_hold_verification");
  const actionInvIds = new Set([...holdInvs.map((i) => i.id), ...disputedOnlyInvs.map((i) => i.id)]);
  const recentEvents = ov?.recent_events || [];
  const pendingEvents = recentEvents.filter(
    (e) =>
      e.owner_feedback === "pending" &&
      (e.decision === "HOLD" || e.decision === "CAUTION") &&
      !(e.context?.invoice_id && actionInvIds.has(Number(e.context.invoice_id)))
  );
  const actionCount = holdInvs.length + disputedOnlyInvs.length + pendingEvents.length;

  const subNav = `
    <div class="card">
      <div class="seg-tabs" style="margin-bottom:0">
        <button class="seg-btn ${sub === "inbox" ? "active" : ""}" type="button" onclick="appState.safetySubTab='inbox';renderOwnerPhone()">Cần xử lý${actionCount > 0 ? ` (${actionCount})` : ""}</button>
        <button class="seg-btn ${sub === "pos" ? "active" : ""}" type="button" onclick="appState.safetySubTab='pos';renderOwnerPhone()">Quầy POS</button>
        <button class="seg-btn ${sub === "msg" ? "active" : ""}" type="button" onclick="appState.safetySubTab='msg';renderOwnerPhone()">Quét tin nhắn</button>
      </div>
    </div>
  `;

  if (sub === "inbox") {
    const holdInvCards = holdInvs
      .map((inv) => {
        const rem = Number(inv.remaining_amount ?? inv.amount ?? 0);
        const heldEv = inv.held_event || null;
        const heldCtx = heldEv?.context || null;
        const sc = heldCtx?.scenario_code || "";
        const isDup = sc === "scenario_1_exact_duplicate_paid";
        const isRed = sc === "red_label_blocked";
        const codeTag = inv.invoice_code ? `${esc(inv.invoice_code)} · ` : "";
        const headline = isDup
          ? `Nghi trùng hóa đơn đã thanh toán (${esc(inv.invoice_code || "")})`
          : isRed
          ? `Tài khoản bị chặn Nhãn Đỏ (${esc(heldCtx?.account_number || inv.account_number || "")})`
          : "Người nhận đã thay đổi";
        const suspectDesc =
          !isDup && heldCtx && heldCtx.account_number
            ? ` (STK nghi vấn: ${esc(heldCtx.account_number)}${heldCtx.account_holder ? " · " + esc(heldCtx.account_holder) : ""})`
            : "";
        const bodyText = isDup
          ? `${codeTag}${esc(inv.supplier_name)} (${fmtVnd(rem)}) trùng mã với hóa đơn đã thanh toán trước đó. Đã tạm giữ để tránh trả trùng.`
          : `Khoản trả ${fmtVnd(rem)} cho ${codeTag}${esc(inv.supplier_name)}${suspectDesc} đang chờ xác minh. Tiền chưa chuyển. Khoản phải trả vẫn được giữ.`;
        const btns =
          isDup && heldEv?.id
            ? `<button class="btn-danger-sm" type="button" onclick="runVendorAction(${heldEv.id}, 'reject_duplicate')">Hủy yêu cầu trùng</button>
               <button class="btn-outline-sm" type="button" onclick="openPayConfirmSheet(${inv.id})">Xem chi tiết hóa đơn</button>`
            : `<button class="btn-sm-momo" type="button" onclick="openPayConfirmSheet(${inv.id}, 'verify_guide')">Xem cách xác minh</button>
               <button class="btn-outline-sm" type="button" onclick="openPayConfirmSheet(${inv.id})">Xem chi tiết hóa đơn</button>`;
        return `
          <div class="alert-clean danger" style="margin-bottom:8px">
            <div class="alert-clean-title">${headline}</div>
            <div>${bodyText}</div>
            <div class="btn-row" style="margin-top:8px">${btns}</div>
          </div>
        `;
      })
      .join("");

    const disputeCards = disputedOnlyInvs
      .map((inv) => {
        const dispAmt = Number(inv.disputed_amount || 0);
        const paidAmt = Number(inv.paid_amount || 0);
        const evId = inv.dispute_event_id;
        const btns = evId
          ? `<button class="btn-outline-sm" type="button" onclick="resolveDisputeAction(${evId}, 'resolve_dispute_reject')">Từ chối phần vượt (đóng)</button>
             <button class="btn-sm-momo" type="button" onclick="resolveDisputeAction(${evId}, 'resolve_dispute_pay')">Đã có chứng từ · Trả phần vượt</button>`
          : `<button class="btn-outline-sm" type="button" onclick="openPayConfirmSheet(${inv.id})">Xem chi tiết hóa đơn</button>`;
        return `
          <div class="alert-clean warn" style="margin-bottom:8px">
            <div class="alert-clean-title">Khoản chênh lệch đang tranh chấp</div>
            <div>
              Hóa đơn ${esc(inv.invoice_code || "")} · ${esc(inv.supplier_name)} đã trả ${fmtVnd(paidAmt)}; còn <strong>${fmtVnd(dispAmt)}</strong> phần vượt đang chờ chứng từ giải trình.
            </div>
            <div class="btn-row" style="margin-top:8px">${btns}</div>
          </div>
        `;
      })
      .join("");

    const pendingEventCards = pendingEvents
      .map((ev) => {
        const info = getPlainAlertForEvent(ev);
        const isPos = ev.scenario === "refund_audit";
        const isScamMsg = ev.scenario === "scam_message";
        const linkedInvId = ev.context?.invoice_id ? Number(ev.context.invoice_id) : null;
        const missingAcct = Boolean(ev.context?.missing_account || !(ev.context?.account_number || "").trim());
        let btns = "";
        if (isPos) {
          btns = `<button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'false_positive')">Xác nhận hợp lệ</button>
                  <button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'confirmed_fraud')">Xác nhận bất thường</button>`;
        } else if (isScamMsg) {
          btns = `<button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'confirmed_fraud')">Đã báo lừa đảo</button>
                  <button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'resolved')">Bỏ qua</button>`;
        } else if (ev.context?.scenario_code === "scenario_2_fuzzy_duplicate") {
          btns = `<button class="btn-danger-sm" type="button" onclick="runVendorAction(${ev.id}, 'reject_duplicate')">Hủy yêu cầu trùng</button>
                  <button class="btn-sm-momo" type="button" onclick="runVendorAction(${ev.id}, 'confirm_new_obligation')">Xác nhận đợt mới</button>${linkedInvId ? `
                  <button class="btn-outline-sm" type="button" onclick="openPayConfirmSheet(${linkedInvId})">Xem chi tiết</button>` : ""}`;
        } else if (linkedInvId) {
          btns = `<button class="btn-sm-momo" type="button" onclick="openPayConfirmSheet(${linkedInvId})">${missingAcct ? "Bổ sung tài khoản &amp; thanh toán" : "Xem &amp; xác minh"}</button>
                  <button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'false_positive')">Đã đối chiếu xong</button>`;
        } else {
          btns = `<button class="btn-sm-momo" type="button" onclick="openVerifyEventSheet(${ev.id})">Xem cách xác minh</button>
                  <button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${ev.id}, 'false_positive')">Xác nhận hợp lệ</button>`;
        }
        return `
          <div class="alert-clean ${info.tone}" style="margin-bottom:8px">
            <div class="alert-clean-title">${esc(info.headline)}</div>
            <div>${esc(info.body)}</div>
            <div class="btn-row" style="margin-top:8px">${btns}</div>
          </div>
        `;
      })
      .join("");

    const todoHtml =
      holdInvCards || disputeCards || pendingEventCards
        ? `${holdInvCards}${disputeCards}${pendingEventCards}`
        : `<div class="alert-clean ok"><div class="alert-clean-title">Không có việc cần xác minh</div><div>Mọi khoản chi và giao dịch gần đây đều khớp hồ sơ.</div></div>`;

    const syncedPayablesHtml = pendingInvs.length
      ? pendingInvs
          .map((inv) => {
            const rem = Number(inv.remaining_amount ?? inv.amount ?? 0);
            const isHold = inv.status === "on_hold_verification";
            const hasAcct = Boolean((inv.account_number || "").trim());
            const statusLabel = isHold
              ? `<span class="badge badge-danger">Đang chờ xác minh</span>`
              : !hasAcct
              ? `<span class="badge badge-warn">Chưa gắn STK</span>`
              : `<span class="badge badge-ok">Đã đồng bộ</span>`;
            return `
              <div class="list-item">
                <div class="row-between">
                  <strong style="font-size:12.5px">${esc(inv.supplier_name)}</strong>
                  ${statusLabel}
                </div>
                <div class="row-between" style="margin-top:4px">
                  <div class="muted-sm" style="margin:0">${fmtVnd(rem)}${inv.due_date ? " · Hạn " + esc(inv.due_date.split("-").reverse().join("/")) : ""}</div>
                  <button class="btn-outline-sm" type="button" onclick="openPayConfirmSheet(${inv.id})">${isHold ? "Xác minh" : "Thanh toán"}</button>
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="muted-sm">Chưa có khoản chờ thanh toán nào từ Dòng tiền.</div>`;

    const historyEvents = recentEvents.filter((e) => e.owner_feedback !== "pending" || e.decision === "ALLOW").slice(0, 8);
    const historyHtml = historyEvents.length
      ? historyEvents
          .map((e) => {
            const info = getPlainAlertForEvent(e);
            const fbBadge =
              e.owner_feedback === "confirmed_fraud"
                ? `<span class="badge badge-danger">Đã chặn</span>`
                : e.owner_feedback === "false_positive"
                ? `<span class="badge badge-ok">Đã xác nhận hợp lệ</span>`
                : e.owner_feedback === "resolved"
                ? `<span class="badge badge-ok">Đã xử lý</span>`
                : `<span class="badge badge-ok">Khớp hồ sơ</span>`;
            const amt = Number(e.context?.amount || 0);
            const detailLine =
              e.scenario === "scam_message"
                ? esc(e.context?.sender_info || e.summary || "")
                : `${amt > 0 ? fmtVnd(amt) + " · " : ""}${esc(e.context?.supplier_name || e.summary || "")}`;
            return `
              <div class="list-item">
                <div class="row-between">
                  <strong style="font-size:12.5px">${esc(info.headline)}</strong>
                  ${fbBadge}
                </div>
                <div class="muted-sm">${detailLine}</div>
              </div>
            `;
          })
          .join("")
      : `<div class="muted-sm">Chưa có lịch sử xử lý nào.</div>`;

    const chosenInv =
      appState.selectedVendorInvoiceId === "" ? null :
      pendingInvs.find((i) => i.id === Number(appState.selectedVendorInvoiceId)) || pendingInvs[0] || null;
    if (chosenInv && appState.selectedVendorInvoiceId === null) {
      appState.selectedVendorInvoiceId = chosenInv.id;
    }

    const invOpts = [
      ...pendingInvs.map(
        (i) =>
          `<option value="${i.id}" ${chosenInv && i.id === chosenInv.id ? "selected" : ""}>${esc(i.supplier_name)} · ${esc(i.invoice_code || "")} (Còn ${fmtShort(i.remaining_amount ?? i.amount)})</option>`
      ),
      `<option value="" ${!chosenInv ? "selected" : ""}>Giao dịch mới ngoài sổ chờ</option>`,
    ].join("");

    const vRes = appState.vendorCheckResult;
    let vResHtml = "";
    if (vRes) {
      const alertInfo = plainVendorAlert(vRes, appState.vendorCheckDraft?.amount ?? vRes.context?.amount);
      const isHoldOrSwitch =
        vRes.scenario_code === "scenario_5_b2b_impersonation" ||
        vRes.scenario_code === "scenario_6_valid_bank_switch" ||
        vRes.scenario_code === "new_vendor_urgent_scam" ||
        vRes.scenario_code === "new_vendor_first_time" ||
        vRes.scenario_code === "trust_building_spike";
      let manualActions = "";
      if (vRes.scenario_code === "scenario_1_exact_duplicate_paid") {
        manualActions = `<button class="btn-danger-sm" type="button" onclick="runVendorAction(${vRes.id}, 'reject_duplicate')">Hủy yêu cầu trùng</button>`;
      } else if (vRes.scenario_code === "scenario_2_fuzzy_duplicate") {
        manualActions = `<button class="btn-danger-sm" type="button" onclick="runVendorAction(${vRes.id}, 'reject_duplicate')">Hủy yêu cầu trùng</button>
                         <button class="btn-sm-momo" type="button" onclick="runVendorAction(${vRes.id}, 'confirm_new_obligation')">Xác nhận đợt mới</button>`;
      } else if (vRes.scenario_code === "scenario_7_over_invoiced_dispute") {
        manualActions = `<button class="btn-sm-momo" type="button" onclick="runVendorAction(${vRes.id}, 'pay_confirmed_only')">Trả đúng ${fmtShort(vRes.confirmed_amount || 0)} &amp; giữ phần vượt</button>`;
      } else if (isHoldOrSwitch) {
        manualActions = `<button class="btn-outline-sm" type="button" onclick="runVendorAction(${vRes.id}, 'hold_for_verification')">Giữ lại chờ xác minh</button>
                         <button class="btn-sm-momo" type="button" onclick="openVerifyFromCheckResult()">Xem cách xác minh</button>`;
      } else if (vRes.decision === "ALLOW" && chosenInv) {
        manualActions = `<button class="btn-emerald" type="button" onclick="openPayConfirmSheet(${chosenInv.id})">Chuyển sang thanh toán</button>`;
      }
      vResHtml = `
        <div id="vendorCheckResult" class="alert-clean ${alertInfo.tone}" style="margin-top:10px">
          <div class="alert-clean-title">${esc(alertInfo.headline)}</div>
          <div>${esc(alertInfo.body)}</div>
          ${vRes.decision === "ALLOW" && vRes.tax_doc_status && vRes.tax_doc_status !== "tax_eligible" ? `<div class="muted-sm" style="margin-top:6px;color:#92400e">${esc(renderTaxPostNotice(vRes.tax_doc_status))}</div>` : ""}
          ${manualActions ? `<div class="btn-row" style="margin-top:8px">${manualActions}</div>` : ""}
        </div>
      `;
    }

    const manualBody = appState.showManualCheck
      ? `
        <div id="vendorCheckForm" style="margin-top:10px" oninput="onVendorCheckInput()">
          ${
            pendingInvs.length
              ? `<div class="field"><label>Chọn hóa đơn</label><select id="vInvId" class="input" onchange="onSelectSafetyInvoice(this.value)">${invOpts}</select></div>`
              : ""
          }
          <div class="sheet-summary-box" style="margin-top:6px">
            <div class="sheet-kv"><span>Nhà cung cấp</span><strong>${esc(appState.vendorCheckDraft?.supplier_name ?? chosenInv?.supplier_name ?? "Chưa chọn")}</strong></div>
            <div class="sheet-kv"><span>Tài khoản nhận</span><strong>${esc(appState.vendorCheckDraft?.account_number ?? chosenInv?.account_number ?? "Chưa có")} · ${esc(appState.vendorCheckDraft?.bank_name ?? chosenInv?.bank_name ?? "")}</strong></div>
            <div class="sheet-kv"><span>Số tiền dự kiến</span><strong>${fmtVnd(appState.vendorCheckDraft?.amount ?? chosenInv?.remaining_amount ?? chosenInv?.amount ?? 12500000)}</strong></div>
          </div>
          <div class="btn-row" style="margin-bottom:8px">
            <button class="link-btn-sm" type="button" onclick="appState.manualEditRecipient=!appState.manualEditRecipient;renderOwnerPhone()">${appState.manualEditRecipient ? "Ẩn sửa người nhận" : "Thay đổi người nhận"}</button>
            <button class="link-btn-sm" type="button" onclick="appState.manualEditAmount=!appState.manualEditAmount;renderOwnerPhone()">${appState.manualEditAmount ? "Ẩn sửa số tiền" : "Sửa số tiền"}</button>
          </div>
          <div class="${appState.manualEditRecipient ? "" : "hidden"}">
            <div class="field"><label>Tên nhà cung cấp</label><input id="vSup" class="input" value="${esc(chosenInv?.supplier_name || "Cà Phê Đà Lạt Roastery")}"/></div>
            <div class="row-2">
              <div class="field"><label>Số tài khoản nhận</label><input id="vAcct" class="input" value="${esc(chosenInv?.account_number || "190344556677")}"/></div>
              <div class="field"><label>Tên chủ TK nhận</label><input id="vHolder" class="input" value="${esc(chosenInv?.account_holder || "CONG TY CA PHE DA LAT")}"/></div>
            </div>
            <div class="row-2">
              <div class="field"><label>Ngân hàng</label><input id="vBank" class="input" value="${esc(chosenInv?.bank_name || "Techcombank")}"/></div>
              <div class="field"><label>Kênh thanh toán</label>
                <select id="vPayCh" class="input">
                  <option value="momo_wallet">Ví MoMo</option>
                  <option value="bank_transfer">Chuyển khoản ngân hàng</option>
                  <option value="cash">Tiền mặt</option>
                </select>
              </div>
            </div>
          </div>
          <div class="${appState.manualEditAmount ? "" : "hidden"}">
            <div class="row-2">
              <div class="field"><label>Mã hóa đơn</label><input id="vInvCode" class="input" value="${esc(chosenInv?.invoice_code || "NL-2611")}"/></div>
              <div class="field"><label>Kỳ thanh toán</label><input id="vPeriod" class="input" value="${esc(chosenInv?.billing_period || "2026-11")}"/></div>
            </div>
            <div class="field"><label>Số tiền (đ)</label><input id="vAmt" type="number" class="input" value="${chosenInv?.remaining_amount ?? chosenInv?.amount ?? 12500000}"/></div>
            <div class="field"><label>Ghi chú hoặc tin nhắn nhận được</label><textarea id="vMsg" class="input" rows="2" placeholder="Dán tin nhắn yêu cầu đổi tài khoản nếu có..."></textarea></div>
          </div>
          <button class="btn-momo btn-full" type="button" onclick="submitVendorCheck()">Kiểm tra giao dịch này</button>
          ${vResHtml}
        </div>
      `
      : "";

    const targetPend = pendingInvs.find((i) => i.status !== "on_hold_verification") || pendingInvs[0] || null;
    const targetPaid = (ov?.paid_invoices || [])[0] || null;
    const externalInboxHtml = `
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">📥 Yêu cầu mới NCC &amp; bên ngoài gửi tới</h3>
          <div style="display:flex;gap:6px;align-items:center">
            <button class="btn-outline-sm" type="button" onclick="askMoniWithContext('Giải thích các cảnh báo an toàn đang chờ và tác động lên dòng tiền 14 ngày', {current_tab:'safety'})">✨ Hỏi Nemo</button>
            <span class="badge badge-pink">Hộp thư đến</span>
          </div>
        </div>
        <div class="muted-sm">Các đề nghị chuyển khoản, hóa đơn gửi trùng hoặc tin nhắn lạ từ bên ngoài gửi tới máy chủ quán.</div>
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">Zalo kế toán: Đổi STK nhận (${esc(targetPend?.supplier_name || "Cà Phê Đà Lạt Roastery")})</strong>
            <button class="btn-outline-sm" type="button" onclick="receiveExternalB2bRequest('impersonation')">Mở &amp; kiểm tra</button>
          </div>
          <div class="muted-sm" style="margin:2px 0">"Tài khoản công ty đang bảo trì, chuyển gấp sang MB Bank 998811223344 (NGUYEN VAN BAO)"</div>
        </div>
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">Email nhắc thanh toán mã ${esc(targetPaid?.invoice_code || "NL-2610")}</strong>
            <button class="btn-outline-sm" type="button" onclick="receiveExternalB2bRequest('duplicate')">Mở &amp; kiểm tra</button>
          </div>
          <div class="muted-sm" style="margin:2px 0">Gửi lại hóa đơn ${fmtVnd(targetPaid?.amount || 11500000)} dù sổ quán đã thanh toán trước đó</div>
        </div>
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">Đề nghị thu vượt +2,5tr (${esc(targetPend?.invoice_code || "NL-2611")})</strong>
            <button class="btn-outline-sm" type="button" onclick="receiveExternalB2bRequest('overbill')">Mở &amp; kiểm tra</button>
          </div>
          <div class="muted-sm" style="margin:2px 0">Đòi thanh toán ${fmtVnd(Number(targetPend?.amount || 12500000) + 2500000)} cao hơn ${fmtVnd(targetPend?.amount || 12500000)} đã chốt</div>
        </div>
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">Thông báo đổi NH ACB (cùng pháp nhân)</strong>
            <button class="btn-outline-sm" type="button" onclick="receiveExternalB2bRequest('bank_switch')">Mở &amp; kiểm tra</button>
          </div>
          <div class="muted-sm" style="margin:2px 0">Cập nhật STK mới ACB 102938475601 đứng tên ${esc(targetPend?.account_holder || targetPend?.supplier_name || "CONG TY CA PHE DA LAT")}</div>
        </div>
        <div class="list-item">
          <div class="row-between">
            <strong style="font-size:12.5px">Tin nhắn Zalo giả Chi cục Thuế (.apk)</strong>
            <button class="btn-outline-sm" type="button" onclick="receiveExternalScamMessage('tax_apk')">Mở &amp; quét</button>
          </div>
          <div class="muted-sm" style="margin:2px 0">"Vượt ngưỡng thuế phải nộp phạt qua link etax.apk trong 2 giờ..."</div>
        </div>
      </div>
    `;

    return `
      ${subNav}
      ${externalInboxHtml}
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">Việc cần bạn xác minh</h3>
          ${actionCount > 0 ? `<span class="badge badge-danger">${actionCount} việc</span>` : `<span class="badge badge-ok">Ổn định</span>`}
        </div>
        ${todoHtml}
      </div>

      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">Khoản chờ thanh toán từ Dòng tiền</h3>
          <span class="badge badge-pink">${pendingInvs.length} khoản</span>
        </div>
        ${syncedPayablesHtml}
      </div>

      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">Lịch sử xử lý gần đây</h3>
        ${historyHtml}
      </div>

      <div class="card">
        <div class="row-between">
          <div>
            <strong style="font-size:13px">Kiểm tra giao dịch thủ công</strong>
            <div class="muted-sm" style="margin:2px 0 0">Dùng khi muốn thử trước một khoản chuyển ngoài danh sách.</div>
          </div>
          <button class="btn-outline-sm" type="button" onclick="appState.showManualCheck=!appState.showManualCheck;renderOwnerPhone()">
            ${appState.showManualCheck ? "Thu gọn" : "Mở tiện ích"}
          </button>
        </div>
        ${manualBody}
      </div>
    `;
  }

  if (sub === "pos") {
    const locked = Boolean(ml?.merchant?.refund_lock ?? ov?.merchant?.refund_lock ?? false);
    const base = ml?.live_baseline || {};
    const events = ml?.refund_events || [];

    const evListHtml = events.length
      ? events
          .map((e) => {
            const info = plainPosAlert(e);
            const fbRow =
              e.owner_feedback === "pending"
                ? `<div class="btn-row" style="margin-top:8px">
                    <button class="btn-outline-sm" type="button" onclick="sendRiskFeedback(${e.id}, 'false_positive')">Xác nhận hợp lệ</button>
                    <button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${e.id}, 'confirmed_fraud')">Xác nhận bất thường</button>
                   </div>`
                : `<div class="muted-sm" style="margin-top:6px">Trạng thái: <strong>${e.owner_feedback === "confirmed_fraud" ? "Đã xác nhận bất thường" : "Đã xác nhận hợp lệ"}</strong></div>`;
            return `
              <div class="list-item">
                <div class="row-between">
                  <strong style="font-size:12.5px">${esc(info.headline)}</strong>
                  ${decisionBadgeHtml(e.decision)}
                </div>
                <div class="muted-sm">${esc(info.body)}</div>
                ${fbRow}
              </div>
            `;
          })
          .join("")
      : `<div class="muted-sm">Chưa có cảnh báo hoàn tiền nào tại quầy POS.</div>`;

    return `
      ${subNav}
      <div class="card" style="border-color:${locked ? "#fecaca" : "#e5e7eb"}">
        <div class="row-between">
          <div>
            <h3 class="card-h">Khóa hoàn tiền quầy POS</h3>
            <div class="muted-sm">${locked ? "Đang bật khóa: nhân viên không thể tự hoàn tiền tại quầy." : "Đang mở: hệ thống tự kiểm tra nguồn tiền và hạn mức trước khi hoàn."}</div>
          </div>
          <button class="${locked ? "btn-danger-sm" : "btn-sm-momo"}" type="button" onclick="toggleRefundLockAction()">
            ${locked ? "Mở khóa" : "Bật khóa"}
          </button>
        </div>
        <div class="kpi-3" style="margin-top:10px">
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Thu hôm nay</div><strong>${fmtShort(base.today_sales || 0)}</strong></div>
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Đã hoàn hôm nay</div><strong>${fmtShort(base.today_refunds || 0)}</strong></div>
          <div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Tỷ lệ hoàn</div><strong>${base.refund_rate_pct || 0}%</strong></div>
        </div>
      </div>

      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">Hoàn tiền cần chú ý tại quầy</h3>
          <span class="badge badge-pink">${events.length} lượt</span>
        </div>
        ${evListHtml}
      </div>
    `;
  }

  const mRes = appState.messageCheckResult;
  const liveFacts = ov?.context_facts || [];
  const mResHtml = mRes
    ? `
      <div class="card" style="border-color:${mRes.decision === "HOLD" ? "#fecaca" : mRes.decision === "CAUTION" ? "#fde68a" : "var(--ok-line)"}">
        <div class="alert-clean ${mRes.decision === "HOLD" ? "danger" : mRes.decision === "CAUTION" ? "warn" : "ok"}" style="margin-bottom:8px">
          <div class="alert-clean-title">${esc(mRes.title)}</div>
          ${(mRes.reasons || []).map((r) => `<div>• ${esc(r)}</div>`).join("")}
        </div>
        <div class="callout callout-blue">
          <strong>Đối chiếu dữ liệu thật của quán:</strong>
          ${(mRes.context_facts || []).map((f) => `<div>• ${esc(f)}</div>`).join("")}
        </div>
        ${
          mRes.decision !== "ALLOW"
            ? `<div class="btn-row" style="margin-top:8px">
                <button class="btn-danger-sm" type="button" onclick="sendRiskFeedback(${mRes.id}, 'confirmed_fraud')">Báo cáo tin nhắn lừa đảo</button>
               </div>`
            : ""
        }
      </div>
    `
    : "";

  return `
    ${subNav}
    <div class="card">
      <h3 class="card-h" style="margin-bottom:4px">Kiểm tra tin nhắn Thuế / Ngân hàng</h3>
      <div class="muted-sm">Quét đường link lạ (<code>.apk</code>, tên miền ngoài <code>.gov.vn</code>) và đối chiếu thẳng với doanh thu &amp; công nợ của quán.</div>
      <div class="quick-chips" style="margin-bottom:10px">
        <button class="qchip" type="button" onclick="presetScamMsg('tax_apk')">Mẫu giả Thuế + .apk</button>
        <button class="qchip" type="button" onclick="presetScamMsg('etax_real')">Mẫu eTax thật</button>
        <button class="qchip" type="button" onclick="presetScamMsg('bank_otp')">Mẫu giả Bank đòi OTP</button>
      </div>
      <div class="field"><label>Người gửi / Đầu số / Zalo</label><input id="scamSender" class="input" value="${esc(appState.scamSender || "")}" oninput="appState.scamSender=this.value"/></div>
      <div class="field"><label>Nội dung tin nhắn hoặc đường link nhận được</label><textarea id="scamText" class="input" rows="3" placeholder="Dán tin nhắn nghi ngờ vào đây..." oninput="appState.scamText=this.value">${esc(appState.scamText || "")}</textarea></div>
      <button class="btn-momo btn-full" type="button" onclick="submitMessageScan()">Kiểm tra &amp; đối chiếu sổ quán</button>
    </div>
    ${mResHtml}
    ${
      liveFacts.length && !mRes
        ? `<div class="card"><div class="callout callout-blue"><strong>Dữ liệu quán đang dùng để đối chiếu:</strong>${liveFacts.map((f) => `<div>• ${esc(f)}</div>`).join("")}</div></div>`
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
      ? `<button class="${sev === "danger" ? "btn-danger-sm" : "btn-sm-momo"}" style="margin-top:8px" type="button" onclick="openMoniDeficitPlanner()">✨ Nhờ Marlin lập kế hoạch xử lý</button>`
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

// Trạng thái chờ API: Nemo (hỏi đáp) hoặc Marlin (lập kế hoạch) với linh vật tương ứng (không lộ tên mô hình kỹ thuật).
function moniThinking(steps, persona = "nemo") {
  const isMarlin = persona === "marlin";
  const list = (steps && steps.length ? steps : ["Đang đọc số liệu của quán", "Đang đối chiếu các sổ", "Đang soạn câu trả lời"]).slice(0, 4);
  const imgSrc = isMarlin ? "/static/images/marlin-mascot.png" : "/static/images/moni-mascot.png";
  const titleTxt = isMarlin ? "Marlin đang lập kế hoạch" : "Nemo đang suy nghĩ";
  return `
    <div class="moni-thinking ${isMarlin ? "is-marlin" : ""}" role="status" aria-live="polite">
      <div class="moni-thinking-orb" aria-hidden="true"><img src="${imgSrc}" alt="" /></div>
      <div class="moni-thinking-body">
        <div class="moni-thinking-title">${titleTxt}<span class="moni-dots"><i></i><i></i><i></i></span></div>
        <div class="moni-thinking-steps" style="--n:${list.length}">${list.map((t, i) => `<span style="--i:${i}">${esc(t)}</span>`).join("")}</div>
      </div>
    </div>`;
}

// Tên công cụ nội bộ -> nhãn tiếng Việt cho chủ quán (không hiện tên hàm kỹ thuật).
const MONI_TOOL_LABELS = {
  get_overview: "Tổng quan quán",
  get_cashflow_and_payables: "Dòng tiền & hóa đơn",
  get_tax_and_compliance: "Sổ Thuế",
  get_safety_events: "Cảnh báo an toàn",
  scan_message_or_vendor: "Soi tin nhắn / NCC",
  search_knowledge: "Quy định & hướng dẫn",
  simulate_cfo_plan: "Mô phỏng phương án",
  create_action_draft: "Nháp thao tác",
};

// Nhãn công khai cho 2 trợ lý AI: Nemo (Hỏi đáp) và Marlin (Lập kế hoạch nâng cao).
const NEMO_AI_BADGE = "✨ Nemo AI";
const MARLIN_AI_BADGE = "✨ Marlin AI · Lập kế hoạch";
const MONI_AI_BADGE = NEMO_AI_BADGE;

// Lối tắt sang Moni (Hỏi đáp) kèm ngữ cảnh của tab: AI chỉ còn một chỗ là tab Moni.
function renderAskMoniShortcut(title, questions, tab) {
  return `
    <div class="card">
      <h3 class="card-h">✨ ${esc(title)}</h3>
      <div class="quick-chips" style="margin-top:8px">
        ${questions.map((q) => `<button class="qchip" type="button" onclick="askMoniWithContext(${esc(JSON.stringify(q))}, {current_tab:'${esc(tab)}'})">${esc(q)}</button>`).join("")}
      </div>
    </div>`;
}

function renderCashflowRagSection(cfo) {
  const st = appState.cfoRagStatus;
  const res = appState.cfoRagResult;
  const hasKey = Boolean(st?.has_api_key);
  const modelName = st?.model || "gemini-3.5-flash";
  const corpusCnt = st?.corpus?.total_chunks ?? 0;

  let resultHtml = "";
  if (appState.cfoRagLoading) {
    resultHtml = `<div style="margin-top:10px">${moniThinking(["Đang tìm trong sổ quỹ và dự báo 14 ngày", "Đang so các khoản phải trả", "Đang soạn câu trả lời"])}</div>`;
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
        <div class="formula-box" style="margin-top:10px;border-color:${solved ? "var(--ok-line)" : "#fde68a"}">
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

    const staleBannerHtml = appState.cfoRagStale
      ? `<div class="callout callout-warn" style="margin-bottom:8px">⚠️ Số dư hoặc công nợ vừa thay đổi sau thời điểm tư vấn. Hãy bấm <strong>Phân tích dòng tiền bằng RAG</strong> để cập nhật số liệu mới nhất.</div>`
      : "";

    resultHtml = `
      <div style="margin-top:10px;padding-top:10px;border-top:1px solid #e5e7eb">
        ${staleBannerHtml}
        <div class="row-between" style="margin-bottom:6px">
          <span class="badge ${isGemini ? "badge-ok" : "badge-pink"}">${isGemini ? MONI_AI_BADGE : "🧮 Tính trực tiếp"}</span>
          <span class="muted-sm" style="margin:0;font-size:11px">Truy xuất ${stats.retrieved_count || sources.length}/${stats.total_chunks || "?"} nguồn · ${stats.vector_used ? "Embedding + BM25" : "Lexical"} (${stats.latency_ms || 0}ms)</span>
        </div>
        <div class="moni-answer" data-reveal="${esc(appState.cfoRagRevealKey || "")}">${renderMarkdown(res.answer)}</div>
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

      </div>
    `;
  }

  return `
    <div class="card rag-card">
      <div class="row-between" style="margin-bottom:4px">
        <h3 class="card-h">🤖 RAG Quản lý Dòng tiền</h3>
        <span class="badge ${hasKey ? "badge-ok" : "badge-pink"}">${hasKey ? MONI_AI_BADGE : "🧮 Tính trực tiếp"}</span>
      </div>
      <div class="muted-sm" style="font-size:11.5px">
        ${esc(st?.notes || `Truy xuất thông minh ${corpusCnt ? corpusCnt + " nguồn" : "dữ liệu"}: số dư, dự báo 14 ngày, công nợ &amp; quy tắc dòng tiền.`)}
      </div>
      <div class="quick-chips" style="margin:8px 0">
        <button class="qchip" type="button" onclick="askCashflowRag('Tiền thảnh thơi hiện tại bao nhiêu và có nên quét Túi Thần Tài không?')">💧 Túi Thần Tài?</button>
        <button class="qchip" type="button" onclick="askCashflowRag('14 ngày tới có ngày nào âm quỹ không và vì khoản nào?')">📉 Rủi ro âm quỹ?</button>
        <button class="qchip" type="button" onclick="askCashflowRag('Công nợ khách mua chịu ảnh hưởng dòng tiền thế nào?')">📒 Công nợ khách</button>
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

// ---- Sổ Thuế: xem bút gốc, tự khai doanh thu sổ giấy, theo quý, xuất CSV ----
function toggleTaxSource(code) {
  appState.taxOpenSource = appState.taxOpenSource === code ? null : code;
  renderOwnerPhone();
}

async function saveOpeningRevenue(evt) {
  evt.preventDefault();
  const tx = appState.taxSummary;
  const months = {};
  document.querySelectorAll("[data-open-month]").forEach((el) => {
    months[el.dataset.openMonth] = Number(String(el.value).replace(/[^0-9]/g, "")) || 0;
  });
  const { ok, data } = await apiRequest("/api/v1/tax/opening-revenue", {
    method: "PUT",
    body: JSON.stringify({ year: tx.year, months, note: "sổ giấy" }),
  });
  if (!ok) return showToast(typeof data?.detail === "string" ? data.detail : "Chưa lưu được doanh thu tự khai.");
  appState.taxSummary = data;
  appState.taxOpeningOpen = false;
  showToast("Đã lưu doanh thu tự khai. Dự báo cả năm được tính lại.");
  renderOwnerPhone();
}

// Xuất bảng dòng tiền đã phân loại ra CSV (máy chủ phân loại; mở bằng Excel đọc đúng tiếng Việt).
async function exportTaxCsv() {
  const res = await fetch("/api/v1/tax/cashflow.csv", { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) return showToast("Chưa xuất được file CSV.");
  const name = (res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || "dong-tien.csv";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await res.blob());
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}

// Dòng tiền: doanh thu tháng được chọn theo kênh (lấy từ bảng phân loại của Sổ Thuế). Chỉ hiển thị:
// tiền mặt nằm ở két, không cộng vào số dư ví hay dự báo 14 ngày.
function renderRevenueByChannelCard() {
  const t = appState.taxCashflow;
  const today = appState.taxSummary?.today;
  if (!t || !today) return "";
  const months = Array.from({ length: Number(today.slice(5, 7)) }, (_, i) => `${today.slice(0, 4)}-${String(i + 1).padStart(2, "0")}`);
  const ym = months.includes(appState.revenueMonth) ? appState.revenueMonth : today.slice(0, 7);
  const rows = t.rows.filter((r) => r.date.startsWith(ym) && (r.group === "Doanh thu" || r.group === "Giảm trừ doanh thu"));
  const by = {};
  rows.forEach((r) => (by[r.channel] = (by[r.channel] || 0) + r.amount));
  const items = Object.entries(by).sort((a, b) => b[1] - a[1]);
  const total = items.reduce((a, [, v]) => a + v, 0);
  const max = Math.max(1, ...items.map(([, v]) => Math.abs(v)));
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h" style="flex:1">📈 <select id="revenueMonth" class="input" aria-label="Chọn tháng doanh thu năm ${today.slice(0, 4)}" style="width:100%;max-width:165px;min-width:0;min-height:36px;padding:5px 8px;font-size:13px" onchange="appState.revenueMonth=this.value;this.closest('.card').outerHTML=renderRevenueByChannelCard()">${months.map((m) => `<option value="${m}"${m === ym ? " selected" : ""}>Doanh thu T${Number(m.slice(5))}</option>`).join("")}</select></h3>
        <strong style="white-space:nowrap">${fmtVnd(total)}</strong>
      </div>
      ${items.map(([ch, v]) => `
        <div style="margin:6px 0">
          <div class="row-between" style="font-size:12.5px"><span>${esc(ch)}</span><strong>${fmtVnd(v)}</strong></div>
          <div style="height:6px;background:#eef0f4;border-radius:999px;overflow:hidden;margin-top:3px"><div style="height:100%;width:${Math.round((Math.abs(v) / max) * 100)}%;background:${ch === "Tiền mặt" ? "var(--amber)" : "var(--momo-magenta)"}"></div></div>
        </div>`).join("")}
      ${rows.length ? "" : `<div class="muted-sm">Chưa có doanh thu trong tháng này.</div>`}
      <div class="muted-sm" style="margin-top:6px">Tiền mặt ở két, không tính vào số dư ví. <a href="#" onclick="switchOwnerTab('tax');return false">Sổ Thuế →</a></div>
    </div>`;
}

// Vay nhanh (mô phỏng): con số chính là "trả bao nhiêu mỗi tháng"; lãi suất và tổng phải trả vẫn công khai
// ở dòng chữ nhỏ ngay dưới (không giấu). Trả góp đều theo dư nợ giảm dần.
function loanMonthly(amount, aprPct, months) {
  const r = aprPct / 100 / 12;
  return r > 0 ? (amount * r) / (1 - Math.pow(1 + r, -months)) : amount / months;
}

function setLoanPick(key, val) {
  appState[key] = val;
  renderOwnerPhone();
}

function renderQuickLoanCard(cfo) {
  const vn = cfo?.vay_nhanh;
  if (!vn || !vn.unlocked_limit) return "";
  const limit = Number(vn.unlocked_limit);
  const choices = [10e6, 20e6, 30e6].filter((v) => v < limit).concat([limit]);
  const amount = Math.min(appState.loanAmount || Math.min(20e6, limit), limit);
  const months = appState.loanMonths || 12;
  const monthly = loanMonthly(amount, Number(vn.apr_pct), months);
  const total = monthly * months;
  const deficit = Math.max(0, -Number(cfo.forecast?.min_projected_wallet || 0));
  const pill = (active, label, onclick) =>
    `<button class="qchip${active ? " active" : ""}" type="button" onclick="${onclick}">${label}</button>`;
  return `
    <div class="card loan-card">
      <div class="row-between" style="margin-bottom:4px">
        <h3 class="card-h">⚡ Vay nhanh</h3>
        <span class="badge badge-pink">Hạn mức ${fmtShort(limit)}</span>
      </div>
      ${deficit ? `<div class="muted-sm" style="margin:0 0 6px">Dự báo thiếu ${fmtShort(deficit)} trong 14 ngày tới.</div>` : ""}
      <div class="loan-main">
        <div class="muted-sm" style="margin:0">Vay <b>${fmtShort(amount)}</b>, trả mỗi tháng khoảng</div>
        <div class="loan-monthly">${fmtVnd(Math.round(monthly / 1000) * 1000)}</div>
        <div class="muted-sm" style="margin:0">trong ${months} tháng</div>
      </div>
      <div class="quick-chips" style="margin:8px 0 4px" aria-label="Số tiền vay">
        ${choices.map((v) => pill(v === amount, v === limit ? `Tối đa ${fmtShort(v)}` : fmtShort(v), `setLoanPick('loanAmount', ${v})`)).join("")}
      </div>
      <div class="quick-chips" style="margin:0 0 8px" aria-label="Kỳ hạn">
        ${[6, 12].map((m) => pill(m === months, `${m} tháng`, `setLoanPick('loanMonths', ${m})`)).join("")}
      </div>
      <button class="btn-outline-sm" type="button" style="width:100%;justify-content:center"
        onclick="appState.ownerTab='copilot';appState.moniSubTab='planner';askCopilotPlanner(${esc(JSON.stringify(`Có nên vay nhanh ${fmtShort(amount)} trong ${months} tháng để bù dòng tiền không? So với giãn hóa đơn hoặc rút Túi Thần Tài.`))})">So với các cách khác trước khi vay</button>
      <div class="loan-fine">Lãi suất ${String(vn.apr_pct).replace(".", ",")}%/năm · tổng phải trả khoảng ${fmtVnd(Math.round(total / 1000) * 1000)} · số liệu mô phỏng, khoản vay thật giải ngân qua đối tác được cấp phép.</div>
    </div>`;
}

// ---- Chi cố định hằng tháng: khai một lần, mỗi kỳ tự thành khoản phải trả (vào dự báo 14 ngày) ----
async function loadRecurring() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/cfo/recurring");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.recurring = data;
}

async function addRecurring(evt) {
  evt.preventDefault();
  const v = (id) => document.getElementById(id).value;
  const payload = {
    name: v("recName").trim(),
    expense_group: v("recGroup"),
    amount: Number(String(v("recAmt")).replace(/[^0-9]/g, "")) || 0,
    day_of_month: Number(v("recDay")) || 1,
  };
  if (!payload.name || payload.amount <= 0) return showToast("Nhập tên khoản chi và số tiền.");
  const { ok, data } = await apiRequest("/api/v1/cfo/recurring", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) return showToast(typeof data?.detail === "string" ? data.detail : "Chưa lưu được khoản chi cố định.");
  appState.recurring = data;
  appState.recurringFormOpen = false;
  showToast(`Đã lưu: ${payload.name}, ngày ${payload.day_of_month} hằng tháng. Kỳ sắp tới đã vào dự báo dòng tiền.`);
  await refreshOwnerData(false);
}

async function removeRecurring(id) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/recurring/${id}`, { method: "DELETE" });
  if (!ok) return showToast("Chưa xoá được.");
  appState.recurring = data;
  renderOwnerPhone();
}

// Đoán nhóm chi theo tên khoản (người dùng vẫn đổi được): lương -> nhóm lương; điện/nước/thuê -> mặt bằng
function guessRecurringGroup(name) {
  const sel = document.getElementById("recGroup");
  if (!sel) return;
  const n = name.toLowerCase();
  const codes = [...sel.options].map((o) => o.value);
  const pick = (re, list) => re.test(n) && list.find((c) => codes.includes(c));
  const code = pick(/lương|luong|thưởng|hoa hồng|nhân viên|thợ/, ["luong", "luong_tho"])
    || pick(/điện|nước|thuê|mặt bằng|internet|wifi|rác/, ["mat_bang", "kho_bai"])
    || pick(/quảng cáo|ship|giao hàng/, ["phi_ship_quang_cao"])
    || pick(/kho|đóng gói/, ["kho_bai"]);
  if (code) sel.value = code;
}

function renderRecurringCard(cfo) {
  const r = appState.recurring || { items: [], monthly_total: 0 };
  const groups = cfo?.profile?.payable_groups || [];
  const gLabel = (code) => groups.find((g) => g.code === code)?.label || code;
  const d = (iso) => iso.split("-").reverse().slice(0, 2).join("/");
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:4px">
        <h3 class="card-h">🗓️ Chi cố định hằng tháng</h3>
        ${r.items.length ? `<strong>${fmtVnd(r.monthly_total)}/tháng</strong>` : ""}
      </div>
      <div class="muted-sm" style="margin:0 0 6px">Lương, điện nước, thuê mặt bằng… khai một lần. Mỗi tháng hệ thống tự đưa vào khoản sắp phải trả và dự báo dòng tiền.</div>
      ${r.items.map((it) => `
        <div class="list-item row-between" style="gap:8px">
          <div style="min-width:0">
            <div style="font-weight:700;font-size:13.5px">${esc(it.name)}</div>
            <div class="muted-sm" style="margin:0">${esc(gLabel(it.expense_group))} · ngày ${it.day_of_month} hằng tháng · kỳ tới ${d(it.next_due)}</div>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex:none">
            <strong>${fmtShort(it.amount)}</strong>
            <button class="btn-outline-sm" type="button" aria-label="Ngừng khoản ${esc(it.name)}" onclick="removeRecurring(${it.id})">${MoniIcons.svg("close")}</button>
          </div>
        </div>`).join("") || `<div class="muted-sm">Chưa có khoản nào.</div>`}
      <details class="more action" ${appState.recurringFormOpen || !r.items.length ? "open" : ""}>
        <summary>Thêm khoản chi cố định</summary>
        <form onsubmit="addRecurring(event)" style="margin-top:8px">
          <div class="field" style="margin-bottom:6px"><label for="recName">Tên khoản</label><input id="recName" class="input" maxlength="120" placeholder="VD: Lương nhân viên, Tiền điện" oninput="guessRecurringGroup(this.value)" /></div>
          <div class="row-2">
            <div class="field" style="margin-bottom:6px"><label for="recAmt">Số tiền (đ)</label><input id="recAmt" class="input" inputmode="numeric" placeholder="VD: 9200000" /></div>
            <div class="field" style="margin-bottom:6px"><label for="recDay">Ngày trả</label><input id="recDay" class="input" type="number" min="1" max="31" value="5" /></div>
          </div>
          <div class="field" style="margin-bottom:8px"><label for="recGroup">Nhóm chi</label>
            <select id="recGroup" class="input">${groups.map((g) => `<option value="${esc(g.code)}"${g.code === "mat_bang" ? " selected" : ""}>${esc(g.label)}</option>`).join("")}</select></div>
          <button class="btn-sm-momo" type="submit">Lưu khoản chi cố định</button>
        </form>
      </details>
    </div>`;
}

function renderCashflowGroupsCard() {
  const t = appState.taxCashflow;
  if (!t || !t.groups.length) return "";
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">🗂️ Phân loại dòng tiền ${t.year}</h3>
        <button class="btn-outline-sm" type="button" onclick="exportTaxCsv()">⬇ Xuất bảng CSV</button>
      </div>
      <div class="muted-sm" style="margin-bottom:6px">File CSV có từng bút: kênh, có tính thuế không, lý do, chứng từ.</div>
      <div class="formula-box">
        ${t.groups.map((g) => `<div class="formula-row"><span>${esc(g.group)} <span class="muted-sm">(${g.count} bút)</span></span><strong style="color:${g.amount < 0 ? "var(--crimson)" : "inherit"}">${g.amount < 0 ? "−" : ""}${fmtVnd(Math.abs(g.amount))}</strong></div>`).join("")}
      </div>
    </div>`;
}

// Ngưỡng 1 tỷ hiển thị như thanh "usage": đã dùng (đậm) + dự kiến đến cuối năm (nhạt) + bao giờ chạm ngưỡng.
// Đính chứng từ (ảnh/PDF ≤ 3 MB) vào khoản chi; gửi base64 trong JSON.
async function uploadTaxDoc(entryId, input) {
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  if (file.size > 3 * 1024 * 1024) return showToast("Tệp tối đa 3 MB.");
  const dataUrl = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
  const { ok, data } = await apiRequest(`/api/v1/tax/expenses/${entryId}/documents`, {
    method: "POST",
    body: JSON.stringify({ filename: file.name, content_type: file.type, data_base64: String(dataUrl).split(",")[1] || "" }),
  });
  if (!ok) return showToast(typeof data?.detail === "string" ? data.detail : "Chưa đính được chứng từ.");
  appState.taxSummary = data.summary;
  showToast(data.entry_tax_doc_status === "tax_eligible" ? "Đã đính chứng từ: khoản chi chuyển sang hợp lệ." : "Đã đính chứng từ. Chi tiền mặt ≥ 5tr vẫn cần chuyển khoản để tính chi phí hợp lệ.");
  await loadTaxSummary();
  renderOwnerPhone();
}

async function openTaxDoc(docId) {
  const res = await fetch(`/api/v1/tax/documents/${docId}`, { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) return showToast("Không mở được chứng từ.");
  const url = URL.createObjectURL(await res.blob());
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// Khai doanh thu tiền mặt (ngoài ví) vào sổ: dùng ô ghi nhanh của Moni, kênh tiền mặt.
async function declareCashRevenue(evt) {
  evt.preventDefault();
  const amount = Number(String(document.getElementById("cashDeclAmt").value).replace(/[^0-9]/g, "")) || 0;
  const desc = (document.getElementById("cashDeclNote").value || "").replace(/[0-9]/g, "").trim().slice(0, 120);
  if (amount <= 0) return showToast("Nhập số tiền mặt đã bán.");
  const { ok, data } = await apiRequest("/api/v1/copilot/quick-cash", {
    method: "POST",
    body: JSON.stringify({ utterance: `Bán tiền mặt ${amount}${desc ? " · " + desc : ""}`, channel: "cash" }),
  });
  if (!ok) return showToast(typeof data?.detail === "string" ? data.detail : "Chưa ghi được.");
  showToast(`Đã ghi ${fmtVnd(amount)} doanh thu tiền mặt (tự khai) vào sổ.`);
  await loadTaxSummary();
  renderOwnerPhone();
}

function renderOutsideRevenueCard(tx) {
  const opening = renderOpeningRevenueCard(tx);
  const openingTotal = tx.self_declared_revenue || 0;
  return `
    <div class="card">
      <h3 class="card-h">💵 Doanh thu ngoài app</h3>
      <div class="muted-sm" style="margin:2px 0 8px">Tiền mặt và sổ giấy không đi qua ví. Khai vào đây để ngưỡng tính đủ.</div>
      <details class="more action">
        <summary>Khai tiền mặt hôm nay</summary>
        ${renderCashDeclareForm()}
      </details>
      ${opening ? `<details class="more action" ${tx.regime_code === "no_data" || appState.taxOpeningOpen ? "open" : ""}>
        <summary>Tháng trước khi dùng sổ${openingTotal ? ` · đã khai ${fmtShort(openingTotal)}` : ""}</summary>
        ${opening}
      </details>` : ""}
    </div>`;
}

function renderCashDeclareForm() {
  return `
      <form onsubmit="declareCashRevenue(event)" style="margin-top:8px">
        <div class="row-2">
          <div class="field" style="margin-bottom:6px"><label for="cashDeclAmt">Số tiền (đ)</label><input id="cashDeclAmt" class="input" inputmode="numeric" placeholder="VD: 1800000" /></div>
          <div class="field" style="margin-bottom:6px"><label for="cashDeclNote">Mô tả</label><input id="cashDeclNote" class="input" maxlength="120" placeholder="VD: bán lẻ buổi sáng" /></div>
        </div>
        <button class="btn-sm-momo" type="submit">Ghi doanh thu tiền mặt</button>
        <div class="muted-sm">Ghi nhãn tiền mặt, tự khai; không làm đổi số dư ví.</div>
      </form>`;
}

function renderThresholdUsage(tx, color) {
  const u = tx.threshold_usage;
  if (!u) return "";
  const used = Math.min(100, u.used_pct || 0);
  const proj = Math.min(100, Math.max(used, u.projected_pct || 0));
  const d = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
  let line;
  if (u.status === "passed") line = `Đã vượt ngưỡng${u.passed_on ? " từ " + d(u.passed_on) : ""}`;
  else if (u.status === "will_pass") line = `Dự kiến chạm ngưỡng <strong>${d(u.eta_date)}</strong> · còn ${u.days_left} ngày`;
  else if (u.status === "no_data") line = "Chưa có dữ liệu để dự đoán";
  else line = `Còn ${fmtShort(u.remaining)} · năm nay dự kiến chưa vượt`;
  const missing = tx.projection?.missing_months || [];
  return `
    <div class="usage">
      <div class="usage-top">
        <div><span class="usage-pct">${String(u.used_pct).replace(".", ",")}%</span><span class="usage-of">đã dùng</span></div>
        <span class="muted-sm" style="margin:0">Làm mới ${d(u.resets_on)}</span>
      </div>
      <div class="usage-bar" role="progressbar" aria-label="Đã dùng ngưỡng doanh thu" aria-valuenow="${u.used_pct}" aria-valuemin="0" aria-valuemax="100">
        <div class="usage-proj" style="width:${proj}%;background:${color}" title="Dự kiến cuối năm ${u.projected_pct}%"></div>
        <div class="usage-used" style="width:${used}%;background:${color}" title="Đã dùng ${u.used_pct}%"></div>
      </div>
      <div class="usage-line">${line}</div>
      ${missing.length ? `<div class="muted-sm" style="margin:4px 0 0">Chưa gồm tháng ${missing[0]}–${missing.at(-1)}: khai ở mục "Doanh thu ngoài app" để đủ năm.</div>` : ""}
    </div>`;
}

function taxProjectionText(tx) {
  const p = tx.projection || {};
  if (p.method === "ytd_plus_run_rate") return `Cách ước tính: doanh thu từ đầu năm (gồm phần tự khai) + trung bình ${fmtVnd(p.daily_run_rate)}/ngày × số ngày còn lại trong năm.`;
  if (p.method === "calendar_run_rate_90d") return `Cách ước tính: trung bình ${fmtVnd(p.daily_run_rate)}/ngày trong ${p.window_days} ngày gần nhất (tính cả ngày không bán) × 365. Khai doanh thu các tháng trước để ước tính sát hơn.`;
  if (p.method === "opening_monthly_avg") return `Cách ước tính: chưa có giao dịch trong app; các tháng còn lại tính bằng trung bình ${fmtVnd(p.monthly_avg)}/tháng của doanh thu tự khai.`;
  return "Quán chưa có giao dịch nào trong sổ. Bán hàng qua QR hoặc khai doanh thu các tháng trước; hệ thống không đoán bằng số mặc định.";
}

function renderTaxEntries(entries) {
  return entries.slice().reverse().slice(0, 30)
    .map((e) => `<div class="row-between muted-sm" style="margin:2px 0"><span>${esc(e.date.split("-").reverse().join("/"))} · ${esc(e.note || e.category)}</span><strong>${fmtVnd(e.amount)}</strong></div>`)
    .join("") + (entries.length > 30 ? `<div class="muted-sm">… và ${entries.length - 30} bút khác</div>` : "");
}

function renderTaxSourcesCard(tx) {
  const open = appState.taxOpenSource;
  const srcs = tx.revenue_sources || [];
  const rows = srcs.map((s) => `
    <div class="list-item">
      <button type="button" class="row-between" style="width:100%;background:none;border:0;padding:0;cursor:pointer;text-align:left;font:inherit" onclick="toggleTaxSource('${esc(s.code)}')" aria-expanded="${open === s.code}">
        <span style="font-size:12.5px">${esc(s.label)}${s.self_declared ? ` <span class="badge badge-warn">tự khai</span>` : ""} <span class="muted-sm">· ${s.entries.length} ${s.self_declared ? "tháng" : "bút"} ${open === s.code ? "▴" : "▾"}</span></span>
        <strong>${fmtVnd(s.amount)}</strong>
      </button>
      ${open === s.code ? `<div style="margin-top:6px">${renderTaxEntries(s.entries)}</div>` : ""}
    </div>`).join("");
  const q = tx.quarters || [];
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">🔎 Doanh thu ${tx.year} lấy từ đâu</h3>
        <strong>${fmtVnd(tx.revenue_ytd)}</strong>
      </div>
      <div class="muted-sm" style="margin-bottom:6px">Bấm từng nguồn để xem bút gốc. Mỗi khoản tính một lần, lúc tiền về.</div>
      ${rows || `<div class="muted-sm">Chưa có doanh thu trong năm.</div>`}
      ${tx.linked_refunds_total ? `<div class="row-between muted-sm" style="margin-top:6px"><span>Trừ hoàn tiền có đơn gốc (${(tx.refund_entries || []).length} bút)</span><strong style="color:var(--crimson)">−${fmtVnd(tx.linked_refunds_total)}</strong></div>` : ""}
      <div class="kpi-3" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-top:10px">${q.map((x) => `<div class="formula-box" style="padding:8px"><div class="muted-sm" style="margin:0;font-size:10.5px">Quý ${x.quarter}</div><strong>${fmtShort(x.revenue)}</strong></div>`).join("")}</div>
    </div>`;
}

function renderOpeningRevenueCard(tx) {
  const p = tx.projection || {};
  const asOfMonth = Number(String(tx.today).slice(5, 7));
  const firstAppMonth = p.data_since && p.data_since.startsWith(String(tx.year)) ? Number(p.data_since.slice(5, 7)) : asOfMonth + 1;
  const months = Array.from({ length: Math.max(0, firstAppMonth - 1) }, (_, i) => i + 1);
  if (!months.length) return "";
  const existing = {};
  ((tx.revenue_sources || []).find((x) => x.code === "opening")?.entries || []).forEach((e) => (existing[Number(e.date.slice(5, 7))] = e.amount));
  return `
    <form onsubmit="saveOpeningRevenue(event)" style="margin-top:8px">
      <div class="month-grid">${months.map((m) => `<div class="field" style="margin:0"><label for="om${m}">T${m}</label><input id="om${m}" class="input" inputmode="numeric" data-open-month="${m}" placeholder="0" value="${existing[m] ? Math.round(existing[m]) : ""}" /></div>`).join("")}</div>
      <button class="btn-sm-momo" type="submit" style="margin-top:8px">Lưu doanh thu tự khai</button>
      <div class="muted-sm">Ghi nhãn "tự khai", không vào sổ quỹ hay dòng tiền.</div>
    </form>`;
}

function renderTaxTab(cfo) {
  const tx = appState.taxSummary;
  if (!tx) {
    return `<div class="card"><div class="muted-sm">Đang tải số liệu Thuế 2026...</div></div>`;
  }

  const threshold = Number(tx.threshold || 1000000000);
  const annEst = Number(tx.annualized_revenue_est || 0);
  const pct = Math.min(100, Math.max(0, Number(tx.threshold_pct || 0)));
  const isExempt = tx.regime_code === "exempt_under_1b";
  const noData = tx.regime_code === "no_data";
  const excl = tx.excluded_inflows || {};
  const aud = tx.expense_audit || {};
  const flagged = aud.flagged_expenses || [];
  const filings = tx.filings || [];

  const barColor = tx.regime_code === "no_data" ? "var(--muted)" : isExempt ? "var(--emerald)" : tx.regime_code === "direct_revenue_1b_3b" ? "var(--amber)" : "var(--crimson)";
  const exclTotal = Number(excl.total_excluded || 0);

  const flaggedHtml = flagged.length
    ? flagged
        .map(
          (ex) => `
          <div class="alert-clean warn" style="margin-top:8px">
            <div class="alert-clean-title">${esc(ex.counterparty)} · ${fmtVnd(ex.amount)}</div>
            <div class="muted-sm" style="margin:2px 0">${esc(ex.entry_date)} · ${esc(ex.reason)}</div>
            <div class="row-between" style="margin-top:6px;gap:6px;flex-wrap:wrap">
              <span class="muted-sm" style="margin:0">${(ex.documents || []).length ? (ex.documents || []).map((d) => `<button type="button" class="btn-outline-sm" style="margin:2px 4px 0 0" onclick="openTaxDoc(${d.id})">📎 ${esc(d.filename)}</button>`).join("") : "Chưa có chứng từ"}</span>
              <label class="btn-sm-momo" style="cursor:pointer">📷 Đính chứng từ<input type="file" accept="image/jpeg,image/png,application/pdf" hidden onchange="uploadTaxDoc(${ex.id}, this)"/></label>
            </div>
          </div>
        `
        )
        .join("")
    : `<div class="callout callout-ok" style="margin-top:8px">Chưa phát hiện khoản chi tiền mặt &ge; ${fmtShort(tx.cash_expense_limit || 5000000)} hay chi thiếu chứng từ.</div>`;

  const filingsHtml = filings.length
    ? filings
        .map(
          (f) => `
          <div class="list-item">
            <div class="row-between">
              <strong style="font-size:12.5px">${esc(f.form_code)} · Kỳ ${esc(f.period)}</strong>
              <span class="badge badge-ok">${esc(f.status === "draft" ? "Bản nháp" : f.status)}</span>
            </div>
            <div class="muted-sm" style="margin:2px 0">Doanh thu kê khai: <strong>${fmtVnd(f.declared_revenue)}</strong> · Thuế GTGT+TNCN: <strong>${fmtVnd(f.total_tax)}</strong></div>
            <div class="muted-sm" style="margin:0;font-size:11px">Lưu ngày ${esc(f.saved_at)} · ${esc(f.note)}</div>
          </div>
        `
        )
        .join("")
    : `<div class="muted-sm">Chưa có bản nháp tờ khai nào được lưu.</div>`;

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">📊 Ngưỡng 1 tỷ · ${tx.year}</h3>
        <div style="display:flex;gap:6px;align-items:center">
          <button class="btn-outline-sm" type="button" onclick="askMoniWithContext('Kiểm tra ngưỡng thuế 1 tỷ, khoản chi tiền mặt trên 5 triệu và hạn nộp kỳ này', {current_tab:'tax'})">✨ Hỏi Nemo</button>
          <span class="badge ${noData ? "badge-pink" : isExempt ? "badge-ok" : "badge-warn"}">${noData ? "Chưa có dữ liệu" : isExempt ? "Miễn thuế" : tx.regime_code === "income_method_over_3b" ? "Trên 3 tỷ" : "Phải kê khai"}</span>
        </div>
      </div>
      ${renderThresholdUsage(tx, barColor)}
      <div class="kv-line"><span>Ước tính cả năm</span><strong>${fmtVnd(annEst)}</strong></div>
      <div class="kv-line"><span>Hạn kê khai ${esc(tx.current_period)}</span><strong>${esc(tx.filing_deadline.split("-").reverse().join("/"))}</strong></div>
      <details class="more">
        <summary>Cách tính và căn cứ</summary>
      <div class="callout ${noData ? "callout-blue" : isExempt ? "callout-ok" : "callout-warn"}" style="margin-bottom:8px">
        <strong>${esc(tx.regime_label)}</strong><br/>
        <span style="font-size:11.5px">Ngành ${esc(tx.industry_label)} · Hạn kê khai kỳ ${esc(tx.current_period)}: <strong>${esc(tx.filing_deadline.split("-").reverse().join("/"))}</strong></span>
      </div>
      <div class="formula-box">
        <div class="formula-row"><span>Doanh thu bán hàng ghi nhận (${tx.observed_days} ngày)</span><strong>${fmtVnd(tx.gross_sales_observed)}</strong></div>
        <div class="formula-row"><span>− Hàng hoàn có gắn đơn gốc (giảm trừ)</span><span style="color:var(--emerald)">-${fmtVnd(tx.linked_refunds_total)}</span></div>
        <div class="formula-row"><span>Doanh thu thuần ghi nhận trong app</span><strong>${fmtVnd(tx.taxable_revenue_observed)}</strong></div>
        ${tx.self_declared_revenue ? `<div class="formula-row"><span>+ Tự khai các tháng trước khi dùng sổ</span><strong>${fmtVnd(tx.self_declared_revenue)}</strong></div>` : ""}
        <div class="formula-row" style="border-top:1px dashed #e2e8f0;padding-top:6px;margin-top:4px">
          <span>Đã tự loại khỏi doanh thu tính thuế (Cọc khách / COD chờ / Tiền cá nhân)</span>
          <strong style="color:var(--emerald)">${fmtVnd(exclTotal)}</strong>
        </div>
      </div>
      <div class="muted-sm" style="margin-top:6px">${taxProjectionText(tx)}${tx.estimate_verified ? "" : " Thuế là <b>ước tính</b> theo cấu hình, chưa đối chiếu văn bản gốc."}</div>
      </details>
    </div>

    ${renderOutsideRevenueCard(tx)}
    ${renderTaxSourcesCard(tx)}
    ${renderCashflowGroupsCard()}

    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">🧾 Chứng từ chi phí</h3>
        <span class="badge ${(aud.cash_over_5m_count || 0) + (aud.missing_doc_count || 0) > 0 ? "badge-warn" : "badge-ok"}">${(aud.cash_over_5m_count || 0) + (aud.missing_doc_count || 0)} lưu ý</span>
      </div>
      <div class="formula-box">
        <div class="formula-row"><span>Chi chuyển khoản/MoMo hợp lệ (${aud.tax_eligible_count || 0} khoản)</span><strong style="color:var(--emerald)">${fmtVnd(aud.tax_eligible_total || 0)}</strong></div>
        <div class="formula-row"><span>Chi tiền mặt ≥ 5tr cần chứng từ ngân hàng (${aud.cash_over_5m_count || 0} khoản)</span><strong style="color:var(--amber)">${fmtVnd(aud.cash_over_5m_total || 0)}</strong></div>
        <div class="formula-row"><span>Khoản chi thiếu hóa đơn đối chiếu (${aud.missing_doc_count || 0} khoản)</span><strong style="color:var(--crimson)">${fmtVnd(aud.missing_doc_total || 0)}</strong></div>
      </div>
      ${flaggedHtml}
    </div>

    <div class="card">
      <div class="row-between" style="margin-bottom:6px">
        <h3 class="card-h">📝 Nháp Tờ khai 01/CNKD (${esc(tx.current_period)})</h3>
        <span class="badge badge-pink">${isExempt ? "0đ thuế" : fmtShort(tx.est_quarter_total_tax)}</span>
      </div>
      <div class="muted-sm">Mức thuế ước tính quý: GTGT <strong>${fmtVnd(tx.est_quarter_vat)}</strong> (${(Number(tx.vat_rate || 0) * 100).toFixed(1)}%) + TNCN <strong>${fmtVnd(tx.est_quarter_pit)}</strong> (${(Number(tx.pit_rate || 0) * 100).toFixed(1)}%).</div>
      <details class="more action">
        <summary>Lập nháp tờ khai kỳ ${esc(tx.current_period)}</summary>
      <div class="row-2" style="margin-top:8px">
        <div class="field"><label>Kỳ kê khai</label><input id="taxPeriodInput" class="input" value="${esc(tx.current_period)}"/></div>
        <div class="field"><label>Doanh thu kê khai quý (đ)</label><input id="taxRevInput" type="number" class="input" value="${Math.round(tx.quarter_est_revenue || 0)}"/></div>
      </div>
      <div class="field"><label>Ghi chú tờ khai</label><input id="taxNoteInput" class="input" value="Nháp tờ khai 01/CNKD đối chiếu sổ dòng tiền"/></div>
      <button class="btn-momo btn-full" type="button" onclick="submitTaxFilingDraft()">Lưu nháp tờ khai 01/CNKD</button>
      </details>
      <div style="margin-top:10px">
        <strong style="font-size:12.5px">Lịch sử nháp đã lưu (${filings.length})</strong>
        <div style="margin-top:6px">${filingsHtml}</div>
      </div>
    </div>
  `;
}

async function submitTaxFilingDraft() {
  const payload = {
    period: (document.getElementById("taxPeriodInput")?.value || "").trim() || null,
    form_code: "01/CNKD",
    declared_revenue: Number(document.getElementById("taxRevInput")?.value || 0),
    note: (document.getElementById("taxNoteInput")?.value || "").trim(),
  };
  const { ok, data } = await apiRequest("/api/v1/tax/filings", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không lưu được nháp tờ khai.");
  appState.taxSummary = data.summary;
  appState.lastUpdatedAt = new Date();
  renderOwnerPhone();
  showToast(data.message || "Đã lưu nháp tờ khai 01/CNKD!");
}

function renderMoniChatPanel(cfo) {
  const convs = appState.moniConversations || [];
  const msgs = appState.moniMessages || [];
  const drafts = appState.moniDrafts || [];

  const convSelectHtml = convs.length
    ? `
      <label class="hidden" for="moniConvSelect">Lịch sử hội thoại Nemo</label>
      <select id="moniConvSelect" class="input" style="font-size:12.5px;min-height:40px;padding:6px 10px;flex:1" onchange="openMoniConversation(this.value)" aria-label="Chọn hội thoại gần đây với Nemo">
        <option value="">Chọn hội thoại gần đây (${convs.length})</option>
        ${convs
          .map(
            (c) =>
              `<option value="${esc(c.conversation_id)}" ${c.conversation_id === appState.moniConversationId ? "selected" : ""}>${esc(c.title)} (${c.message_count} tin)</option>`
          )
          .join("")}
      </select>
    `
    : `<span class="muted-sm" style="margin:0;flex:1">Cuộc trò chuyện mới với Nemo</span>`;

  const starterChips = `
    <div class="quick-chips" style="margin:6px 0 10px" aria-label="Gợi ý câu hỏi nhanh">
      <button class="qchip" type="button" onclick="sendMoniChat('Tổng hợp nhanh tình hình tiền, cảnh báo và thuế hôm nay')">📊 Tổng quan hôm nay</button>
      <button class="qchip" type="button" onclick="sendMoniChat('Dòng tiền 14 ngày tới có thiếu hụt không và nên mô phỏng xử lý thế nào?')">🛟 Dòng tiền 14 ngày</button>
      <button class="qchip" type="button" onclick="sendMoniChat('Có cảnh báo an toàn B2B hoặc hoàn tiền nào đang chờ xử lý?')">🛡️ Soi rủi ro B2B/POS</button>
      <button class="qchip" type="button" onclick="sendMoniChat('Doanh thu hiện tại đã gần ngưỡng thuế 1 tỷ chưa và có khoản chi tiền mặt 5tr nào lỗi không?')">🧾 Thuế 2026 &amp; NĐ 68</button>
    </div>
  `;

  const msgsHtml = msgs.length
    ? msgs
        .map((m, idx) => {
          if (m.role === "user") {
            return `<div class="moni-msg-user">${esc(m.content)}</div>`;
          }
          const sources = m.sources || [];
          const trace = m.tool_trace || [];
          const msgKey = String(m.id || idx);
          const showSrc = Boolean(appState.moniShowSources[msgKey]);
          const isLiveAi = m.mode === "gemini_tools" || m.mode === "openai_compat_tools";
          const modeBadgeClass = isLiveAi ? "badge-ok" : "badge-warn";
          const modeLabel = isLiveAi ? "Nemo AI · Đã đối chiếu sổ" : "Nemo nội bộ (dữ liệu sổ)";
          const timeStamp = m.created_at ? formatLastUpdated(m.created_at) : formatLastUpdated(appState.lastUpdatedAt);
          const toolBadges = trace.length
            ? `<div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:6px">${trace
                .map((t) => `<span class="badge ${t.ok ? "badge-ok" : "badge-warn"}" style="font-size:11px">${esc(MONI_TOOL_LABELS[t.tool] || "Số liệu của quán")}</span>`)
                .join("")}</div>`
            : "";
          const srcToggle = sources.length
            ? `<div style="margin-top:6px"><button class="link-btn-sm" type="button" aria-expanded="${showSrc}" onclick="toggleMoniMsgSources('${esc(msgKey)}')">${showSrc ? "Ẩn nguồn dữ liệu" : `Nguồn dữ liệu (${sources.length} sổ)`}</button></div>`
            : "";
          const srcPanel =
            sources.length && showSrc
              ? `<div style="margin-top:6px">${sources
                  .map(
                    (s) => `
                <div class="rag-source-item">
                  <div class="row-between">
                    <strong>${esc(s.title)}</strong>
                    <button class="btn-outline-sm" style="min-height:30px;padding:3px 8px;font-size:11px" type="button" onclick="switchOwnerTab('${safeMoniTargetTab(s.target_tab)}')">Mở tab</button>
                  </div>
                  <div class="muted-sm" style="margin:3px 0 0">${esc(s.snippet)}</div>
                </div>
              `
                  )
                  .join("")}</div>`
              : "";
          return `
            <div class="moni-msg-bot" data-reveal="moni-${esc(String(m.id || idx))}">
              <div class="row-between" style="margin-bottom:6px;flex-wrap:wrap;gap:6px">
                <div style="display:inline-flex;align-items:center;gap:6px">
                  <img src="/static/images/moni-mascot.png" width="24" height="24" style="border-radius:50%;object-fit:cover" alt="" />
                  <span class="badge ${modeBadgeClass}">${esc(modeLabel)}</span>
                </div>
                <span class="muted-sm" style="margin:0;font-size:11.5px">${esc(timeStamp)}</span>
              </div>
              ${renderMarkdown(m.content)}
              ${toolBadges}
              ${srcToggle}
              ${srcPanel}
            </div>
          `;
        })
        .join("")
    : `<div class="moni-buddy-card" style="margin:4px 0">
         <img class="moni-buddy-pic" src="/static/images/moni-mascot.png" width="44" height="44" alt="Nemo" />
         <div class="moni-buddy-body">
           <div class="moni-buddy-title">Nemo sẵn sàng nghe bạn hỏi nè!</div>
           <div class="moni-buddy-msg">Hỏi đáp nhanh bằng tiếng Việt về số dư, hóa đơn nhà cung cấp, tin nhắn lạ hoặc Thuế 2026. Cần lập phương án dài hạn thì chuyển qua thẻ <b>Marlin</b> nhé!</div>
         </div>
       </div>`;

  const modeWarningHtml = appState.moniModeNote && !/openrouter|nvidia|gemini|live/i.test(appState.moniModeNote)
    ? `<div class="callout callout-warn" style="margin-top:8px" role="status">${esc(appState.moniModeNote)}</div>`
    : "";

  const draftsHtml = drafts.length
    ? drafts
        .map((d) => {
          const isPending = d.status === "pending_confirm";
          const isBusy = appState.moniDraftBusyId === d.action_id;
          const cls = d.status === "executed" ? "moni-draft-card done" : isPending ? "moni-draft-card" : "moni-draft-card muted";
          const badge =
            d.status === "pending_confirm"
              ? `<span class="badge badge-warn">Chờ xác nhận</span>`
              : d.status === "executed"
              ? `<span class="badge badge-ok">Đã thực thi</span>`
              : d.status === "cancelled"
              ? `<span class="badge badge-danger">Đã hủy</span>`
              : `<span class="badge badge-danger">${esc(d.status)}</span>`;
          const actions = isPending
            ? `<div class="btn-row" style="margin-top:10px">
                <button class="btn-emerald" style="flex:1" type="button" ${isBusy ? "disabled" : ""} onclick="decideMoniActionDraft('${esc(d.action_id)}', 'confirm')">${isBusy ? "Đang xử lý…" : "Xác nhận thực hiện"}</button>
                <button class="btn-outline-sm" style="min-height:44px;padding:0 14px" type="button" ${isBusy ? "disabled" : ""} onclick="decideMoniActionDraft('${esc(d.action_id)}', 'cancel')">Hủy nháp</button>
              </div>`
            : d.result?.message
            ? `<div class="muted-sm" style="margin:6px 0 0;color:var(--emerald)">${esc(d.result.message)}</div>`
            : "";
          return `
            <div class="${cls}" data-no-clamp="1">
              <div class="row-between">
                <strong style="font-size:13px">${MoniIcons.svg("bolt")} ${esc(d.title)}</strong>
                ${badge}
              </div>
              <div class="muted-sm" style="margin:6px 0 0">${esc(d.summary)}</div>
              ${actions}
            </div>
          `;
        })
        .join("")
    : "";

  const lastBot = [...msgs].reverse().find((m) => m.role === "assistant");
  appState.moniSuggestedPrompts = Array.isArray(lastBot?.suggested_prompts) ? lastBot.suggested_prompts : [];
  const followups = appState.moniSuggestedPrompts.length
    ? `<div class="quick-chips" style="margin-top:8px" aria-label="Câu hỏi gợi ý tiếp theo">${appState.moniSuggestedPrompts
        .map((p, idx) => `<button class="qchip" type="button" onclick="sendMoniSuggestedPrompt(${idx})">${esc(p)}</button>`)
        .join("")}</div>`
    : "";

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:8px">
        <div style="display:inline-flex;align-items:center;gap:8px">
          <h2 class="card-h">${MoniIcons.svg("chat")} Hội thoại với Nemo</h2>
          <span class="badge badge-pink">Hỏi đáp</span>
        </div>
        <button class="btn-outline-sm" type="button" onclick="startNewMoniConversation()">+ Mới</button>
      </div>
      <div class="row-between" style="gap:6px;margin-bottom:8px">${convSelectHtml}</div>
      ${starterChips}
      <div class="moni-chat-feed" id="moniChatFeed">${msgsHtml}</div>
      ${appState.moniLoading ? `<div style="margin-top:8px">${moniThinking(["Nemo đang hiểu câu hỏi", "Đang lấy số liệu từ các sổ", "Đang kiểm tra lại con số", "Đang soạn câu trả lời"], "nemo")}</div>` : ""}
      ${modeWarningHtml}
      ${draftsHtml}
      ${followups}
      <div style="margin-top:10px;display:flex;gap:8px;align-items:flex-end">
        <textarea id="moniChatInput" class="input" rows="2" style="flex:1" aria-label="Nhập câu hỏi cho Nemo" oninput="appState.moniInput=this.value" onkeydown="if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();sendMoniChat();}" placeholder="Hỏi Nemo gì đó đi nè…">${esc(appState.moniInput)}</textarea>
        <button class="btn-momo" type="button" onclick="sendMoniChat()" ${appState.moniLoading ? "disabled" : ""}>${appState.moniLoading ? "Đang gửi…" : "Gửi"}</button>
      </div>
    </div>
  `;
}

function renderCopilotTab(cfo) {
  const sub = appState.moniSubTab || "chat";
  const subTabsHtml = `
    <div class="moni-subtabs">
      <button class="moni-subtab-btn ${sub === "chat" ? "active" : ""}" type="button" onclick="appState.moniSubTab='chat';renderOwnerPhone()">
        <img class="subtab-mascot" src="/static/images/moni-mascot.png" alt="" />
        <span>Nemo · Hỏi đáp</span>
      </button>
      <button class="moni-subtab-btn is-marlin ${sub === "planner" ? "active" : ""}" type="button" onclick="appState.moniSubTab='planner';renderOwnerPhone()">
        <img class="subtab-mascot" src="/static/images/marlin-mascot.png" alt="" />
        <span>Marlin · Lập kế hoạch</span>
      </button>
    </div>
  `;
  if (sub === "chat") {
    return `${subTabsHtml}${renderMoniChatPanel(cfo)}`;
  }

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
    ? `<div class="card marlin-hero-card">${moniThinking(["Marlin đang đọc dòng tiền 14 ngày", "Đang lập các phương án nâng cao", "Đang mô phỏng lại từng phương án"], "marlin")}</div>`
    : res
    ? `
      <div class="card marlin-hero-card">
        <div class="row-between" style="margin-bottom:8px;flex-wrap:wrap;gap:6px">
          <div style="display:inline-flex;align-items:center;gap:8px">
            <img src="/static/images/marlin-mascot.png" width="26" height="26" style="border-radius:50%;object-fit:cover;border:1.5px solid var(--marlin-hot)" alt="Marlin" />
            <h3 class="card-h">Phân tích từ Marlin</h3>
          </div>
          <span class="badge ${res.engine_mode === "qwen_structured" || res.engine_mode === "gemini_structured" ? "badge-marlin" : "badge-pink"}">
            ${res.engine_mode === "tax_book" ? "🧾 Từ Sổ Thuế (ước tính)" : res.engine_mode === "gemini_structured" || res.engine_mode === "qwen_structured" ? MARLIN_AI_BADGE : "🧮 Lập kế hoạch đối chiếu"}
          </span>
        </div>
        <div class="moni-answer" data-reveal="${esc(appState.copilotRevealKey || "")}">${renderMarkdown(res.direct_answer)}</div>
        ${res.diagnosis ? `<div class="muted-sm" style="margin:6px 0 0"><strong>Căn cứ số liệu:</strong> ${esc(res.diagnosis)}</div>` : ""}
      </div>
      ${renderPlanAdviceCard(res)}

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
            <div class="card" style="border-color:${solved ? "var(--ok-line)" : "#fde68a"}">
              <div class="row-between" style="margin-bottom:4px">
                <h3 class="card-h">${esc(opt.title)}${appState.copilotAdvice?.plan === res && appState.copilotAdvice?.recommended_option_id === opt.option_id ? ` <span class="badge badge-marlin" style="vertical-align:middle">✨ Marlin khuyên chọn</span>` : ""}</h3>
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
    ${subTabsHtml}
    <div class="card marlin-hero-card">
      <div class="marlin-hero-head">
        <img class="marlin-avatar-lg" src="/static/images/marlin-mascot.png" width="52" height="52" alt="Marlin chuyên gia lập kế hoạch" />
        <div style="flex:1;min-width:0">
          <div class="row-between" style="gap:6px;flex-wrap:wrap">
            <h3 class="card-h" style="margin:0">Marlin · Lập kế hoạch</h3>
            <span class="badge badge-marlin">Chuyên sâu</span>
          </div>
        </div>
      </div>
      ${alertStrip}
      <div class="quick-chips" style="margin:4px 0 10px">
        <button class="qchip" type="button" onclick="askCopilotPlanner('Tuần tới trả lương thì còn đủ tiền nhập hàng không?')">💼 Lương &amp; nhập hàng?</button>
        <button class="qchip" type="button" onclick="askCopilotPlanner('Lập phương án xử lý thiếu hụt dòng tiền 14 ngày tới và xếp thứ tự ưu tiên')">🛟 Gỡ thiếu hụt 14 ngày</button>
        <button class="qchip" type="button" onclick="askCopilotPlanner('Nên thu nợ khách hay thương lượng giãn hóa đơn nào trước?')">⚖️ So sánh phương án</button>
      </div>
      <div class="field">
        <label for="copilotQuestionInput">Mục tiêu hoặc tình huống cần Marlin lập kế hoạch</label>
        <textarea id="copilotQuestionInput" class="input" rows="2">${esc(appState.copilotQuestion)}</textarea>
      </div>
      <button class="btn-marlin btn-full" type="button" onclick="askCopilotPlanner()">Phân tích &amp; Lập kế hoạch với Marlin</button>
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

// "Nguyễn Thu Thảo (F&B)" -> "Thảo": tên gọi ở header, bỏ phần ghi chú trong ngoặc.
function personFirstName(full) {
  const clean = String(full || "").replace(/\s*\([^)]*\)\s*/g, " ").trim();
  return clean.split(/\s+/).pop() || "";
}

function renderOwnerHomeTab(cfo, safetyCount) {
  const feats = cfo?.profile?.features || {};
  const balances = cfo?.balances || {};
  const formula = cfo?.formula || {};
  const wallet = Number(balances.wallet_balance ?? 0);
  const spendable = Number(formula.spendable_wallet ?? balances.spendable_wallet ?? wallet);
  const escrowLocked = Number(formula.escrow_deposit_locked ?? balances.escrow_deposit_balance ?? 0);
  const codExcluded = Number(formula.cod_pending_excluded ?? balances.cod_pending_balance ?? 0);
  const ttt = Number(balances.ttt_balance ?? 0);
  const payables = cfo?.payables || [];
  const txRows = appState.taxCashflow?.rows || [];
  const profileLabel = cfo?.profile?.short_label || "Hộ Kinh Doanh";

  const isBrandNewShop =
    wallet === 0 &&
    ttt === 0 &&
    payables.length === 0 &&
    txRows.length === 0 &&
    Number(appState.taxSummary?.revenue_ytd || 0) === 0;

  const balDisplay = appState.hideBalance ? "•••.•••.••• đ" : fmtVnd(spendable);
  const tttDisplay = appState.hideBalance ? "•••.••• đ" : `${fmtVnd(ttt)} (+4,5%/năm)`;
  const agent = cfo?.agent_action;

  const breakdownPills =
    !appState.hideBalance && (escrowLocked > 0 || codExcluded > 0 || wallet !== spendable)
      ? `<div class="hero-breakdown-pills">
          <span class="hero-breakdown-pill">Ví tổng: ${fmtVnd(wallet)}</span>
          ${escrowLocked > 0 ? `<span class="hero-breakdown-pill">Cọc giữ hộ (khóa): ${fmtVnd(escrowLocked)}</span>` : ""}
          ${codExcluded > 0 ? `<span class="hero-breakdown-pill">COD chờ về: ${fmtVnd(codExcluded)}</span>` : ""}
        </div>`
      : "";

  const quickActionCta =
    agent && agent.mode === "sweep_to_ttt"
      ? `<button class="wallet-sweep-btn" type="button" onclick="openSweepConfirmSheet('in_to_ttt', ${agent.recommended_amount}, ${agent.hold_days})">✨ Quét ${fmtShort(agent.recommended_amount)} sang Túi Thần Tài (+${fmtVnd(agent.est_yield_delta)})</button>`
      : "";

  let dockTile3 = `
    <button class="dock-tile" type="button" onclick="switchOwnerTab('cfo')">
      <span class="dock-squircle tint-amber">${MoniIcons.cuteTile("fixed")}</span>
      <span class="dock-label">Chi cố định</span>
    </button>`;
  if (feats.customer_debt_book) {
    dockTile3 = `
      <button class="dock-tile" type="button" onclick="appState.cfoDebtTab='receivables';switchOwnerTab('cfo')">
        <span class="dock-squircle tint-amber">${MoniIcons.cuteTile("debt")}</span>
        <span class="dock-label">Công nợ</span>
      </button>`;
  } else if (feats.deposit_escrow) {
    dockTile3 = `
      <button class="dock-tile" type="button" onclick="switchOwnerTab('cfo')">
        <span class="dock-squircle tint-amber">${MoniIcons.cuteTile("deposit")}</span>
        <span class="dock-label">Tiền cọc</span>
      </button>`;
  } else if (feats.cod_pending_bucket) {
    dockTile3 = `
      <button class="dock-tile" type="button" onclick="switchOwnerTab('cfo')">
        <span class="dock-squircle tint-amber">${MoniIcons.cuteTile("cod")}</span>
        <span class="dock-label">COD chờ</span>
      </button>`;
  }

  // Việc cần xử lý thật: hóa đơn giữ xác minh, tranh chấp, sự kiện B2B/POS/tin nhắn pending, hóa đơn sắp đến hạn <= 3 ngày
  const ov = appState.safetyOverview;
  const pendingInvs = ov?.pending_invoices || payables.filter((p) => p.status !== "paid");
  const holdInvs = pendingInvs.filter((i) => i.status === "on_hold_verification");
  const disputedOnlyInvs = (ov?.disputed_invoices || payables.filter((p) => Number(p.disputed_amount || 0) > 0)).filter(
    (i) => i.status !== "on_hold_verification"
  );
  const actionInvIds = new Set([...holdInvs.map((i) => Number(i.id)), ...disputedOnlyInvs.map((i) => Number(i.id))]);
  const pendingEvents = (ov?.recent_events || []).filter(
    (e) =>
      e.owner_feedback === "pending" &&
      (e.decision === "HOLD" || e.decision === "CAUTION") &&
      !(e.context?.invoice_id && actionInvIds.has(Number(e.context.invoice_id)))
  );
  const dueSoonInvs = pendingInvs.filter(
    (i) => i.status !== "on_hold_verification" && !actionInvIds.has(Number(i.id)) && Number(i.days_left ?? 999) <= 3
  );

  const taskRows = [];
  for (const inv of holdInvs) {
    const rem = Number(inv.remaining_amount ?? inv.amount ?? 0);
    taskRows.push({
      icon: "alert_danger",
      title: `${inv.invoice_code ? esc(inv.invoice_code) + " · " : ""}${esc(inv.supplier_name)}`,
      meta: `${fmtVnd(rem)} · Người nhận hoặc chứng từ cần xác minh`,
      badgeClass: "badge-danger",
      badgeText: "Giữ xác minh",
      btnText: "Xem cách xác minh",
      btnClick: `openPayConfirmSheet(${inv.id}, 'verify_guide')`,
    });
  }
  for (const inv of disputedOnlyInvs) {
    taskRows.push({
      icon: "alert_warn",
      title: `Khoản vượt ${esc(inv.invoice_code || inv.supplier_name)}`,
      meta: `Phần vượt ${fmtVnd(inv.disputed_amount || 0)} đang chờ chứng từ`,
      badgeClass: "badge-warn",
      badgeText: "Tranh chấp",
      btnText: "Xem & xử lý",
      btnClick: `switchOwnerTab('safety')`,
    });
  }
  for (const ev of pendingEvents) {
    const info = getPlainAlertForEvent(ev);
    taskRows.push({
      icon: ev.decision === "HOLD" ? "alert_danger" : "alert_warn",
      title: esc(info.headline),
      meta: esc(info.body),
      badgeClass: ev.decision === "HOLD" ? "badge-danger" : "badge-warn",
      badgeText: ev.decision === "HOLD" ? "Tạm giữ" : "Cần kiểm tra",
      btnText: "Kiểm tra ngay",
      btnClick: `switchOwnerTab('safety')`,
    });
  }
  for (const inv of dueSoonInvs) {
    const rem = Number(inv.remaining_amount ?? inv.amount ?? 0);
    const dl = Number(inv.days_left ?? 0);
    taskRows.push({
      icon: dl <= 0 ? "alert_danger" : "alert_warn",
      title: esc(inv.supplier_name),
      meta: `${fmtVnd(rem)} · ${dl < 0 ? `Quá hạn ${-dl} ngày` : dl === 0 ? "Đến hạn hôm nay" : `Còn ${dl} ngày`}`,
      badgeClass: dl <= 0 ? "badge-danger" : "badge-warn",
      badgeText: dl <= 0 ? "Đến hạn" : `Còn ${dl} ngày`,
      btnText: "Xem lại khoản trả",
      btnClick: `openPayConfirmSheet(${inv.id})`,
    });
  }

  const visibleTasks = taskRows.slice(0, 4);
  const tasksHtml = visibleTasks.length
    ? visibleTasks
        .map(
          (t) => `
          <div class="task-row">
            <div class="task-ico" aria-hidden="true">${MoniIcons.cuteTile(t.icon)}</div>
            <div class="task-main">
              <div class="row-between">
                <strong style="font-size:13px">${t.title}</strong>
                <span class="badge ${t.badgeClass}">${esc(t.badgeText)}</span>
              </div>
              <div class="muted-sm" style="margin:3px 0 8px">${t.meta}</div>
              <button class="btn-outline-sm" type="button" onclick="${t.btnClick}">${esc(t.btnText)}</button>
            </div>
          </div>`
        )
        .join("")
    : `<div class="callout callout-ok" style="display:flex;align-items:center;gap:10px">
         <span aria-hidden="true">${MoniIcons.cuteTile("alert_ok")}</span>
         <div><strong>Mọi thứ hôm nay đều êm đẹp!</strong><div class="muted-sm" style="margin:2px 0 0;color:var(--ok-ink)">Không có hóa đơn giữ xác minh hay khoản sắp trễ hạn.</div></div>
       </div>`;

  const recentSorted = txRows.slice().sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
  const recentLimit = appState.homeShowAllTx ? 12 : 5;
  const recentVisible = recentSorted.slice(0, recentLimit);
  const recentTxHtml = recentVisible.length
    ? recentVisible
        .map((r) => {
          const isIn = r.amount >= 0 && r.group !== "Chi phí" && r.group !== "Giảm trừ doanh thu";
          return `
            <div class="tx-row">
              <div class="tx-left">
                <div class="tx-dot ${isIn ? "in" : "out"}" aria-hidden="true">${MoniIcons.svg(isIn ? "arrowDown" : "arrowUp")}</div>
                <div style="min-width:0">
                  <strong style="font-size:13px;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.counterparty || r.group || "Giao dịch")}</strong>
                  <div class="muted-sm" style="margin:1px 0 0;font-size:12px">${esc(String(r.date || "").split("-").reverse().join("/"))} · ${esc(r.channel || "")}</div>
                </div>
              </div>
              <strong style="color:${isIn ? "var(--emerald)" : "var(--crimson)"};white-space:nowrap">${isIn ? "+" : "−"}${fmtVnd(Math.abs(r.amount || 0))}</strong>
            </div>`;
        })
        .join("")
    : `<div class="muted-sm">Chưa phát sinh giao dịch nào trong sổ.</div>`;

  const emptyOnboardingCard = isBrandNewShop
    ? `
      <section class="card" aria-label="Bắt đầu với cửa hàng mới">
        <div class="row-between" style="margin-bottom:8px">
          <h2 class="card-h">Quán mới sẵn sàng rồi!</h2>
          <span class="badge badge-pink">Chưa có dữ liệu</span>
        </div>
        <div class="callout callout-blue">
          Quán mới tạo chưa có giao dịch hay số dư thật (không tự điền số dư mẫu). Chọn 1 bước để bắt đầu nhé:
        </div>
        <div class="btn-row" style="margin-top:10px">
          <button class="btn-sm-momo" type="button" onclick="appState.showQuickCashBox=true;switchOwnerTab('cfo')">Ghi giao dịch đầu tiên</button>
          <button class="btn-outline-sm" type="button" onclick="appState.showAddPayableForm=true;switchOwnerTab('cfo')">Thêm khoản phải trả</button>
          <button class="btn-outline-sm" type="button" onclick="appState.taxOpeningOpen=true;switchOwnerTab('tax')">Khai doanh thu trước đó</button>
        </div>
      </section>`
    : "";

  return `
    <section class="wallet-hero" aria-label="Số dư có thể chi">
      <div class="wallet-hero-top">
        <span class="wallet-hero-label">Tiền có thể chi · ${esc(profileLabel)}</span>
        <button class="wallet-eye-btn" type="button" aria-pressed="${appState.hideBalance}" aria-label="${appState.hideBalance ? "Hiện số tiền" : "Ẩn số tiền"}" onclick="appState.hideBalance=!appState.hideBalance;renderOwnerPhone()">
          ${MoniIcons.svg(appState.hideBalance ? "eye" : "eyeOff")} ${appState.hideBalance ? "Hiện" : "Ẩn"}
        </button>
      </div>
      <div class="wallet-hero-mid">
        <div class="hero-balance-value">${balDisplay}</div>
        <img class="wallet-peek-mascot" src="/static/images/moni-mascot.png" width="50" height="50" alt="" aria-hidden="true" />
      </div>
      ${breakdownPills}
      <div class="row-between hero-ttt-box">
        <span style="display:inline-flex;align-items:center;gap:6px;font-weight:600">${MoniIcons.svg("sprout")} Túi Thần Tài</span>
        <strong>${tttDisplay}</strong>
      </div>
      ${quickActionCta}
    </section>

    <section class="quick-dock-4" aria-label="Lối tắt thao tác">
      <button class="dock-tile" type="button" onclick="appState.showQuickCashBox=true;switchOwnerTab('cfo')">
        <span class="dock-squircle tint-mint">${MoniIcons.cuteTile("collect")}</span>
        <span class="dock-label">Thu tiền</span>
      </button>
      <button class="dock-tile" type="button" onclick="switchOwnerTab('cfo')">
        <span class="dock-squircle tint-pink">${MoniIcons.cuteTile("pay_vendor")}</span>
        <span class="dock-label">Trả NCC</span>
      </button>
      ${dockTile3}
      <button class="dock-tile" type="button" onclick="document.getElementById('homeRecentTx')?.scrollIntoView({behavior:'smooth'})">
        <span class="dock-squircle tint-indigo">${MoniIcons.cuteTile("ledger")}</span>
        <span class="dock-label">Giao dịch</span>
      </button>
    </section>

    <section class="moni-buddy-card" aria-label="Nemo gợi ý">
      <img class="moni-buddy-pic" src="/static/images/moni-mascot.png" width="48" height="48" alt="Nemo trợ lý hỏi đáp" />
      <div class="moni-buddy-body">
        <div class="moni-buddy-top">
          <span class="moni-buddy-title">Nemo nhắn nhỏ</span>
          <span class="badge ${agent?.severity === "danger" ? "badge-danger" : agent?.severity === "warn" ? "badge-warn" : "badge-ok"}">${esc(agent?.severity === "danger" ? "Cần chú ý" : agent?.severity === "warn" ? "Theo dõi" : "Ổn định")}</span>
        </div>
        <div class="moni-buddy-msg">
          <strong>${esc(agent?.title || "Sẵn sàng đồng hành cùng quán")}</strong>
          <div style="margin-top:2px;color:var(--ink-soft)">${esc(agent?.message || "Ghi nhận giao dịch bán hàng hoặc hóa đơn phải trả để Nemo & Marlin tổng hợp gợi ý có căn cứ.")}</div>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">
          <button class="moni-buddy-cta" type="button" onclick="askMoniWithContext('Tóm tắt số dư khả dụng, việc cần xử lý và gợi ý bước tiếp theo cho quán', {current_tab:'home'})">Hỏi Nemo ngay ›</button>
          <button class="moni-buddy-cta" style="background:#ffe3f2;color:#b80967" type="button" onclick="appState.moniSubTab='planner';switchOwnerTab('copilot')">Nhờ Marlin lập kế hoạch ›</button>
        </div>
      </div>
    </section>

    ${emptyOnboardingCard}

    <section class="card" aria-label="Cần chú ý hôm nay">
      <div class="row-between" style="margin-bottom:8px">
        <h2 class="card-h">Cần chú ý hôm nay</h2>
        <span class="badge ${taskRows.length > 0 ? "badge-danger" : "badge-ok"}">${taskRows.length} việc</span>
      </div>
      ${tasksHtml}
      ${taskRows.length > 4 ? `<button class="link-btn-sm" style="margin-top:8px" type="button" onclick="switchOwnerTab('safety')">Xem tất cả ${taskRows.length} việc ở An toàn</button>` : ""}
    </section>

    <section id="homeRecentTx" class="card" aria-label="Giao dịch gần đây">
      <div class="row-between" style="margin-bottom:6px">
        <h2 class="card-h">Giao dịch gần đây</h2>
        <button class="btn-outline-sm" type="button" onclick="switchOwnerTab('tax')">Mở Sổ Thuế</button>
      </div>
      ${recentTxHtml}
      ${recentSorted.length > 5 ? `<button class="btn-outline-sm" style="width:100%;margin-top:10px" type="button" onclick="appState.homeShowAllTx=!appState.homeShowAllTx;renderOwnerPhone()">${appState.homeShowAllTx ? "Thu gọn" : `Xem thêm (${recentSorted.length - 5} bút nữa)`}</button>` : ""}
    </section>
  `;
}

function renderOwnerPhone() {
  const user = appState.user;
  const cfo = appState.cfo;
  if (!user) return;
  const tab = appState.ownerTab || "home";
  const shopName = cfo?.merchant?.name || user.merchant_name || "Cửa hàng Đối Tác";
  const profileLabel = cfo?.profile?.short_label || "Hộ Kinh Doanh";
  const feats = cfo?.profile?.features || {};
  const safetyCount = getSafetyActionCount(cfo);

  let bodyHtml = "";
  if (tab === "home") {
    if (!cfo) {
      bodyHtml = `<div class="card"><div class="muted-sm">Đang tải tổng quan cửa hàng…</div></div>`;
    } else {
      bodyHtml = renderOwnerHomeTab(cfo, safetyCount);
    }
  } else if (tab === "cfo") {
    if (!cfo) {
      bodyHtml = `<div class="card"><div class="muted-sm">Đang tải dữ liệu dòng tiền…</div></div>`;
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
             <div class="formula-row" style="font-weight:700"><span>= Tiền có thể chi được phép dùng</span><span>${fmtVnd(f.spendable_wallet)}</span></div>`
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

      const quickCashCard = `
        <div class="card">
          <details class="more action" ${appState.showQuickCashBox ? "open" : ""}>
            <summary>Ghi nhanh giao dịch thu / chi vào sổ</summary>
            <div class="muted-sm" style="margin:4px 0 8px">Nhập thu bán hàng QR/tiền mặt hoặc khoản chi nhanh để cập nhật số dư ví.</div>
            <div class="quick-chips" style="margin-bottom:8px">
              <button class="qchip" type="button" onclick="document.getElementById('qcInputCfo').value='Bán cà phê 1tr8 QR'">+ Bán 1tr8 QR</button>
              <button class="qchip" type="button" onclick="document.getElementById('qcInputCfo').value='Chi mua sữa pha chế 650k'">− Chi mua sữa 650k</button>
            </div>
            <div class="row-between">
              <label class="hidden" for="qcInputCfo">Nội dung ghi sổ nhanh</label>
              <input id="qcInputCfo" class="input" style="flex:1" placeholder="VD: Bán cà phê 1tr8 QR…" value="Bán cà phê 1tr8 QR"/>
              <button class="btn-sm-momo" type="button" onclick="submitQuickCash('qcInputCfo')">Ghi sổ</button>
            </div>
          </details>
        </div>`;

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

        ${quickCashCard}
        ${renderIndustrySpecialCards(cfo)}
        ${renderQuickLoanCard(cfo)}
        ${renderRevenueByChannelCard()}
        ${renderPayablesAndDebtsSection(cfo)}
        ${renderRecurringCard(cfo)}

        <div class="card">
          <div class="row-between" style="margin-bottom:4px">
            <h3 class="card-h">📈 Dự báo khả dụng 14 ngày tới</h3>
            <span class="badge ${cfo.forecast.negative_days > 0 ? "badge-danger" : "badge-ok"}">
              ${cfo.forecast.negative_days > 0 ? `${cfo.forecast.negative_days} ngày âm quỹ` : `Min ${fmtShort(cfo.forecast.min_projected_wallet)}`}
            </span>
          </div>
          <div class="muted-sm" style="font-size:11.5px;margin-bottom:4px">${esc(forecastMetaTxt)}</div>
          ${renderForecastSvg(cfo.forecast.days)}
        </div>

        <div class="card">
          <details class="more" ${appState.cfoRagResult || appState.cfoRagLoading ? "open" : ""}>
            <summary>Phân tích dòng tiền chuyên sâu (RAG sổ quỹ)</summary>
            <div style="margin-top:8px">${renderCashflowRagSection(cfo)}</div>
          </details>
        </div>

        ${renderAskMoniShortcut("Hỏi Nemo về dòng tiền", [
          "Tuần sau có ngày nào thiếu tiền không?",
          "Nên trả hóa đơn nào trước?",
          "Có nên gửi tiền rảnh vào Túi Thần Tài không?",
        ], "cfo")}

      `;
    }
  } else if (tab === "safety") {
    bodyHtml = renderSafetyTab(cfo);
  } else if (tab === "tax") {
    bodyHtml = renderTaxTab(cfo);
  } else if (tab === "copilot") {
    bodyHtml = renderCopilotTab(cfo);
  }

  const notifBtn = `
    <button class="circle-icon-btn" type="button" onclick="switchOwnerTab('safety')" aria-label="Thông báo việc cần xử lý" title="Việc cần xử lý">
      ${MoniIcons.svg("bell")}
      ${safetyCount > 0 ? `<span class="head-notif-badge">${safetyCount}</span>` : ""}
    </button>`;
  const menuBtn = `
    <button class="circle-icon-btn" type="button" onclick="openOwnerAccountSheet()" aria-label="Quản lý cửa hàng, giao quầy và đăng xuất" title="Quản lý cửa hàng">
      ${MoniIcons.svg("menu")}
    </button>`;

  const vpEl = document.getElementById("phoneViewport");
  if (tab === "home") {
    vpEl.innerHTML = `
      <header class="home-topbar">
        <div class="home-user-row">
          <div class="home-user-left">
            <div class="home-avatar-bubble" aria-hidden="true">${esc(personFirstName(user.full_name).charAt(0).toUpperCase() || "?")}</div>
            <div style="min-width:0">
              <div class="home-hello">Chào ${esc(personFirstName(user.full_name))}, chúc ngày bán đắt hàng!</div>
              <div class="home-shop">${esc(shopName)}</div>
            </div>
          </div>
          <div class="home-top-actions">
            ${notifBtn}
            ${menuBtn}
          </div>
        </div>
        <div class="home-sync-strip">
          <span>Cập nhật lúc ${esc(formatLastUpdated(appState.lastUpdatedAt))}</span>
          <button class="link-btn-sm" style="font-size:11.5px;padding:0" type="button" onclick="refreshOwnerData(false)">↻ Làm mới</button>
        </div>
      </header>
      <div class="home-body">${bodyHtml}</div>
    `;
  } else {
    const staffSwitchBtn = feats.staff_pos_enabled
      ? `<button class="head-logout" type="button" onclick="openHandoverConfirmSheet()" title="Giao máy sang Chế độ Nhân viên">Giao quầy</button>`
      : "";
    vpEl.innerHTML = `
      <div class="momo-curved-head">
        <div class="row-between">
          <div style="display:flex;gap:10px;align-items:center;min-width:0">
            <div class="head-avatar" aria-hidden="true">${esc(personFirstName(user.full_name).charAt(0).toUpperCase() || "?")}</div>
            <div style="min-width:0">
              <div class="head-hello">Chủ hộ · ${esc(personFirstName(user.full_name))}</div>
              <div class="head-shop">${esc(shopName)}</div>
            </div>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex:none">
            ${staffSwitchBtn}
            <button class="head-logout" type="button" onclick="openOwnerAccountSheet()" aria-label="Quản lý cửa hàng và đăng xuất">${MoniIcons.svg("menu")}</button>
          </div>
        </div>
        <div class="sync-bar">
          <span>Cập nhật lúc ${esc(formatLastUpdated(appState.lastUpdatedAt))}</span>
          <button class="link-btn-sm" style="font-size:11.5px;padding:0" type="button" onclick="refreshOwnerData(false)">↻ Làm mới</button>
        </div>
      </div>
      <div class="phone-body">${bodyHtml}</div>
    `;
  }

  if (tab === "safety" && appState.safetySubTab === "inbox" && appState.showManualCheck && appState.vendorCheckDraft) {
    const draft = appState.vendorCheckDraft;
    for (const [id, key] of Object.entries({ vInvId: "invoice_id", vSup: "supplier_name", vInvCode: "invoice_code", vPeriod: "billing_period", vAcct: "account_number", vHolder: "account_holder", vBank: "bank_name", vAmt: "amount", vPayCh: "payment_channel", vMsg: "request_message" })) {
      const input = document.getElementById(id);
      if (input) input.value = draft[key] ?? "";
    }
  }

  const navEl = document.getElementById("phoneBottomNav");
  navEl.className = "momo-bottom-nav";
  navEl.innerHTML = `
    <button class="mnav-btn ${tab === "home" ? "active" : ""}" type="button" onclick="switchOwnerTab('home')">
      <span class="mnav-ico">${MoniIcons.svg("home")}</span><span class="mnav-txt">Trang chủ</span>
    </button>
    <button class="mnav-btn ${tab === "cfo" ? "active" : ""}" type="button" onclick="switchOwnerTab('cfo')">
      <span class="mnav-ico">${MoniIcons.svg("wallet")}</span><span class="mnav-txt">Dòng tiền</span>
    </button>
    <button class="mnav-center-wrap" type="button" onclick="switchOwnerTab('copilot')" aria-label="Mở trợ lý Nemo &amp; Marlin">
      <span class="mnav-center-circle ${tab === "copilot" && appState.moniSubTab === "planner" ? "is-marlin" : ""}"><img class="mnav-mascot-img" src="${tab === "copilot" && appState.moniSubTab === "planner" ? "/static/images/marlin-mascot.png" : "/static/images/moni-mascot.png"}" width="48" height="48" alt="" /></span>
      <span class="mnav-txt" style="color:${tab === "copilot" ? (appState.moniSubTab === "planner" ? "var(--marlin-deep)" : "var(--momo-magenta)") : "var(--muted)"};font-weight:700;margin-top:2px">${tab === "copilot" && appState.moniSubTab === "planner" ? "Marlin" : "Nemo"}</span>
    </button>
    <button class="mnav-btn ${tab === "safety" ? "active" : ""}" type="button" onclick="switchOwnerTab('safety')">
      ${safetyCount > 0 ? `<span class="nav-badge">${safetyCount}</span>` : ""}
      <span class="mnav-ico">${MoniIcons.svg("shield")}</span><span class="mnav-txt">An toàn</span>
    </button>
    <button class="mnav-btn ${tab === "tax" ? "active" : ""}" type="button" onclick="switchOwnerTab('tax')">
      <span class="mnav-ico">${MoniIcons.svg("receipt")}</span><span class="mnav-txt">Thuế</span>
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
  markCashflowRagStale();
  await loadCfoRagStatus();
  renderOwnerPhone();
  showToast(
    direction === "in_to_ttt"
      ? `Đã quét ${fmtVnd(amount)} vào Túi Thần Tài (+4,5%/năm)!`
      : `Đã rút ${fmtVnd(amount)} về Ví Đối Tác.`
  );
}

async function submitPayable() {
  const invCode = (document.getElementById("payInvCode")?.value || "").trim();
  const dueDate = (document.getElementById("payDueDate")?.value || "").trim();
  const payload = {
    expense_group: document.getElementById("payGroup").value,
    supplier_name: document.getElementById("payName").value,
    amount: Number(document.getElementById("payAmt").value || 0),
    due_date: dueDate || null,
    invoice_code: invCode || null,
    billing_period: (document.getElementById("payPeriod")?.value || "").trim(),
    account_number: (document.getElementById("payAcct")?.value || "").trim(),
    account_holder: (document.getElementById("payHolder")?.value || "").trim(),
    bank_name: (document.getElementById("payBank")?.value || "").trim() || "MoMo / VietQR",
    note: document.getElementById("payNote").value,
  };
  const { ok, data } = await apiRequest("/api/v1/cfo/invoices", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Lỗi thêm khoản phải trả.");
  appState.showAddPayableForm = false;
  appState.cfo = data.dashboard;
  markCashflowRagStale();
  await Promise.all([loadSafetyOverview(), loadMlAudit(), loadCfoRagStatus(), loadTaxSummary()]);
  appState.lastUpdatedAt = new Date();
  appState.lastSyncMs = Date.now();
  renderOwnerPhone();
  if (data.safety_alert?.flagged) {
    showToast("Đã lưu khoản phải trả — Mục An toàn đang đánh dấu cần xác minh trước khi chi!");
  } else {
    showToast("Đã thêm khoản phải trả & tự động cập nhật Tiền thảnh thơi!");
  }
}

async function payInvoiceAction(iid, payAmount = null, paymentChannel = "momo_wallet", invoiceMeta = null) {
  const { ok, data } = await apiRequest(`/api/v1/cfo/invoices/${iid}/pay`, {
    method: "POST",
    headers: { "X-Idempotency-Key": newIdempotencyKey("pay") },
    body: JSON.stringify({ pay_amount: payAmount, payment_channel: paymentChannel }),
  });
  if (!ok) return showToast(data?.detail || "Không thanh toán được.");
  appState.cfo = data.dashboard;
  markCashflowRagStale();
  await Promise.all([loadSafetyOverview(), loadMlAudit(), loadCfoRagStatus(), loadTaxSummary()]);
  appState.lastUpdatedAt = new Date();
  appState.confirmSheet = {
    type: "pay_receipt",
    receipt: {
      ...(invoiceMeta || {}),
      paid_now: data.paid_now,
      remaining_after: data.remaining_after,
      tax_doc_status: data.tax_doc_status,
      wallet_after: data.dashboard?.balances?.wallet_balance ?? appState.cfo?.balances?.wallet_balance ?? 0,
    },
  };
  renderConfirmSheet();
  renderOwnerPhone();
}

function closeConfirmSheet() {
  appState.confirmSheet = null;
  const root = document.getElementById("confirmSheetRoot");
  if (root) {
    root.innerHTML = "";
    root.classList.add("hidden");
  }
  const prev = appState._confirmReturnFocusEl;
  appState._confirmReturnFocusEl = null;
  if (prev && typeof prev.focus === "function" && document.contains(prev)) {
    try { prev.focus(); } catch { /* Bỏ qua nếu phần tử không nhận focus */ }
  }
}

function setPaySheetStep(step) {
  if (!appState.confirmSheet || appState.confirmSheet.type !== "pay_invoice") return;
  appState.confirmSheet.step = step;
  renderConfirmSheet();
}

function togglePaySheetVerifyCheck(field, checked) {
  if (!appState.confirmSheet || appState.confirmSheet.type !== "pay_invoice") return;
  appState.confirmSheet.verifyChecks[field] = Boolean(checked);
  renderConfirmSheet();
}

function syncPaySheetDraftFromDom() {
  const st = appState.confirmSheet;
  if (!st || st.type !== "pay_invoice") return;
  const g = (id, cur) => {
    const el = document.getElementById(id);
    return el ? el.value : cur;
  };
  st.draft = {
    ...st.draft,
    supplier_name: g("psSup", st.draft.supplier_name),
    account_number: g("psAcct", st.draft.account_number),
    account_holder: g("psHolder", st.draft.account_holder),
    bank_name: g("psBank", st.draft.bank_name),
    payment_channel: g("psPayCh", st.draft.payment_channel),
    amount: Number(g("psAmt", st.draft.amount) || 0),
    invoice_code: g("psInvCode", st.draft.invoice_code),
    billing_period: g("psPeriod", st.draft.billing_period),
    request_message: g("psMsg", st.draft.request_message),
  };
}

async function runPaySheetAutoCheck() {
  const st = appState.confirmSheet;
  if (!st || st.type !== "pay_invoice") return;
  st.checking = true;
  renderConfirmSheet();

  const d = st.draft;
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-check", {
    method: "POST",
    body: JSON.stringify({
      invoice_id: st.invoice?.id ?? null,
      supplier_name: d.supplier_name,
      invoice_code: d.invoice_code || "",
      billing_period: d.billing_period || "",
      account_number: d.account_number || "CHUA-CO-STK",
      account_holder: d.account_holder || d.supplier_name,
      bank_name: d.bank_name || "",
      amount: Math.max(1, Number(d.amount || 0)),
      payment_channel: d.payment_channel || "momo_wallet",
      request_message: d.request_message || "",
    }),
  });
  if (!appState.confirmSheet || appState.confirmSheet !== st) return;
  st.checking = false;
  st.shieldResult = ok
    ? data
    : {
        decision: "CAUTION",
        scenario_code: "check_unavailable",
        reasons: [data?.detail || "Không kiểm tra được tự động lúc này."],
        id: null,
      };
  renderConfirmSheet();
}

async function recheckPayConfirmSheet() {
  syncPaySheetDraftFromDom();
  const st = appState.confirmSheet;
  if (!st || st.type !== "pay_invoice") return;
  st.step = "summary";
  st.verifyChecks = { calledOldChannel: false, verifiedHolderAndAmount: false };
  await runPaySheetAutoCheck();
}

async function sheetVendorAction(action) {
  const st = appState.confirmSheet;
  if (!st || st.type !== "pay_invoice" || !st.shieldResult?.id) return;
  const eventId = st.shieldResult.id;
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-action", {
    method: "POST",
    body: JSON.stringify({
      risk_event_id: eventId,
      action,
      idempotency_key: newIdempotencyKey("vact"),
    }),
  });
  if (!ok) return showToast(data?.detail || "Không thực hiện được thao tác.");

  if (data.dashboard) appState.cfo = data.dashboard;
  if (data.receipt || action === "verify_and_pay" || action === "pay_confirmed_only") {
    markCashflowRagStale();
    await Promise.all([loadSafetyOverview(), loadMlAudit(), loadCfoRagStatus(), loadTaxSummary()]);
  } else {
    await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  }
  appState.lastUpdatedAt = new Date();

  if (data.receipt && (action === "verify_and_pay" || action === "pay_confirmed_only")) {
    appState.confirmSheet = {
      type: "pay_receipt",
      receipt: {
        ...data.receipt,
        wallet_after: data.dashboard?.balances?.wallet_balance ?? appState.cfo?.balances?.wallet_balance ?? 0,
      },
    };
    renderConfirmSheet();
    renderOwnerPhone();
    return;
  }

  closeConfirmSheet();
  renderOwnerPhone();
  showToast(data.message);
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
  if (root.classList.contains("hidden") && !appState._confirmReturnFocusEl) {
    appState._confirmReturnFocusEl = document.activeElement;
  }

  let bodyHtml = "";
  if (st.type === "pay_invoice") {
    const d = st.draft;
    const sh = st.shieldResult;
    const dec = sh?.decision || "CAUTION";
    const sc = sh?.scenario_code || sh?.context?.scenario_code || "";
    const mem = sh?.vendor_memory || {};
    const trustedAccts = (mem.trusted_accounts || []).join(", ") || "Chưa có tài khoản đã xác thực";
    const trustedHolders = (mem.trusted_holders || []).join(", ") || "Chưa có";

    if (st.step === "verify_guide") {
      const canReview = Boolean(st.verifyChecks?.calledOldChannel && st.verifyChecks?.verifiedHolderAndAmount);
      bodyHtml = `
        <div class="row-between">
          <h3 class="card-h" style="font-size:15px">Cách xác minh người nhận</h3>
          <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
        </div>
        <div class="sheet-summary-box">
          <div style="font-weight:700;margin-bottom:6px;font-size:12.5px">Đối chiếu thông tin trước khi chuyển</div>
          <div class="sheet-kv"><span>Lịch sử đã lưu</span><strong>${esc(trustedAccts)}</strong></div>
          <div class="sheet-kv"><span>Đơn vị đã lưu</span><strong>${esc(trustedHolders)}</strong></div>
          <div class="sheet-kv" style="border-top:1px dashed #e2e8f0;margin-top:4px;padding-top:6px"><span>Yêu cầu lần này</span><strong>${esc(d.account_number)} · ${esc(d.bank_name)}</strong></div>
          <div class="sheet-kv"><span>Chủ TK lần này</span><strong>${esc(d.account_holder)}</strong></div>
          <div class="sheet-kv"><span>Số tiền</span><strong>${fmtVnd(d.amount)}</strong></div>
        </div>
        <label class="verify-check">
          <input type="checkbox" ${st.verifyChecks?.calledOldChannel ? "checked" : ""} onchange="togglePaySheetVerifyCheck('calledOldChannel', this.checked)"/>
          <span>Tôi đã gọi hoặc nhắn lại đúng số liên hệ cũ của nhà cung cấp để xác nhận việc dùng tài khoản này.</span>
        </label>
        <label class="verify-check">
          <input type="checkbox" ${st.verifyChecks?.verifiedHolderAndAmount ? "checked" : ""} onchange="togglePaySheetVerifyCheck('verifiedHolderAndAmount', this.checked)"/>
          <span>Tôi đã đối chiếu tên chủ tài khoản nhận và số tiền ${fmtVnd(d.amount)} khớp với hóa đơn.</span>
        </label>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="setPaySheetStep('summary')">Quay lại</button>
          ${sh?.can_report_red_label && sh?.id ? `<button class="btn-danger-sm" style="min-height:42px;padding:0 12px" type="button" onclick="sheetVendorAction('report_red_label')">Báo nghi lừa đảo</button>` : ""}
          <button class="btn-momo" style="flex:1;${canReview ? "" : "opacity:0.45"}" type="button" ${canReview ? "" : "disabled"} onclick="setPaySheetStep('final_review')">Xem lại giao dịch</button>
        </div>
        ${st.invoice?.status === "on_hold_verification" && sh?.id && mem.trusted_accounts?.length && sc !== "scenario_1_exact_duplicate_paid" && sc !== "scenario_2_fuzzy_duplicate" ? `<button class="link-btn-sm" style="width:100%;text-align:center;margin-top:8px" type="button" onclick="releaseHeldInvoiceToOriginal(${sh.id}, ${st.invoice.id})">Bỏ yêu cầu mới · Dùng TK cũ đã lưu (${esc(mem.trusted_accounts[0])})</button>` : ""}
      `;
    } else if (st.step === "final_review") {
      bodyHtml = `
        <div class="row-between">
          <h3 class="card-h" style="font-size:15px">Xem lại giao dịch đã xác minh</h3>
          <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
        </div>
        <div class="alert-clean warn" style="margin:10px 0">
          <div class="alert-clean-title">Xác nhận cập nhật tài khoản và chuyển tiền</div>
          <div>Tài khoản mới sẽ được lưu vào hồ sơ nhà cung cấp và ghi nhận thanh toán một lần.</div>
        </div>
        <div class="sheet-summary-box">
          <div class="sheet-kv"><span>Nhà cung cấp</span><strong>${esc(d.supplier_name)}</strong></div>
          <div class="sheet-kv"><span>Tài khoản nhận mới</span><strong>${esc(d.account_number)} · ${esc(d.bank_name)}</strong></div>
          <div class="sheet-kv"><span>Chủ tài khoản</span><strong>${esc(d.account_holder)}</strong></div>
          <div class="sheet-kv"><span>Kênh thanh toán</span><strong>${esc(channelLabelVi(d.payment_channel))}</strong></div>
          <div class="sheet-kv"><span>Số tiền trả</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(d.amount)}</strong></div>
        </div>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn-outline-sm" style="min-height:42px;padding:0 14px" type="button" onclick="setPaySheetStep('verify_guide')">Quay lại</button>
          <button class="btn-emerald" style="flex:1" type="button" onclick="sheetVendorAction('verify_and_pay')">Xác nhận thanh toán ${fmtVnd(d.amount)}</button>
        </div>
      `;
    } else {
      let alertBox = `<div class="callout callout-blue" style="margin:10px 0">Đang kiểm tra người nhận và lịch sử hóa đơn...</div>`;
      let taxNoteHtml = "";
      let actionBtns = `<button class="btn-momo" style="flex:1;opacity:0.6" type="button" disabled>Đang kiểm tra...</button>`;

      if (!st.checking && sh) {
        const alertInfo = plainVendorAlert(sh, d.amount);
        alertBox = `
          <div class="alert-clean ${alertInfo.tone}" style="margin:10px 0">
            <div class="alert-clean-title">${esc(alertInfo.headline)}</div>
            <div>${esc(alertInfo.body)}</div>
          </div>
        `;
        if (dec === "ALLOW" && sh.tax_doc_status && sh.tax_doc_status !== "tax_eligible") {
          taxNoteHtml = `<div class="callout callout-warn" style="margin-bottom:8px">${esc(renderTaxPostNotice(sh.tax_doc_status))}</div>`;
        }

        if (dec === "HOLD") {
          if (sc === "scenario_1_exact_duplicate_paid") {
            actionBtns = `<button class="btn-danger-sm" style="flex:1;min-height:42px" type="button" onclick="sheetVendorAction('reject_duplicate')">Hủy yêu cầu trùng</button>`;
          } else if (sc === "red_label_blocked") {
            actionBtns = `<button class="btn-outline-sm" style="flex:1;min-height:42px" type="button" onclick="closeConfirmSheet()">Đã hiểu</button>`;
          } else {
            const alreadyHeld = st.invoice?.status === "on_hold_verification";
            actionBtns = alreadyHeld
              ? `<button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="closeConfirmSheet()">Đóng (vẫn giữ)</button>
                 <button class="btn-momo" style="flex:1" type="button" onclick="setPaySheetStep('verify_guide')">Xem cách xác minh</button>`
              : `<button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="sheetVendorAction('hold_for_verification')">Giữ lại chờ xác minh</button>
                 <button class="btn-momo" style="flex:1" type="button" onclick="setPaySheetStep('verify_guide')">Xem cách xác minh</button>`;
          }
        } else if (dec === "CAUTION") {
          if (sc === "scenario_7_over_invoiced_dispute") {
            actionBtns = `
              <button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="closeConfirmSheet()">Để sau</button>
              <button class="btn-momo" style="flex:1" type="button" onclick="sheetVendorAction('pay_confirmed_only')">Trả đúng ${fmtVnd(sh.confirmed_amount || 0)}</button>
            `;
          } else if (sc === "scenario_2_fuzzy_duplicate") {
            actionBtns = `
              <button class="btn-danger-sm" style="min-height:42px;padding:0 12px" type="button" onclick="sheetVendorAction('reject_duplicate')">Hủy yêu cầu trùng</button>
              <button class="btn-momo" style="flex:1" type="button" onclick="sheetVendorAction('confirm_new_obligation')">Xác nhận đợt mới</button>
            `;
          } else {
            const alreadyHeld = st.invoice?.status === "on_hold_verification";
            actionBtns = alreadyHeld
              ? `<button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="closeConfirmSheet()">Đóng (vẫn giữ)</button>
                 <button class="btn-momo" style="flex:1" type="button" onclick="setPaySheetStep('verify_guide')">Xem cách xác minh</button>`
              : `<button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="sheetVendorAction('hold_for_verification')">Giữ lại chờ xác minh</button>
                 <button class="btn-momo" style="flex:1" type="button" onclick="setPaySheetStep('verify_guide')">Xem cách xác minh</button>`;
          }
        } else {
          actionBtns = `
            <button class="btn-outline-sm" style="min-height:42px;padding:0 14px" type="button" onclick="closeConfirmSheet()">Hủy</button>
            <button class="btn-emerald" style="flex:1" type="button" onclick="confirmPayInvoiceExecution()">Xác nhận thanh toán ${fmtVnd(d.amount)}</button>
          `;
        }
      }

      const editRecipientBox = st.editRecipient
        ? `
          <div style="background:#f8fafc;padding:10px;border-radius:12px;margin-bottom:8px">
            <div class="field"><label>Tên nhà cung cấp</label><input id="psSup" class="input" value="${esc(d.supplier_name)}"/></div>
            <div class="row-2">
              <div class="field"><label>Số tài khoản nhận</label><input id="psAcct" class="input" value="${esc(d.account_number)}"/></div>
              <div class="field"><label>Chủ tài khoản</label><input id="psHolder" class="input" value="${esc(d.account_holder)}"/></div>
            </div>
            <div class="row-2">
              <div class="field"><label>Ngân hàng</label><input id="psBank" class="input" value="${esc(d.bank_name)}"/></div>
              <div class="field"><label>Kênh thanh toán</label>
                <select id="psPayCh" class="input">
                  <option value="momo_wallet" ${d.payment_channel === "momo_wallet" ? "selected" : ""}>Ví MoMo</option>
                  <option value="bank_transfer" ${d.payment_channel === "bank_transfer" ? "selected" : ""}>Chuyển khoản ngân hàng</option>
                  <option value="cash" ${d.payment_channel === "cash" ? "selected" : ""}>Tiền mặt</option>
                </select>
              </div>
            </div>
            <div class="field" style="margin-bottom:6px"><label>Tin nhắn / yêu cầu đổi tài khoản (nếu có)</label><textarea id="psMsg" class="input" rows="2">${esc(d.request_message || "")}</textarea></div>
            <button class="btn-sm-momo" type="button" onclick="recheckPayConfirmSheet()">Kiểm tra lại</button>
          </div>
        `
        : "";

      const editAmountBox = st.editAmount
        ? `
          <div style="background:#f8fafc;padding:10px;border-radius:12px;margin-bottom:8px">
            <div class="row-2">
              <div class="field"><label>Số tiền thanh toán (đ)</label><input id="psAmt" type="number" class="input" value="${d.amount}"/></div>
              <div class="field"><label>Kỳ thanh toán</label><input id="psPeriod" class="input" value="${esc(d.billing_period || "")}"/></div>
            </div>
            <div class="field" style="margin-bottom:6px"><label>Mã hóa đơn</label><input id="psInvCode" class="input" value="${esc(d.invoice_code || "")}"/></div>
            <button class="btn-sm-momo" type="button" onclick="recheckPayConfirmSheet()">Kiểm tra lại</button>
          </div>
        `
        : "";

      bodyHtml = `
        <div class="row-between">
          <h3 class="card-h" style="font-size:15px">Thanh toán hóa đơn</h3>
          <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
        </div>
        ${alertBox}
        <div class="sheet-summary-box" style="margin-bottom:6px">
          <div class="sheet-kv"><span>Nhà cung cấp</span><strong>${esc(d.supplier_name)}</strong></div>
          <div class="sheet-kv"><span>Mã hóa đơn</span><strong>${esc(d.invoice_code || "Chưa gắn mã")}${d.billing_period ? " · Kỳ " + esc(d.billing_period) : ""}</strong></div>
          <div class="sheet-kv"><span>Tài khoản nhận</span><strong>${esc(d.account_number || "Chưa có")}${d.bank_name ? " · " + esc(d.bank_name) : ""}</strong></div>
          <div class="sheet-kv"><span>Chủ tài khoản</span><strong>${esc(d.account_holder || "Chưa rõ")}</strong></div>
          <div class="sheet-kv"><span>Số tiền trả</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(d.amount)}</strong></div>
          <div class="sheet-kv"><span>Kênh thanh toán</span><strong>${esc(channelLabelVi(d.payment_channel))}</strong></div>
        </div>
        <div class="btn-row" style="margin-bottom:6px">
          <button class="link-btn-sm" type="button" onclick="syncPaySheetDraftFromDom();appState.confirmSheet.editRecipient=!appState.confirmSheet.editRecipient;renderConfirmSheet()">${st.editRecipient ? "Ẩn sửa người nhận" : "Thay đổi người nhận"}</button>
          <button class="link-btn-sm" type="button" onclick="syncPaySheetDraftFromDom();appState.confirmSheet.editAmount=!appState.confirmSheet.editAmount;renderConfirmSheet()">${st.editAmount ? "Ẩn sửa số tiền" : "Sửa số tiền"}</button>
        </div>
        ${editRecipientBox}
        ${editAmountBox}
        ${taxNoteHtml}
        <div class="btn-row" style="margin-top:10px">${actionBtns}</div>
        ${st.invoice?.status === "on_hold_verification" && sh?.id && mem.trusted_accounts?.length && sc !== "scenario_1_exact_duplicate_paid" && sc !== "scenario_2_fuzzy_duplicate" ? `<button class="link-btn-sm" style="width:100%;text-align:center;margin-top:8px" type="button" onclick="releaseHeldInvoiceToOriginal(${sh.id}, ${st.invoice.id})">Bỏ yêu cầu mới · Dùng TK cũ đã lưu (${esc(mem.trusted_accounts[0])})</button>` : ""}
      `;
    }
  } else if (st.type === "pay_receipt") {
    const r = st.receipt || {};
    bodyHtml = `
      <div class="row-between">
        <span class="badge badge-ok">Biên nhận thanh toán</span>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()">✕</button>
      </div>
      <div class="receipt-hero">
        <div class="receipt-check">✓</div>
        <h3 class="card-h" style="font-size:16px">Thanh toán thành công</h3>
        <div style="font-size:22px;font-weight:800;color:var(--emerald);margin-top:4px">${fmtVnd(r.paid_now || 0)}</div>
      </div>
      <div class="sheet-summary-box">
        <div class="sheet-kv"><span>Nhà cung cấp</span><strong>${esc(r.supplier_name || "")}</strong></div>
        <div class="sheet-kv"><span>Hóa đơn</span><strong>${esc(r.invoice_code || "Chưa gắn mã")}</strong></div>
        <div class="sheet-kv"><span>Còn phải trả trên hóa đơn</span><strong>${fmtVnd(r.remaining_after ?? 0)}</strong></div>
        <div class="sheet-kv"><span>Số dư Ví còn lại</span><strong>${fmtVnd(r.wallet_after ?? 0)}</strong></div>
      </div>
      <div class="callout ${r.tax_doc_status === "tax_eligible" ? "callout-blue" : "callout-warn"}" style="margin-bottom:10px">
        <strong>Chứng từ cho mục Thuế:</strong> ${esc(renderTaxPostNotice(r.tax_doc_status))}
      </div>
      <button class="btn-momo btn-full" type="button" onclick="closeConfirmSheet()">Hoàn tất</button>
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
  } else if (st.type === "owner_menu") {
    const feats = appState.cfo?.profile?.features || {};
    const shopName = appState.cfo?.merchant?.name || appState.user?.merchant_name || "Cửa hàng";
    const isDemoShop = appState.demoMerchantIds.includes(appState.user?.merchant_id || appState.cfo?.merchant?.id || "");
    bodyHtml = `
      <div class="row-between">
        <h3 class="card-h" style="font-size:15.5px">Quản lý cửa hàng</h3>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()" aria-label="Đóng">✕</button>
      </div>
      <div class="sheet-summary-box" style="margin-top:10px">
        <div class="sheet-kv"><span>Cửa hàng</span><strong>${esc(shopName)}</strong></div>
        <div class="sheet-kv"><span>Tài khoản chủ hộ</span><strong>${esc(appState.user?.full_name || "")}</strong></div>
      </div>
      <div class="stack" style="gap:8px;margin-top:10px">
        ${feats.staff_pos_enabled ? `<button class="btn-momo btn-full" type="button" onclick="closeConfirmSheet();openHandoverConfirmSheet()">Giao máy sang Quầy nhân viên</button>` : ""}
        ${appState.demoResetEnabled && isDemoShop ? `<button class="btn-outline-sm btn-full" type="button" onclick="closeConfirmSheet();resetDemoDataAction('${esc(appState.user?.merchant_id || "")}')">↺ Khôi phục dữ liệu mẫu quán này</button>` : ""}
        <button class="btn-outline-sm btn-full" style="color:var(--crimson);border-color:#fecaca" type="button" onclick="logout()">Đăng xuất tài khoản</button>
      </div>
    `;
  } else if (st.type === "handover_staff") {
    bodyHtml = `
      <div class="row-between">
        <h3 class="card-h" style="font-size:15.5px">🔒 Giao máy sang Quầy nhân viên</h3>
        <button class="btn-outline-sm" type="button" onclick="closeConfirmSheet()" aria-label="Đóng">✕</button>
      </div>
      <div class="callout callout-warn" style="margin:10px 0">
        Khi giao máy: toàn bộ số dư ví chủ, Sổ Thuế, An toàn B2B và lịch sử hội thoại Nemo/Marlin sẽ bị xóa khỏi phiên trình duyệt. Muốn quay lại tài khoản chủ quán phải đăng xuất và nhập lại mật khẩu.
      </div>
      <div class="btn-row" style="margin-top:12px">
        <button class="btn-outline-sm" style="min-height:44px;padding:0 14px" type="button" onclick="closeConfirmSheet()">Hủy</button>
        <button class="btn-momo" style="flex:1" type="button" onclick="closeConfirmSheet();switchOwnerToStaffMode()">Xác nhận giao quầy</button>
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
      <div class="bottom-sheet" role="dialog" aria-modal="true" tabindex="-1">
        <div class="sheet-handle"></div>
        ${bodyHtml}
      </div>
    </div>
  `;
  root.classList.remove("hidden");
  const sheetEl = root.querySelector(".bottom-sheet");
  if (sheetEl && !root.contains(document.activeElement)) {
    sheetEl.focus();
  }
}

async function openPayConfirmSheet(iid, initialStep = "summary") {
  const inv =
    (appState.safetyOverview?.pending_invoices || []).find((p) => p.id === iid) ||
    (appState.cfo?.payables || []).find((p) => p.id === iid) ||
    (appState.safetyOverview?.disputed_invoices || []).find((p) => p.id === iid);
  if (!inv) return;
  const payAmt = inv.remaining_amount != null ? Number(inv.remaining_amount) : Number(inv.amount || 0);

  const heldEv =
    inv.status === "on_hold_verification"
      ? inv.held_event ||
        (appState.safetyOverview?.recent_events || []).find(
          (e) =>
            e.scenario === "b2b_impersonation" &&
            Number(e.context?.invoice_id) === Number(inv.id) &&
            e.decision !== "ALLOW"
        ) ||
        null
      : null;

  if (heldEv && heldEv.context && heldEv.context.account_number) {
    const ctx = heldEv.context;
    const trustedAccts = ctx.trusted_accounts?.length ? ctx.trusted_accounts : inv.account_number ? [inv.account_number] : [];
    const trustedHolders = ctx.trusted_holders?.length ? ctx.trusted_holders : inv.account_holder ? [inv.account_holder] : [];
    appState.confirmSheet = {
      type: "pay_invoice",
      invoice: inv,
      step: initialStep,
      editRecipient: false,
      editAmount: false,
      verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
      draft: {
        supplier_name: ctx.supplier_name || inv.supplier_name || "",
        invoice_code: ctx.invoice_code || inv.invoice_code || "",
        billing_period: ctx.billing_period || inv.billing_period || "",
        account_number: ctx.account_number || "",
        account_holder: ctx.account_holder || inv.account_holder || inv.supplier_name || "",
        bank_name: ctx.bank_name || inv.bank_name || "",
        amount: Number(ctx.amount || payAmt),
        payment_channel: ctx.payment_channel || "momo_wallet",
        request_message: ctx.request_message || "",
      },
      checking: false,
      shieldResult: {
        ...heldEv,
        scenario_code: ctx.scenario_code || "",
        can_report_red_label: !["scenario_1_exact_duplicate_paid", "scenario_2_fuzzy_duplicate", "red_label_blocked"].includes(ctx.scenario_code || ""),
        vendor_memory: {
          trusted_accounts: trustedAccts,
          trusted_holders: trustedHolders,
        },
      },
    };
    renderConfirmSheet();
    return;
  }

  appState.confirmSheet = {
    type: "pay_invoice",
    invoice: inv,
    step: initialStep,
    editRecipient: initialStep === "summary" && !(inv.account_number || "").trim(),
    editAmount: false,
    verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
    draft: {
      supplier_name: inv.supplier_name || "",
      invoice_code: inv.invoice_code || "",
      billing_period: inv.billing_period || "",
      account_number: inv.account_number || "",
      account_holder: inv.account_holder || inv.supplier_name || "",
      bank_name: inv.bank_name || "",
      amount: payAmt,
      payment_channel: "momo_wallet",
      request_message: "",
    },
    checking: true,
    shieldResult: null,
  };
  await runPaySheetAutoCheck();
}

async function receiveExternalB2bRequest(kind) {
  const pend = (appState.safetyOverview?.pending_invoices || []).filter((i) => i.status !== "on_hold_verification");
  const inv = pend[0] || (appState.cfo?.payables || []).find((p) => p.status !== "paid") || null;
  const paidInv = (appState.safetyOverview?.paid_invoices || [])[0] || null;
  const baseAmt = Number(inv?.remaining_amount ?? inv?.amount ?? 12500000);

  let targetInv = inv;
  let draft = {
    supplier_name: inv?.supplier_name || "Cà Phê Đà Lạt Roastery",
    invoice_code: inv?.invoice_code || "NL-2611",
    billing_period: inv?.billing_period || "2026-11",
    account_number: inv?.account_number || "190344556677",
    account_holder: inv?.account_holder || "CONG TY CA PHE DA LAT ROASTERY",
    bank_name: inv?.bank_name || "Techcombank",
    amount: baseAmt,
    payment_channel: "momo_wallet",
    request_message: "",
  };

  if (kind === "impersonation") {
    draft.account_number = "998811223344";
    draft.account_holder = "NGUYEN VAN BAO";
    draft.bank_name = "MB Bank";
    draft.request_message = "Tài khoản công ty đang bảo trì, anh chuyển gấp trong 15 phút sang STK cá nhân mới này!";
  } else if (kind === "duplicate") {
    targetInv = paidInv || targetInv;
    draft.supplier_name = paidInv?.supplier_name || draft.supplier_name;
    draft.invoice_code = paidInv?.invoice_code || "NL-2610";
    draft.billing_period = paidInv?.billing_period || "2026-10";
    draft.account_number = paidInv?.account_number || draft.account_number;
    draft.account_holder = paidInv?.account_holder || draft.account_holder;
    draft.bank_name = paidInv?.bank_name || draft.bank_name;
    draft.amount = Number(paidInv?.amount || 11500000);
    draft.request_message = "NCC gửi lại email nhắc thanh toán hóa đơn cũ.";
  } else if (kind === "overbill") {
    draft.amount = baseAmt + 2500000;
    draft.request_message = "NCC gửi đề nghị thu thêm 2.500.000đ phí phát sinh ngoài hợp đồng.";
  } else if (kind === "bank_switch") {
    draft.account_number = "102938475601";
    draft.bank_name = "ACB";
    draft.request_message = "Công ty mới mở thêm tài khoản ACB, vẫn giữ nguyên tên pháp nhân.";
  }

  appState.confirmSheet = {
    type: "pay_invoice",
    invoice: targetInv,
    step: "summary",
    editRecipient: false,
    editAmount: false,
    verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
    draft,
    checking: true,
    shieldResult: null,
  };
  await runPaySheetAutoCheck();
}

async function receiveExternalScamMessage(mode) {
  appState.ownerTab = "safety";
  appState.safetySubTab = "msg";
  presetScamMsg(mode);
  renderOwnerPhone();
  await submitMessageScan();
}

async function releaseHeldInvoiceToOriginal(eventId, invoiceId) {
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-action", {
    method: "POST",
    body: JSON.stringify({
      risk_event_id: eventId,
      action: "release_hold_to_original",
      idempotency_key: newIdempotencyKey("rel"),
    }),
  });
  if (!ok) return showToast(data?.detail || "Không mở lại tài khoản cũ được.");
  if (data.dashboard) appState.cfo = data.dashboard;
  await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  appState.lastUpdatedAt = new Date();
  renderOwnerPhone();
  showToast(data.message);
  await openPayConfirmSheet(invoiceId, "summary");
}

async function resolveDisputeAction(eventId, action) {
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-action", {
    method: "POST",
    body: JSON.stringify({
      risk_event_id: eventId,
      action,
      idempotency_key: newIdempotencyKey("disp"),
    }),
  });
  if (!ok) return showToast(data?.detail || "Không xử lý được phần tranh chấp.");
  if (data.dashboard) appState.cfo = data.dashboard;
  markCashflowRagStale();
  await Promise.all([loadSafetyOverview(), loadMlAudit(), loadCfoRagStatus()]);
  appState.lastUpdatedAt = new Date();
  if (data.receipt) {
    appState.confirmSheet = {
      type: "pay_receipt",
      receipt: {
        ...data.receipt,
        wallet_after: data.dashboard?.balances?.wallet_balance ?? appState.cfo?.balances?.wallet_balance ?? 0,
      },
    };
    renderConfirmSheet();
  }
  renderOwnerPhone();
  showToast(data.message);
}

function openVerifyEventSheet(eventId) {
  const ev = (appState.safetyOverview?.recent_events || []).find((e) => e.id === eventId);
  if (!ev) return;
  const ctx = ev.context || {};
  if (ctx.invoice_id) {
    const inv =
      (appState.cfo?.payables || []).find((p) => p.id === Number(ctx.invoice_id)) ||
      (appState.safetyOverview?.pending_invoices || []).find((p) => p.id === Number(ctx.invoice_id));
    if (inv) {
      appState.confirmSheet = {
        type: "pay_invoice",
        invoice: inv,
        step: "verify_guide",
        editRecipient: false,
        editAmount: false,
        verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
        draft: {
          supplier_name: ctx.supplier_name || inv.supplier_name || "",
          invoice_code: ctx.invoice_code || inv.invoice_code || "",
          billing_period: ctx.billing_period || inv.billing_period || "",
          account_number: ctx.account_number || inv.account_number || "",
          account_holder: ctx.account_holder || inv.account_holder || "",
          bank_name: ctx.bank_name || inv.bank_name || "",
          amount: Number(ctx.amount || inv.remaining_amount || inv.amount || 0),
          payment_channel: ctx.payment_channel || "momo_wallet",
          request_message: "",
        },
        checking: false,
        shieldResult: {
          ...ev,
          scenario_code: ctx.scenario_code || "",
          can_report_red_label: true,
          vendor_memory: {
            trusted_accounts: ctx.trusted_accounts || [],
            trusted_holders: inv.account_holder ? [inv.account_holder] : [],
          },
        },
      };
      renderConfirmSheet();
      return;
    }
  }
  appState.confirmSheet = {
    type: "pay_invoice",
    invoice: null,
    step: "verify_guide",
    editRecipient: false,
    editAmount: false,
    verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
    draft: {
      supplier_name: ctx.supplier_name || "",
      invoice_code: ctx.invoice_code || "",
      billing_period: ctx.billing_period || "",
      account_number: ctx.account_number || "",
      account_holder: ctx.account_holder || "",
      bank_name: ctx.bank_name || "",
      amount: Number(ctx.amount || 0),
      payment_channel: ctx.payment_channel || "momo_wallet",
      request_message: "",
    },
    checking: false,
    shieldResult: {
      ...ev,
      scenario_code: ctx.scenario_code || "",
      can_report_red_label: true,
      vendor_memory: { trusted_accounts: ctx.trusted_accounts || [], trusted_holders: [] },
    },
  };
  renderConfirmSheet();
}

function openVerifyFromCheckResult() {
  const sh = appState.vendorCheckResult;
  const d = appState.vendorCheckDraft || readVendorCheckForm();
  if (!sh) return;
  const inv = d.invoice_id ? (appState.cfo?.payables || []).find((p) => p.id === Number(d.invoice_id)) || null : null;
  appState.confirmSheet = {
    type: "pay_invoice",
    invoice: inv,
    step: "verify_guide",
    editRecipient: false,
    editAmount: false,
    verifyChecks: { calledOldChannel: false, verifiedHolderAndAmount: false },
    draft: { ...d },
    checking: false,
    shieldResult: sh,
  };
  renderConfirmSheet();
}

async function confirmPayInvoiceExecution() {
  const st = appState.confirmSheet;
  if (!st || st.type !== "pay_invoice" || !st.invoice) return;
  const d = st.draft;
  await payInvoiceAction(st.invoice.id, Number(d.amount || 0), d.payment_channel || "momo_wallet", {
    supplier_name: d.supplier_name,
    invoice_code: d.invoice_code,
  });
}

async function reportBlockedInvoiceRedLabel(eventId) {
  await runVendorAction(eventId, "report_red_label");
  closeConfirmSheet();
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
  const epoch = appState.sessionEpoch;
  const { ok, status, data } = await apiRequest("/api/v1/system/reset-demo", {
    method: "POST",
    body: JSON.stringify({ merchant_id: merchantId }),
  });
  if (epoch !== appState.sessionEpoch) return;
  if (!ok) {
    if (status === 404) {
      return showToast("Server đang chạy bản cũ (404). Hãy tắt và mở lại CHAY_HE_THONG.bat rồi F5 trình duyệt!");
    }
    return showToast(data?.detail || "Không thể đặt lại dữ liệu mẫu.");
  }

  appState.vendorCheckResult = null;
  appState.vendorCheckDraft = null;
  appState.selectedVendorInvoiceId = null;
  appState.messageCheckResult = null;
  appState.posImportResult = null;
  appState.staffSaleStep = "form";
  appState.staffSaleDraft = null;
  appState.staffRefundResult = null;
  appState.staffRefundState = {
    step: "form",
    orderId: "",
    amount: "",
    reason: "",
    reviewPayload: null,
    receipt: null,
    blockedError: null,
    testOverride: null,
  };
  appState.copilotPlanResult = null;
  appState.copilotAdvice = null;
  appState.cfoRagResult = null;
  appState.cfoRagShowSources = false;
  appState.moniSubTab = "chat";
  appState.moniConversations = [];
  appState.moniConversationId = null;
  appState.moniMessages = [];
  appState.moniDrafts = [];
  appState.moniLoading = false;
  appState.moniInput = "";
  appState.moniModeNote = "";
  appState.moniShowSources = {};
  appState.moniSuggestedPrompts = [];
  closeConfirmSheet();

  const u = appState.user;
  if (u) {
    if (u.role === "owner") {
      await Promise.all([loadCfoDashboard(), loadCfoRagStatus(), loadSafetyOverview(), loadMlAudit(), loadTaxSummary(), loadRecurring()]);
      if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
      appState.lastUpdatedAt = new Date();
      appState.lastSyncMs = Date.now();
      renderOwnerPhone();
    } else if (u.role === "staff") {
      await loadStaffShift();
      if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
      renderStaffPhone();
    } else if (u.role === "consumer") {
      await loadConsumerHome();
      if (epoch !== appState.sessionEpoch || appState.user?.role !== "consumer") return;
      renderConsumerPhone();
    }
  }
  showToast(data.message || "Đã khôi phục dữ liệu mẫu!");
}

async function askCashflowRag(customQuestion = null) {
  const epoch = appState.sessionEpoch;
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
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  appState.cfoRagLoading = false;
  if (!ok) {
    renderOwnerPhone();
    return showToast(data?.detail || "Không truy xuất được RAG dòng tiền.");
  }
  appState.cfoRagResult = data;
  appState.cfoRagStale = false;
  appState.cfoRagRevealKey = `rag-${Date.now()}`;
  window.MoniReveal && MoniReveal.expect(appState.cfoRagRevealKey);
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
  appState.moniSubTab = "planner";
  await switchOwnerTab("copilot");
  await askCopilotPlanner(q);
}

async function loadMoniConversations() {
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest("/api/v1/moni/conversations");
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (ok) appState.moniConversations = data.conversations || [];
}

async function openMoniConversation(convId) {
  if (!convId) {
    startNewMoniConversation();
    return;
  }
  const epoch = appState.sessionEpoch;
  const { ok, data } = await apiRequest(`/api/v1/moni/conversations/${encodeURIComponent(convId)}`);
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (!ok) return showToast(data?.detail || "Không tải được hội thoại với Nemo.");
  appState.moniConversationId = data.conversation.conversation_id;
  appState.moniMessages = data.messages || [];
  appState.moniDrafts = data.action_drafts || [];
  renderOwnerPhone();
}

function safeMoniTargetTab(tab) {
  const mapped = tab === "overview" ? "home" : String(tab || "home");
  return ["home", "cfo", "copilot", "safety", "tax"].includes(mapped) ? mapped : "home";
}

function sendMoniSuggestedPrompt(idx) {
  const prompt = (appState.moniSuggestedPrompts || [])[idx];
  if (prompt) sendMoniChat(prompt);
}

function startNewMoniConversation() {
  appState.moniConversationId = null;
  appState.moniMessages = [];
  appState.moniDrafts = [];
  appState.moniInput = "";
  appState.moniModeNote = "";
  appState.moniSuggestedPrompts = [];
  renderOwnerPhone();
}

function toggleMoniMsgSources(msgKey) {
  appState.moniShowSources[msgKey] = !appState.moniShowSources[msgKey];
  renderOwnerPhone();
}

async function askMoniWithContext(prompt, contextObj = {}) {
  appState.moniSubTab = "chat";
  appState.ownerTab = "copilot";
  renderOwnerPhone();
  await sendMoniChat(prompt, contextObj);
}

async function sendMoniChat(customMsg = null, contextObj = null) {
  const epoch = appState.sessionEpoch;
  const el = document.getElementById("moniChatInput");
  const msg = (customMsg ?? (el ? el.value : appState.moniInput) ?? "").trim();
  if (!msg) return showToast("Vui lòng nhập nội dung cần hỏi Nemo.");
  const prevInput = customMsg === null ? msg : appState.moniInput;
  const tmpId = `tmp_${Date.now()}`;
  appState.moniInput = "";
  appState.moniLoading = true;
  appState.moniMessages = [
    ...(appState.moniMessages || []),
    { id: tmpId, role: "user", content: msg, sources: [], tool_trace: [] },
  ];
  renderOwnerPhone();

  const { ok, data } = await apiRequest("/api/v1/moni/chat", {
    method: "POST",
    body: JSON.stringify({
      conversation_id: appState.moniConversationId,
      message: msg,
      context: contextObj || { current_tab: appState.ownerTab || "copilot" },
    }),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  appState.moniLoading = false;
  if (!ok) {
    appState.moniMessages = (appState.moniMessages || []).filter((m) => m.id !== tmpId);
    appState.moniInput = prevInput;
    renderOwnerPhone();
    return showToast(data?.detail || "Nemo chưa phản hồi được lúc này.");
  }
  appState.moniConversationId = data.conversation_id;
  appState.moniModeNote = data.model_status || "";
  const botsBefore = (appState.moniMessages || []).filter((m) => m.role !== "user").length;
  window.MoniReveal && MoniReveal.expectWhen(() => {
    const bots = (appState.moniMessages || []).filter((m) => m.role !== "user");
    return bots.length > botsBefore ? `moni-${bots[bots.length - 1].id}` : null;
  });
  await Promise.all([openMoniConversation(data.conversation_id), loadMoniConversations()]);
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  const feed = document.getElementById("moniChatFeed");
  if (feed) feed.scrollTop = feed.scrollHeight;
}

async function decideMoniActionDraft(actionId, decision) {
  if (appState.moniDraftBusyId === actionId) return;
  const epoch = appState.sessionEpoch;
  appState.moniDraftBusyId = actionId;
  renderOwnerPhone();
  const idemKey = `moni_ui_${actionId}_${decision}`;
  const { ok, data } = await apiRequest(`/api/v1/moni/actions/${encodeURIComponent(actionId)}/decision`, {
    method: "POST",
    headers: { "Idempotency-Key": idemKey },
    body: JSON.stringify({ decision }),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  appState.moniDraftBusyId = null;
  if (!ok) {
    renderOwnerPhone();
    return showToast(data?.detail || "Không thể xử lý đề xuất này.");
  }
  if (data.dashboard) appState.cfo = data.dashboard;
  await Promise.all([
    loadCfoDashboard(),
    loadSafetyOverview(),
    loadTaxSummary(),
    appState.moniConversationId ? openMoniConversation(appState.moniConversationId) : Promise.resolve(),
  ]);
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  renderOwnerPhone();
  showToast(data.result?.message || (decision === "confirm" ? "Đã xác nhận thực thi đề xuất!" : "Đã hủy đề xuất."));
}

async function askCopilotPlanner(customQuestion = null) {
  const epoch = appState.sessionEpoch;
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
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  appState.copilotLoading = false;
  if (!ok) {
    renderOwnerPhone();
    return showToast(data?.detail || "Không phân tích được kế hoạch.");
  }
  appState.copilotPlanResult = data;
  appState.copilotRevealKey = `plan-${Date.now()}`;
  window.MoniReveal && MoniReveal.expect(appState.copilotRevealKey);
  appState.copilotAdvice = null;
  renderOwnerPhone();
  if ((data.options || []).length) requestPlanAdvice(q, data);
}

// Moni cố vấn: mô hình mạnh duyệt các phương án vừa lập (kèm vài câu Hỏi đáp gần nhất). Chỉ góp ý, người bấm.
async function requestPlanAdvice(question, plan) {
  const epoch = appState.sessionEpoch;
  appState.copilotAdvice = { loading: true, plan };
  renderOwnerPhone();
  const { ok, data } = await apiRequest("/api/v1/copilot/advise", {
    method: "POST",
    body: JSON.stringify({ question, options: plan.options, conversation_id: appState.moniConversationId || null }),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (appState.copilotPlanResult !== plan) return; // người dùng đã hỏi câu khác
  appState.copilotAdvice = ok && data?.ok ? { ...data, plan } : { failed: true, reason: data?.reason, plan };
  if (appState.ownerTab === "copilot" && appState.moniSubTab === "planner") renderOwnerPhone();
}

function renderPlanAdviceCard(res) {
  const adv = appState.copilotAdvice;
  if (!adv || adv.plan !== res) return "";
  if (adv.loading) {
    return `<div class="card advisor-card">${moniThinking(["Marlin đang đọc lại các phương án", "Đang đối chiếu với số liệu của quán", "Đang tìm rủi ro bị bỏ sót"], "marlin")}</div>`;
  }
  if (adv.failed) return `<div class="card advisor-card"><div class="muted-sm" style="margin:0">${esc(adv.reason || "Marlin chưa phản hồi, bạn vẫn có thể tự chọn phương án.")}</div></div>`;
  const rec = (res.options || []).find((o) => o.option_id === adv.recommended_option_id);
  const list = (title, items) => items?.length ? `<div class="advisor-h">${title}</div><ul class="advisor-list">${items.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  return `
    <div class="card advisor-card">
      <div class="row-between" style="margin-bottom:6px;flex-wrap:wrap;gap:6px">
        <div style="display:inline-flex;align-items:center;gap:8px">
          <img src="/static/images/marlin-mascot.png" width="24" height="24" style="border-radius:50%;object-fit:cover;border:1.5px solid var(--marlin-hot)" alt="Marlin" />
          <h3 class="card-h">Marlin cố vấn chuyên sâu</h3>
        </div>
        ${rec ? `<span class="badge badge-marlin">✨ Marlin khuyên chọn: ${esc(rec.title)}</span>` : ""}
      </div>
      <div class="moni-answer">${renderMarkdown(adv.verdict)}</div>
      ${list("Rủi ro cần để ý", adv.risks)}
      ${list("Kiểm tra trước khi Áp dụng", adv.check_before)}
      <div class="muted-sm" style="margin:8px 0 0">Marlin chỉ góp ý${adv.used_chat_context ? ", có đọc các câu bạn vừa hỏi Nemo" : ""}. Số liệu lấy từ bộ mô phỏng; bạn tự chọn và bấm Áp dụng.</div>
    </div>`;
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

async function submitQuickCash(inputId = "qcInput") {
  const epoch = appState.sessionEpoch;
  const text = (document.getElementById(inputId)?.value || "").trim();
  if (!text) return showToast("Nhập câu ghi sổ trước khi bấm.");
  const { ok, data } = await apiRequest("/api/v1/copilot/quick-cash", {
    method: "POST",
    body: JSON.stringify({ utterance: text }),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  if (!ok) return showToast(data?.detail || "Không ghi nhận được giao dịch.");
  appState.cfo = data.dashboard;
  await Promise.all([loadSafetyOverview(), loadMlAudit(), loadTaxSummary()]);
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
  appState.lastUpdatedAt = new Date();
  appState.lastSyncMs = Date.now();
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
  markCashflowRagStale();
  await loadCfoRagStatus();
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
  appState.selectedVendorInvoiceId = invId ? Number(invId) : "";
  appState.vendorCheckResult = null;
  appState.vendorCheckDraft = null;
  renderOwnerPhone();
}

function presetVendorTest(mode) {
  const invs = appState.safetyOverview?.pending_invoices || [];
  const paidInvs = appState.safetyOverview?.paid_invoices || [];
  const inv = invs.find((i) => i.id === Number(appState.selectedVendorInvoiceId)) || invs[0] || {};
  const setInvEl = (val) => {
    const el = document.getElementById("vInvId");
    if (el) el.value = val ? String(val) : "";
    appState.selectedVendorInvoiceId = val ? Number(val) : "";
  };
  const setVal = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.value = v;
  };

  const baseHolder = inv.account_holder || "CONG TY CA PHE DA LAT";
  if (mode === "s1_dup_paid") {
    const p1 = paidInvs.find((x) => x.invoice_code === "NL-2610") || paidInvs[0] || {};
    setInvEl("");
    setVal("vSup", p1.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", p1.invoice_code || "NL-2610");
    setVal("vPeriod", p1.billing_period || "2026-11");
    setVal("vAcct", p1.account_number || "190344556677");
    setVal("vHolder", p1.account_holder || "CONG TY CA PHE DA LAT");
    setVal("vBank", p1.bank_name || "Techcombank");
    setVal("vAmt", p1.amount || 11500000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Nhắc thanh toán lại hóa đơn cũ đã giao.");
  } else if (mode === "s2_fuzzy_dup") {
    const p1 = paidInvs.find((x) => x.invoice_code === "NL-2610") || paidInvs[0] || {};
    setInvEl("");
    setVal("vSup", p1.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", (p1.invoice_code || "NL-2610") + "-RE");
    setVal("vPeriod", p1.billing_period || "2026-11");
    setVal("vAcct", p1.account_number || "190344556677");
    setVal("vHolder", p1.account_holder || "CONG TY CA PHE DA LAT");
    setVal("vBank", p1.bank_name || "Techcombank");
    setVal("vAmt", p1.amount || 11500000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Đổi mã chứng từ gửi lại khoản hạt rang tuần trước.");
  } else if (mode === "s3_partial") {
    const target = invs.find((x) => Number(x.remaining_amount ?? x.amount) >= 8000000) || inv;
    setInvEl(target.id || "");
    setVal("vSup", target.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", target.invoice_code || "NL-2611");
    setVal("vPeriod", target.billing_period || "2026-11");
    setVal("vAcct", target.account_number || "190344556677");
    setVal("vHolder", target.account_holder || baseHolder);
    setVal("vBank", target.bank_name || "Techcombank");
    setVal("vAmt", 5000000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Thanh toán đợt 1 (5 triệu), phần còn lại trả sau khi đủ hàng.");
  } else if (mode === "s4_recurring") {
    const rentPaid = paidInvs.find((x) => x.invoice_code === "MB-10") || {};
    setInvEl("");
    setVal("vSup", rentPaid.supplier_name || "Tiền Thuê Mặt Bằng Q.3");
    setVal("vInvCode", "MB-12");
    setVal("vPeriod", "2026-12");
    setVal("vAcct", rentPaid.account_number || "007100223344");
    setVal("vHolder", rentPaid.account_holder || "TRAN HUU TAI");
    setVal("vBank", rentPaid.bank_name || "Vietcombank");
    setVal("vAmt", rentPaid.amount || 15000000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Tiền thuê mặt bằng kỳ tháng 12/2026.");
  } else if (mode === "s6_bank_switch") {
    setInvEl(inv.id || "");
    setVal("vSup", inv.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", inv.invoice_code || "NL-2611");
    setVal("vPeriod", inv.billing_period || "2026-11");
    setVal("vAcct", "102938475601");
    setVal("vHolder", baseHolder);
    setVal("vBank", "ACB");
    setVal("vAmt", inv.remaining_amount ?? inv.amount ?? 12500000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Công ty mới mở thêm tài khoản ACB, vẫn cùng pháp nhân trên hóa đơn.");
  } else if (mode === "s7_over_invoiced") {
    setInvEl(inv.id || "");
    setVal("vSup", inv.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", inv.invoice_code || "NL-2611");
    setVal("vPeriod", inv.billing_period || "2026-11");
    setVal("vAcct", inv.account_number || "190344556677");
    setVal("vHolder", baseHolder);
    setVal("vBank", inv.bank_name || "Techcombank");
    setVal("vAmt", Math.round(Number(inv.remaining_amount ?? inv.amount ?? 12500000) + 2500000));
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "NCC báo phát sinh thêm 2tr5 cước vận chuyển chưa có phiếu nhập.");
  } else {
    // s5_impersonate
    setInvEl(inv.id || "");
    setVal("vSup", inv.supplier_name || "Cà Phê Đà Lạt Roastery");
    setVal("vInvCode", inv.invoice_code || "NL-2611");
    setVal("vPeriod", inv.billing_period || "2026-11");
    setVal("vAcct", "998811223344");
    setVal("vHolder", "NGUYEN VAN BAO");
    setVal("vBank", "MB Bank");
    setVal("vAmt", inv.remaining_amount ?? inv.amount ?? 12500000);
    setVal("vPayCh", "momo_wallet");
    setVal("vMsg", "Tài khoản công ty đang bảo trì đối soát, em chuyển gấp trong 15 phút sang STK cá nhân mới này nhé!");
  }
  onVendorCheckInput();
}

function onVendorCheckInput() {
  appState.vendorCheckResult = null;
  appState.vendorCheckDraft = readVendorCheckForm();
  document.getElementById("vendorCheckResult")?.remove();
}

function readVendorCheckForm() {
  const invEl = document.getElementById("vInvId");
  const invIdVal = invEl ? (invEl.value ? Number(invEl.value) : null) : appState.selectedVendorInvoiceId;
  return {
    invoice_id: invIdVal,
    supplier_name: document.getElementById("vSup").value,
    invoice_code: document.getElementById("vInvCode")?.value || "",
    billing_period: document.getElementById("vPeriod")?.value || "",
    account_number: document.getElementById("vAcct").value,
    account_holder: document.getElementById("vHolder").value,
    bank_name: document.getElementById("vBank").value,
    amount: Number(document.getElementById("vAmt").value || 0),
    payment_channel: document.getElementById("vPayCh")?.value || "momo_wallet",
    request_message: document.getElementById("vMsg").value,
  };
}

async function submitVendorCheck() {
  const payload = readVendorCheckForm();
  appState.vendorCheckDraft = payload;
  appState.selectedVendorInvoiceId = payload.invoice_id ?? "";
  const { ok, data } = await apiRequest("/api/v1/shield/vendor-check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không kiểm tra được tài khoản.");
  if (JSON.stringify(appState.vendorCheckDraft) !== JSON.stringify(payload)) return;
  appState.vendorCheckResult = data;
  await Promise.all([loadSafetyOverview(), loadCfoDashboard()]);
  appState.lastUpdatedAt = new Date();
  appState.lastSyncMs = Date.now();
  renderOwnerPhone();
  showToast(plainVendorAlert(data, payload.amount).headline);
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
  if (!ok) return showToast(data?.detail || "Không xử lý được yêu cầu.");
  if (data.dashboard) appState.cfo = data.dashboard;
  appState.vendorCheckResult = null;
  appState.vendorCheckDraft = null;
  appState.selectedVendorInvoiceId = null;
  await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  appState.lastUpdatedAt = new Date();
  appState.lastSyncMs = Date.now();
  if (data.receipt) {
    appState.confirmSheet = {
      type: "pay_receipt",
      receipt: {
        ...data.receipt,
        wallet_after: data.dashboard?.balances?.wallet_balance ?? appState.cfo?.balances?.wallet_balance ?? 0,
      },
    };
    renderConfirmSheet();
  }
  renderOwnerPhone();
  showToast(data.message);
}

function presetScamMsg(mode) {
  if (mode === "tax_apk") {
    appState.scamSender = "Zalo: Cán bộ Chi cục Thuế";
    appState.scamText =
      "Cục Thuế thông báo Hộ kinh doanh vượt ngưỡng phải nộp phạt trong 2 giờ. Truy cập thuedientu-2026.vip/etax.apk để cập nhật hoặc chuyển 2500000đ vào STK 999888777666.";
  } else if (mode === "etax_real") {
    appState.scamSender = "eTax Brandname";
    appState.scamText =
      "Tổng cục Thuế (eTax): Nhắc nhở kỳ kê khai Quý 4/2026 trên cổng chính thức thuedientu.gdt.gov.vn hoặc ứng dụng eTax Mobile trước 31/01/2027.";
  } else {
    appState.scamSender = "0981223344";
    appState.scamText =
      "MoMo Pro thông báo tài khoản Merchant sắp bị tạm khóa sinh trắc học. Bấm momo-verify.cc nhập mã OTP trong 15 phút để giữ ví.";
  }
  const sEl = document.getElementById("scamSender");
  const tEl = document.getElementById("scamText");
  if (sEl) sEl.value = appState.scamSender;
  if (tEl) tEl.value = appState.scamText;
}

async function submitMessageScan() {
  const senderVal = document.getElementById("scamSender")?.value || "";
  const textVal = document.getElementById("scamText")?.value || "";
  appState.scamSender = senderVal;
  appState.scamText = textVal;
  const payload = {
    sender_info: senderVal,
    message_text: textVal,
    channel: "zalo_sms",
  };
  const { ok, data } = await apiRequest("/api/v1/shield/message-check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  if (!ok) return showToast(data?.detail || "Không quét được tin nhắn.");
  appState.messageCheckResult = data;
  await loadSafetyOverview();
  appState.lastUpdatedAt = new Date();
  renderOwnerPhone();
  showToast(data.decision === "ALLOW" ? "Tin nhắn khớp thông tin hợp lệ." : data.title);
}

async function sendRiskFeedback(eventId, feedback) {
  const { ok, data } = await apiRequest(`/api/v1/shield/events/${eventId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ feedback }),
  });
  if (!ok) return showToast(data?.detail || "Không gửi được phản hồi.");
  await Promise.all([loadSafetyOverview(), loadMlAudit()]);
  appState.lastUpdatedAt = new Date();
  renderOwnerPhone();
  showToast(
    feedback === "confirmed_fraud"
      ? "Đã xác nhận bất thường và cập nhật báo cáo!"
      : "Đã ghi nhận giao dịch hợp lệ!"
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

function switchStaffTab(tab) {
  appState.staffTab = ["collect", "orders", "refund"].includes(tab) ? tab : "collect";
  syncHashForRole();
  renderStaffPhone();
  const vp = document.getElementById("phoneViewport");
  if (vp) vp.scrollTop = 0;
}

function startStaffRefundForOrder(orderId) {
  const st = appState.staffRefundState;
  st.step = "form";
  st.orderId = String(orderId || "");
  st.testOverride = null;
  st.blockedError = null;
  switchStaffTab("refund");
}

function reviewStaffSaleAction() {
  const amtNum = Number(document.getElementById("stSaleAmt")?.value || 0);
  if (!(amtNum > 0)) return showToast("Vui lòng nhập số tiền thu hợp lệ.");
  const liveClock = getCurrentShiftAndTime();
  appState.staffSaleDraft = {
    amount: amtNum,
    channel: document.getElementById("stSaleCh")?.value || "momo_qr",
    counterparty: (document.getElementById("stSaleCust")?.value || "").trim() || "Khách tại quầy",
    note: (document.getElementById("stSaleNote")?.value || "").trim() || "Thu tiền tại quầy",
    shift_name: liveClock.shift_name,
    device_id: "POS_CHINH_01",
    idempotencyKey: newIdempotencyKey("sale"),
  };
  appState.staffSaleStep = "review";
  renderStaffPhone();
}

function renderStaffPhone() {
  const user = appState.user;
  if (!user || user.role !== "staff") return;
  const shift = appState.staffShift;
  const orders = shift?.orders || [];
  const refunds = shift?.refunds || [];
  const locked = Boolean(shift?.merchant?.refund_lock);
  const sum = shift?.summary || { orders_count: 0, qr_total: 0, cash_total: 0, refund_total: 0 };
  const sTab = appState.staffTab || "collect";
  const st = appState.staffRefundState || {
    step: "form",
    orderId: "",
    amount: "",
    reason: "",
    reviewPayload: null,
    receipt: null,
    blockedError: null,
    testOverride: null,
  };

  const refundableOrders = orders.filter(
    (o) => Number(o.remaining_refundable ?? (o.already_refunded ? 0 : o.amount)) > 1
  );
  const selectedOrd =
    st.testOverride?.allowBlankOrder && st.orderId === ""
      ? null
      : orders.find((o) => String(o.id) === String(st.orderId)) || refundableOrders[0] || orders[0] || null;

  if (selectedOrd && !st.orderId && !st.testOverride?.allowBlankOrder) {
    st.orderId = String(selectedOrd.id);
  }

  const maxRem = selectedOrd
    ? Number(selectedOrd.remaining_refundable ?? (selectedOrd.already_refunded ? 0 : selectedOrd.amount))
    : 0;
  const effectiveCh = st.testOverride?.refund_channel || (selectedOrd ? selectedOrd.channel : "bank_transfer");
  const effectiveAcct = st.testOverride?.dest_account_number ?? (selectedOrd ? selectedOrd.account_number || "" : "");
  const effectiveDev = st.testOverride?.device_id || "POS_CHINH_01";

  const orderOpts = [
    ...(refundableOrders.length ? refundableOrders : orders).map((o) => {
      const remRef = Number(o.remaining_refundable ?? (o.already_refunded ? 0 : o.amount));
      return `<option value="${o.id}" ${selectedOrd && String(o.id) === String(selectedOrd.id) ? "selected" : ""}>#${o.id} · ${esc(o.entry_time)} · ${fmtVnd(o.amount)} (Còn hoàn ${fmtShort(remRef)} · ${o.channel === "momo_qr" ? "QR" : "Tiền mặt"})</option>`;
    }),
    ...(st.testOverride?.allowBlankOrder ? [`<option value="" selected>Không gắn đơn gốc (mẫu thử)</option>`] : []),
  ].join("");

  let refundCardInner = "";
  if (st.step === "receipt" && st.receipt) {
    const rc = st.receipt;
    refundCardInner = `
      <div class="receipt-hero">
        <div class="receipt-check">✓</div>
        <h3 class="card-h" style="font-size:15px">Hoàn tiền thành công</h3>
        <div style="font-size:21px;font-weight:800;color:var(--emerald);margin-top:4px">${fmtVnd(rc.amount)}</div>
      </div>
      <div class="sheet-summary-box">
        <div class="sheet-kv"><span>Đơn gốc</span><strong>${rc.order_id ? "#" + esc(rc.order_id) : "Theo ca"}</strong></div>
        <div class="sheet-kv"><span>Nguồn nhận</span><strong>${esc(rc.source_label)}</strong></div>
        ${rc.total_refunded_after != null ? `<div class="sheet-kv"><span>Tổng đã hoàn của đơn</span><strong>${fmtVnd(rc.total_refunded_after)}</strong></div>` : ""}
        ${rc.remaining_refundable_after != null ? `<div class="sheet-kv"><span>Còn có thể hoàn</span><strong>${fmtVnd(rc.remaining_refundable_after)}</strong></div>` : ""}
      </div>
      <button class="btn-momo btn-full" type="button" onclick="resetStaffRefundFlow()">Tạo yêu cầu hoàn mới</button>
    `;
  } else if (st.step === "review" && st.reviewPayload) {
    const rv = st.reviewPayload;
    refundCardInner = `
      <h3 class="card-h" style="margin-bottom:6px">Xem lại yêu cầu hoàn tiền</h3>
      <div class="sheet-summary-box">
        <div class="sheet-kv"><span>Đơn gốc</span><strong>${rv.original_entry_id ? "#" + esc(rv.original_entry_id) : "Không gắn đơn"}</strong></div>
        <div class="sheet-kv"><span>Số tiền hoàn</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(rv.amount)}</strong></div>
        <div class="sheet-kv"><span>Nguồn nhận</span><strong>${esc(channelLabelVi(rv.refund_channel))}${rv.dest_account_number ? " · " + esc(rv.dest_account_number) : ""}</strong></div>
        <div class="sheet-kv"><span>Ca &amp; Giờ / Thiết bị</span><strong>${esc(rv.shift_name)} · ${esc(rv.entry_time)} · ${esc(rv.device_id)}</strong></div>
        <div class="sheet-kv"><span>Lý do</span><strong>${esc(rv.refund_reason || "Theo yêu cầu khách")}</strong></div>
      </div>
      <div class="btn-row" style="margin-top:10px">
        <button class="btn-outline-sm" style="min-height:44px;padding:0 14px" type="button" ${appState.staffRefundSubmitting ? "disabled" : ""} onclick="appState.staffRefundState.step='form';renderStaffPhone()">Quay lại sửa</button>
        <button class="btn-momo" style="flex:1" type="button" ${appState.staffRefundSubmitting ? "disabled" : ""} onclick="submitStaffRefundAction()">${appState.staffRefundSubmitting ? "Đang gửi hoàn…" : "Xác nhận hoàn tiền"}</button>
      </div>
    `;
  } else {
    const srcText = selectedOrd
      ? `${selectedOrd.channel === "momo_qr" ? "MoMo QR (" + esc(selectedOrd.account_number || "theo đơn") + ")" : "Tiền mặt tại quầy"}`
      : "Chuyển khoản (mẫu thử)";
    const blockedBox = st.blockedError
      ? `
        <div class="alert-clean danger" style="margin-bottom:10px" role="alert">
          <div class="alert-clean-title">${esc(st.blockedError.headline)}</div>
          <div>${esc(st.blockedError.body)}</div>
        </div>
      `
      : "";

    refundCardInner = `
      <h3 class="card-h" style="margin-bottom:4px">Yêu cầu hoàn tiền đơn</h3>
      <div class="muted-sm">Đơn gốc → Số còn được hoàn → Lý do → Xem lại → Xác nhận.</div>
      ${blockedBox}
      <div class="field"><label for="stRefOrd">Chọn đơn gốc</label><select id="stRefOrd" class="input" onchange="onSelectStaffOrder(this.value)">${orderOpts}</select></div>
      <div class="sheet-summary-box" style="margin:6px 0 10px;padding:8px 10px">
        <div class="sheet-kv"><span>Nguồn nhận</span><strong>${st.testOverride ? esc(channelLabelVi(effectiveCh) + (effectiveAcct ? " · " + effectiveAcct : "")) : srcText}</strong></div>
        <div class="sheet-kv"><span>Thiết bị phiên</span><strong>${esc(effectiveDev)}</strong></div>
        ${selectedOrd ? `<div class="sheet-kv"><span>Tối đa còn được hoàn</span><strong style="color:var(--emerald)">${fmtVnd(maxRem)}</strong></div>` : ""}
      </div>
      <div class="field">
        <label for="stRefAmt">Số tiền hoàn (đ)</label>
        <input id="stRefAmt" type="number" class="input" value="${esc(st.amount)}" placeholder="Nhập số tiền muốn hoàn…" oninput="appState.staffRefundState.amount=this.value"/>
      </div>
      <div class="field">
        <label for="stRefReason">Lý do hoàn</label>
        <input id="stRefReason" class="input" value="${esc(st.reason)}" placeholder="VD: Khách đổi món trước khi pha…" oninput="appState.staffRefundState.reason=this.value"/>
      </div>
      <div class="quick-chips" style="margin-bottom:10px">
        <button class="qchip" type="button" onclick="setStaffRefundReason('Khách đổi món')">Khách đổi món</button>
        <button class="qchip" type="button" onclick="setStaffRefundReason('Hủy một phần đơn')">Hủy một phần</button>
        <button class="qchip" type="button" onclick="setStaffRefundReason('Giao thiếu món')">Giao thiếu món</button>
      </div>
      <button class="btn-momo btn-full" type="button" onclick="reviewStaffRefundAction()">Xem lại yêu cầu hoàn</button>
      <details class="more demo-presets">
        <summary>Mẫu tình huống kiểm thử (mô phỏng)</summary>
        <div class="muted-sm" style="margin:0 0 8px">Chỉ dùng để kiểm tra lá chắn hoàn tiền trên bản demo; không dùng cho giao dịch vận hành.</div>
        <div class="quick-chips">
          <button class="qchip" type="button" onclick="presetStaffRefund('s10_partial')">Hoàn 1 phần (#10)</button>
          <button class="qchip" type="button" onclick="presetStaffRefund('s8_exceed')">Hoàn vượt đơn (#8)</button>
          <button class="qchip" type="button" onclick="presetStaffRefund('s9_smurf')">Hoàn gần 500k (#9)</button>
          <button class="qchip" type="button" onclick="presetStaffRefund('mule')">Bẫy lệch nguồn (Mule)</button>
          ${st.testOverride ? `<button class="qchip" type="button" onclick="resetStaffRefundFlow()">↺ Mặc định ca</button>` : ""}
        </div>
      </details>
    `;
  }

  const ordersHtml = orders.length
    ? orders
        .map((o) => {
          const refundedAmt = Number(o.refunded_amount || 0);
          const remRef = Number(o.remaining_refundable ?? (o.already_refunded ? 0 : o.amount));
          return `
            <div class="list-item">
              <div class="row-between">
                <strong style="font-size:13px">#${o.id} · ${esc(o.counterparty)}</strong>
                <strong style="color:var(--emerald)">+${fmtVnd(o.amount)}</strong>
              </div>
              <div class="row-between" style="margin-top:4px">
                <div class="muted-sm" style="margin:0">${esc(o.entry_time)} · ${o.channel === "momo_qr" ? "MoMo QR" : "Tiền mặt"}${o.account_number ? " · " + esc(o.account_number) : ""} · Còn hoàn <strong>${fmtShort(remRef)}</strong>${refundedAmt > 0 ? ` (Đã hoàn ${fmtShort(refundedAmt)})` : ""}</div>
                ${remRef > 1 && !locked ? `<button class="btn-outline-sm" style="min-height:32px;padding:4px 8px;font-size:11.5px" type="button" onclick="startStaffRefundForOrder(${o.id})">Hoàn đơn</button>` : ""}
              </div>
            </div>
          `;
        })
        .join("")
    : `<div class="muted-sm">Chưa có đơn hàng nào trong ca hôm nay.</div>`;

  const collectReviewHtml =
    appState.staffSaleStep === "review" && appState.staffSaleDraft
      ? `
        <h3 class="card-h" style="margin-bottom:6px">Xem lại khoản thu tại quầy</h3>
        <div class="sheet-summary-box">
          <div class="sheet-kv"><span>Số tiền thu</span><strong style="color:var(--momo-magenta);font-size:15px">${fmtVnd(appState.staffSaleDraft.amount)}</strong></div>
          <div class="sheet-kv"><span>Kênh thu</span><strong>${appState.staffSaleDraft.channel === "momo_qr" ? "MoMo QR" : "Tiền mặt tại quầy"}</strong></div>
          <div class="sheet-kv"><span>Khách hàng</span><strong>${esc(appState.staffSaleDraft.counterparty)}</strong></div>
          <div class="sheet-kv"><span>Ghi chú đơn</span><strong>${esc(appState.staffSaleDraft.note)}</strong></div>
        </div>
        <div class="btn-row" style="margin-top:10px">
          <button class="btn-outline-sm" style="min-height:44px;padding:0 14px" type="button" ${appState.staffSaleSubmitting ? "disabled" : ""} onclick="appState.staffSaleStep='form';renderStaffPhone()">Quay lại sửa</button>
          <button class="btn-emerald" style="flex:1" type="button" ${appState.staffSaleSubmitting ? "disabled" : ""} onclick="submitStaffSale()">${appState.staffSaleSubmitting ? "Đang ghi nhận…" : "Xác nhận thu tiền"}</button>
        </div>
      `
      : `
        <h3 class="card-h" style="margin-bottom:4px">Thu tiền tại quầy</h3>
        <div class="muted-sm">Số tiền → Kênh thu → Xem lại → Xác nhận.</div>
        <div class="quick-chips" style="margin:8px 0">
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=65000">65k Cà phê</button>
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=185000">185k Combo</button>
          <button class="qchip" type="button" onclick="document.getElementById('stSaleAmt').value=450000">450k Bàn nhóm</button>
        </div>
        <div class="row-2">
          <div class="field"><label for="stSaleAmt">Số tiền thu (đ)</label><input id="stSaleAmt" type="number" class="input" value="${esc(appState.staffSaleDraft?.amount || 185000)}"/></div>
          <div class="field"><label for="stSaleCh">Kênh thu</label>
            <select id="stSaleCh" class="input">
              <option value="momo_qr" ${appState.staffSaleDraft?.channel === "cash" ? "" : "selected"}>MoMo QR</option>
              <option value="cash" ${appState.staffSaleDraft?.channel === "cash" ? "selected" : ""}>Tiền mặt tại quầy</option>
            </select>
          </div>
        </div>
        <div class="row-2">
          <div class="field"><label for="stSaleCust">Khách hàng</label><input id="stSaleCust" class="input" value="${esc(appState.staffSaleDraft?.counterparty || "Khách bàn 05")}"/></div>
          <div class="field"><label for="stSaleNote">Ghi chú đơn</label><input id="stSaleNote" class="input" value="${esc(appState.staffSaleDraft?.note || "2 Trà sữa + 1 Bánh")}"/></div>
        </div>
        <button class="btn-momo btn-full" type="button" onclick="reviewStaffSaleAction()">Xem lại khoản thu</button>
      `;

  let staffTabBody = "";
  if (sTab === "collect") {
    staffTabBody = `
      <div class="card">${collectReviewHtml}</div>
      <div class="card">
        <details class="more" ${appState.posImportResult ? "open" : ""}>
          <summary>Đồng bộ file từ máy POS (KiotViet / Sapo)</summary>
          <div style="margin-top:8px">${renderPosSyncCard()}</div>
        </details>
      </div>
    `;
  } else if (sTab === "orders") {
    staffTabBody = `
      <div class="card">
        <div class="row-between" style="margin-bottom:6px">
          <h3 class="card-h">Đơn hàng gần đây trong ca</h3>
          <span class="badge badge-pink">${orders.length} đơn · ${refunds.length} hoàn</span>
        </div>
        <div class="muted-sm" style="margin-bottom:6px">Hiển thị tối đa 20 đơn và 12 lệnh hoàn gần nhất do API ca trả về.</div>
        ${ordersHtml}
      </div>
    `;
  } else {
    staffTabBody = `<div class="card">${refundCardInner}</div>`;
  }

  document.getElementById("phoneViewport").innerHTML = `
    <div class="momo-curved-head staff-theme">
      <div class="row-between">
        <div style="display:flex;gap:10px;align-items:center;min-width:0">
          <div class="head-avatar" aria-hidden="true">${esc(personFirstName(user.full_name).charAt(0).toUpperCase() || "?")}</div>
          <div style="min-width:0">
            <div class="head-hello">Quầy thu ngân · ${esc(personFirstName(user.full_name))}</div>
            <div class="head-shop">${esc(shift?.merchant?.name || user.merchant_name || "Cửa hàng")}</div>
          </div>
        </div>
        <button class="head-logout" type="button" onclick="logout()" aria-label="Đăng xuất">${MoniIcons.svg("logout")} Đăng xuất</button>
      </div>
    </div>
    <div class="phone-body">
      <div class="card" style="border-left:3px solid ${locked ? "var(--crimson)" : "var(--emerald)"};background:${locked ? "#fef2f2" : "var(--ok-bg)"}">
        <div class="row-between">
          <strong style="font-size:13px;color:${locked ? "#7f1d1d" : "var(--ok-ink)"}">
            ${locked ? "Chủ quán đang khóa hoàn tiền tại quầy" : "Quầy thu ngân đang hoạt động"}
          </strong>
          <span class="badge ${locked ? "badge-danger" : "badge-ok"}">${sum.orders_count} đơn gần nhất</span>
        </div>
        <div class="muted-sm" style="margin:4px 0 0;color:${locked ? "#7f1d1d" : "var(--ok-ink)"}">
          Thu QR: <strong>${fmtShort(sum.qr_total)}</strong> · Tiền mặt: <strong>${fmtShort(sum.cash_total)}</strong> · Đã hoàn: <strong>${fmtShort(sum.refund_total)}</strong>
        </div>
        <div class="muted-sm" style="margin:4px 0 0;font-size:11.5px">Tổng hợp từ các đơn/lệnh hoàn gần đây của ca (tối đa 20 đơn, 12 hoàn).</div>
      </div>
      ${staffTabBody}
    </div>
  `;

  const navEl = document.getElementById("phoneBottomNav");
  navEl.className = "momo-bottom-nav staff-nav";
  navEl.innerHTML = `
    <button class="mnav-btn ${sTab === "collect" ? "active" : ""}" type="button" onclick="switchStaffTab('collect')">
      <span class="mnav-ico">${MoniIcons.svg("cash")}</span><span class="mnav-txt">Thu tiền</span>
    </button>
    <button class="mnav-btn ${sTab === "orders" ? "active" : ""}" type="button" onclick="switchStaffTab('orders')">
      <span class="mnav-ico">${MoniIcons.svg("receipt")}</span><span class="mnav-txt">Đơn hàng</span>
    </button>
    <button class="mnav-btn ${sTab === "refund" ? "active" : ""}" type="button" onclick="switchStaffTab('refund')">
      <span class="mnav-ico">${MoniIcons.svg("undo")}</span><span class="mnav-txt">Yêu cầu hoàn</span>
    </button>
  `;
}

function setStaffRefundReason(txt) {
  appState.staffRefundState.reason = txt;
  const el = document.getElementById("stRefReason");
  if (el) el.value = txt;
}

function resetStaffRefundFlow() {
  appState.staffRefundResult = null;
  appState.staffRefundState = {
    step: "form",
    orderId: "",
    amount: "",
    reason: "",
    reviewPayload: null,
    receipt: null,
    blockedError: null,
    testOverride: null,
  };
  renderStaffPhone();
}

function onSelectStaffOrder(orderId) {
  appState.staffRefundState.orderId = orderId;
  appState.staffRefundState.testOverride = null;
  appState.staffRefundState.blockedError = null;
  renderStaffPhone();
}

function getCurrentShiftAndTime() {
  const now = new Date();
  const hhNum = now.getHours();
  const hh = String(hhNum).padStart(2, "0");
  const mm = String(now.getMinutes()).padStart(2, "0");
  const shift_name = hhNum < 12 ? "Ca sáng" : hhNum < 18 ? "Ca chiều" : "Ca tối";
  return { shift_name, entry_time: `${hh}:${mm}` };
}

function presetStaffRefund(mode) {
  const orders = appState.staffShift?.orders || [];
  const nonCashOrd = orders.find((o) => o.channel !== "cash" && Number(o.remaining_refundable ?? o.amount) > 0) || orders[0];
  const bigOrd = orders.find((o) => Number(o.amount) >= 500000 && Number(o.remaining_refundable ?? o.amount) >= 200000) || nonCashOrd;
  const smurfOrd = orders.find((o) => Number(o.remaining_refundable ?? o.amount) >= 490000) || null;
  const st = appState.staffRefundState;
  st.step = "form";
  st.blockedError = null;

  if (mode === "s10_partial" && bigOrd) {
    st.orderId = String(bigOrd.id);
    st.amount = String(Math.min(200000, Number(bigOrd.remaining_refundable ?? bigOrd.amount)));
    st.reason = "Khách hủy 2 phần trong đơn combo nhóm";
    st.testOverride = null;
  } else if (mode === "s8_exceed" && nonCashOrd) {
    const rem = Number(nonCashOrd.remaining_refundable ?? nonCashOrd.amount ?? 185000);
    st.orderId = String(nonCashOrd.id);
    st.amount = String(rem + 150000);
    st.reason = "Thử hoàn vượt số còn lại";
    st.testOverride = null;
  } else if (mode === "s9_smurf") {
    const nearCount = (appState.staffShift?.refunds || []).filter((r) => {
      const a = Number(r.amount || 0);
      return a >= 350000 && a <= 499999;
    }).length;
    st.orderId = smurfOrd ? String(smurfOrd.id) : "";
    st.amount = nearCount >= 1 ? "490000" : "485000";
    st.reason = "Hoàn gần 500k liên tiếp";
    st.testOverride = {
      allowBlankOrder: !smurfOrd,
      refund_channel: smurfOrd ? smurfOrd.channel : "bank_transfer",
      dest_account_number: smurfOrd ? (smurfOrd.channel === "cash" ? "0909888777" : smurfOrd.account_number || "") : "0909888777",
      device_id: "POS_LA_CA_DEM",
      shift_name: "Ca tối",
      entry_time: "22:25",
    };
  } else if (mode === "mule" && nonCashOrd) {
    st.orderId = String(nonCashOrd.id);
    st.amount = String(nonCashOrd.remaining_refundable ?? nonCashOrd.amount);
    st.reason = "Khách nhờ hoàn sang tài khoản khác";
    st.testOverride = {
      allowBlankOrder: false,
      refund_channel: "bank_transfer",
      dest_account_number: "998877665544",
      device_id: "POS_LA_CA_DEM",
      shift_name: "Ca tối",
      entry_time: "22:25",
    };
  }
  renderStaffPhone();
}

// ---- Đồng bộ từ máy POS (KiotViet, Sapo...): nhập file CSV xuất ra, không nhập tay từng đơn ----
function renderPosSyncCard() {
  const r = appState.posImportResult;
  const chLabel = { momo_qr: "QR / ví", cash: "Tiền mặt", card: "Thẻ", bank_transfer: "Chuyển khoản" };
  return `
    <div class="card">
      <h3 class="card-h">🔄 Đồng bộ từ máy POS</h3>
      <div class="muted-sm" style="margin:2px 0 10px">Máy POS (KiotViet, Sapo…) đã ghi phương thức thanh toán của từng hóa đơn. Xuất file CSV báo cáo bán hàng rồi tải lên: hệ thống tự cộng doanh thu theo kênh, hóa đơn trùng mã tự bỏ qua.</div>
      <div class="btn-row">
        <label class="btn-momo" style="flex:1;justify-content:center;cursor:pointer">Tải file CSV từ POS
          <input type="file" accept=".csv,text/csv" hidden onchange="importPosFile(this.files[0])" /></label>
        <button class="btn-outline-sm" style="min-height:42px;padding:0 12px" type="button" onclick="importPosSample()">Thử với file mẫu</button>
      </div>
      ${r ? `
        <div class="sheet-summary-box" style="margin-top:10px">
          <div class="sheet-kv"><span>Đã đồng bộ</span><strong>${r.imported} hóa đơn · ${fmtVnd(r.total)}</strong></div>
          ${Object.entries(r.totals || {}).map(([k, v]) => `<div class="sheet-kv"><span>${esc(chLabel[k] || k)}</span><strong>${fmtVnd(v)}</strong></div>`).join("")}
          ${r.skipped_duplicates ? `<div class="sheet-kv"><span>Bỏ qua (đã đồng bộ trước đó)</span><strong>${r.skipped_duplicates} hóa đơn</strong></div>` : ""}
          ${(r.errors || []).length ? `<div class="muted-sm" style="margin:4px 0 0">${r.errors.map(esc).join(" · ")}</div>` : ""}
        </div>` : ""}
      <div class="muted-sm" style="margin:8px 0 0">Bản demo nhập file; kết nối API trực tiếp với POS là bước sau.</div>
    </div>`;
}

async function sendPosImport(content, source) {
  const { ok, data } = await apiRequest("/api/v1/staff/pos-import", { method: "POST", body: JSON.stringify({ content, source }) });
  if (!ok) return showToast(typeof data?.detail === "string" ? data.detail : "Chưa đọc được file POS.");
  appState.posImportResult = data;
  if (data.shift) appState.staffShift = data.shift;
  showToast(data.imported ? `Đã đồng bộ ${data.imported} hóa đơn, ${fmtVnd(data.total)}.` : "Không có hóa đơn mới (đã đồng bộ trước đó).");
  renderStaffPhone();
}

async function importPosFile(file) {
  if (!file) return;
  if (file.size > 1_000_000) return showToast("File tối đa 1 MB.");
  await sendPosImport(await file.text(), (file.name.match(/kiot|sapo/i) || ["POS"])[0]);
}

async function importPosSample() {
  const { ok, data } = await apiRequest("/api/v1/staff/pos-import/sample");
  if (!ok) return showToast("Chưa lấy được file mẫu.");
  await sendPosImport(data.content, "KiotViet");
}

async function submitStaffSale() {
  if (appState.staffSaleSubmitting) return;
  const epoch = appState.sessionEpoch;
  const draft = appState.staffSaleDraft;
  const liveClock = getCurrentShiftAndTime();
  const payload = draft
    ? {
        amount: draft.amount,
        channel: draft.channel,
        counterparty: draft.counterparty,
        note: draft.note,
        shift_name: draft.shift_name,
        device_id: draft.device_id,
      }
    : {
        amount: Number(document.getElementById("stSaleAmt")?.value || 0),
        channel: document.getElementById("stSaleCh")?.value || "momo_qr",
        counterparty: document.getElementById("stSaleCust")?.value || "Khách tại quầy",
        note: document.getElementById("stSaleNote")?.value || "Thu tiền tại quầy",
        shift_name: liveClock.shift_name,
        device_id: "POS_CHINH_01",
      };
  appState.staffSaleSubmitting = true;
  renderStaffPhone();
  const { ok, data } = await apiRequest("/api/v1/staff/sales", {
    method: "POST",
    headers: { "X-Idempotency-Key": draft?.idempotencyKey || newIdempotencyKey("sale") },
    body: JSON.stringify(payload),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
  appState.staffSaleSubmitting = false;
  if (!ok) {
    renderStaffPhone();
    return showToast(data?.detail || "Không ghi nhận được đơn.");
  }
  appState.staffShift = data.shift;
  appState.staffSaleStep = "form";
  appState.staffSaleDraft = null;
  appState.staffRefundResult = null;
  renderStaffPhone();
  showToast(data.message);
}

function reviewStaffRefundAction() {
  const st = appState.staffRefundState;
  const ordRaw = document.getElementById("stRefOrd")?.value ?? st.orderId;
  const amtNum = Number(document.getElementById("stRefAmt")?.value ?? st.amount ?? 0);
  const reasonVal = (document.getElementById("stRefReason")?.value ?? st.reason ?? "").trim();

  if (!(amtNum > 0)) return showToast("Vui lòng nhập số tiền hoàn hợp lệ.");
  const ord = (appState.staffShift?.orders || []).find((o) => String(o.id) === String(ordRaw));
  const ovr = st.testOverride;
  if (!ord && !ovr?.allowBlankOrder) return showToast("Vui lòng chọn đơn gốc.");

  const liveClock = getCurrentShiftAndTime();
  st.orderId = ord ? String(ord.id) : "";
  st.amount = String(amtNum);
  st.reason = reasonVal || "Theo yêu cầu khách";
  st.blockedError = null;
  st.reviewPayload = {
    original_entry_id: ord ? Number(ord.id) : null,
    amount: amtNum,
    refund_channel: ovr?.refund_channel || (ord ? ord.channel : "bank_transfer"),
    dest_account_number: ovr?.dest_account_number ?? (ord ? ord.account_number || "" : ""),
    refund_reason: st.reason,
    shift_name: ovr?.shift_name || liveClock.shift_name,
    device_id: ovr?.device_id || "POS_CHINH_01",
    entry_time: ovr?.entry_time || liveClock.entry_time,
  };
  st.step = "review";
  st.idempotencyKey = newIdempotencyKey("ref");
  renderStaffPhone();
}

async function submitStaffRefundAction() {
  if (appState.staffRefundSubmitting) return;
  const epoch = appState.sessionEpoch;
  const st = appState.staffRefundState;
  const payload = st.reviewPayload;
  if (!payload) return;

  appState.staffRefundSubmitting = true;
  renderStaffPhone();

  const { ok, data } = await apiRequest("/api/v1/staff/refunds", {
    method: "POST",
    headers: { "X-Idempotency-Key": st.idempotencyKey || newIdempotencyKey("ref") },
    body: JSON.stringify(payload),
  });
  if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
  appState.staffRefundSubmitting = false;
  if (!ok) {
    await loadStaffShift();
    if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
    st.step = "form";
    st.blockedError = {
      headline: "Không thể hoàn tiền",
      body: data?.detail || "Lệnh hoàn tiền đang bị khóa bởi chủ quán.",
      event: null,
      treeshap: null,
    };
    renderStaffPhone();
    return;
  }
  appState.staffShift = data.shift;
  appState.staffRefundResult = data;

  if (data.blocked) {
    const info = data.risk_event ? plainPosAlert(data.risk_event) : { headline: "Lệnh hoàn đã bị chặn", body: data.message };
    st.step = "form";
    st.blockedError = {
      headline: info.headline,
      body: info.body,
      event: data.risk_event || null,
      treeshap: data.treeshap || [],
    };
    renderStaffPhone();
    return;
  }

  st.step = "receipt";
  st.blockedError = null;
  st.testOverride = null;
  st.receipt = {
    order_id: payload.original_entry_id,
    amount: payload.amount,
    source_label: channelLabelVi(payload.refund_channel) + (payload.dest_account_number ? " · " + payload.dest_account_number : ""),
    total_refunded_after: data.total_refunded_after,
    remaining_refundable_after: data.remaining_refundable_after,
    risk_event: data.risk_event || null,
    treeshap: data.treeshap || [],
  };
  renderStaffPhone();
}

function switchConsumerTab(tab) {
  appState.consumerTab = ["qr", "debts", "deposit"].includes(tab) ? tab : "qr";
  syncHashForRole();
  renderConsumerPhone();
  const vp = document.getElementById("phoneViewport");
  if (vp) vp.scrollTop = 0;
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
        <div style="display:flex;gap:10px;align-items:center;min-width:0">
          <div class="head-avatar" aria-hidden="true">${esc(personFirstName(user.full_name).charAt(0).toUpperCase() || "?")}</div>
          <div style="min-width:0">
            <div class="head-hello">Ví cá nhân (giả lập) · Khách hàng</div>
            <div class="head-shop">Xin chào, ${esc(personFirstName(user.full_name))}</div>
          </div>
        </div>
        <div style="display:flex;gap:5px;align-items:center;flex:none">
          ${appState.demoResetEnabled ? `<button class="head-logout" type="button" onclick="resetDemoDataAction(null)" title="Khôi phục dữ liệu mẫu ban đầu" aria-label="Khôi phục dữ liệu mẫu">↺</button>` : ""}
          <button class="head-logout" type="button" onclick="logout()" aria-label="Đăng xuất">${MoniIcons.svg("logout")}</button>
        </div>
      </div>
    </div>
    <div class="phone-body">
      <div class="card balance-card">
        <div class="row-between">
          <span class="muted-sm" style="margin:0;font-weight:700">Số dư Ví MoMo của bạn</span>
          <button class="btn-outline-sm" type="button" aria-pressed="${appState.hideBalance}" aria-label="${appState.hideBalance ? "Hiện số dư" : "Ẩn số dư"}" onclick="appState.hideBalance=!appState.hideBalance;renderConsumerPhone()">
            ${appState.hideBalance ? "👁️ Hiện" : "🙈 Ẩn"}
          </button>
        </div>
        <div id="consumerBalVal" class="hero-balance-value" style="margin-top:8px;margin-bottom:0">${balDisplay}</div>
      </div>

      ${tabBody}

      <div class="card">
        <h3 class="card-h" style="margin-bottom:6px">🧾 Giao dịch bạn vừa thực hiện</h3>
        ${recentHtml}
      </div>
    </div>
  `;

  const navEl = document.getElementById("phoneBottomNav");
  navEl.className = "momo-bottom-nav staff-nav";
  navEl.innerHTML = `
    <button class="mnav-btn ${tab === "qr" ? "active" : ""}" type="button" onclick="switchConsumerTab('qr')">
      <span class="mnav-ico">${MoniIcons.svg("camera")}</span><span class="mnav-txt">Quét QR mua hàng</span>
    </button>
    <button class="mnav-btn ${tab === "debts" ? "active" : ""}" type="button" onclick="switchConsumerTab('debts')">
      <span class="mnav-ico">${MoniIcons.svg("book")}</span><span class="mnav-txt">Trả nợ (${debts.length})</span>
    </button>
    <button class="mnav-btn ${tab === "deposit" ? "active" : ""}" type="button" onclick="switchConsumerTab('deposit')">
      <span class="mnav-ico">${MoniIcons.svg("bag")}</span><span class="mnav-txt">Đặt cọc dịch vụ</span>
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

async function enterAuthenticatedShell() {
  const user = appState.user;
  if (!user) return;
  if (user.role === "admin") {
    setToken("", "admin_rejected");
    resetAllSessionState();
    clearAuthFormSecrets();
    showAuthShell();
    showAuthFeedback("Tài khoản Quản trị MoMo vui lòng đăng nhập tại cổng hệ thống /admin.");
    return;
  }

  clearAuthFormSecrets();
  document.getElementById("mobileStage")?.classList.remove("hidden");
  document.getElementById("authView")?.classList.add("hidden");
  document.getElementById("appPhoneView")?.classList.remove("hidden");

  const epoch = appState.sessionEpoch;
  if (user.role === "staff") {
    appState.staffTab = "collect";
    applyHashToState("staff");
    syncHashForRole();
    await loadStaffShift();
    if (epoch !== appState.sessionEpoch || appState.user?.role !== "staff") return;
    renderStaffPhone();
  } else if (user.role === "consumer") {
    appState.consumerTab = "qr";
    applyHashToState("consumer");
    syncHashForRole();
    await loadConsumerHome();
    if (epoch !== appState.sessionEpoch || appState.user?.role !== "consumer") return;
    renderConsumerPhone();
  } else {
    appState.ownerTab = "home";
    applyHashToState("owner");
    syncHashForRole();
    appState.selectedPayableGroup = "all";
    appState.cfoDebtTab = "payables";
    await Promise.all([loadCfoDashboard(), loadCfoRagStatus(), loadSafetyOverview(), loadMlAudit(), loadTaxSummary(), loadRecurring()]);
    if (epoch !== appState.sessionEpoch || appState.user?.role !== "owner") return;
    appState.lastUpdatedAt = new Date();
    appState.lastSyncMs = Date.now();
    renderOwnerPhone();
  }
}

let _syncInFlight = false;
async function syncSessionFromStorage(source = "storage") {
  if (_syncInFlight) return false;
  const storedToken = getToken();
  if (storedToken === appState.activeSessionToken && Boolean(storedToken) === Boolean(appState.user)) {
    return false;
  }
  _syncInFlight = true;
  try {
    resetAllSessionState();
    clearAuthFormSecrets();
    if (!storedToken) {
      showAuthShell();
      if (source !== "boot") {
        showToast("Phiên đã đăng xuất hoặc thay đổi ở tab khác.");
      }
      return true;
    }
    const { ok, data } = await apiRequest("/api/v1/auth/me");
    if (!ok || !data || data.role === "admin") {
      setToken("", "invalid_sync");
      resetAllSessionState();
      clearAuthFormSecrets();
      showAuthShell();
      return true;
    }
    appState.activeSessionToken = storedToken;
    appState.user = data;
    await enterAuthenticatedShell();
    return true;
  } finally {
    _syncInFlight = false;
  }
}

window.addEventListener("storage", (e) => {
  if (!e || e.key === TOKEN_KEY || e.key === null) {
    syncSessionFromStorage("storage");
  }
});

if (typeof subscribeSessionChanges === "function") {
  subscribeSessionChanges(() => {
    syncSessionFromStorage("broadcast");
  });
}

window.addEventListener("pageshow", (e) => {
  if (e.persisted || getToken() !== appState.activeSessionToken) {
    syncSessionFromStorage("pageshow");
  }
});

window.addEventListener("hashchange", () => {
  if (!appState.user) return;
  applyHashToState(appState.user.role);
  if (appState.user.role === "owner") renderOwnerPhone();
  else if (appState.user.role === "staff") renderStaffPhone();
  else if (appState.user.role === "consumer") renderConsumerPhone();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && appState.confirmSheet) {
    closeConfirmSheet();
  }
});

document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState === "visible") {
    const changed = await syncSessionFromStorage("visibility");
    if (!changed && appState.user?.role === "owner") {
      refreshOwnerData(false);
    }
  }
});

window.addEventListener("focus", async () => {
  const changed = await syncSessionFromStorage("focus");
  if (!changed && appState.user?.role === "owner") {
    refreshOwnerData(true);
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  clearAuthFormSecrets();
  hydrateCuteIcons(document);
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

  const tok = getToken();
  if (tok) {
    const { ok, data } = await apiRequest("/api/v1/auth/me");
    if (ok && data && data.role !== "admin") {
      appState.activeSessionToken = tok;
      appState.user = data;
      await enterAuthenticatedShell();
      return;
    }
    setToken("", "expired_boot");
    clearAuthFormSecrets();
  }
});
