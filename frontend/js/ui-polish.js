/* Gọn thông tin: đoạn mô tả dài trực tiếp trong thẻ chỉ hiện 2 dòng, bấm để mở hết.
 * Chạy lại mỗi khi giao diện vẽ lại; chỉ gắn class, không đổi nội dung. */
"use strict";
(() => {
  // Số tiền kiểu Anh từ backend ("40,500,000đ") -> kiểu Việt ("40.500.000đ"); chỉ đổi khi có đơn vị tiền phía sau
  const MONEY_EN = /(^|[^\d,.])(\d{1,3})((?:,\d{3})+)(?=\s?(?:đ|VNĐ|VND|đồng))/g;
  function fixMoney(root) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.parentElement && n.parentElement.closest("input,textarea,code,pre,script,style") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    const hits = [];
    while (w.nextNode()) { MONEY_EN.lastIndex = 0; if (MONEY_EN.test(w.currentNode.nodeValue)) hits.push(w.currentNode); }
    hits.forEach((t) => { t.nodeValue = t.nodeValue.replace(MONEY_EN, (m, pre, a, b) => pre + a + b.replace(/,/g, ".")); });
  }

  function polish(root) {
    fixMoney(root);
    root.querySelectorAll(".card > .muted-sm:not(.clampable)").forEach((el) => {
      if (el.closest(".alert-clean, .callout, .moni-draft-card, .sheet-summary-box, [data-no-clamp]")) return;
      if (el.querySelector("input, select, textarea, button, a")) return; // có điều khiển thì không cắt
      if ((el.textContent || "").length < 130) return;
      el.classList.add("clampable");
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-expanded", "false");
      el.title = "Bấm để xem đầy đủ";
      const toggle = () => {
        const open = el.classList.toggle("open");
        el.setAttribute("aria-expanded", String(open));
      };
      el.addEventListener("click", toggle);
      el.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggle();
        }
      });
    });
  }
  let queued = false;
  const run = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; polish(document.body); }); };
  document.addEventListener("DOMContentLoaded", () => {
    polish(document.body);
    new MutationObserver(run).observe(document.body, { childList: true, subtree: true });
  });
})();

/* Hiệu ứng "chữ chạy ra" cho câu trả lời mới của Moni (kiểu streaming của các trợ lý AI).
 * - Chỉ chạy cho kết quả vừa nhận (app gọi MoniReveal.expect / expectWhen), tin cũ hiện ngay.
 * - Từng từ hiện dần (mờ -> rõ), bảng/đường kẻ hiện theo khối, con trỏ nhấp nháy ở cuối.
 * - Giao diện vẽ lại giữa chừng thì chạy tiếp từ chỗ đang dở; prefers-reduced-motion thì hiện ngay. */
const MoniReveal = (() => {
  const pending = new Set();
  const lazy = [];
  const progress = new Map();
  const reduce = () => window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function expect(key) { if (key) pending.add(key); }
  function expectWhen(resolver) { lazy.push(resolver); }

  function wrapWords(block, units) {
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    const texts = [];
    while (walker.nextNode()) texts.push(walker.currentNode);
    texts.forEach((t) => {
      if (!t.nodeValue.trim()) return;
      const frag = document.createDocumentFragment();
      t.nodeValue.split(/(\s+)/).forEach((tok) => {
        if (!tok) return;
        if (/^\s+$/.test(tok)) { frag.appendChild(document.createTextNode(tok)); return; }
        const sp = document.createElement("span");
        sp.className = "rv-w";
        sp.textContent = tok;
        frag.appendChild(sp);
        units.push(sp);
      });
      t.parentNode.replaceChild(frag, t);
    });
  }

  function animate(host, key) {
    const target = host.querySelector(".md") || host;
    if (reduce()) { pending.delete(key); return; }
    const units = [];
    [...target.children].forEach((block) => {
      if (block.matches(".md-table, .md-hr")) { block.classList.add("rv-block"); units.push(block); }
      else wrapWords(block, units);
    });
    if (!units.length) { pending.delete(key); return; }
    host.classList.add("rv-running");
    const caret = document.createElement("span");
    caret.className = "rv-caret";
    const feed = host.closest(".moni-chat-feed");
    let shown = Math.min(progress.get(key) || 0, units.length);
    for (let i = 0; i < shown; i++) units[i].classList.add("rv-on");
    const rate = Math.max(40, units.length / 2.5);  // đơn vị / giây
    let last = performance.now(), acc = 0;
    function place() {
      const u = units[Math.max(0, shown - 1)];
      if (u.classList.contains("rv-block")) u.after(caret); else u.after(caret);
    }
    function step(now) {
      if (!host.isConnected) return;                     // bị vẽ lại: phần tử mới sẽ chạy tiếp từ progress
      acc += ((now - last) / 1000) * rate; last = now;
      const n = Math.floor(acc);
      if (n > 0) {
        acc -= n;
        const end = Math.min(units.length, shown + n);
        for (let i = shown; i < end; i++) units[i].classList.add("rv-on");
        shown = end;
        progress.set(key, shown);
        place();
        if (feed && feed.scrollHeight - feed.scrollTop - feed.clientHeight < 120) feed.scrollTop = feed.scrollHeight;
      }
      if (shown < units.length) { requestAnimationFrame(step); return; }
      caret.remove();
      host.classList.remove("rv-running");
      host.classList.add("rv-done");
      pending.delete(key);
      progress.delete(key);
    }
    place();
    requestAnimationFrame(step);
  }

  function scan(root) {
    for (let i = lazy.length - 1; i >= 0; i--) {
      const k = lazy[i]();
      if (k) { pending.add(k); lazy.splice(i, 1); }
    }
    if (!pending.size) return;
    root.querySelectorAll("[data-reveal]").forEach((el) => {
      const k = el.dataset.reveal;
      if (!k || !pending.has(k) || el.__rv) return;
      el.__rv = true;
      el.classList.add("rv-enter");
      animate(el, k);
    });
  }

  let queued = false;
  const run = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; scan(document.body); }); };
  document.addEventListener("DOMContentLoaded", () => new MutationObserver(run).observe(document.body, { childList: true, subtree: true }));
  return { expect, expectWhen };
})();
window.MoniReveal = MoniReveal;
