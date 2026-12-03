/* Bộ icon thân thiện cho Moni Merchant:
 * 1) MoniIcons.svg(name)      -> icon nét mềm 2 tông (duotone) đồng bộ
 * 2) MoniIcons.cuteTile(kind) -> icon nhiều màu phong cách ví hiện đại cho ô tiện ích, chọn quán & cảnh báo
 * 3) MoniIcons.hydrate(root)  -> thay emoji trong text bằng icon nét gọn (không đụng input/textarea)
 */
"use strict";

const MoniIcons = (() => {
  const P = {
    home: "M3 11 10.5 4a2.2 2.2 0 0 1 3 0L21 11M5 9.5V18a3 3 0 0 0 3 3h2v-5a2 2 0 0 1 4 0v5h2a3 3 0 0 0 3-3V9.5",
    wallet: "M5 7h13a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V7a3 3 0 0 1 2-2.8L15 2v5M21 12h-4a2 2 0 0 0 0 4h4M17.5 14h.01",
    cashflow: "M3 17l6-6 4 4 8-8M15 7h6v6",
    trendDown: "M3 7l6 6 4-4 8 8M15 17h6v-6",
    sparkle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z",
    sparkles: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z",
    shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
    receipt: "M7 3h10a2 2 0 0 1 2 2v15l-3-1.5-4 2-4-2L5 20V5a2 2 0 0 1 2-2ZM9 8h6M9 12h6M9 16h3",
    book: "M4 5a2 2 0 0 1 2-2h10a3 3 0 0 1 3 3v14a1 1 0 0 1-1 1H6.5A2.5 2.5 0 0 1 4 18.5V5ZM18 19H6.5A1.5 1.5 0 0 0 5 20.5M8 8h6M8 12h5",
    mic: "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0V5zM5 11a7 7 0 0 0 14 0M12 18v3",
    eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
    eyeOff: "M3 3l18 18M10.6 5.1A10.6 10.6 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.6 6.6C3.9 8.4 2 12 2 12s3.5 7 10 7c1.8 0 3.4-.5 4.8-1.3M9.9 9.9a3 3 0 0 0 4.2 4.2",
    lock: "M7 11h10a3 3 0 0 1 3 3v4a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-4a3 3 0 0 1 3-3ZM8 11V7a4 4 0 0 1 8 0v4M12 15v2",
    speaker: "M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 0 1 0 6M19.5 6.5a8 8 0 0 1 0 11",
    alert: "M12 3l10 18H2L12 3zM12 10v5M12 18h.01",
    chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
    scale: "M12 3v18M7 21h10M4 7h16M7 7l-3 7a3 3 0 0 0 6 0zM17 7l-3 7a3 3 0 0 0 6 0z",
    check: "M5 12.5l4.5 4.5L19 7",
    close: "M6 6l12 12M18 6L6 18",
    box: "M3 7.5 12 3l9 4.5v9L12 21l-9-4.5zM3 7.5l9 4.5 9-4.5M12 12v9",
    scissors: "M8.5 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM8.5 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM8 7.5 20 18M8 16.5 20 6",
    undo: "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
    calculator: "M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM9 7h6M9 11h.01M12 11h.01M15 11h.01M9 14h.01M12 14h.01M15 14h.01M9 17h.01M12 17h.01M15 17h.01",
    camera: "M4 8h3l2-3h6l2 3h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2ZM12 17a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z",
    briefcase: "M5 8h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2ZM9 8V5h6v3M3 13h18",
    coffee: "M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2.5 2.5 0 0 1 0 5h-2M8 3v3M12 3v3",
    store: "M4 9l1.5-5h13L20 9M4 9h16M4 9a2.7 2.7 0 0 0 5.3 0 2.7 2.7 0 0 0 5.4 0A2.7 2.7 0 0 0 20 9M5 11v9h14v-9M10 20v-5h4v5",
    truck: "M2 6h12v10H2zM14 10h4l3 3v3h-7M8 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0zM19 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
    inbox: "M3 13l3-8h12l3 8v6H3zM3 13h5l1 2h6l1-2h5",
    outbox: "M12 3v10M8 7l4-4 4 4M3 13h5l1 2h6l1-2h5v6H3z",
    cash: "M5 6h14a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3ZM15 12.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM5 10v5M19 10v5",
    sprout: "M12 21v-9M12 12c0-4.4-3.1-7-7.5-7 0 4.4 3.1 7 7.5 7zM12 14c0-3.6 2.6-5.8 6.3-5.8 0 3.6-2.6 5.8-6.3 5.8z",
    bolt: "M13 2 4 14h7l-1 8 9-12h-7z",
    phone: "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM11 18h2",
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
    chat: "M4 5h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z",
    info: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01",
    mail: "M4 6h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2ZM22 8l-10 6L2 8",
    menu: "M4 7h16M4 12h16M4 17h10",
    settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z",
    arrowUp: "M12 19V5M6 11l6-6 6 6",
    arrowDown: "M12 5v14M6 13l6 6 6-6",
    clock: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2",
    gift: "M20 12v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8M2 7h20v5H2zM12 22V7M12 7H7.5a2.5 2.5 0 1 1 0-5C11 2 12 7 12 7zM12 7h4.5a2.5 2.5 0 1 0 0-5C13 2 12 7 12 7z",
  };

  const TONES = {
    home: "M5 10 12 4l7 6v10H5z",
    wallet: "M3 7h16v13H3z",
    cash: "M2 7h20v10H2z",
    receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2z",
    book: "M4 4h14v16H4z",
    shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
    store: "M5 10h14v10H5z",
    chart: "M3 10h4v10H3zM9 4h4v16H9zM15 13h4v7h-4z",
    chat: "M4 5h16v12H9l-5 4z",
    briefcase: "M3 8h18v12H3z",
    bell: "M6 16V11a6 6 0 0 1 12 0v5z",
    note: "M5 3h10l4 4v14H5z",
    box: "M3 7.5 12 3l9 4.5v9L12 21l-9-4.5z",
    coffee: "M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z",
    sprout: "M12 12c0-4.4-3.1-7-7.5-7 0 4.4 3.1 7 7.5 7z",
  };

  /* Bộ icon minh họa nhiều màu phong cách dễ thương & rõ nét (36x36) */
  const CUTE_TILES = {
    collect: `
      <rect x="4" y="9" width="28" height="20" rx="7" fill="#10B981"/>
      <rect x="4" y="13" width="28" height="4" fill="#059669"/>
      <circle cx="25" cy="21" r="4" fill="#FDE68A"/>
      <path d="M25 19v4M23 21h4" stroke="#B45309" stroke-width="1.8" stroke-linecap="round"/>
      <circle cx="10" cy="8" r="3" fill="#6EE7B7"/>`,
    pay_vendor: `
      <rect x="4" y="6" width="28" height="24" rx="8" fill="#FCE7F3"/>
      <path d="M8 18 27 10l-7 17-3.5-6.5L8 18z" fill="#D81B7A"/>
      <path d="M27 10 16.5 20.5" stroke="#FFF" stroke-width="1.8" stroke-linecap="round"/>`,
    debt: `
      <rect x="6" y="4" width="24" height="28" rx="6" fill="#F59E0B"/>
      <rect x="10" y="8" width="16" height="20" rx="3" fill="#FFFBEB"/>
      <path d="M13 13h10M13 18h8M13 23h6" stroke="#D97706" stroke-width="2" stroke-linecap="round"/>`,
    deposit: `
      <rect x="7" y="14" width="22" height="17" rx="6" fill="#8B5CF6"/>
      <path d="M12 14v-3a6 6 0 0 1 12 0v3" stroke="#6D28D9" stroke-width="3" fill="none" stroke-linecap="round"/>
      <circle cx="18" cy="22" r="2.6" fill="#FDE68A"/>`,
    cod: `
      <path d="M5 12l13-7 13 7v12l-13 7-13-7V12z" fill="#3B82F6"/>
      <path d="M5 12l13 7 13-7" fill="#60A5FA"/>
      <path d="M18 19v12" stroke="#DBEAFE" stroke-width="2"/>
      <circle cx="27" cy="24" r="5" fill="#FBBF24"/>
      <path d="M25.5 24l1.2 1.2 2.3-2.4" stroke="#78350F" stroke-width="1.6" stroke-linecap="round" fill="none"/>`,
    fixed: `
      <rect x="5" y="7" width="26" height="24" rx="7" fill="#FB7185"/>
      <rect x="5" y="13" width="26" height="18" rx="5" fill="#FFF1F2"/>
      <path d="M12 5v4M24 5v4" stroke="#E11D48" stroke-width="2.6" stroke-linecap="round"/>
      <path d="M13 21l3 3 7-7" stroke="#E11D48" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`,
    ledger: `
      <path d="M8 4h20a3 3 0 0 1 3 3v24l-4.5-2.5L22 31l-4-2.5L14 31l-4.5-2.5L5 31V7a3 3 0 0 1 3-3z" fill="#6366F1"/>
      <path d="M11 11h14M11 16h14M11 21h9" stroke="#E0E7FF" stroke-width="2.2" stroke-linecap="round"/>`,
    shop_fb: `
      <path d="M7 15h17v6a8.5 8.5 0 0 1-17 0v-6z" fill="#F43F5E"/>
      <path d="M24 16h3a3.5 3.5 0 0 1 0 7h-3" stroke="#E11D48" stroke-width="2.4" fill="none"/>
      <path d="M12 7c0 2 2 2 2 4M18 6c0 2 2 2 2 4" stroke="#FB7185" stroke-width="2" stroke-linecap="round" fill="none"/>
      <ellipse cx="15.5" cy="15" rx="8.5" ry="2.5" fill="#FFE4E6"/>`,
    shop_retail: `
      <rect x="6" y="14" width="24" height="17" rx="4" fill="#10B981"/>
      <path d="M4 14l2.5-8h23L32 14a4 4 0 0 1-7 2.5A4 4 0 0 1 18 16.5a4 4 0 0 1-7 0A4 4 0 0 1 4 14z" fill="#F59E0B"/>
      <rect x="14" y="21" width="8" height="10" rx="2" fill="#ECFDF5"/>`,
    shop_spa: `
      <circle cx="18" cy="18" r="14" fill="#F3E8FF"/>
      <path d="M18 7c3 5 7 9 7 14a7 7 0 0 1-14 0c0-5 4-9 7-14z" fill="#A855F7"/>
      <path d="M27 8l1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3z" fill="#F472B6"/>`,
    shop_cod: `
      <rect x="5" y="10" width="26" height="20" rx="6" fill="#0EA5E9"/>
      <path d="M5 17h26" stroke="#BAE6FD" stroke-width="2.4"/>
      <rect x="14" y="10" width="8" height="10" fill="#FDE68A"/>`,
    shop_consumer: `
      <path d="M7 12h22l-2 19H9L7 12z" fill="#EC4899"/>
      <path d="M13 12V9a5 5 0 0 1 10 0v3" stroke="#9D174D" stroke-width="2.4" fill="none"/>
      <path d="M18 24.5s-4-2.4-4-5a2.3 2.3 0 0 1 4-1.4 2.3 2.3 0 0 1 4 1.4c0 2.6-4 5-4 5z" fill="#FFF1F2"/>`,
    alert_danger: `
      <circle cx="18" cy="18" r="14" fill="#FEE2E2"/>
      <path d="M18 8l9 3.5v5.5c0 5-3.8 8.5-9 10-5.2-1.5-9-5-9-10v-5.5L18 8z" fill="#EF4444"/>
      <path d="M18 14v5M18 22h.01" stroke="#FFF" stroke-width="2.3" stroke-linecap="round"/>`,
    alert_warn: `
      <circle cx="18" cy="18" r="14" fill="#FEF3C7"/>
      <circle cx="18" cy="18" r="9.5" fill="#F59E0B"/>
      <path d="M18 13v5.5l3.5 2" stroke="#FFF" stroke-width="2.2" stroke-linecap="round" fill="none"/>`,
    alert_ok: `
      <circle cx="18" cy="18" r="14" fill="#DCFCE7"/>
      <circle cx="18" cy="18" r="9.5" fill="#16A34A"/>
      <path d="M13.5 18.2l3 3 6-6.2" stroke="#FFF" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`,
  };

  // Emoji đang có trong app -> icon nét gọn. Emoji không có trong bảng giữ nguyên.
  const EMOJI = {
    "✨": "sparkle", "🧾": "receipt", "📒": "book", "✅": "check", "✓": "check", "✕": "close", "⚠️": "alert", "⚠": "alert",
    "📦": "box", "💇": "scissors", "↩️": "undo", "↩": "undo", "🤖": "sparkle", "🧮": "calculator", "📷": "camera",
    "💼": "briefcase", "☕": "coffee", "🥤": "coffee", "🏪": "store", "🔒": "lock", "🚚": "truck", "📥": "inbox", "📤": "outbox",
    "💵": "cash", "📈": "cashflow", "📉": "trendDown", "🎙️": "mic", "🎙": "mic", "👁️": "eye", "👁": "eye", "🙈": "eyeOff",
    "🌱": "sprout", "🛡️": "shield", "🛡": "shield", "⚡": "bolt", "📲": "phone", "⏸": "pause", "⏸️": "pause",
    "🚨": "alert", "📚": "book", "💧": "drop", "🗂️": "folder", "🗂": "folder", "⬇": "download", "⬇️": "download",
    "🔎": "search", "🔍": "search", "📎": "clip", "📊": "chart", "📝": "note", "💡": "bulb", "🛟": "lifebuoy",
    "⚖️": "scale", "⚖": "scale", "📐": "ruler", "🧑‍🍳": "user", "🧑": "user", "↻": "refresh", "↺": "refresh", "🏠": "home",
    "🔊": "speaker", "🤝": "handshake", "🙋": "user", "🛍️": "bag", "🛍": "bag", "💰": "wallet", "🔔": "bell", "💬": "chat",
    "📋": "note", "📌": "clip", "📅": "note", "⏰": "clock", "💸": "cash", "🏦": "store", "✔️": "check", "✔": "check",
    "❗": "alert", "❌": "close", "🎯": "star", "📞": "phone", "🧠": "sparkle", "📑": "receipt", "🗓️": "note", "🗓": "note",
    "👉": "chevron", "➡️": "chevron", "➡": "chevron", "🔄": "refresh", "ℹ️": "info", "ℹ": "info", "🧭": "sparkle", "🎁": "gift",
    "📧": "mail", "✉️": "mail", "✉": "mail",
    "↪": "chevron", "▾": null, "▴": null,
  };
  const KEYS = Object.keys(EMOJI).filter((k) => EMOJI[k]).sort((a, b) => b.length - a.length);
  const RE = new RegExp(KEYS.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "INPUT", "CODE", "PRE", "svg", "SVG"]);

  function svg(name, cls = "") {
    const d = P[name];
    if (!d) return "";
    return `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">${TONES[name] ? `<path class="ic-tone" d="${TONES[name]}"/>` : ""}<path d="${d}"/></svg>`;
  }

  function cuteTile(kind, cls = "") {
    const body = CUTE_TILES[kind] || CUTE_TILES.ledger;
    return `<svg class="cute-svg ${cls}" viewBox="0 0 36 36" aria-hidden="true" focusable="false">${body}</svg>`;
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
    if (typeof root.querySelectorAll === "function") {
      root.querySelectorAll("[data-cute]").forEach((el) => {
        if (!el.querySelector(".cute-svg")) {
          el.innerHTML = cuteTile(el.getAttribute("data-cute"));
        }
      });
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(n) {
        for (let p = n.parentNode; p && p !== root.parentNode; p = p.parentNode) {
          if (SKIP.has(p.nodeName) || (p.hasAttribute && p.hasAttribute("data-cute"))) return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const batch = [];
    while (walker.nextNode()) batch.push(walker.currentNode);
    batch.forEach(hydrateText);
  }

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

  return { svg, cuteTile, hydrate, names: Object.keys(P) };
})();
