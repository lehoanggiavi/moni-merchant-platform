/* Gọn thông tin: đoạn mô tả dài trực tiếp trong thẻ chỉ hiện 2 dòng, bấm để mở hết.
 * Chạy lại mỗi khi giao diện vẽ lại; chỉ gắn class, không đổi nội dung. */
"use strict";
(() => {
  function polish(root) {
    root.querySelectorAll(".card > .muted-sm:not(.clampable)").forEach((el) => {
      if (el.querySelector("input, select, textarea, button, a")) return; // có điều khiển thì không cắt
      if ((el.textContent || "").length < 110) return;
      el.classList.add("clampable");
      el.title = "Bấm để xem đầy đủ";
      el.addEventListener("click", () => el.classList.toggle("open"));
    });
  }
  let queued = false;
  const run = () => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; polish(document.body); }); };
  document.addEventListener("DOMContentLoaded", () => {
    polish(document.body);
    new MutationObserver(run).observe(document.body, { childList: true, subtree: true });
  });
})();
