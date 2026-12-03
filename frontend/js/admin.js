/* Dedicated MoMo Risk Ops & Ecosystem Console (/admin) */

const ADMIN_SLOTS = [
  {
    key: "risk_stream",
    label: "🛡️ Luồng Xử lý Rủi ro & ML",
    desc: "Theo dõi trực tiếp các quyết định HOLD/CAUTION/ALLOW, điểm rủi ro, đối chiếu B2B và TreeSHAP từ mọi quán.",
  },
  {
    key: "red_label",
    label: "🔴 Duyệt Nhãn Đỏ Toàn Mạng",
    desc: "Hàng đợi STK nghi vấn được đẩy lên từ các chủ quán để chặn chéo toàn hệ sinh thái MoMo.",
  },
  {
    key: "casa",
    label: "📊 CASA & Điểm Minh Bạch",
    desc: "Theo dõi số dư Túi Thần Tài giữ lại, Điểm Minh Bạch và Hạn mức Vay Nhanh mở khóa.",
  },
  {
    key: "policy",
    label: "⚖️ Chính sách Thuế 2026",
    desc: "Điều chỉnh ngưỡng doanh thu 1 tỷ và trần chi tiền mặt toàn mạng không cần sửa code.",
  },
];

const adminState = {
  user: null,
  overview: null,
  filteredEvents: null,
  slot: "risk_stream",
  autoPoll: true,
  pollTimer: null,
  lastSyncAt: null,
  demoResetEnabled: false,
  filters: {
    merchant_id: "",
    decision: "",
    scenario: "",
  },
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtVnd(val) {
  return Math.round(Number(val) || 0).toLocaleString("vi-VN") + "đ";
}

function fmtShort(val) {
  const num = Number(val) || 0;
  if (Math.abs(num) >= 1e9) return (num / 1e9).toFixed(2) + " tỷ";
  if (Math.abs(num) >= 1e6) return (num / 1e6).toFixed(1) + "tr";
  if (Math.abs(num) >= 1e3) return Math.round(num / 1e3) + "k";
  return String(Math.round(num));
}

function fmtTime(val) {
  if (!val) return "vừa xong";
  const d = val instanceof Date ? val : new Date(val);
  if (Number.isNaN(d.getTime())) return String(val);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
}

function showAdminToast(msg) {
  const el = document.getElementById("adminToast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showAdminToast._tid);
  showAdminToast._tid = setTimeout(() => el.classList.add("hidden"), 3600);
}

function showAdminAuthError(msg) {
  const el = document.getElementById("adminAuthFeedback");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
}

function hideAdminAuthError() {
  const el = document.getElementById("adminAuthFeedback");
  if (el) el.classList.add("hidden");
}

function updateSyncIndicator() {
  const el = document.getElementById("adminSyncStatus");
  if (!el) return;
  el.textContent = adminState.lastSyncAt
    ? `Đồng bộ lúc ${fmtTime(adminState.lastSyncAt)}`
    : "Chưa đồng bộ";
}

async function handleAdminLogin(evt) {
  evt.preventDefault();
  hideAdminAuthError();
  const email = document.getElementById("admEmail").value.trim();
  const password = document.getElementById("admPassword").value;
  const { ok, data } = await apiRequest("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  if (!ok) {
    return showAdminAuthError(data?.detail || "Đăng nhập thất bại.");
  }
  if (!data?.user || data.user.role !== "admin") {
    setToken("");
    adminState.user = null;
    return showAdminAuthError("Cổng này chỉ dành cho tài khoản Quản trị / Risk Ops MoMo.");
  }
  setToken(data.access_token);
  adminState.user = data.user;
  await enterAdminPortal();
}

function adminLogout() {
  setToken("");
  adminState.user = null;
  adminState.overview = null;
  adminState.filteredEvents = null;
  stopAdminPolling();
  document.getElementById("adminPortalView").classList.add("hidden");
  document.getElementById("adminLoginView").classList.remove("hidden");
}

async function loadAdminOverview() {
  const { ok, status, data } = await apiRequest("/api/v1/admin/overview");
  if (!ok) {
    if (status === 401 || status === 403) adminLogout();
    return false;
  }
  adminState.overview = data;
  adminState.lastSyncAt = new Date();

  const { merchant_id, decision, scenario } = adminState.filters;
  if (merchant_id || decision || scenario) {
    await loadFilteredRiskEvents(false);
  } else {
    adminState.filteredEvents = data.risk_events || [];
  }
  updateSyncIndicator();
  return true;
}

async function loadFilteredRiskEvents(shouldRender = true) {
  const qs = new URLSearchParams();
  if (adminState.filters.merchant_id) qs.set("merchant_id", adminState.filters.merchant_id);
  if (adminState.filters.decision) qs.set("decision", adminState.filters.decision);
  if (adminState.filters.scenario) qs.set("scenario", adminState.filters.scenario);
  qs.set("limit", "60");
  const { ok, data } = await apiRequest(`/api/v1/admin/risk-events?${qs.toString()}`);
  if (ok && data) {
    adminState.filteredEvents = data.items || [];
    adminState.lastSyncAt = new Date();
    updateSyncIndicator();
    if (shouldRender) renderAdminPortal();
  }
}

async function refreshAdminNow(silent = false) {
  if (!adminState.user || adminState.user.role !== "admin") return;
  const loaded = await loadAdminOverview();
  if (!loaded) return;
  if (!(silent && adminState.slot === "policy")) {
    renderAdminPortal();
  }
}

function startAdminPolling() {
  stopAdminPolling();
  adminState.pollTimer = setInterval(() => {
    if (!adminState.autoPoll || document.visibilityState !== "visible") return;
    if (adminState.slot === "policy") return;
    refreshAdminNow(true);
  }, 5000);
}

function stopAdminPolling() {
  if (adminState.pollTimer) {
    clearInterval(adminState.pollTimer);
    adminState.pollTimer = null;
  }
}

function toggleAdminAutoPoll(enabled) {
  adminState.autoPoll = Boolean(enabled);
  if (adminState.autoPoll) refreshAdminNow(true);
}

function switchAdminSlot(key) {
  adminState.slot = key;
  renderAdminPortal();
}

async function updateRiskFilter(field, value) {
  adminState.filters[field] = value;
  const { merchant_id, decision, scenario } = adminState.filters;
  if (!merchant_id && !decision && !scenario) {
    adminState.filteredEvents = adminState.overview?.risk_events || [];
    renderAdminPortal();
  } else {
    await loadFilteredRiskEvents(true);
  }
}

async function enterAdminPortal() {
  document.getElementById("adminLoginView").classList.add("hidden");
  document.getElementById("adminPortalView").classList.remove("hidden");
  const resetBtn = document.getElementById("admResetBtn");
  if (resetBtn) {
    resetBtn.classList.toggle("hidden", !adminState.demoResetEnabled);
  }
  await loadAdminOverview();
  renderAdminPortal();
  startAdminPolling();
}

function decisionPillHtml(decision) {
  const d = String(decision || "ALLOW").toUpperCase();
  const cls = d === "HOLD" ? "badge-danger" : d === "CAUTION" ? "badge-warn" : "badge-ok";
  return `<span class="badge ${cls}">${esc(d)}</span>`;
}

function feedbackPillHtml(fb) {
  if (fb === "confirmed_fraud") return `<span class="badge badge-danger">Chủ quán: Xác nhận lừa đảo</span>`;
  if (fb === "false_positive") return `<span class="badge badge-ok">Chủ quán: Hợp lệ</span>`;
  if (fb === "resolved") return `<span class="badge badge-ok">Đã xử lý</span>`;
  return `<span class="badge badge-warn">Chờ phản hồi</span>`;
}

function scenarioLabel(scenario) {
  if (scenario === "b2b_impersonation") return "Chi B2B / Nhà cung cấp";
  if (scenario === "refund_audit") return "Hoàn tiền Quầy POS";
  if (scenario === "scam_message") return "Quét Tin nhắn / Link";
  return scenario || "Hệ thống";
}

function renderTreeShapRows(treeshap) {
  if (!Array.isArray(treeshap) || !treeshap.length) return "";
  return `
    <div class="ops-shap-box">
      <div style="font-size:11.5px;font-weight:700;color:#334155;margin-bottom:4px">Giải thích ML (Exact TreeSHAP)</div>
      ${treeshap
        .map(
          (s) => `
        <div class="shap-row">
          <div class="row-between" style="font-size:11px">
            <span>${esc(s.label)}</span>
            <strong>${s.impact === "increase" ? "+" : "-"}${s.share_pct}%</strong>
          </div>
          <div class="shap-bar-track"><div class="shap-bar-fill ${s.impact === "decrease" ? "safe" : ""}" style="width:${Math.min(100, Number(s.share_pct) || 0)}%"></div></div>
        </div>
      `
        )
        .join("")}
    </div>
  `;
}

function renderRiskStreamSlot(ov) {
  const k = ov?.kpis || {};
  const merchants = ov?.merchants || [];
  const events = adminState.filteredEvents ?? ov?.risk_events ?? [];
  const bench = ov?.ml_benchmark || null;
  const f = adminState.filters;

  const merchantOpts = [
    `<option value="">Tất cả quán (${merchants.length})</option>`,
    ...merchants.map((m) => `<option value="${esc(m.id)}" ${f.merchant_id === m.id ? "selected" : ""}>${esc(m.name)}</option>`),
  ].join("");

  const eventsHtml = events.length
    ? events
        .map((ev) => {
          const ctx = ev.context || {};
          const sc = ctx.scenario_code || "";
          const reasonsHtml = (ev.reasons || []).map((r) => `<div>• ${esc(r)}</div>`).join("");
          const ctxBits = [];
          if (ctx.supplier_name) ctxBits.push(`NCC: ${ctx.supplier_name}`);
          if (ctx.invoice_code) ctxBits.push(`HĐ: ${ctx.invoice_code}`);
          if (Number(ctx.amount || 0) > 0) ctxBits.push(`Số tiền: ${fmtVnd(ctx.amount)}`);
          if (ctx.account_number) ctxBits.push(`STK: ${ctx.account_number}${ctx.bank_name ? " (" + ctx.bank_name + ")" : ""}`);
          if (ctx.tax_doc_status) ctxBits.push(`Thuế: ${ctx.tax_doc_status}`);

          return `
            <div class="ops-event-card">
              <div class="row-between" style="gap:8px;flex-wrap:wrap">
                <div class="ops-meta-row">
                  <strong>#${ev.id} · ${esc(ev.merchant_name || ev.merchant_id)}</strong>
                  <span class="ops-code-pill">${esc(scenarioLabel(ev.scenario))}</span>
                  ${sc ? `<code class="ops-code-pill">${esc(sc)}</code>` : ""}
                </div>
                <div class="ops-meta-row">
                  ${decisionPillHtml(ev.decision)}
                  <span class="badge badge-pink">Risk ${Math.round(Number(ev.risk_score || 0))}/100</span>
                  <span class="ops-code-pill">${esc(ev.layer_triggered || "hybrid")}</span>
                  ${feedbackPillHtml(ev.owner_feedback)}
                </div>
              </div>
              <div style="font-weight:700;font-size:13.5px;margin-top:6px">${esc(ev.title)}</div>
              ${ev.summary ? `<div class="muted-sm" style="margin:2px 0">${esc(ev.summary)}</div>` : ""}
              ${reasonsHtml ? `<div class="muted-sm" style="margin-top:4px;color:#334155">${reasonsHtml}</div>` : ""}
              ${ctxBits.length ? `<div class="ops-ctx-strip">${ctxBits.map((b) => `<span>${esc(b)}</span>`).join("")}</div>` : ""}
              ${renderTreeShapRows(ctx.treeshap)}
              <div class="muted-sm" style="margin:6px 0 0;font-size:11px">Thời điểm ghi nhận: ${esc(fmtTime(ev.created_at))}</div>
            </div>
          `;
        })
        .join("")
    : `<div class="muted-sm">Chưa có sự kiện xử lý rủi ro nào khớp bộ lọc.</div>`;

  const benchHtml = bench
    ? `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px">
          <h3 class="card-h">📐 Kiểm định Mô hình ML Hoàn tiền (XGBoost + Exact TreeSHAP)</h3>
          <span class="badge badge-pink">${esc(bench.model_name || "XGBoost Refund Audit")}</span>
        </div>
        <div class="row-2">
          <div class="formula-box">
            <strong>Time-Split Validation</strong>
            <div class="muted-sm" style="margin-top:4px">
              PR-AUC: <strong>${bench.time_split.pr_auc}</strong> · Recall: <strong>${bench.time_split.recall_pct}%</strong><br/>
              Bỏ sót (FNR): <strong>${bench.time_split.miss_rate_fnr_pct}%</strong> · Báo nhầm Hard-Neg: <strong>${bench.time_split.hard_negative_fpr_pct}%</strong>
            </div>
          </div>
          <div class="formula-box">
            <strong>Merchant-Split Validation</strong>
            <div class="muted-sm" style="margin-top:4px">
              PR-AUC: <strong>${bench.merchant_split.pr_auc}</strong> · Recall: <strong>${bench.merchant_split.recall_pct}%</strong><br/>
              Báo nhầm Hard-Neg: <strong>${bench.merchant_split.hard_negative_fpr_pct}%</strong>
            </div>
          </div>
        </div>
        ${bench.fca_caveat ? `<div class="muted-sm" style="margin-top:8px">${esc(bench.fca_caveat)}</div>` : ""}
      </div>
    `
    : "";

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:10px;gap:8px;flex-wrap:wrap">
        <div>
          <h3 class="card-h">Luồng Sự kiện Chấm điểm &amp; Xử lý Rủi ro Toàn mạng</h3>
          <div class="muted-sm" style="margin:2px 0 0">
            Tổng: <strong>${k.total_risk_events || 0}</strong> · Đang HOLD: <strong style="color:var(--danger)">${k.active_hold_events_count ?? k.hold_events_count ?? 0}</strong> (lũy kế ${k.hold_events_count || 0}) · CAUTION: <strong>${k.caution_events_count || 0}</strong> · Xác nhận lừa đảo: <strong>${k.confirmed_fraud_feedback || 0}</strong>
          </div>
        </div>
        <button class="btn-outline-sm" type="button" onclick="refreshAdminNow(false)">↻ Quét lại ngay</button>
      </div>

      <div class="admin-filter-row">
        <select id="fltMerchant" class="input" onchange="updateRiskFilter('merchant_id', this.value)">${merchantOpts}</select>
        <select id="fltDecision" class="input" onchange="updateRiskFilter('decision', this.value)">
          <option value="" ${f.decision === "" ? "selected" : ""}>Tất cả quyết định</option>
          <option value="HOLD" ${f.decision === "HOLD" ? "selected" : ""}>HOLD (Chặn/Giữ)</option>
          <option value="CAUTION" ${f.decision === "CAUTION" ? "selected" : ""}>CAUTION (Cảnh báo)</option>
          <option value="ALLOW" ${f.decision === "ALLOW" ? "selected" : ""}>ALLOW (Cho phép)</option>
        </select>
        <select id="fltScenario" class="input" onchange="updateRiskFilter('scenario', this.value)">
          <option value="" ${f.scenario === "" ? "selected" : ""}>Tất cả kịch bản</option>
          <option value="b2b_impersonation" ${f.scenario === "b2b_impersonation" ? "selected" : ""}>Chi B2B / Nhà cung cấp</option>
          <option value="refund_audit" ${f.scenario === "refund_audit" ? "selected" : ""}>Hoàn tiền Quầy POS</option>
          <option value="scam_message" ${f.scenario === "scam_message" ? "selected" : ""}>Quét Tin nhắn / Link</option>
        </select>
      </div>

      <div class="stack" style="margin-top:10px">
        ${eventsHtml}
      </div>
    </div>
    ${benchHtml}
  `;
}

function renderAdminPortal() {
  const slot = ADMIN_SLOTS.find((s) => s.key === adminState.slot) || ADMIN_SLOTS[0];
  const ov = adminState.overview;
  const k = ov?.kpis || {};
  const merchants = ov?.merchants || [];
  const redLabels = ov?.red_labels || [];
  const taxCfg = ov?.tax_config || { threshold: 1000000000, cash_expense_limit: 5000000 };

  document.getElementById("adminNavList").innerHTML = ADMIN_SLOTS.map(
    (s) => `<button class="anav-btn ${s.key === adminState.slot ? "active" : ""}" type="button" onclick="switchAdminSlot('${s.key}')">${esc(s.label)}</button>`
  ).join("");

  let slotBody = "";
  if (adminState.slot === "risk_stream") {
    slotBody = renderRiskStreamSlot(ov);
  } else if (adminState.slot === "red_label") {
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
  } else if (adminState.slot === "casa") {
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
          <span class="badge badge-pink">MoMo M4B Risk Ops &amp; Ecosystem</span>
          <h2 class="card-h" style="font-size:18px;margin-top:6px">${esc(slot.label)}</h2>
          <p class="muted-sm">${esc(slot.desc)}</p>
        </div>
        <div class="btn-row">
          <button class="btn-outline-sm" type="button" onclick="refreshAdminNow(false)">↻ Làm mới</button>
        </div>
      </div>
      <div class="kpi-3" style="margin-top:12px">
        <div class="formula-box"><div class="muted-sm" style="margin:0">Tổng CASA Túi TT</div><strong style="font-size:16px;color:var(--emerald)">${fmtShort(k.total_ttt_casa || 0)}</strong></div>
        <div class="formula-box"><div class="muted-sm" style="margin:0">Vay Nhanh mở khóa</div><strong style="font-size:16px;color:var(--momo-magenta)">${fmtShort(k.total_unlocked_vay_nhanh || 0)}</strong></div>
        <div class="formula-box"><div class="muted-sm" style="margin:0">Nhãn Đỏ chờ / đã chặn</div><strong style="font-size:16px">${k.pending_red_labels || 0} chờ / ${k.approved_red_labels || 0} chặn</strong></div>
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
  if (!ok) return showAdminToast(data?.detail || "Không duyệt được Nhãn Đỏ.");
  adminState.overview = data.overview;
  adminState.lastSyncAt = new Date();
  updateSyncIndicator();
  renderAdminPortal();
  showAdminToast(data.message);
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
  if (!ok) return showAdminToast(data?.detail || "Không lưu được chính sách thuế.");
  await loadAdminOverview();
  renderAdminPortal();
  showAdminToast(data.message);
}

async function resetAdminDemoAction() {
  const { ok, data } = await apiRequest("/api/v1/system/reset-demo", {
    method: "POST",
    body: JSON.stringify({}),
  });
  if (!ok) return showAdminToast(data?.detail || "Không thể reset dữ liệu mẫu.");
  await refreshAdminNow(false);
  showAdminToast(data.message || "Đã khôi phục dữ liệu mẫu toàn hệ thống!");
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && adminState.slot !== "policy") {
    refreshAdminNow(true);
  }
});

window.addEventListener("focus", () => {
  if (adminState.slot !== "policy") {
    refreshAdminNow(true);
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  const envRes = await apiRequest("/api/v1/system/env");
  if (envRes.ok && envRes.data) {
    adminState.demoResetEnabled = envRes.data.app_env === "development" && Boolean(envRes.data.demo_reset_enabled);
  }

  if (getToken()) {
    const { ok, data } = await apiRequest("/api/v1/auth/me");
    if (ok && data?.role === "admin") {
      adminState.user = data;
      await enterAdminPortal();
      return;
    }
    setToken("");
  }
});
