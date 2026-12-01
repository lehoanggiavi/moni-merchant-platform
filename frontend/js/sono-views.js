/* Sổ Nợ Hai Phía: component dùng chung cho app chính (/) và trang demo chia đôi (/sono).
 *
 *   const v = new Sono.MerchantView(element, { getToken: () => token });  await v.mount();
 *   const c = new Sono.CustomerView(element, { getToken: () => token });  await c.mount();
 *   v.destroy();   // đóng WebSocket khi rời màn hình
 *
 * Mọi chữ do người dùng nhập đều đi qua esc() trước khi vào innerHTML.
 */
"use strict";

const Sono = (() => {
  const API = "/api/v1/sono";
  const STATUS = {
    one_sided: "Một phía · chưa xác nhận",
    pending_confirm: "Chờ khách xác nhận",
    disputed: "Khách báo sai",
    confirmed_locked: "Đã khớp · khóa",
    partially_paid: "Đã khớp · trả một phần",
    settled: "Đã trả xong",
    forgiven: "Đã xóa nợ",
  };
  const OPEN = new Set(["one_sided", "pending_confirm", "disputed", "confirmed_locked", "partially_paid"]);
  const COLLECTIBLE = new Set(["confirmed_locked", "partially_paid"]);
  const SAMPLES = [
    "Chị Hoa đầu hẻm lấy hai gói mì với chai dầu, tám lăm nghìn",
    "Anh Tuấn xe ôm lấy ba lon bia, năm tư nghìn",
    "Chị Hoa đầu hẻm lấy hai gói mì với chai dầu, năm tám nghìn",
    "Cô Lan bán rau lấy một ký gạo hai hai nghìn",
    "Anh Tuấn xe ôm trả năm chục",
  ];

  // Icon nét đơn tự vẽ (không dùng asset của MoMo)
  const ICON_PATHS = {
    chart: "M3 3v18h18M7 15l4-4 3 3 6-6",
    box: "M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8",
    book: "M4 4h11a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3V4zM18 20H7M8 8h6M8 12h6",
    wallet: "M3 7h15a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H3V7zM3 7l12-4v4M17 14h.01",
    sprout: "M12 21v-8M12 13C12 8 8 6 4 6c0 4 3 7 8 7zM12 11c0-4 3-7 8-7 0 4-3 7-8 7",
    shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
    receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2V3zM9 8h6M9 12h6",
    qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2",
    link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
    mic: "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0V5zM5 11a7 7 0 0 0 14 0M12 18v3",
    folder: "M3 6h6l2 2h10v11H3V6z",
  };
  const icon = (name) => `<svg class="sn-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON_PATHS[name]}"/></svg>`;
  const bubble = (name) => `<span class="sn-ico-bubble">${icon(name)}</span>`;
  const HONOR = new Set(["chị", "anh", "cô", "chú", "bác", "em", "bà", "ông", "dì", "thím", "cậu", "mợ", "đại", "lý", "nhà", "phân", "phối"]);
  function avatar(name) {
    const words = String(name || "?").trim().split(/\s+/);
    // Bỏ danh xưng và ký tự không phải chữ ("&", "-"), vd "Tạp Hóa & Đại Lý Gia Hưng" -> "Đ"
    const core = words.find((w) => /^\p{L}/u.test(w) && !HONOR.has(w.toLowerCase())) || words[0] || "?";
    let h = 0;
    for (const ch of String(name)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return `<span class="sn-avatar c${(h % 5) + 1}">${esc(core.charAt(0).toUpperCase())}</span>`;
  }

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const vnd = (n) => (n ?? 0).toLocaleString("vi-VN") + "đ";
  function parseVndInput(raw) {
    if (raw == null) return null;
    const s = String(raw).trim().toLowerCase().replace(/\s+/g, "");
    if (!s) return null;
    let m = s.match(/^(\d+)tr(\d{1,2})$/);
    if (m) return Math.round((Number(m[1]) + Number(m[2]) / Math.pow(10, m[2].length)) * 1_000_000);
    m = s.match(/^(\d+(?:[.,]\d+)?)tr$/);
    if (m) return Math.round(Number(m[1].replace(",", ".")) * 1_000_000);
    m = s.match(/^(\d+)k(\d{1,2})$/);
    if (m) return Math.round((Number(m[1]) + Number(m[2]) / Math.pow(10, m[2].length)) * 1_000);
    m = s.match(/^(\d+(?:[.,]\d+)?)k$/);
    if (m) return Math.round(Number(m[1].replace(",", ".")) * 1_000);
    const digits = s.replace(/[^\d]/g, "");
    return digits ? parseInt(digits, 10) : NaN;
  }
  const vndShort = (n) => (Math.abs(n) >= 1e6 ? (n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) + " triệu" : vnd(n));
  const ddmm = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "");
  const itemsText = (items) => (items || []).map((i) => `${i.qty} ${i.name}`).join(", ");
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());

  function toast(msg, isErr = false) {
    let t = document.getElementById("sn-toast");
    if (!t) {
      t = document.createElement("div");
      t.id = "sn-toast";
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.className = "sn-toast" + (isErr ? " err" : "");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.add("sn-hidden"), 3400);
  }

  async function login(email, password) {
    const res = await fetch("/api/v1/auth/login", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Đăng nhập thất bại");
    return data;
  }

  class Base {
    constructor(root, opts = {}) {
      this.root = root;
      this.getToken = opts.getToken;
      this.onEvent = opts.onEvent || (() => {});
      this.lastCodes = {};
      this.changed = new Set();
      this.ws = null;
      this.alive = true;
      root.classList.add("sn-root");
    }
    q(sel) { return this.root.querySelector(sel); }

    async call(method, path, body, extraHeaders = {}) {
      const headers = { "Content-Type": "application/json", ...extraHeaders };
      const tok = this.getToken();
      if (tok) headers.Authorization = `Bearer ${tok}`;
      const res = await fetch(path.startsWith("/api") ? path : API + path, {
        method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const err = new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
        err.status = res.status;
        throw err;
      }
      return data;
    }
    async act(fn, okMsg) {
      try {
        const r = await fn();
        if (okMsg) toast(okMsg);
        return r;
      } catch (e) {
        toast(e.message, true);
        return null;
      }
    }

    connectWs(onMessage) {
      if (!this.alive) return;
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${proto}://${location.host}${API}/ws?token=${encodeURIComponent(this.getToken())}`);
      const dot = this.q(".sn-live");
      ws.onopen = () => dot && dot.classList.add("on");
      ws.onclose = () => {
        dot && dot.classList.remove("on");
        if (this.alive && this.ws === ws) setTimeout(() => this.connectWs(onMessage), 1500);
      };
      ws.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.event === "subscribed") return;
        if (m.debt_id) this.changed.add(m.debt_id);
        this.onEvent(m);
        onMessage(m);
      };
      this.ws = ws;
    }
    destroy() {
      this.alive = false;
      if (this.ws) { const w = this.ws; this.ws = null; w.close(); }
      (this.recs || []).forEach((r) => { try { r.abort(); } catch (_) {} });
    }

    codeBadge(relId, code) {
      const prev = this.lastCodes[relId];
      this.lastCodes[relId] = code;
      return `<span class="sn-code${prev && prev !== code ? " flash" : ""}" title="Mã khớp sổ: hai bên thấy cùng một mã">${esc(code)}</span>`;
    }
    debtRow(d, actionsHtml, extraHtml = "") {
      const closed = !OPEN.has(d.status);
      const flash = this.changed.has(d.id) ? " flash" : "";
      const amount = d.paid && d.status !== "settled"
        ? `<span class="sn-money">${vnd(d.balance)}</span> <span class="sn-small sn-muted">/ ${vnd(d.amount)}</span>`
        : `<span class="sn-money">${vnd(d.amount)}</span>`;
      return `<div class="sn-debt${closed ? " closed" : ""}${flash}">
        <div class="sn-debt-top"><div>${amount}</div><span class="sn-status st-${esc(d.status)}">${esc(STATUS[d.status] || d.status)}</span></div>
        <div class="sn-items" title="Dòng nợ #${d.id}">${esc(itemsText(d.items) || "Không ghi món")}<div class="sn-small sn-muted">${ddmm(d.created_at)}${d.snoozed_until ? ` · hẹn trả ${ddmm(d.snoozed_until)}` : ""}</div></div>
        ${extraHtml}
        ${actionsHtml ? `<div class="sn-actions">${actionsHtml}</div>` : ""}
      </div>`;
    }
  }

  // ================================================================ CHỦ QUÁN
  class MerchantView extends Base {
    constructor(root, opts = {}) {
      super(root, opts);
      this.onLinkCode = opts.onLinkCode || (() => {});
      this.mode = opts.mode || "owner"; // owner | staff (nhân viên: chỉ ghi nợ, không thu/sửa/xóa/nhắc)
      this.book = null;
      this.draft = null;
    }

    async mount() {
      this.root.innerHTML = `<div class="sn-loading">Đang mở sổ nợ…</div>`;
      try {
        this.book = await this.call("GET", "/merchant/book");
      } catch (e) {
        if (e.status === 404 && this.mode === "staff") {
          this.root.innerHTML = `<div class="sn-card sn-empty">Quán chưa bật Sổ Nợ hai phía. Nhờ chủ quán bật trước.</div>`;
          return;
        }
        if (e.status === 404) {
          this.industry = await this.call("GET", "/merchant/industry").catch(() => null);
          return this.renderEnable();
        }
        this.root.innerHTML = `<div class="sn-card sn-empty">${esc(e.message)}</div>`;
        return;
      }
      this.industry = this.book.industry || null;
      this.renderShell();
      await this.refresh();
      this.connectWs(() => this.refresh());
    }

    renderEnable() {
      this.root.innerHTML = `<div class="sn-card">
        <div class="sn-label">Sổ Nợ hai phía${this.industry ? ` · ${esc(this.industry.title)}` : ""}</div>
        <p class="sn-small sn-muted">${this.industry ? esc(this.industry.intro) : "Ghi nợ bằng một câu nói, khách xác nhận trong ví của họ, nợ tự gạch khi khách quét QR mua hàng."} Không tính lãi, không tính phí.</p>
        <button class="sn-btn primary" data-x="enable">Bật cho quán</button></div>`;
      this.q('[data-x="enable"]').onclick = async () => {
        if (await this.act(() => this.call("POST", "/merchant/enable"), "Đã bật.")) this.mount();
      };
    }

    renderShell() {
      const owner = this.mode !== "staff";
      const ind = this.industry;
      const samples = (ind && ind.samples && ind.samples.length) ? ind.samples : SAMPLES;
      this.root.innerHTML = `
        <div class="sn-wallet-line"><span>${owner ? (ind ? esc(ind.title) : "Sổ nợ hai phía") : "Ghi nợ tại quầy"}</span><span class="sn-live" title="Realtime">live</span></div>
        ${owner && ind ? `<div class="sn-small sn-muted" style="margin:0 2px 8px">${esc(ind.intro)}</div>` : ""}
        <div class="sn-card">
          <div class="sn-label">Ghi nợ bằng giọng nói</div>
          <div class="sn-voice-row">
            <button class="sn-mic sn-rec-mic" type="button" aria-label="Giữ để nói"></button>
            <textarea class="sn-voice-text" rows="2" placeholder="Giữ mic rồi nói, hoặc gõ: ${esc(samples[0])}"></textarea>
          </div>
          <div class="sn-row sn-gap sn-wrap"><button class="sn-btn primary" data-x="parse">Hiểu câu</button><span class="sn-hint sn-mic-hint"></span></div>
          <div class="sn-chips sn-rec-chips">${samples.map((s) => `<button class="sn-chip" type="button">${esc(s)}</button>`).join("")}</div>
          <div class="sn-draft-box"></div>
        </div>
        <div class="sn-book-list"></div>
        ${owner ? `<details class="sn-card">
          <summary>Kiểm tra ảnh / tin nhắn "đã chuyển khoản"</summary>
          <div class="sn-row sn-gap sn-wrap sn-mt">
            <input class="sn-claim-amount" type="number" placeholder="Số tiền trên ảnh" />
            <input class="sn-claim-ref" placeholder="Mã giao dịch (nếu có)" />
            <button class="sn-btn" data-x="claim">Đối chiếu ví</button>
          </div>
          <div class="sn-claim-result"></div>
        </details>
        <div class="sn-card"><div class="sn-label">Căn cứ ứng vốn ${ind && ["an_uong", "dich_vu"].includes(ind.code) ? "kinh doanh" : "nhập hàng"} <span class="sn-tag sim">Mô phỏng</span></div><div class="sn-capital"></div></div>` : ""}`;
      const text = this.q(".sn-voice-text");
      this.q('[data-x="parse"]').onclick = () => this.parse();
      text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); this.parse(); } });
      this.q(".sn-rec-chips").onclick = (e) => { if (e.target.classList.contains("sn-chip")) { text.value = e.target.textContent; this.parse(); } };
      this.q(".sn-draft-box").onclick = (e) => { const b = e.target.closest("[data-draft]"); if (b) this.draftAction(b.dataset.draft); };
      this.q(".sn-book-list").onclick = (e) => { const b = e.target.closest("[data-act]"); if (b) this.bookAction(b); };
      if (owner) this.q('[data-x="claim"]').onclick = () => this.checkClaim();
      this.setupMic(this.q(".sn-rec-mic"), text, this.q(".sn-mic-hint"), () => this.parse());
    }

    async refresh() {
      const b = await this.act(() => this.call("GET", "/merchant/book"));
      if (!b || !this.alive) return;
      this.book = b;
      this.renderBook();
      if (this.mode !== "staff") this.refreshCapital();
    }

    renderBook() {
      const rels = this.book.relationships;
      this.q(".sn-book-list").innerHTML = rels.length
        ? rels.map((r) => this.relHtml(r)).join("")
        : `<div class="sn-card sn-empty">Chưa có sổ nào. Nói một câu ghi nợ để bắt đầu.</div>`;
      this.changed.clear();
    }

    relHtml(r) {
      const linked = r.link_status === "linked";
      const sub = linked ? "Đã liên kết ví" : r.link_status === "revoked" ? "Khách đã hủy liên kết" : "Chưa liên kết ví";
      const debts = r.debts.slice().reverse().map((d) => {
        let acts = "";
        const staff = this.mode === "staff";
        if (OPEN.has(d.status) && !staff) acts += `<button class="sn-btn" data-act="cash" data-debt="${d.id}" data-bal="${d.balance}">Đã thu tiền mặt</button>`;
        if (COLLECTIBLE.has(d.status) && !staff) acts += `<button class="sn-btn" data-act="remind" data-debt="${d.id}">Nhắc nhẹ</button>`;
        if (OPEN.has(d.status) && !staff) acts += `<button class="sn-btn" data-act="amend" data-debt="${d.id}" data-amount="${d.amount}">Sửa</button>`;
        if (OPEN.has(d.status) && !staff) acts += `<button class="sn-btn danger" data-act="forgive" data-debt="${d.id}">Xóa nợ</button>`;
        let extra = "";
        if (d.status === "disputed") {
          extra = `<div class="sn-note">Khách báo: “${esc(d.dispute_reason)}”${d.dispute_proposed_amount ? ` · khách nhớ là <b>${vnd(d.dispute_proposed_amount)}</b>` : ""}</div>`;
          if (d.dispute_proposed_amount && !staff) acts = `<button class="sn-btn ok" data-act="accept" data-debt="${d.id}" data-amount="${d.dispute_proposed_amount}">Sửa theo khách</button>` + acts;
        }
        if (d.status === "one_sided") extra = `<div class="sn-small sn-muted sn-mt">Chưa xác nhận: không nhắc, không tính vào căn cứ ứng vốn.</div>`;
        return this.debtRow(d, acts, extra);
      }).join("");
      return `<div class="sn-card sn-book">
        <div class="sn-book-head">
          <div>${avatar(r.alias)}<div><b>${esc(r.alias)}</b><div class="sn-small sn-muted">${sub} · ${this.codeBadge(r.relationship_id, r.match_code)}</div></div></div>
          ${linked ? "" : `<button class="sn-btn" data-act="linkcode" data-rel="${r.relationship_id}">Mã liên kết</button>`}
        </div>
        <div class="sn-linkcode" data-lc="${r.relationship_id}"></div>
        ${debts || `<div class="sn-empty sn-small">Sổ trống</div>`}
        <div class="sn-totals"><span>Đã khớp: <b>${vnd(r.balance_confirmed)}</b></span><span>Chưa xác nhận: <b>${vnd(r.balance_unconfirmed)}</b></span></div>
      </div>`;
    }

    async parse() {
      const text = this.q(".sn-voice-text").value.trim();
      if (!text) return toast("Nói hoặc gõ một câu trước đã.", true);
      const btn = this.q('[data-x="parse"]');
      btn.disabled = true;
      this.q(".sn-draft-box").innerHTML = `<div class="sn-draft"><span class="sn-muted">AI đang đọc câu…</span></div>`;
      this.draft = await this.act(() => this.call("POST", "/debts/parse", { text }));
      btn.disabled = false;
      if (this.draft) this.draft.text = text;
      this.renderDraft();
    }

    relById(id) { return id && this.book ? this.book.relationships.find((r) => r.relationship_id === id) : null; }

    renderDraft() {
      const d = this.draft;
      const box = this.q(".sn-draft-box");
      if (!d) { box.innerHTML = ""; return; }
      if (!d.ok) { box.innerHTML = `<div class="sn-draft"><div class="sn-q">${esc((d.questions || []).join(" "))}</div></div>`; return; }
      const label = { ghi_no: "Ghi nợ", tru_no: "Khách trả tiền", xoa_no: "Xóa nợ", hoi: "Hỏi số nợ" }[d.action];
      const prov = String(d.provider || "");
      const provTag = prov.startsWith("rules(fallback)")
        ? `<span class="sn-tag fallback" title="${esc(d.fallback_reason || "")}">AI lỗi · dùng bộ luật dự phòng</span>`
        : prov === "rules" ? `<span class="sn-tag">Bộ luật offline</span>` : `<span class="sn-tag ai">AI · Gemini</span>`;
      const deb = d.debtor || {};
      const rel = this.relById(deb.relationship_id);
      const who = rel ? esc(rel.alias) : deb.status === "new" ? `${esc(d.debtor_mention)} <span class="sn-tag">khách mới</span>` : `<span class="sn-muted">${esc(d.debtor_mention || "?")}</span>`;
      const pc = d.price_check || {};
      const amount = d.amount_vnd ?? d.suggested_amount_vnd ?? (d.full_balance && rel ? rel.balance_confirmed + rel.balance_unconfirmed : null);
      const priceLine = pc.expected_vnd ? `Bảng giá: ${vnd(pc.expected_vnd)} ${pc.status === "ok" ? "✓ khớp" : ""}`
        : (pc.unknown_items || []).length ? `Món chưa có giá: ${esc(pc.unknown_items.join(", "))}` : "";
      let buttons = "";
      if (d.action === "ghi_no") buttons = `<button class="sn-btn primary" data-draft="create">${d.ready ? "Ghi vào sổ" : "Vẫn ghi"}</button>`;
      else if (this.mode === "staff") buttons = `<div class="sn-small sn-muted">Nhân viên chỉ ghi nợ. Thu tiền, sửa hay xóa nợ cần chủ quán.</div>`;
      else if (d.action === "tru_no" && rel) buttons = `<button class="sn-btn primary" data-draft="cash">Xác nhận đã thu tiền mặt</button>
          <div class="sn-small sn-muted sn-mt">Chỉ tiền về ví hoặc chủ quán tự xác nhận tiền mặt mới gạch được nợ. Khách sẽ thấy dòng này trong ví.</div>`;
      else if (d.action === "xoa_no" && rel) buttons = `<button class="sn-btn danger" data-draft="forgive">Xóa nợ (cần nhập lại mật khẩu)</button>`;
      else if (d.action === "hoi" && rel) buttons = `<div>Còn nợ đã khớp <b>${vnd(rel.balance_confirmed)}</b>, chưa xác nhận <b>${vnd(rel.balance_unconfirmed)}</b>.</div>`;
      box.innerHTML = `<div class="sn-draft${d.ready ? " ready" : ""}">
        <div class="sn-row sn-between"><b>Bản nháp: ${esc(label)}</b>${provTag}</div>
        <dl class="sn-kv">
          <dt>Người nợ</dt><dd>${who}</dd>
          <dt>Món</dt><dd>${esc(itemsText(d.items) || "—")}</dd>
          <dt>Số tiền</dt><dd><input class="sn-draft-amount" type="number" value="${amount ?? ""}" style="width:120px" /> ${d.amount_spoken ? `<span class="sn-small sn-muted">“${esc(d.amount_spoken)}”</span>` : ""}</dd>
          ${priceLine ? `<dt>Kiểm tra</dt><dd class="sn-small">${priceLine}</dd>` : ""}
        </dl>
        ${(d.questions || []).map((q) => `<div class="sn-q">${esc(q)}</div>`).join("")}
        <div class="sn-row sn-gap sn-wrap sn-mt">${buttons}<button class="sn-btn ghost" data-draft="cancel">Bỏ</button></div>
      </div>`;
    }

    async draftAction(kind) {
      const d = this.draft;
      if (kind === "cancel") { this.draft = null; return this.renderDraft(); }
      const amount = parseInt(this.q(".sn-draft-amount").value, 10);
      const relId = d.debtor && d.debtor.relationship_id;
      if (kind === "create") {
        if (!amount || amount <= 0) return toast("Nhập số tiền trước đã.", true);
        const body = { amount, items: d.items, source_text: d.text };
        if (relId) body.relationship_id = relId;
        else if (d.debtor_mention) body.new_alias = d.debtor_mention;
        else return toast("Câu nói chưa có tên người nợ.", true);
        const r = await this.act(() => this.call("POST", "/debts", body, { "Idempotency-Key": uuid() }));
        if (!r) return;
        this.changed.add(r.debt.id);
        toast(r.debt.status === "one_sided" ? "Đã ghi. Khách chưa liên kết ví nên đây là sổ một phía." : "Đã ghi. Đang chờ khách xác nhận trong ví.");
      } else if (kind === "cash") {
        await this.cashAcross(relId, amount);
      } else if (kind === "forgive") {
        const rel = this.relById(relId);
        const open = rel.debts.filter((x) => OPEN.has(x.status));
        if (!open.length) return toast("Sổ này không còn nợ.", true);
        const pw = prompt(`Xóa ${open.length} dòng nợ của ${rel.alias}. Nhập lại mật khẩu để xác thực:`);
        if (!pw) return;
        for (const x of open) await this.act(() => this.call("POST", `/debts/${x.id}/forgive`, { password: pw }));
      }
      this.draft = null;
      this.q(".sn-voice-text").value = "";
      this.renderDraft();
      this.refresh();
    }

    async cashAcross(relId, amount) {
      if (!amount || amount <= 0) return toast("Nhập số tiền trước đã.", true);
      const rel = this.relById(relId);
      const prio = { confirmed_locked: 0, partially_paid: 1, pending_confirm: 2, one_sided: 3, disputed: 4 };
      const openDebts = rel.debts
        .filter((x) => OPEN.has(x.status))
        .slice()
        .sort((a, b) => (prio[a.status] ?? 9) - (prio[b.status] ?? 9) || a.id - b.id);
      let left = amount;
      for (const x of openDebts) {
        if (left <= 0) break;
        const part = Math.min(left, x.balance);
        if (!(await this.act(() => this.call("POST", `/debts/${x.id}/cash-received`, { amount: part })))) return;
        left -= part;
      }
      toast(left > 0 ? `Đã gạch hết nợ, thừa ${vnd(left)}.` : `Đã ghi nhận ${vnd(amount)} tiền mặt.`);
    }

    async bookAction(btn) {
      const id = btn.dataset.debt;
      switch (btn.dataset.act) {
        case "linkcode": {
          const r = await this.act(() => this.call("POST", `/relationships/${btn.dataset.rel}/link-code`));
          if (r) {
            this.q(`[data-lc="${btn.dataset.rel}"]`).innerHTML = `<div class="sn-linkcode-box">
              <div class="sn-small sn-muted">${esc(this.industry && this.industry.link_hint ? this.industry.link_hint : "Đưa khách nhập mã này trong ví MoMo.")} Mã hết hạn sau 10 phút.</div>
              <div class="sn-linkcode-num">${esc(r.code)}</div></div>`;
            this.onLinkCode(r.code);
          }
          return;
        }
        case "cash": {
          const v = prompt("Khách đưa bao nhiêu tiền mặt? (VD: 50000, 50.000 hoặc 50k)", btn.dataset.bal);
          if (v !== null) {
            const amt = parseVndInput(v);
            if (!amt || amt <= 0) return toast("Số tiền không hợp lệ.", true);
            await this.act(() => this.call("POST", `/debts/${id}/cash-received`, { amount: amt }), "Đã ghi nhận tiền mặt. Khách thấy trong ví.");
          }
          break;
        }
        case "remind": {
          const r = await this.act(() => this.call("POST", `/debts/${id}/remind`));
          if (r) toast("Đã gửi nhắc trong ứng dụng: " + r.message);
          break;
        }
        case "amend": {
          const v = prompt("Số tiền đúng là bao nhiêu? (VD: 85000 hoặc 85.000) Khách sẽ phải xác nhận lại.", btn.dataset.amount);
          if (v !== null) {
            const amt = parseVndInput(v);
            if (!amt || amt <= 0) return toast("Số tiền không hợp lệ.", true);
            await this.act(() => this.call("POST", `/debts/${id}/amend`, { amount: amt, reason: "Chủ quán sửa" }), "Đã sửa, chờ khách xác nhận lại.");
          }
          break;
        }
        case "accept":
          await this.act(() => this.call("POST", `/debts/${id}/amend`, { amount: parseInt(btn.dataset.amount, 10), reason: "Sửa theo khách" }), "Đã sửa theo khách, chờ khách xác nhận lại.");
          break;
        case "forgive": {
          const pw = prompt("Xóa nợ cần xác thực lại. Nhập mật khẩu:");
          if (pw) await this.act(() => this.call("POST", `/debts/${id}/forgive`, { password: pw }), "Đã xóa nợ.");
          break;
        }
      }
      this.refresh();
    }

    async checkClaim() {
      const amount = parseInt(this.q(".sn-claim-amount").value, 10);
      if (!amount) return toast("Nhập số tiền trên ảnh.", true);
      const r = await this.act(() => this.call("POST", "/claims/screenshot", { claimed_amount: amount, claimed_ref: this.q(".sn-claim-ref").value.trim() }));
      if (r) this.q(".sn-claim-result").innerHTML = `<div class="sn-verdict ${r.verdict === "money_received" ? "ok" : "bad"}">
        ${r.verdict === "money_received" ? "✓" : "✗"} ${esc(r.message)}
        ${r.matched_payment ? `<div class="sn-small">Giao dịch ${esc(r.matched_payment.wallet_txn_ref)} · ${vnd(r.matched_payment.amount)}</div>` : ""}
        <div class="sn-small">Sổ nợ không thay đổi.</div></div>`;
    }
    fillClaim(ref, amount) {
      const a = this.q(".sn-claim-amount"), r = this.q(".sn-claim-ref");
      if (a && r) { a.value = amount; r.value = ref; }
    }

    async refreshCapital() {
      const r = await this.act(() => this.call("GET", "/merchant/capital-offer"));
      const el = this.q(".sn-capital");
      if (!r || !el) return;
      el.innerHTML = `<dl class="sn-kv">
          <dt>Bán chịu đã khớp</dt><dd class="sn-money">${vnd(r.confirmed_credit_sales)}</dd>
          <dt>Trả qua ví</dt><dd>${vnd(r.repaid_via_wallet_independent)} · ${r.independent_payer_wallets} ví độc lập</dd>
          <dt>Đúng hẹn</dt><dd>${r.on_time_rate == null ? "—" : Math.round(r.on_time_rate * 100) + "%"}</dd>
        </dl>
        ${r.eligible ? `<div class="sn-verdict ok">Gợi ý ứng vốn: ${vnd(r.indicative_amount)}</div>` : r.reasons.map((x) => `<div class="sn-q">${esc(x)}</div>`).join("")}
        <div class="sn-small sn-muted sn-mt">${esc(r.disclaimer)}</div>`;
    }

    setupMic(btn, text, hint, onDone) {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { btn.disabled = true; hint.textContent = "Trình duyệt chưa hỗ trợ giọng nói; hãy gõ chữ hoặc dùng Chrome."; return; }
      const rec = new SR();
      rec.lang = "vi-VN"; rec.interimResults = true; rec.continuous = true;
      let finalText = "";
      rec.onresult = (e) => {
        let interim = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          if (e.results[i].isFinal) finalText += e.results[i][0].transcript; else interim += e.results[i][0].transcript;
        }
        text.value = (finalText + interim).trim();
      };
      rec.onerror = (e) => { hint.textContent = "Lỗi micro: " + e.error + ". Có thể gõ chữ thay thế."; };
      rec.onend = () => { btn.classList.remove("rec"); if (this.alive && text.value.trim()) onDone(); };
      const start = (e) => { e.preventDefault(); finalText = ""; text.value = ""; btn.classList.add("rec"); hint.textContent = "Đang nghe… thả nút khi nói xong"; try { rec.start(); } catch (_) {} };
      const stop = () => { if (btn.classList.contains("rec")) { hint.textContent = ""; rec.stop(); } };
      btn.addEventListener("pointerdown", start);
      btn.addEventListener("pointerup", stop);
      btn.addEventListener("pointerleave", stop);
      hint.textContent = "Giữ mic để nói (trình duyệt xử lý giọng nói).";
      (this.recs = this.recs || []).push(rec);
    }
  }

  // ================================================================ KHÁCH
  class CustomerView extends Base {
    constructor(root, opts = {}) {
      super(root, opts);
      this.onPaid = opts.onPaid || (() => {});
      this.wording = null;
      this.shops = [];
      this.quote = null;
      this.prefillCode = "";
    }

    async mount() {
      this.root.innerHTML = `<div class="sn-loading">Đang mở ví…</div>`;
      try {
        [this.wording, this.shops] = await Promise.all([this.call("GET", "/consents/wording"), this.call("GET", "/shops")]);
      } catch (e) {
        this.root.innerHTML = `<div class="sn-card sn-empty">${esc(e.message)}</div>`;
        return;
      }
      this.root.onclick = (e) => this.onClick(e);
      await this.refresh();
      this.connectWs(() => this.refresh());
    }

    setLinkCode(code) {
      this.prefillCode = code;
      const inp = this.q(".sn-link-code");
      if (inp) inp.value = code;
    }

    async refresh() {
      const me = await this.act(() => this.call("GET", "/me/debts"));
      if (!me || !this.alive) return;
      const keep = { purchase: this.q(".sn-purchase")?.value, shop: this.q(".sn-shop")?.value, code: this.q(".sn-link-code")?.value };
      const books = me.books.map((b) => this.bookHtml(b)).join("");
      const shopOpts = this.shops.map((s) => `<option value="${esc(s.merchant_id)}">${esc(s.shop_name)}${s.verified ? " ✓" : ""}</option>`).join("");
      this.root.innerHTML = `
        <div class="sn-wallet-line"><span>Ví ${esc(me.wallet_id)}</span><span class="sn-live" title="Realtime">live</span></div>
        ${books || `<div class="sn-card sn-empty">Bạn chưa có sổ nợ nào được liên kết.</div>`}
        <div class="sn-card sn-checkout">
          <div class="sn-label">Quét QR thanh toán</div>
          <div class="sn-row sn-gap sn-wrap">
            <select class="sn-shop">${shopOpts}</select>
            <input class="sn-purchase" type="number" placeholder="Tiền hàng" value="20000" style="width:110px" />
            <button class="sn-btn primary" data-c="quote">Quét mã</button>
          </div>
          <div class="sn-quote"></div>
        </div>
        <div class="sn-card">
          <div class="sn-label">Liên kết sổ với quán</div>
          <div class="sn-small sn-muted">Nhập mã 6 số chủ quán đưa ở quầy. Quán không cần danh bạ của bạn.</div>
          <div class="sn-row sn-gap sn-mt"><input class="sn-link-code" inputmode="numeric" maxlength="6" placeholder="Mã 6 số" style="width:110px" />
            <button class="sn-btn primary" data-c="link">Liên kết</button></div>
          <label class="sn-consent"><input type="checkbox" class="sn-link-agree" /> <span>${esc(this.wording.link_ledger.text)}</span></label>
        </div>`;
      if (keep.purchase) this.q(".sn-purchase").value = keep.purchase;
      // Mặc định chọn quán mà khách đang có sổ (giống cảnh quét QR ở quán quen).
      const defaultShop = keep.shop || (me.books[0] && me.books[0].merchant_id);
      if (defaultShop) this.q(".sn-shop").value = defaultShop;
      this.q(".sn-link-code").value = keep.code || this.prefillCode || "";
      this.ws && this.ws.readyState === 1 && this.q(".sn-live").classList.add("on");
      this.changed.clear();
      if (this.quote) this.renderQuote();
    }

    bookHtml(b) {
      const debts = b.debts.slice().reverse().map((d) => {
        let acts = "";
        if (d.status === "pending_confirm") acts = `<button class="sn-btn ok" data-c="confirm" data-debt="${d.id}">Đúng</button><button class="sn-btn danger" data-c="dispute" data-debt="${d.id}">Không đúng</button>`;
        else if (COLLECTIBLE.has(d.status)) acts = `<button class="sn-btn" data-c="snooze" data-debt="${d.id}">Hẹn ngày trả</button>`;
        const extra = d.status === "pending_confirm" ? `<div class="sn-small sn-mt">Quán vừa ghi khoản này. Bấm <b>Đúng</b> để hai bên cùng khóa sổ.</div>` : "";
        return this.debtRow(d, acts, extra);
      }).join("");
      const owed = b.debts.filter((d) => COLLECTIBLE.has(d.status)).reduce((s, d) => s + d.balance, 0);
      const pending = b.debts.filter((d) => d.status === "pending_confirm" || d.status === "disputed").reduce((s, d) => s + d.balance, 0);
      const remind = b.reminders_consent_id
        ? `<button class="sn-btn ghost" data-c="remind-off" data-consent="${b.reminders_consent_id}">Tắt nhắc nợ</button>`
        : `<button class="sn-btn ghost" data-c="remind-on" data-rel="${b.relationship_id}">Cho phép quán nhắc nhẹ</button>`;
      return `<div class="sn-card sn-book">
        <div class="sn-book-head"><div>${avatar(b.shop_name.replace(/^Tạp hóa\s*(&\s*Đại lý\s*)?/i, ""))}<div><b>${esc(b.shop_name)}</b><div class="sn-small sn-muted">${b.book_title ? `${esc(b.book_title)} · ` : ""}${b.shop_verified ? `<span class="sn-tag verified">✓ Quán đã xác minh</span> · ` : ""}${this.codeBadge(b.relationship_id, b.match_code)}</div></div></div></div>
        ${debts}
        <div class="sn-totals"><span>Đã khớp: <b>${vnd(owed)}</b>${pending ? ` · chờ bạn xác nhận: <b>${vnd(pending)}</b>` : ""}</span>${remind}</div>
      </div>`;
    }

    async onClick(e) {
      const b = e.target.closest("[data-c]");
      if (!b) return;
      const id = b.dataset.debt;
      switch (b.dataset.c) {
        case "confirm": await this.act(() => this.call("POST", `/debts/${id}/confirm`), "Đã xác nhận. Sổ hai bên đã khóa."); break;
        case "dispute": {
          const reason = prompt("Sai ở đâu? (VD: em lấy 1 gói mì thôi)");
          if (!reason) return;
          const v = prompt("Bạn nhớ là bao nhiêu tiền? (VD: 58.000 hoặc để trống nếu không nhớ)");
          const body = { reason };
          const proposed = parseVndInput(v);
          if (proposed && proposed > 0) body.proposed_amount = proposed;
          await this.act(() => this.call("POST", `/debts/${id}/dispute`, body), "Đã báo quán. Quán sẽ sửa và gửi lại.");
          break;
        }
        case "snooze": {
          const d = new Date(Date.now() + 7 * 864e5).toISOString().slice(0, 10);
          const v = prompt("Hẹn trả ngày nào? (YYYY-MM-DD, trong 60 ngày)", d);
          if (v) await this.act(() => this.call("POST", `/debts/${id}/snooze`, { until: v }), "Đã hẹn. Quán sẽ không nhắc trước ngày này.");
          break;
        }
        case "remind-on": {
          const w = this.wording.reminders;
          if (!confirm(w.text)) return;
          await this.act(() => this.call("POST", "/consents", { relationship_id: +b.dataset.rel, scope: "reminders", agree: true, wording_version: w.version }), "Đã bật nhắc nợ.");
          break;
        }
        case "remind-off": await this.act(() => this.call("DELETE", `/consents/${b.dataset.consent}`), "Đã tắt nhắc nợ."); break;
        case "link": {
          if (!this.q(".sn-link-agree").checked) return toast("Bạn cần đọc và tích đồng ý trước khi liên kết.", true);
          const r = await this.act(() => this.call("POST", "/me/links", { code: this.q(".sn-link-code").value.trim(), agree: true, wording_version: this.wording.link_ledger.version }));
          if (r) { toast(`Đã liên kết với ${r.shop_name}. Mã khớp sổ: ${r.match_code}`); this.prefillCode = ""; this.q(".sn-link-code").value = ""; }
          break;
        }
        case "quote": return this.getQuote();
        case "pay": return this.pay();
        default: return;
      }
      this.refresh();
    }

    async getQuote() {
      const purchase = parseInt(this.q(".sn-purchase").value, 10) || 0;
      const merchantId = this.q(".sn-shop").value;
      this.quote = await this.act(() => this.call("POST", "/checkout/quote", { merchant_id: merchantId, purchase_amount: purchase }));
      if (this.quote) this.quote.merchant_id = merchantId;
      this.renderQuote();
    }

    renderQuote() {
      const q = this.quote, box = this.q(".sn-quote");
      if (!q || !box) return;
      const sug = q.suggestion;
      box.innerHTML = `<div class="sn-mt">
        <div class="sn-pay-line"><span>Tiền hàng · ${esc(q.shop_name)}</span><span class="sn-money">${vnd(q.purchase_amount)}</span></div>
        ${sug ? `<label class="sn-consent sn-ink"><input type="checkbox" class="sn-pay-debt" /> <span><b>${esc(sug.label)}</b><br/><span class="sn-muted">Trả một lần cho cả hai, sổ tự gạch.</span></span></label>`
              : `<div class="sn-small sn-muted">${q.linked ? "Không có khoản nợ đã khớp nào." : "Chưa liên kết sổ với quán này."}</div>`}
        <div class="sn-pay-line"><span>Tổng thanh toán</span><span class="sn-pay-total">${vnd(q.purchase_amount)}</span></div>
        <button class="sn-btn primary sn-full" data-c="pay">Thanh toán bằng ví (giả lập)</button>
      </div>`;
      const cb = this.q(".sn-pay-debt");
      if (cb) cb.onchange = () => { this.q(".sn-pay-total").textContent = vnd(cb.checked ? sug.amount : q.purchase_amount); };
    }

    async pay() {
      const q = this.quote;
      const withDebt = !!(this.q(".sn-pay-debt") && this.q(".sn-pay-debt").checked);
      const amount = withDebt ? q.suggestion.amount : q.purchase_amount;
      if (amount <= 0) return toast("Số tiền phải lớn hơn 0.", true);
      const r = await this.act(() => this.call("POST", "/sim/payments", {
        merchant_id: q.merchant_id, purchase_amount: q.purchase_amount,
        debt_allocations: withDebt ? q.suggestion.debt_allocations : [], amount,
      }, { "Idempotency-Key": uuid() }));
      if (r) {
        toast(r.settled_debt_ids.length ? `Đã trả ${vnd(r.amount)}. Gạch xong ${r.settled_debt_ids.length} khoản nợ.` : `Đã trả ${vnd(r.amount)} (${r.wallet_txn_ref}).`);
        this.onPaid(r);
      }
      this.quote = null;
      this.refresh();
    }
  }

  return { MerchantView, CustomerView, login, toast, esc };
})();
