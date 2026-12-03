/* Bộ icon nét tự vẽ cho Moni Merchant (24x24, màu theo currentColor). Không dùng asset của MoMo.
 *
 *   MoniIcons.svg("wallet")   -> chuỗi <svg> để chèn vào template
 *   MoniIcons.hydrate(root)   -> thay emoji trong text bằng icon (tự chạy khi giao diện vẽ lại)
 *
 * Vì sao thay emoji lúc chạy: app.js có ~120 emoji rải trong template; thay ở một chỗ giúp mọi màn
 * (kể cả code viết sau) dùng cùng bộ icon mà không phải sửa từng dòng. Emoji trong ô nhập liệu không bị đụng.
 */
"use strict";

const MoniIcons = (() => {
  const P = {
    home: "M3 10.5 12 3l9 7.5M5 9v11h5v-6h4v6h5V9",
    wallet: "M3 7h15a3 3 0 0 1 3 3v8a2 2 0 0 1-2 2H3zM3 7l12-4v4M17 13.5h.01",
    cashflow: "M3 17l6-6 4 4 8-8M15 7h6v6",
    trendDown: "M3 7l6 6 4-4 8 8M15 17h6v-6",
    sparkle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z",
    shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
    receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2V3zM9 8h6M9 12h6M9 16h3",
    book: "M4 4h11a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3V4zM18 20H7M8 8h6M8 12h6",
    mic: "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0V5zM5 11a7 7 0 0 0 14 0M12 18v3",
    eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
    eyeOff: "M3 3l18 18M10.6 5.1A10.6 10.6 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6C3.9 8.4 2 12 2 12s3.5 7 10 7c1.8 0 3.4-.5 4.8-1.3M9.9 9.9a3 3 0 0 0 4.2 4.2",
    lock: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4M12 15v2",
    speaker: "M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 0 1 0 6M19.5 6.5a8 8 0 0 1 0 11",
    alert: "M12 3l10 18H2L12 3zM12 10v5M12 18h.01",
    chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
    scale: "M12 3v18M7 21h10M4 7h16M7 7l-3 7a3 3 0 0 0 6 0zM17 7l-3 7a3 3 0 0 0 6 0z",
    check: "M5 12.5l4.5 4.5L19 7",
    close: "M6 6l12 12M18 6L6 18",
    box: "M3 7.5 12 3l9 4.5v9L12 21l-9-4.5zM3 7.5l9 4.5 9-4.5M12 12v9",
    scissors: "M8.5 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM8.5 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM8 7.5 20 18M8 16.5 20 6",
    undo: "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
    calculator: "M6 3h12v18H6zM9 7h6M9 11h.01M12 11h.01M15 11h.01M9 14h.01M12 14h.01M15 14h.01M9 17h.01M12 17h.01M15 17h.01",
    camera: "M4 8h3l2-3h6l2 3h3v11H4zM12 17a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
    briefcase: "M3 8h18v12H3zM9 8V5h6v3M3 13h18",
    coffee: "M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2.5 2.5 0 0 1 0 5h-2M8 3v3M12 3v3",
    store: "M4 9l1.5-5h13L20 9M4 9h16M4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9M5 11v9h14v-9M10 20v-5h4v5",
    truck: "M2 6h12v10H2zM14 10h4l3 3v3h-7M8 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM19 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
    inbox: "M3 13l3-8h12l3 8v6H3zM3 13h5l1 2h6l1-2h5",
    outbox: "M12 3v10M8 7l4-4 4 4M3 13h5l1 2h6l1-2h5v6H3z",
    cash: "M2 7h20v10H2zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM5 10v4M19 10v4",
    sprout: "M12 21v-9M12 12c0-4.4-3.1-7-7.5-7 0 4.4 3.1 7 7.5 7zM12 14c0-3.6 2.6-5.8 6.3-5.8 0 3.6-2.6 5.8-6.3 5.8z",
    bolt: "M13 2 4 14h7l-1 8 9-12h-7z",
    phone: "M7 2h10v20H7zM11 18h2",
    pause: "M8 5v14M16 5v14",
    folder: "M3 6h6l2 2h10v11H3z",
    download: "M12 4v11M7 10l5 5 5-5M5 20h14",
    search: "M18 11a7 7 0 1 1-14 0 7 7 0 0 1 14 0zM16 16l5 5",
    clip: "M20 11.5 12 19.5a5 5 0 0 1-7-7l8-8a3.3 3.3 0 0 1 4.7 4.7l-8 8a1.7 1.7 0 0 1-2.4-2.4l7.3-7.3",
    note: "M5 3h10l4 4v14H5zM14 3v5h5M8 12h8M8 16h6",
    bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z",
    lifebuoy: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM5.6 5.6l3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6",
    user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM4 21a8 8 0 0 1 16 0",
    refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
    handshake: "M2 11l4-4 4 2 3-2 4 1 5 4M6 13l3.5 3.5a2 2 0 0 0 2.8 0L18 11M9.5 10.5l3 3",
    bag: "M5 8h14l-1 13H6zM9 8V6a3 3 0 0 1 6 0v2",
    drop: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z",
    ruler: "M3 17 17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
    bell: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
    logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
    chevron: "M9 6l6 6-6 6",
    star: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z",
  };

  // Emoji đang có trong app -> icon. Emoji không có trong bảng thì giữ nguyên.
  const EMOJI = {
    "✨": "sparkle", "🧾": "receipt", "📒": "book", "✅": "check", "✓": "check", "✕": "close", "⚠️": "alert", "⚠": "alert",
    "📦": "box", "💇": "scissors", "↩️": "undo", "↩": "undo", "🤖": "sparkle", "🧮": "calculator", "📷": "camera",
    "💼": "briefcase", "☕": "coffee", "🥤": "coffee", "🏪": "store", "🔒": "lock", "🚚": "truck", "📥": "inbox", "📤": "outbox",
    "💵": "cash", "📈": "cashflow", "📉": "trendDown", "🎙️": "mic", "🎙": "mic", "👁️": "eye", "👁": "eye", "🙈": "eyeOff",
    "🌱": "sprout", "🛡️": "shield", "🛡": "shield", "⚡": "bolt", "📲": "phone", "⏸": "pause", "⏸️": "pause",
    "🚨": "alert", "📚": "book", "💧": "drop", "🗂️": "folder", "🗂": "folder", "⬇": "download", "⬇️": "download",
    "🔎": "search", "🔍": "search", "📎": "clip", "📊": "chart", "📝": "note", "💡": "bulb", "🛟": "lifebuoy",
    "⚖️": "scale", "⚖": "scale", "📐": "ruler", "🧑‍🍳": "user", "🧑": "user", "↻": "refresh", "↺": "refresh", "🏠": "home",
    "🔊": "speaker", "🤝": "handshake", "🙋": "user", "🛍️": "bag", "🛍": "bag", "💰": "wallet", "🔔": "bell", "💬": "chat", "📋": "note", "📌": "clip", "📅": "note", "⏰": "bell", "💸": "cash", "🏦": "store", "✔️": "check", "✔": "check", "❗": "alert", "❌": "close", "🎯": "star", "📞": "phone", "🧠": "sparkle", "📑": "receipt", "🗓️": "note", "🗓": "note", "👉": "chevron", "➡️": "chevron", "➡": "chevron",
    "↪": "chevron", "▾": null, "▴": null,
  };
  const KEYS = Object.keys(EMOJI).filter((k) => EMOJI[k]).sort((a, b) => b.length - a.length);
  const RE = new RegExp(KEYS.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "INPUT", "CODE", "PRE", "svg", "SVG"]);

  function svg(name, cls = "") {
    const d = P[name];
    if (!d) return "";
    return `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="${d}"/></svg>`;
  }

  function node(name) {
    const span = document.createElement("span");
    span.className = "ic-wrap";
    span.innerHTML = svg(name);
    return span;
  }

  function hydrateText(t) {
    const text = t.nodeValue;
    RE.lastIndex = 0;
    if (!RE.test(text)) return;
    const parent = t.parentNode;
    if (!parent) return;
    // <option> không chứa được SVG: chỉ bỏ emoji
    if (parent.nodeName === "OPTION") { t.nodeValue = text.replace(RE, "").replace(/️/g, "").trim(); return; }
    const frag = document.createDocumentFragment();
    let last = 0;
    text.replace(RE, (m, idx) => {
      if (idx > last) frag.appendChild(document.createTextNode(text.slice(last, idx)));
      frag.appendChild(node(EMOJI[m]));
      last = idx + m.length;
      return m;
    });
    const rest = text.slice(last).replace(/^️/, "");
    if (rest) frag.appendChild(document.createTextNode(rest));
    parent.replaceChild(frag, t);
  }

  function hydrate(root) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(n) {
        for (let p = n.parentNode; p && p !== root.parentNode; p = p.parentNode) {
          if (SKIP.has(p.nodeName)) return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const batch = [];
    while (walker.nextNode()) batch.push(walker.currentNode);
    batch.forEach(hydrateText);
  }

  // Tự chạy khi giao diện vẽ lại (innerHTML), gom theo từng khung hình
  let queued = false;
  function schedule() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; hydrate(document.body); });
  }
  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", () => {
      hydrate(document.body);
      new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
    });
  }

  return { svg, hydrate, names: Object.keys(P) };
})();
