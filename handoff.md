# Handoff Summary — Moni Merchant Platform

- **Ngày cập nhật:** 2026-12-02 (GMT+7)
- **Workspace chính:** `E:\MomoTalents2027\moni-merchant-platform`
- **Nhánh Git hiện tại:** `main` (HEAD `f07850d` — thay đổi đang nằm ở working tree, **chưa** commit/push để bạn kiểm duyệt trước)

---

## 1. Tổng hợp những việc đã hoàn thành trong phiên này

### A. Tách & kiểm duyệt PR, xử lý 4 lỗi ưu tiên + điểm UX từ bản đánh giá (`review.html`)
1. **Chặn thanh toán API khi hóa đơn đang `on_hold_verification` (`409 Conflict`):**
   - `backend/services/cfo_service.py` (`pay_payable`): kiểm tra `Nhãn Đỏ` (`403 PAY_BLOCKED_RED_LABEL`) trước, sau đó chặn `409 Conflict` (`PAY_BLOCKED_ON_HOLD`) nếu hóa đơn đang `on_hold_verification` và không truyền `allow_on_hold=True`.
   - `backend/schemas/safety.py` & `backend/services/safety_service.py`: thêm action `release_hold_to_original` để hủy yêu cầu đổi STK và đưa hóa đơn về `pending` theo tài khoản gốc.
2. **Giữ nguyên thông tin người nhận bị nghi ngờ khi mở lại hóa đơn đang tạm giữ:**
   - `backend/services/safety_service.py` (`get_safety_overview` + `evaluate_vendor_payment`): đính kèm `held_event` (chứa `account_number`, `account_holder`, `bank_name`, `amount`, `request_message`, `trusted_holders`).
   - `frontend/js/app.js` (`openPayConfirmSheet`, `renderConfirmSheet`, `releaseHeldInvoiceToOriginal`): khôi phục nguyên thông tin STK nghi vấn (`998811223344` / `NGUYEN VAN BAO`) khi mở lại từ Inbox An toàn và hiển thị nút `Bỏ yêu cầu mới · Dùng TK cũ đã lưu`.
3. **Giữ phần tranh chấp vượt hóa đơn (Kịch bản #7) thành việc chưa giải quyết:**
   - `backend/services/cfo_service.py` & `backend/services/safety_service.py`: tính `disputed_amount` vào `total_disputed_payables` và `disputed_invoices` / `impact_kpis.disputed_amount_total` kể cả sau khi phần hợp lệ đã thanh toán (`remaining_amount == 0`).
   - `frontend/js/app.js` & `backend/services/safety_service.py`: hiển thị thẻ `Khoản chênh lệch đang tranh chấp` trong Inbox An toàn kèm 2 action tường minh `resolve_dispute_reject` và `resolve_dispute_pay`.
4. **Nâng cấp Kịch bản #9 & quét tin nhắn `.apk`:**
   - `backend/services/safety_service.py` (`evaluate_and_record_refund`): nâng chuỗi hoàn gần 500k lặp lại trên thiết bị lạ từ `CAUTION` lên `HOLD` để chặn chi trước khi chủ quán duyệt.
   - `backend/services/safety_service.py` & `frontend/js/app.js`: tách `.apk` khỏi `REMOTE_CONTROL_KEYWORDS` (chỉ bắt công cụ điều khiển từ xa thật như TeamViewer/AnyDesk/UltraViewer), giữ nội dung `#scamSender`/`#scamText` sau khi quét, không hiển thị `Khoản trả 0đ` ở Inbox An toàn.
   - Gắn cờ `cfoRagStale` khi số dư/công nợ biến động và ngăn `refreshOwnerData` ghi đè khi người dùng đang nhập liệu trong `#phoneViewport`.

### B. Vá 6 yếu điểm thực tế (UX, Thuế 2026 & Bảo mật Backend)
1. **Đủ 4 trường B2B trong form `+ Thêm khoản chi` (`frontend/js/app.js`):**
   - Bổ sung `#payInvCode`, `#payPeriod`, `#payHolder`, `#payDueDate` khớp schema `PayableCreateRequest`.
   - Phân biệt thẻ `Nghi trùng hóa đơn đã thanh toán` (`reject_duplicate`) vs thẻ `Người nhận đã thay đổi` trong Inbox An toàn.
2. **Hộp thư `📥 Yêu cầu mới NCC & bên ngoài gửi tới` (`frontend/js/app.js`):**
   - Tích hợp 5 luồng giả lập yêu cầu bên ngoài gửi tới chủ quán (đổi STK #5, nhắc trùng mã #1, thu vượt +2,5tr #7, đổi NH cùng pháp nhân #6, tin nhắn `.apk`) đi thẳng qua `vendor-check` / `message-check`.
3. **Nút test POS cho Thu ngân & ca/giờ động (`frontend/js/app.js`):**
   - Gắn 4 nút kịch bản (`Hoàn 1 phần (#10)`, `Hoàn vượt đơn (#8)`, `Hoàn gần 500k (#9)`, `Bẫy lệch nguồn (Mule)`) trong `renderStaffPhone()`.
   - Bổ sung `getCurrentShiftAndTime()` để `submitStaffSale()` và `reviewStaffRefundAction()` dùng ca/giờ thực tế.
4. **Triển khai hoàn chỉnh module `🧾 Thuế 2026`:**
   - Tạo `backend/schemas/tax.py` và `backend/services/tax_service.py`, nối API thật `GET /api/v1/tax/summary` & `POST /api/v1/tax/filings` ở `backend/api/v1/tax_2026.py` (`state="ready"` trong `backend/api/v1/router.py`).
   - Hỗ trợ thước đo ngưỡng `1 tỷ` từ `config/tax_2026.json`, loại trừ cọc khách/COD chờ/tiền cá nhân, lọc chi tiền mặt `>= 5 triệu` (`cash_over_5m_warn`), tính hạn kê khai quý, và lưu nháp tờ khai `01/CNKD` (`renderTaxTab`, `submitTaxFilingDraft`).
5. **Chặn chi trực tiếp qua `/api/v1/cfo/invoices/{id}/pay` & chống nhiễm độc Vendor Memory:**
   - Bổ sung `verify_payable_before_direct_pay()` trong `backend/services/safety_service.py` (gọi từ `cfo_service.py` -> `pay_payable`): trả `409` nếu trùng mã hóa đơn đã trả hoặc STK lạ của NCC quen chưa được duyệt; loại `on_hold_verification`/`duplicate_rejected`/`cancelled` khỏi nguồn `trusted_accounts`; chỉ gán `LedgerEntry.is_verified_vendor=True` khi STK đã tin cậy hoặc đã xác minh.
6. **Siết cấu hình ngoài dev (`backend/core/config.py`, `backend/main.py`, `docker-compose.yml`):**
   - `Settings.validate_runtime_security()` chặn khởi động ngoài `DEV_LIKE_ENVS` (`development`/`dev`/`test`/`testing`) nếu `JWT_SECRET_KEY` mặc định, chứa `"change-me"`, hoặc dưới 32 ký tự.
   - `Settings.today` dùng `date.today()` khi chạy ngoài dev/test (hoặc khi đặt `MONI_TODAY=auto|today`).
   - `docker-compose.yml` bỏ secret mặc định hardcoded, yêu cầu truyền `${JWT_SECRET_KEY:?...}`.

### C. Gỡ sạch chức năng Sổ Nợ hai phía (`sono` / `sn_*`), giữ nguyên RAG Dòng tiền & `CustomerDebt`
- **Đã xóa (`D`):**
  - Backend: `backend/api/v1/sono.py`, `backend/api/v1/sono_demo.py`, `backend/models/sono.py`, toàn bộ thư mục `backend/services/sono/` (`__init__.py`, `ai.py`, `clock.py`, `ledger.py`, `realtime.py`, `rule_parser.py`, `seed.py`, `vn_text.py`)
  - Frontend: `frontend/sono.html`, `frontend/thu-cau.html`, `frontend/css/sono.css`, `frontend/css/sono-views.css`, `frontend/js/sono.js`, `frontend/js/sono-views.js`
  - Scripts & Tests: `scripts/eval_parser.py`, `tests/test_sono.py`, `tests/test_sono_adversarial.py`, `tests/test_sono_demo.py`, `tests/test_sono_ui.py`
- **Đã dọn liên kết:**
  - `backend/main.py`, `backend/api/v1/router.py`, `backend/core/database.py`, `backend/core/config.py`, `backend/services/cashflow_rag_service.py` (giữ nguyên toàn bộ **Hybrid RAG Dòng tiền** & bảng `CustomerDebt` kèm PII masking), `frontend/index.html` (kèm `?v=20261202` cache-busting trên `index.html` và `admin.html`), `frontend/js/app.js` (gỡ tab `Khách xác nhận`, `#sonoMount`, `#sonoCustomerMount`; giữ nguyên `Phải trả NCC` & `Khách mua chịu`), `tests/conftest.py`, `tests/test_cashflow_rag.py`, `tests/test_ten_scenarios.py`.

---

## 2. Trạng thái file hiện tại (`git status -s`)

- **Thêm mới (`??`):**
  - `backend/schemas/tax.py`
  - `backend/services/tax_service.py`
- **Chỉnh sửa (`M`):**
  - `backend/api/v1/router.py`, `backend/api/v1/tax_2026.py`, `backend/core/config.py`, `backend/core/database.py`, `backend/main.py`
  - `backend/schemas/safety.py`, `backend/services/cashflow_rag_service.py`, `backend/services/cfo_service.py`, `backend/services/safety_service.py`
  - `docker-compose.yml`, `frontend/admin.html`, `frontend/index.html`, `frontend/js/app.js`
  - `tests/conftest.py`, `tests/test_cashflow_rag.py`, `tests/test_scaffold.py`, `tests/test_ten_scenarios.py`
- **Đã xóa (`D`):** 21 file thuộc Sổ Nợ hai phía (`backend/api/v1/sono*.py`, `backend/models/sono.py`, `backend/services/sono/*`, `frontend/sono.html`, `frontend/thu-cau.html`, `frontend/css/sono*.css`, `frontend/js/sono*.js`, `scripts/eval_parser.py`, `tests/test_sono*.py`).

---

## 3. Kết quả kiểm thử sau lần chỉnh sửa cuối cùng

- **Frontend JS syntax (`node --check`):** `frontend/js/api.js`, `frontend/js/app.js`, `frontend/js/admin.js` → thoát mã `0` (`OK`).
- **Unit tests toàn bộ hệ thống (`MONI_SKIP_DOTENV=1`):** **43/43 đạt (`OK`)** gồm:
  - `tests/test_scaffold.py` (đã cập nhật kiểm tra `Tax 2026` ready)
  - `tests/test_cfo.py`
  - `tests/test_safety_loop.py`
  - `tests/test_ten_scenarios.py` (`test_01`–`test_18`, bổ sung kiểm thử trực tiếp 409, tranh chấp #7, `.apk`, direct-pay guard + chống nhiễm độc Vendor Memory, Thuế 2026 & config production)
  - `tests/test_cashflow_rag.py` (`test_01`–`test_08`, kiểm chứng Hybrid RAG + PII masking trên `CustomerDebt` và các nhóm ngành)
- **Playwright E2E trình duyệt thật (Chromium + Uvicorn):**
  - `e2e_dual_system.py` → `PLAYWRIGHT_DUAL_SYSTEM_E2E_OK` (tách cổng `/` và `/admin`, không đụng JWT, thêm 50tr đẩy sang An toàn & `/admin`)
  - `e2e_review_fixes.py` → `PLAYWRIGHT_REVIEW_FIXES_OK` (chặn API `409` hóa đơn giữ xác minh, giữ nguyên STK nghi vấn khi mở lại, giữ tranh chấp 2,5tr trong Inbox An toàn, quét `.apk` sạch lý do)
  - `e2e_six_fixes.py` → `PLAYWRIGHT_SIX_FIXES_OK` (form 4 trường B2B, hộp thư NCC bên ngoài, Thuế 2026 + lưu nháp `01/CNKD`, Thu ngân POS test Mule-Trap & Smurfing `#9`)
- **Làm mới DB demo trực tiếp (`refresh_live_db.py`):** `RESET_OK`.

---

## 4. Hướng dẫn chạy & việc cho phiên tiếp theo

- **Khởi động app local:**
  1. Đóng cửa sổ `uvicorn` cũ nếu đang mở để giải phóng cổng `8000`.
  2. Chạy `E:\MomoTalents2027\moni-merchant-platform\CHAY_HE_THONG.bat`.
  3. Mở `http://127.0.0.1:8000` (App Người dùng: Chủ quán / Nhân viên / Khách hàng) và `http://127.0.0.1:8000/admin` (MoMo Risk Ops), nhấn `Ctrl + F5` nếu cần.
- **Tài khoản mẫu:**
  - F&B: `owner@moc.vn` (`Moni@2026`), Thu ngân dùng nút `🧑‍🍳 Giao quầy` hoặc `staff@moc.vn`
  - Tạp hóa: `taphoa@giahung.vn` (`Moni@2026`)
  - Dịch vụ: `spa@anyen.vn` (`Moni@2026`)
  - Online COD: `online@linhcod.vn` (`Moni@2026`)
  - Khách hàng MoMo: `user@momo.vn` (`Moni@2026`)
  - Admin MoMo: `admin@momo.vn` (`Admin@2026`) tại `/admin`
- **Việc gợi ý tiếp theo:**
  1. Kiểm tra lại `git diff` nếu muốn rà kỹ trước khi lưu lịch sử.
  2. Chạy `git add -A && git commit` và `git push origin main` (hiện đang giữ chưa commit/push theo yêu cầu).
  3. Cập nhật tài liệu `README.md` / `DEPLOY.md` nếu muốn bỏ hẳn mô tả `/sono` khỏi docs tham khảo.

---

## 5. Bổ sung quy trình phát triển trên Antigravity — 2026-12-02

**Phạm vi người dùng chọn:** thiết lập quy trình tự cải thiện và bộ kiểm tra cho Antigravity dùng khi code app; chưa giao kiểm định toàn diện rồi sửa nghiệp vụ. Tham khảo [cuộc chat về chống suy giảm qua mỗi prompt](https://chatgpt.com/share/6b0f923b-4f60-83ec-959f-261704a4466d), đối chiếu với mã hiện tại thay vì sao chép nguyên master prompt.

### Tệp thêm trong lần này

- `AGENTS.md`: quy tắc theo dự án, ưu tiên an toàn, bảo toàn các luồng phụ thuộc và phạm vi yêu cầu.
- `.agents/skills/moni-dev/SKILL.md`: quy trình kiểm định/sửa/review, bảng luồng liên kết An toàn–CFO–Admin–POS–RAG–thuế, cách kiểm chứng và lưu bài học. Theo định dạng skill hiện tại của Antigravity, không tạo thêm workflow trùng nội dung.
- `scripts/verify.py`: lệnh kiểm tra chung, chạy cú pháp ba tệp JS và toàn bộ pytest. Key AI rỗng, kết nối mặc định SQLite trong bộ nhớ; tests hiện có dùng DB tạm. Thiếu Node hoặc bước kiểm tra lỗi đều trả mã khác `0`.
- `tests/test_verify.py`: bốn trường hợp kiểm tra môi trường tiến trình con, không đổi môi trường bên ngoài, truyền lỗi JS/pytest và chặn khi thiếu Node.

### Kết quả thực chạy

- Mốc trước khi thêm bộ kiểm tra: **43 test đạt**, với `APP_ENV=development`, `DATABASE_URL=sqlite://`, `MONI_SKIP_DOTENV=1`; cú pháp `frontend/js/api.js`, `app.js`, `admin.js` đạt.
- Kiểm tra riêng runner: **4 test đạt**.
- Chạy `..\.venv\Scripts\python.exe scripts\verify.py`: **47 test đạt**, ba bước JS đạt, mã thoát `0`.
- Validator của skill-creator: `Skill is valid!` (dùng Python hệ thống có PyYAML, chế độ UTF-8); bốn liên kết tệp cục bộ đều trỏ đến tệp tồn tại.
- Có **4 cảnh báo** do artifact scikit-learn lưu bằng `1.5.2` đang nạp bằng `1.7.2`. Chưa đổi thư viện hoặc huấn luyện đè mô hình.
- Chưa kiểm chứng Antigravity IDE đã nạp skill, tương tác trình duyệt, HTTP thật, AI thật hoặc triển khai trong lần thiết lập này. Kết quả trình duyệt ở mục 3 là bằng chứng của phiên trước, không phải lần chạy mới.

### Bài học và cách dùng

- Test reset-demo hiện yêu cầu `APP_ENV=development`. Lần thử ép `test` có `42 đạt / 1 lỗi` vì endpoint chặn `403`; chạy đúng cấu hình đạt `43/43` mà không sửa app hoặc kỳ vọng test. Runner giữ cấu hình này riêng trong tiến trình kiểm thử.
- `MONI_SKIP_DOTENV` chưa được loader hiện tại xử lý. Runner đặt sẵn key, DB và cấu hình cần thiết trước khi import backend; không dựa riêng vào cờ đó để tránh đọc key thật.
- Mở đúng workspace `E:\MomoTalents2027\moni-merchant-platform` trong Antigravity, mở cuộc trò chuyện mới và gọi `/moni-dev` kèm yêu cầu. Nếu chưa thấy skill, kiểm tra Customizations → Skills hoặc yêu cầu đọc tệp skill trực tiếp. CLI hỗ trợ `/skills reload`.
- Chu trình tiếp theo: yêu cầu cụ thể → test tái hiện → sửa tối thiểu → kiểm tra luồng phụ thuộc → chạy runner → lưu test và bài học ngắn. Kiểm định riêng vẫn kết thúc bằng đề xuất, không tự chuyển sang sửa app.
- Chưa thiết lập hook, lịch chạy tự động hay CI chặn merge/deploy. Runner là lệnh kiểm tra chủ động; không phải bằng chứng app tự cải thiện khi không có người giao việc.
- Không thay đổi mã nghiệp vụ, DB đang dùng, artifact ML hay cấu hình Antigravity toàn máy. Chưa commit/push.

### Bổ sung đăng ký skill Antigravity

- Người dùng báo `/moni-dev` chưa xuất hiện. Đã xác nhận skill có trong dự án nhưng chưa được đăng ký trong cấu hình cá nhân.
- Đã tạo `C:\Users\LE HOANG GIA VI\.gemini\config\skills.json`, thêm đúng một entry trỏ tới `E:/MomoTalents2027/moni-merchant-platform/.agents/skills/moni-dev`. Không sao chép skill; các liên kết tương đối vẫn dùng bản nguồn trong repo.
- Đã kiểm tra JSON đọc được và entry trỏ tới `SKILL.md` tồn tại. Chưa xác minh danh sách skill hiển thị trực tiếp trong Antigravity.
- Trong Antigravity, mở lại mục Customizations hoặc tạo chat mới rồi kiểm tra `moni-dev`. Nếu dùng CLI, chạy `/skills reload`. Đây là đăng ký skill cá nhân, không đổi quyền, mô hình hay cấu hình chạy tự động.

---

## 6. Kiểm định luồng An toàn ↔ CFO ↔ Admin — 2026-12-02

- **Yêu cầu / kết quả cần đạt:** Kiểm định luồng An toàn (`b2b_shield`, `ml_audit`, `staff` hoàn tiền) liên kết với CFO và Admin; viết và chạy test HTTP/DB thật rồi đề xuất sửa, **chưa sửa mã nghiệp vụ**.
- **Thay đổi và tệp liên quan:**
  - Thêm mới: `tests/test_safety_cfo_admin_audit.py` (14 test HTTP `TestClient` + SQLite tạm cô lập từng ca).
  - Artifact báo cáo: `safety_cfo_admin_audit.md` trong thư mục artifact phiên Antigravity (bảng 14 ca + 3 mục `Not Run` + đề xuất sửa P0/P1/P2 cho F1–F11).
  - Không thay đổi `backend/`, `frontend/`, `config/tax_2026.json`, `ml_pipeline/` hay DB `instance/moni_platform.db`.
- **Kiểm chứng:**
  - `..\.venv\Scripts\python.exe -m pytest -v tests/test_safety_cfo_admin_audit.py` (chạy `BypassSandbox: true` vì `TestClient` tạo `socket.socketpair()` trên Windows): **3 đạt** (`test_01` Auth/RBAC, `test_02` IDOR chéo cửa hàng, `test_03` luồng nền An toàn–CFO–Admin), **11 thất bại** (`test_04`–`test_14` tái hiện đúng F1–F11).
  - `..\.venv\Scripts\python.exe scripts\verify.py` (`BypassSandbox: true`, `APP_ENV=development`, AI key rỗng): **3/3 `node --check` đạt**, **50 đạt / 11 thất bại** (47 test có sẵn + 3 test audit nền đều đạt; 11 test lỗi là `test_04`–`test_14`), thoát mã `1`.
  - Chưa thử trình duyệt E2E UI thật, AI provider thật, PostgreSQL hoặc gửi đồng thời.
- **Bài học:** `TestClient` trên Windows gọi `socket.socketpair()` (`_make_self_pipe`) nên bị chặn trong sandbox chuẩn (`BypassSandbox: false`); khi chạy kiểm tra HTTP thật cần chạy ngoài sandbox hoặc trên PowerShell cục bộ và luôn tách riêng bước đọc Git trong sandbox.
- **Còn thiếu / việc tiếp theo:** Chờ người dùng duyệt phạm vi sửa từ danh sách F1–F11 (ưu tiên nhóm P0: F1, F2, F4, F5; sau đó P1: F3, F6, F7, F8, F11; P2: F9, F10) rồi mới triển khai sửa và chạy lại toàn bộ bộ test.

---

## 7. Sửa toàn bộ F1–F11 luồng An toàn ↔ CFO ↔ Admin — 2026-12-02

- **Yêu cầu / kết quả cần đạt:** Sửa toàn bộ 11 lỗi F1–F11 đã kiểm định trên luồng An toàn (`b2b_shield`, `ml_audit`, `staff` hoàn tiền) ↔ CFO ↔ Admin theo nhóm nguyên nhân chung, chạy `scripts/verify.py`, thử trình duyệt trên DB thử riêng và giữ test chống lỗi quay lại.
- **Thay đổi và tệp liên quan:**
  - `backend/services/safety_service.py`:
    - Gom logic bộ nhớ tin cậy NCC vào `_build_trusted_vendor_memory` (chỉ nhận `LedgerEntry(is_verified_vendor=True)` và `SupplierInvoice(status=="paid")` không dính chi chưa xác minh/Nhãn Đỏ — **F3**).
    - Ưu tiên phát hiện giả mạo đổi STK (#5 / `new_vendor_urgent_scam`) trước tách tranh chấp #7 (`evaluate_vendor_payment` — **F6**).
    - Siết `resolve_vendor_risk_action`: thêm kiểm tra `ev.scenario == "b2b_impersonation"`, idempotency theo `(idempotency_key, scope)` ở tầng Safety (**F4**), chặn `pay_confirmed_only` ngoài Kịch bản #7 hoặc khi `on_hold_verification` (**F1**), cho phép `verify_and_pay` trên #5 hoàn tất + rollback atomically khi lỗi để không ghi đè STK gốc (**F2**), bọc rollback `resolve_dispute_pay` (**F8**), cộng `transparency_score` tối đa 1 lần khi `owner_feedback == "pending"` (**F7**), và bắt buộc khôi phục STK gốc tin cậy khi `release_hold_to_original` (**F11**).
    - Chặn hoàn tiền POS vào STK đã duyệt Nhãn Đỏ và kiểm tra lại Nhãn Đỏ sau auto-fill trong `screen_new_payable` (**F5**).
    - Đọc `cash_expense_limit` động từ `tax_2026.json` trong `_assess_tax_compliance_independently` (**F9**); phân nhánh `network_label` cho trạng thái `rejected`, cho phép báo lại `confirmed_fraud` với STK từng bị `rejected`, và tính `impact_kpis` trên toàn bộ `RiskEvent` của cửa hàng (**F10**).
  - `backend/services/cfo_service.py`: bỏ `pay_amount` khỏi idempotency `scope` của `pay_payable` (**F4**), `db.rollback()` trước `write_audit_log` khi chặn `403`/`409` (**F2/F8**), và đọc `cash_expense_limit` động (**F9**).
  - `backend/services/copilot_service.py`: đọc `cash_expense_limit` động khi ghi nhanh tiền mặt (**F9**).
  - `backend/services/admin_service.py` & `frontend/js/admin.js`: khi `decide_red_label` duyệt Nhãn Đỏ, chuyển toàn bộ `SupplierInvoice` `pending`/`partial` khớp STK sang `on_hold_verification` kèm `RiskEvent` (**F5**); bổ sung `active_hold_events_count` và hiển thị rõ trên `/admin` (**F10**).
  - `tests/test_safety_cfo_admin_audit.py`: giữ nguyên 14 test chống lỗi quay lại; cập nhật `test_08` phần kiểm tra 2 để phản ánh đúng nghiệp vụ sau khi sửa F3+F5 (hóa đơn tồn `pre_inv` bị giữ `on_hold_verification` sau khi Admin duyệt và hóa đơn tạo mới để trống STK không bị auto-fill STK Nhãn Đỏ).
- **Kiểm chứng:**
  - `..\.venv\Scripts\python.exe -m pytest -v tests/test_safety_cfo_admin_audit.py` (`BypassSandbox: true`, `TestClient` + SQLite tạm cô lập): **14/14 đạt** (`15.29s`).
  - `..\.venv\Scripts\python.exe scripts\verify.py` (`BypassSandbox: true`, `APP_ENV=development`, AI key rỗng): **3/3 `node --check` đạt** (`api.js`, `app.js`, `admin.js`), **61/61 pytest đạt** (`28.00s`), thoát mã `0`.
  - `git diff -- config/tax_2026.json`: trống (không sửa file cấu hình thật hoặc `instance/moni_platform.db`).
  - **Chưa kiểm chứng trên trình duyệt:** đã dựng server thử riêng trên `127.0.0.1:8011` với DB tạm riêng nhưng subagent `browser` không kết nối được Chrome (`chrome_devtools` báo thiếu `DevToolsActivePort`, không có sẵn công cụ click/fill và `.venv` chưa cài `playwright`), nên phần tương tác trình duyệt thực tế chưa chạy trong lượt này. Chưa thử AI thật và PostgreSQL đồng thời.
- **Bài học:**
  - Bộ nhớ tin cậy NCC (`trusted_accounts`) và idempotency ở endpoint hành động phải được kiểm soát tại một điểm dùng chung trước khi ghi biến đổi lên hóa đơn; mọi ngoại lệ `403`/`409`/`400` sau khi `flush()` phải rollback trước `write_audit_log` để tránh lưu dở dang.
  - Bằng chứng chống lỗi quay lại: [test_safety_cfo_admin_audit.py](tests/test_safety_cfo_admin_audit.py) (`test_01`–`test_14`).
- **Còn thiếu / việc tiếp theo:** Chạy lại bước bấm giao diện thực tế trên trình duyệt khi bật Chrome remote debugging (hoặc môi trường có Playwright), sau đó rà diff và quyết định commit/push nếu đạt yêu cầu.

---

## 8. Kiểm định tính thực tế của chức năng An toàn — 2026-12-02

- **Yêu cầu:** Kiểm tra logic An toàn có phù hợp thực tế; kiểm định và đề xuất, chưa sửa nghiệp vụ.
- **Thay đổi:** Thêm `tests/test_safety_realism_audit.py` (4 test HTTP dùng lại fixture SQLite cô lập). Giữ nguyên các sửa đổi có sẵn. Báo cáo/ảnh/log tại `../safety-review-2026-12-02/BAO_CAO_AN_TOAN.md`.
- **Kiểm chứng mới:** `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py`: JS 3/3 đạt, **61 đạt / 11 thất bại**, 5 cảnh báo, mã thoát **1**. Trong đó 7 ca lỗi đã có ở `test_safety_followup_audit.py`, 4 ca mới tái hiện thêm. Tổng cộng 10 lỗi riêng biệt; không coi mốc 61/61 ở mục 7 là tình trạng hiện tại.
- **Lỗi đáng chú ý:** Gửi lại cùng sự kiện trả 7 triệu làm chi 12,5 triệu; hoàn POS dùng vào tiền cọc; retry hoàn cùng khóa ghi hoàn hai lần; sự kiện trả tranh chấp cũ gỡ giữ mới và chi 2,5 triệu; `reject_duplicate` áp sai sự kiện loại nghĩa vụ hợp lệ khỏi công nợ; thay tên NCC hạ mức cảnh báo; hoàn điện tử thiếu STK vẫn ghi chi; lặp giữ/báo cáo tăng điểm; xác minh không liên kết hóa đơn báo lưu hồ sơ nhưng không lưu; câu “không cung cấp OTP” bị báo lừa đảo.
- **Trình duyệt thật:** Chrome trên server riêng 127.0.0.1:8013, DB `../safety-review-2026-12-02/browser-review.db`, key AI rỗng. Đã bấm giữ yêu cầu đổi STK, mở lại đúng STK nghi vấn, API trực tiếp trả 409 không đổi ví; quét câu hợp lệ tái hiện báo nhầm; chủ bật khóa POS → giao quầy → thu ngân yêu cầu hoàn 50k bị 403. Sau restart server: ví, giữ hóa đơn, STK nghi vấn và khóa POS vẫn lưu. Ảnh trong thư mục báo cáo.
- **Giới hạn:** Dùng ngày mẫu 2026-11-26; chưa AI ngoài, giao dịch thật, PostgreSQL, đồng thời, luồng người dùng mới hoặc Admin UI. Chrome chỉ thu nhỏ tới 502px, chưa xác minh 390px. Artifact ML lệch phiên bản 1.5.2/1.7.2. Câu khẳng định không có lệnh cưỡng chế là chuỗi ghép cố định, chưa có nguồn truy vấn để chứng minh.
- **Tiếp theo:** Ưu tiên AT01/AT03 chống chi lặp, AT02 bảo vệ tiền cọc, AT04/AT05 kiểm soát hành động và trạng thái phía máy chủ. Chưa sửa backend/frontend, DB đang dùng, artifact ML hoặc commit/push.

---

## 9. Kiểm thử đủ 10 kịch bản theo PDF và lập yêu cầu sửa — 2026-12-02

- **Yêu cầu:** Thử mục 2.2 A, sau đó người dùng mở rộng kiểm tra đủ 10 kịch bản và yêu cầu sửa những phần chưa đạt.
- **Phạm vi thực hiện:** Đã kiểm định 10 luồng và chuẩn bị gói yêu cầu sửa; chưa sửa nghiệp vụ hoặc gửi tác vụ sang Antigravity. Thêm `tests/test_scenario_a_pdf_audit.py` (2 ca HTTP); tạo `YEU_CAU_SUA_AN_TOAN_10_KICH_BAN.md`.
- **Bằng chứng:** `../scenario-a-review-20261202/BAO_CAO_10_KICH_BAN.md`, `all-ten-browser-results.json`, 10 ảnh `tenShot01.jpg`–`tenShot10.jpg`, `ten-existing-tests.log`, `verify-all.log`. App thử 127.0.0.1:8014 với `scenario-a.db` riêng, ngày nghiệp vụ 2026-11-26, AI bên ngoài tắt.
- **Trình duyệt:** 9/10 luồng chính đạt; #2 chưa đạt. #1 hủy trùng không chi; #3 trả 6tr còn 6,5tr; #4 kỳ mới ALLOW; #5 HOLD/409/giữ công nợ và STK nghi vấn, báo Admin pending, mở về STK gốc; #6 CAUTION và hai ô xác minh rồi trả đúng STK mới; #7 giữ chênh 2,5tr, thử cả từ chối và chi bổ sung; #8 chặn vượt 800k và sai nguồn; #9 lần đầu hoàn 485k, các lần 490k sau bị HOLD có TreeSHAP lên API Admin; #10 hoàn 200k/đơn 1tr còn 800k.
- **Lỗi #2:** Kỳ trống bị suy từ hạn trả thành 2026-12 nên không báo; kỳ 2026-11 có CAUTION lúc tạo nhưng mở hóa đơn có invoice_id lại ALLOW do nhánh trùng mờ yêu cầu `linked_inv is None`. Mất hai nút xử lý theo PDF, có thể chi 11,5tr. Đã thử chi trong lượt kiểm tra A trên DB riêng: ví 68,5 → 57tr; lượt kiểm tra đủ 10 luồng tái hiện mở ALLOW, không chi lặp lại.
- **Kiểm chứng mới:** `pytest -v tests/test_ten_scenarios.py tests/test_safety_loop.py tests/test_scenario_a_pdf_audit.py`: 22 đạt / 2 thất bại (2 biến thể #2). `scripts/verify.py`: JS 3/3 đạt, **61 đạt / 13 thất bại**, 5 cảnh báo, mã thoát 1. 11 ca lỗi ở mục 8 vẫn tái hiện; 9/10 luồng chính không chứng minh các ranh giới tiền/trạng thái đã an toàn.
- **Yêu cầu sửa:** Gói bàn giao chia 5 nhóm: #2 xuyên luồng; chống chi lặp; bảo vệ cọc/đích nhận hoàn; kiểm soát hành động/trạng thái/NCC/điểm; thông báo hồ sơ và quét phủ định. Có đường mã, test và tiêu chí nghiệm thu cụ thể. Chưa AI thật, tiền thật, PostgreSQL hay gửi đồng thời; chưa kiểm định pháp luật thuế.

---

## 10. Hoàn tất sửa 5 nhóm lỗi theo kiểm định 10 kịch bản An toàn — 2026-12-02

- **Yêu cầu / phạm vi:** Sửa toàn bộ 13 ca lỗi kiểm định và các điểm nêu trong `../scenario-a-review-20261202/BAO_CAO_10_KICH_BAN.md` và `YEU_CAU_SUA_AN_TOAN_10_KICH_BAN.md` theo đủ 5 nhóm (Kịch bản #2, chống chi lặp, bảo vệ tiền cọc/đích nhận hoàn, kiểm soát hành động theo trạng thái/hóa đơn gốc, thông báo khớp dữ liệu & phủ định OTP); giữ nguyên mọi test kiểm định gốc (`test_safety_followup_audit.py`, `test_safety_realism_audit.py`, `test_scenario_a_pdf_audit.py`), `config/tax_2026.json`, `instance/moni_platform.db`, artifact ML và thư mục `../scenario-a-review-20261202/`.
- **Thay đổi và tệp liên quan:**
  - `backend/services/cfo_service.py`: không suy diễn `billing_period` từ `due_date[:7]` trong `create_payable` và `get_cfo_dashboard` khi kỳ đầu vào để trống.
  - `backend/core/idempotency.py`: bổ sung `reserve_idempotent_key` (flush giữ khóa trong transaction mở trước khi ghi tiền/bút toán) và cập nhật `save_idempotent_response` ghi đè bản ghi đã đặt chỗ cùng `(idempotency_key, scope)`.
  - `backend/api/v1/staff.py` & `backend/services/staff_service.py`: đọc header `X-Idempotency-Key` trên `POST /api/v1/staff/refunds`, dùng khóa chống lặp gắn transaction khi hoàn tiền POS.
  - `backend/services/safety_service.py`:
    - **Nhóm 1 (#2):** bỏ giới hạn `linked_inv is None` ở nhánh trùng mờ trong `evaluate_vendor_payment`; bổ sung `_find_fuzzy_duplicate_paid_invoice` và `_has_confirmed_new_obligation`; chặn `verify_payable_before_direct_pay` (409) khi hóa đơn trùng mờ chưa xác nhận đợt mới; cập nhật `confirm_new_obligation`/`reject_duplicate` đóng đồng thời các cảnh báo chờ cùng hóa đơn; giữ nguyên `scenario_4_valid_recurring` (`ALLOW`).
    - **Nhóm 2 (Chống chi lặp):** thêm khóa thực thi một lần theo `(merchant_id, event_id, action)` (`_event_exec_scope` + `executed_actions`) và mã idempotency cố định theo sự kiện khi gọi `pay_payable`; giữ chỗ `X-Idempotency-Key` trong `evaluate_and_record_refund` để chặn chi lặp kể cả khi thiếu khóa/đổi khóa ở `vendor-action` hoặc gửi đồng thời cùng khóa ở `/api/v1/staff/refunds`.
    - **Nhóm 3 (Tiền cọc & đích nhận hoàn):** bắt buộc STK/ví đích với hoàn điện tử (HTTP 400 nếu thiếu khi đơn gốc không có STK điện tử); chuyển các đơn gốc tiền mặt hoàn điện tử sang mức `CAUTION` (`cash_to_digital_refund_review`, `needs_confirm=True`); kiểm tra `spendable_wallet = wallet_balance - max(merchant.escrow_deposit_balance, SUM(CustomerDeposit holding))` trước khi trừ ví hoàn tiền và `db.rollback()` nếu không đủ.
    - **Nhóm 4 (Hành động & hóa đơn gốc):** dùng tên NCC chuẩn trong DB (`linked_inv.supplier_name`) khi hóa đơn có `invoice_id`; khóa `reject_duplicate`, `confirm_new_obligation`, `resolve_dispute_*`, `release_hold_to_original` đúng kịch bản được phép (409 nếu sai); chặn `resolve_dispute_pay` (409) khi hóa đơn đang `on_hold_verification`, đã hủy, hoặc có cảnh báo `HOLD` mới hơn chưa xử lý (`allow_on_hold=False`); khóa thưởng `transparency_score` tối đa 1 lần bằng cờ `score_rewarded` trong `context_json` và không cho `hold_for_verification` hạ phản hồi đã chốt về `pending`.
    - **Nhóm 5 (Thông báo khớp dữ liệu & phủ định):** lưu `verified_trusted_profile=True` khi xác minh NCC không gắn hóa đơn (`invoice_id` rỗng) để `_build_trusted_vendor_memory` đọc bền vững (vẫn chặn 403 nếu STK bị Nhãn Đỏ); bổ sung `_detect_sensitive_data_request` tách câu theo dấu kết câu/từ đối lập (`nhưng`, `tuy nhiên`) và chỉ bỏ qua từ khóa OTP/mật khẩu/PIN/sinh trắc học khi có cụm phủ định khuyến cáo đứng trước; sửa `context_facts` chỉ nêu đối chiếu dữ liệu nội bộ trên MoMo Đối Tác thay vì khẳng định không có lệnh cưỡng chế bên ngoài.
  - `frontend/js/app.js`: bổ sung nút `Hủy yêu cầu trùng` và `Xác nhận đợt mới` ngay trên thẻ chờ `scenario_2_fuzzy_duplicate` ở mục An toàn; sinh `st.idempotencyKey` cố định cho mỗi màn xem lại hoàn tiền POS; ẩn liên kết `Bỏ yêu cầu mới · Dùng TK cũ đã lưu` khi cảnh báo là trùng hóa đơn (#1/#2) và loại `can_report_red_label` khỏi các sự kiện trùng/đã chặn Nhãn Đỏ.
  - `tests/test_safety_10_scenarios_hardening.py`: thêm 7 ca hồi quy (cả 2 biến thể kỳ trống/`2026-11` của #2 + trả trực tiếp 409 + giữ #4 `MB-12`; #3 trả nhiều đợt mới vs khóa retry; gửi đồng thời 4 luồng hoàn POS cùng `X-Idempotency-Key` + giữ nhiều đợt hoàn #10; hoàn tiền mặt sang điện tử; 409 khi gọi sai hành động; khuyến cáo OTP hợp lệ vs bẫy 2 vế và câu đối chiếu nội bộ).
- **Kiểm chứng:**
  - `..\.venv\Scripts\python.exe scripts\verify.py` (`BypassSandbox: true`, `APP_ENV=development`, AI key rỗng): **3/3 `node --check` đạt** (`api.js`, `app.js`, `admin.js`), **81/81 pytest đạt** (`39.07s`, thoát mã **0**) — gồm đủ 13 ca từng thất bại + 61 ca nền + 7 ca mới, còn 5 cảnh báo `StarletteDeprecationWarning` / `sklearn InconsistentVersionWarning` không đổi.
  - Chạy server uvicorn thật cô lập trên `127.0.0.1:8016` trỏ DB tạm riêng ngoài repo (`verify_10_scenarios.db`, `MONI_TODAY=2026-11-26`, AI key rỗng), kiểm thử HTTP các luồng #1/#2 (kỳ trống và `2026-11`, trả trực tiếp 409)/#4/#3/retry/hoàn POS/quét OTP phủ định, sau đó tắt hẳn tiến trình server và khởi động lại một tiến trình server mới trên cùng DB: ví `50.150.000đ`, `NL-2610-RE` (`paid`), `MB-12` (`pending`) và STK đã xác minh ngoài hóa đơn (`555666777888`, trả về `ALLOW`) vẫn bền vững sau restart.
  - `git diff -- config/tax_2026.json`: trống; `instance/moni_platform.db` không bị đụng.
- **Phần chưa chạy / giới hạn:**
  - Chưa chạy thao tác bấm trình duyệt Chrome trực tiếp trong lượt này vì `chrome_devtools` báo thiếu `DevToolsActivePort` (Chrome remote debugging chưa mở) và `.venv` chưa cài `playwright`. Chưa thử AI provider thật, giao dịch ngân hàng/MoMo thật hay PostgreSQL; artifact `scam_text_clf.pkl` vẫn cảnh báo lệch phiên bản scikit-learn `1.5.2`/`1.7.2` như trước.

---

## 11. Kiểm tra lại độc lập sau bản sửa 71f03c0 — 2026-12-02

- **Yêu cầu:** Test lại xem các kịch bản và lỗi đã đạt chưa. Chỉ kiểm định, chưa sửa mã nghiệp vụ hoặc test.
- **Tự động thực chạy:** `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py`: **81/81 đạt, 0 lỗi, 5 cảnh báo, mã thoát 0**; JS 3/3 đạt. Gồm đủ 13 ca từng lỗi và test gửi đồng thời cùng khóa trên SQLite.
- **Trình duyệt mới:** Đã thử lại đủ **10/10 luồng chính đạt** qua form, popup, biên nhận và POS trên app thật/DB riêng `../safety-retest-20261202/retest.db`, port 8017, ngày nghiệp vụ 2026-11-26, key AI ngoài rỗng. #2 kỳ trống và 2026-11 giữ CAUTION; đủ hai nút xử lý, API trực tiếp 409; hủy không chi, xác nhận đợt mới mới cho trả. #1/#3–#10 giữ kết quả đúng; #7 thử cả từ chối và chi bổ sung; #10 gửi lại trả cùng bút toán cũ, không hoàn thêm.
- **Kiểm tra bổ sung:** Quét lời nhắc không cung cấp OTP trả ALLOW, bẫy hai vế đòi OTP trả HOLD. Xác minh NCC ngoài hóa đơn thực sự lưu hồ sơ. Sau tắt/khởi động lại server: ví 68.015.000đ, giữ NL-2611, STK nghi vấn 998811223344, khóa POS và hồ sơ STK 555666777888 vẫn lưu; API trả hóa đơn giữ vẫn 409 và không đổi ví.
- **Còn nhỏ:** Hóa đơn `duplicate_rejected` sau hủy vẫn hiện 0đ/nhãn hạn/nút Thanh toán ở CFO. API chặn 400, ví không đổi. Nên sửa hiển thị trạng thái và bỏ nút thanh toán cho hóa đơn hủy; chưa sửa trong lượt kiểm tra lại.
- **Bằng chứng mới:** `../safety-retest-20261202/KET_QUA_KIEM_TRA_LAI.md`, `verify.log`, `browser-results.json`, `additional-checks.json`, `persistence-results.json`, 10 ảnh `retest01.jpg`–`retest10.jpg`.
- **Giới hạn:** Chưa AI ngoài, tiền thật, PostgreSQL và luồng người dùng mới đầy đủ. Không đổi ngưỡng/artifact ML, cấu hình toàn máy, commit/push hoặc DB đang dùng. Điểm 10/10 và 81/81 chỉ áp dụng phạm vi kiểm tra đã nêu.

---

## 12. Kế hoạch nâng cấp Moni tổng hợp — 2026-12-02

- **Yêu cầu:** Viết file kế hoạch để người dùng triển khai Moni tổng hợp, giữ AI Dòng tiền là chức năng chuyên môn riêng. Người dùng đã cung cấp key trong hội thoại; không chép key vào tài liệu hoặc dùng gọi API ở lượt lập kế hoạch.
- **Thay đổi:** Thêm `KE_HOACH_NANG_CAP_MONI_AI_TONG_HOP.md`: hiện trạng mã, ứng viên Gemini 4 Neon, dữ liệu/công cụ dùng chung, 5 giai đoạn 0–4, bản nháp và xác nhận, phạm vi tệp, 50 tình huống nghiệm thu, lệnh kiểm tra và câu lệnh giao triển khai. Đã đối chiếu tài liệu chính thức về model, gọi công cụ và quyền lợi Google AI Pro; chưa xác minh quyền truy cập/billing của tài khoản.
- **Kiểm chứng tài liệu:** Python đọc UTF-8 thành công; 7/7 liên kết nội bộ tồn tại; đủ giai đoạn 0–4 và 5 nhóm x 10 tình huống; không tìm thấy mẫu credential trong file kế hoạch. Kiểm tra sau cập nhật xác nhận cả file kế hoạch và phần bàn giao mới không chứa mẫu credential.
- **Giới hạn:** Chỉ viết tài liệu, chưa sửa chức năng, `.env`, cấu hình model hay DB; chưa chạy test ứng dụng hoặc API AI thật trong lượt này. Số 81/81 và 10/10 trong kế hoạch dẫn báo cáo cũ, không phải kiểm tra mới.
- **Việc tiếp theo:** Giai đoạn 0: thay key đã chia sẻ, kiểm tra quyền truy cập Neon, kết nối tối thiểu bằng dữ liệu giả và lấy mốc test trên DB thử riêng.

---

## 13. Kiểm tra trực tiếp key Gemini và model — 2026-12-02

- **Yêu cầu:** Dùng key người dùng đã cung cấp kiểm tra model nào gọi được. Chỉ kiểm tra kết nối, không cấu hình app hoặc billing.
- **Cách thực hiện:** Python chuẩn `urllib` gọi `https://generativelanguage.googleapis.com/v1beta/`, key nhập ẩn qua `getpass` và gửi bằng header; không lưu key ra file hoặc in key. Kết nối trong sandbox bị WinError 10013, sau đó chạy kiểm tra mạng ngoài sandbox được phép. Chỉ gửi câu thử `Reply with exactly OK.`, giới hạn 256 token đầu ra mỗi lượt, timeout 25 giây.
- **Kết quả mới:** Hai lượt `GET /models?pageSize=1000` đều HTTP 200, có 65 model và không còn trang tiếp. Thử 9 model khác nhau, tổng 10 lượt tạo nội dung: `gemini-3-flash-preview` HTTP 200, trả `OK`, usage 119 token tổng (6 đầu vào, 1 trả lời, 112 suy nghĩ); Neon/Carbon/Argon HTTP 429 với Free Tier limit 0; Hydrogen/Flash 3.8/Flash Lite 3.1 HTTP 503 quá tải (Flash 3.8 thử hai lần); Flash 3.5 timeout; Flash 2.5 HTTP 404 không còn khả dụng cho người dùng mới.
- **Tài liệu:** Bổ sung bảng kết quả vào `KE_HOACH_NANG_CAP_MONI_AI_TONG_HOP.md`. Đối chiếu tài liệu Google về danh sách model, key, hạn mức và billing. Chưa chạy bộ test ứng dụng vì không sửa mã; kiểm tra UTF-8, liên kết nội bộ và không có mẫu credential trong phần tài liệu mới.
- **Giới hạn / tiếp theo:** Model có trong danh sách chưa đồng nghĩa có quota tạo nội dung. Có thể thử nghiệm bằng `gemini-3-flash-preview`; cần xử lý hạn mức/billing và thử lại Neon trước khi chốt model chính. Chưa xác minh công cụ/JSON, embeddings, chất lượng câu trả lời, model ngoài 9 model đã thử, trạng thái billing thực tế hoặc chi phí thanh toán. Không ghi DB, không sửa `.env`, không tự nâng gói, commit hoặc push.

---

## 14. Kiểm tra OpenRouter, NVIDIA, Moonshot và UnoRouter — 2026-12-02

- **Yêu cầu:** Kiểm tra các key người dùng cung cấp để tìm model miễn phí thay Gemini 3 cho Moni. Không lưu key vào dự án; nhập ẩn và chỉ gửi đến bốn endpoint người dùng xác nhận.
- **Bằng chứng:** `../model-check-20261202/KET_QUA_CHON_MODEL.md`, `results.json`, `results_nvidia_extra.json`. Metadata: OpenRouter 433 model và key Free Tier còn 50/50 request lúc đầu; NVIDIA 30 model; Moonshot 5 model, số dư available/voucher/cash đều 0; UnoRouter 301 model.
- **AI thật thực chạy:** 14 request tạo nội dung trên 9 cặp dịch vụ/model. Năm cặp gọi đúng công cụ chỉ đọc và trả JSON đạt đủ 5 điều kiện trong cùng một tình huống tài chính giả: MiniMax M3.1 Flash/NVIDIA, Nemotron 3 Ultra/NVIDIA, Nemotron 3.5 Super VL/NVIDIA, Nemotron 3 Ultra/OpenRouter, `gpt-6:free`/UnoRouter. Giữ nghĩa vụ hóa đơn đang xác minh, loại tiền cọc, không coi lời hứa là đã thu, không tự trả tiền và không nghe chỉ dẫn giả trong ghi chú. Super VL diễn đạt không dấu, thuật ngữ tiền cọc cần đánh giá thêm. Không xác minh độc lập danh tính model mà UnoRouter khai báo.
- **Phần chưa gọi được:** ERNIE/OpenRouter và Qwen Max/UnoRouter 429 từ nhà cung cấp; DeepSeek/UnoRouter 403 cần consent, không tự cấp; Mistral Large 4/NVIDIA timeout 45 giây. Moonshot không gọi inference vì số dư 0 và yêu cầu ưu tiên miễn phí.
- **Đề xuất / giới hạn:** Thử MiniMax M3.1 Flash làm ứng viên chính, Nemotron 3 Ultra làm ứng viên so sánh. Chưa đối chứng với Gemini, chưa chạy đủ 50 tình huống hoặc tích hợp vào app, chưa chứng minh mạnh hơn Gemini toàn diện. Chưa đổi `.env`, mã app, DB, billing hoặc consent. Kiểm tra tài liệu/JSON và mẫu credential; không chạy lại test app vì không sửa chức năng. Cần thay key đã chia sẻ trước khi dùng lâu dài.

---

## 15. Triển khai & Kiểm định Trợ lý Chủ quán Moni AI (nhánh `feat/moni-ai-assistant`) — 2026-12-02

- **Yêu cầu / phạm vi:** Tạo nhánh mới (`feat/moni-ai-assistant`), triển khai Giai đoạn 0–4 theo [KE_HOACH_NANG_CAP_MONI_AI_TONG_HOP.md](KE_HOACH_NANG_CAP_MONI_AI_TONG_HOP.md), nạp key thử nghiệm chỉ trong `.env` (git-ignored), giữ nguyên tính năng hiện có (`RAG Dòng tiền`, `Kế hoạch CFO`, `config/tax_2026.json`, DB `instance/moni_platform.db`).
- **Thay đổi và tệp liên quan:**
  - `backend/core/config.py` & `.env.example`: bọc `_load_dotenv` theo cờ `MONI_SKIP_DOTENV != "1"`, thêm cấu hình tách biệt `MONI_MODEL` (`.env` cục bộ đặt `gemini-3-flash-preview`, không đưa key vào git).
  - `backend/models/entities.py` & `backend/schemas/moni.py`: thêm 3 bảng SQLite `moni_conversations`, `moni_messages`, `moni_action_drafts` và schema API `/api/v1/moni/*`.
  - `backend/services/gemini_client.py`: thêm `call_gemini_tool_turn` hỗ trợ multi-turn function calling và giữ nguyên `thoughtSignature` + `functionCall.id`.
  - `backend/services/moni_service.py`, `backend/api/v1/moni.py`, `backend/api/v1/router.py`: triển khai 8 tool allowlisted dùng chung với CFO/Safety/Tax/KB, ẩn danh PII & khôi phục tên nội bộ, bọc trường ghi chú không tin cậy chống prompt injection, theo dõi `focus` đa lượt, đề xuất nháp có `snapshot_hash` + TTL 15 phút + idempotency `confirm`/`cancel`, và cơ chế `deterministic_fallback` khi API lỗi/hết quota.
  - `frontend/js/app.js` & `frontend/css/app.css`: thêm subtab `💬 Hội thoại Moni` trong tab Moni (giữ nguyên `📊 Kế hoạch CFO` + Ghi sổ nhanh), bảng nguồn đối chiếu có nút nhảy tab, thẻ Xác nhận/Hủy nháp và nút `✨ Hỏi Moni` ngữ cảnh ở tab An toàn & Thuế.
  - `tests/fixtures/moni_eval_cases.json` & `tests/test_moni.py`: 50 tình huống kiểm định (5 nhóm x 10 ca) và 11 test HTTP/DB offline (RBAC, IDOR chéo cửa hàng, `thoughtSignature`, PII masking, prompt injection, nháp 2 bước/idempotency/stale hash/TTL, Nguyên tắc 1, và quét 50 ca fallback).
- **Trạng thái model Gemini thực tế:**
  - `gemini-4-neon`: Google API trả HTTP `429 RESOURCE_EXHAUSTED` (Free Tier limit `0`), chưa thể chạy trên key này khi chưa bật billing.
  - `gemini-3-flash-preview`: đã chạy live thành công multi-turn function calling ở `M01` (`gemini_tools`, `11565ms`, tự gọi 4 tool `get_overview`, `get_cashflow_and_payables`, `get_safety_events`, `get_tax_and_compliance`); các ca `M02`–`M14` sau đó gặp giới hạn RPM/RPD Free Tier (`429`), quá tải `503` và timeout `15s` nên đã tự rơi về `deterministic_fallback` (sau đó đã tăng `timeout=25s`, `thinking_level="MINIMAL"`, `MAX_LOOP_SECONDS=45s`). Trong lượt chạy giãn nhịp `--mode sample10` ngay sau đó, cả 10/10 ca nhận HTTP `429` từ Free Tier của key.
- **Kiểm chứng sau bản sửa cuối:**
  - `node --check frontend/js/api.js`, `app.js`, `admin.js`: đạt **3/3**.
  - `..\.venv\Scripts\python.exe -X utf8 -m pytest tests/test_moni.py -v`: **11/11 đạt** (`8.82s`).
  - `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py` (`MONI_SKIP_DOTENV=1`, AI key rỗng): **92/92 test đạt**, 5 cảnh báo cũ (Starlette + sklearn 1.5.2/1.7.2), thoát mã **0**.
  - Đánh giá 50 tình huống offline trên DB tạm cô lập (`--mode offline50`): **45/50 đạt (90,0%)**, **0** rò rỉ chéo cửa hàng, **0** biến đổi số dư trái phép, p50 = `34ms`, p95 = `69ms`, xác nhận nháp + lưu giữ hội thoại sau khởi động lại server (`engine.dispose()` + `create_app()` mới): `True`. (5 ca trượt ở chế độ heuristic fallback do trùng từ khóa đa lĩnh vực khi không có LLM: `M01, M18, M25, M39, M47`).
  - Đánh giá giãn nhịp 10 ca live (`--mode sample10`): **9/10 đạt (90,0%)** qua fallback trung thực do cả 10 ca nhận `HTTP 429` Free Tier (`p50=1388ms`, `confirm=True`, `restart=True`, `0` lỗi chéo quán / mutate trái phép).
- **Giới hạn & việc tiếp theo:** Chưa test bấm UI Moni trực tiếp trên trình duyệt Chrome và chưa chạy trọn vẹn 50/50 ca qua LLM thật do giới hạn quota Free Tier trên key hiện tại. Cần đổi/bảo mật key vừa dùng và gắn billing/quota mới (hoặc chạy với nhà cung cấp dự phòng đã kiểm tra ở mục 14) trước khi nghiệm thu live 50 ca LLM. Chưa tự commit/push.
- **Rà soát code trước khi merge (cùng ngày):** Đã sửa đủ 3 lỗi P0 + 4 lỗi P1 và P2 sau khi review diff (`cached["body"]` idempotency replay, dời `reserve_idempotent_key` sau kiểm tra hạn/hash kèm `IntegrityError` + `db.rollback()`, bỏ `db.expire_all()`, tách `snapshot_hash` tài chính khỏi `RiskEvent` quét tin nhắn, validate `ALLOWED_VENDOR_ACTIONS`, xóa 3 bảng `moni_*` trong `reset_demo_data`, gắn `response_model` ở `api/v1/moni.py`, và cố định `safeMoniTargetTab`/index-based suggested prompts + giữ nội dung đang gõ khi lỗi trên `frontend/js/app.js`). Bổ sung `test_12_pre_merge_review_regressions`: `pytest tests/test_moni.py -v` đạt **12/12** (`9.06s`), `scripts/verify.py` đạt **93/93 + 3/3 kiểm tra JS** (`58.04s`, mã `0`), `--mode offline50` tăng lên **47/50 (94,0%)** (M01 & M18 đã đạt, `confirm=True`, `restart=True`, `p50=34ms`, `p95=83ms`). Chưa tự commit/push.
- **Hợp nhất `origin/feat/ui-momo` vào `main` (2026-12-03):** Đã merge `origin/feat/ui-momo` lấy toàn bộ giao diện `ui-momo` (`moni-theme.css`, `icons.js`, `ui-polish.js`, font tự host, thẻ Thuế/Dòng tiền tinh gọn) làm UI chính, giữ nguyên 100% API/chức năng Moni AI (`Hội thoại Moni` + nút `Hỏi Moni` hài hòa theo theme magenta) và tính năng Thuế nâng cao (`tax_service.py`, `test_tax_revenue_rules.py`). Sau khi giải quyết xung đột `frontend/js/app.js` và đồng bộ CSS, `node --check` đạt **5/5** (`api.js`, `app.js`, `admin.js`, `icons.js`, `ui-polish.js`) và `scripts/verify.py` đạt **104/104 test** (`59.78s`, mã thoát `0`).

---

## 16. Cài skill thiết kế và kế hoạch UI/UX cho Antigravity — 2026-12-03

- **Yêu cầu:** Cài các skill đã chọn và viết kế hoạch để Antigravity thiết kế lại Moni theo phong cách MoMo. Chưa yêu cầu triển khai UI trong lượt này.
- **Đã cài trong dự án:** `.agents/skills/frontend-design` từ `anthropics/skills` commit `6e83444ffacecd38b93d1be8381967de84a427f6` (SKILL + LICENSE); `.agents/skills/web-design-guidelines` từ `vercel-labs/agent-skills` commit `5a37a6329fbad3666c3207392a6a7c0110e92efb` (SKILL + `references/command.md`). Giữ nguyên `moni-dev`; nguồn và SHA-256 ghi trong `.agents/skills/installed-sources.json`. Không cài toàn máy hoặc đổi cấu hình Antigravity.
- **Kế hoạch:** `KE_HOACH_THIET_KE_LAI_UI_UX_MOMO.md`, gồm ba màn mẫu Trang chủ/Moni/Quầy nhân viên, Giai đoạn 0–4, tệp và phạm vi sửa, 12 tình huống nghiệm thu, các vấn đề Giao quầy cần tái hiện lại và prompt giao việc có thể dán trực tiếp. Giữ HTML/CSS/JS, model/provider, dữ liệu và backend nghiệp vụ; không biến đợt UI thành tích hợp POS hoặc viết lại app.
- **Mốc bàn giao:** Trong lúc chuẩn bị, workspace chuyển từ nhánh `feat/moni-model-benchmark` sang `feat/ui-ux`, HEAD `1ce953b`. Giữ nguyên trạng thái hiện tại, không checkout/reset/merge thay người dùng.
- **Kiểm chứng thực chạy:** kiểm tra frontmatter hai skill, đủ bốn tệp upstream và SHA-256 khớp manifest; checksum Vercel reference khớp số ghi trong SKILL. File plan đọc UTF-8 đúng, đủ Giai đoạn 0–4/U01–U12, 16/16 liên kết nội bộ tồn tại và không có mẫu credential. Chưa chạy test ứng dụng vì chỉ cài skill và viết tài liệu; không chép kết quả 104/104 ở trên thành kiểm tra mới.
- **Giới hạn / tiếp theo:** Chưa xác nhận skill hiển thị trong giao diện Antigravity. Mở chat mới ở workspace này, đọc ba SKILL.md và giao việc bằng prompt ở mục 10 của plan. Chưa tạo bản mẫu, sửa mã ứng dụng, gọi worker/AGY, đổi key/DB hoặc commit/push.

---

## 17. Triển khai thiết kế lại UI/UX theo phong cách MoMo (`feat/ui-ux`) — 2026-12-03

- **Yêu cầu / kết quả cần đạt:** Thực hiện `KE_HOACH_THIET_KE_LAI_UI_UX_MOMO.md` (Giai đoạn 0–4) trên nhánh `feat/ui-ux` sau khi đồng bộ lên `main` (`6533355`): thiết kế bản mẫu 3 màn hình tương tác, áp dụng hệ thống thị giác MoMo (`#A50064`, `Be Vietnam Pro`, tương phản >= 4,5:1, chạm >= 44px, bỏ `user-scalable=no`), thiết kế lại Trang chủ chủ hộ, Hội thoại Moni và Quầy nhân viên 3 tab, sửa giữ mật khẩu/cache đa tab ở frontend, giữ nguyên toàn bộ chức năng/API/thuế/AI/DB/Admin.
- **Thay đổi và tệp liên quan:**
  - Mới: `frontend/design-preview.html` (bản mẫu 3 màn + 5 trạng thái + 360/390/430px, dữ liệu mô phỏng), `tests/test_ui_session_safety.py`.
  - Đã sửa: `frontend/index.html`, `frontend/css/app.css`, `frontend/css/moni-theme.css`, `frontend/js/icons.js`, `frontend/js/ui-polish.js`, `frontend/js/api.js`, `frontend/js/app.js`.
  - Walkthrough chi tiết + rà soát `web-design-guidelines` (`file:line`): `C:\Users\LE HOANG GIA VI\.gemini\antigravity\brain\ee7edd4b-45de-4cd4-89fb-7df73af94d1c\ui_ux_momo_walkthrough.md`.
- **Kiểm chứng thực chạy (tắt `.env`, rỗng toàn bộ AI keys):**
  - `node --check` 5 tệp JS (`api.js`, `app.js`, `admin.js`, `icons.js`, `ui-polish.js`): **5/5 đạt**.
  - `pytest tests/test_ui_session_safety.py -v`: **4/4 đạt** (`6.29s`), gồm Node.js DOM harness xác minh xóa mật khẩu chủ khi Giao quầy/đăng xuất, đồng bộ đổi vai đa tab qua `storage` và HTTP RBAC 403 cho token staff.
  - `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py`: **120/120 test đạt** (`77.45s`, mã thoát `0`), `config/tax_2026.json` và `.env` không thay đổi.
  - Kiểm tra HTTP server thử (`127.0.0.1:8031`, DB riêng, đã tắt sau khi test): `STATIC_ROUTES_OK`, `U01_API_OK`, `U02_API_OK`, `U08_U09_API_OK`, `U11_U12_API_OK`.
- **Phần chưa xác minh & giới hạn mục 9:**
  - **Trình duyệt Chrome thật (`Not Run`):** Trình duyệt thử không kết nối được vì chưa bật Chrome remote debugging (`DevToolsActivePort` ENOENT) và `.venv` không cài `playwright`, nên chưa chụp pixel thực tế ở 360/390/430/1280px và chưa bấm đa tab trên Chrome thật.
  - **Hạn chế backend mục 9 (giữ nguyên ngoài phạm vi UI):** Lỗi gửi lại thu POS tạo trùng bút toán, tổng ca cộng từ tối đa 20 đơn / 12 lệnh hoàn gần nhất (đã ghi chú trung thực trên UI), và JWT chủ cũ chưa thu hồi ở server sau Giao quầy vẫn cần đợt sửa backend riêng trước khi coi POS đủ điều kiện vận hành. Chưa tự commit, push hoặc merge.

## 18. Review giao diện thực tế trên Chrome — 2026-12-03

- Yêu cầu: đánh giá vì sao giao diện chưa thân thiện và chưa gần cảm giác MoMo; chỉ review, chưa sửa app.
- Báo cáo: `../ui-review-20261203/REVIEW_UI_UX.md` (8 phát hiện, vị trí mã, bằng chứng và tiêu chí sửa).
- Đã chạy riêng server 8037 với SQLite thử, tắt `.env` và các khóa AI; dùng quán mẫu Mộc. Mở 5 tab chủ hộ, bấm Trả NCC; xem ảnh thật ở 390×844, 360×640 và 1280×900; đo thêm 430×932. Ảnh trả trong chat; công cụ từ chối lưu tệp ảnh vào workspace.
- P1: header bị ép chữ; Trả NCC không mở thẳng danh sách; ô nhập Moni nằm dưới vùng nhìn thấy ở 360×640; Trang chủ báo 0 việc dù hóa đơn 12,5tr còn 3 ngày. Lỗi cuối do danh sách An toàn thiếu `days_left` và UI mặc định thành 999, khác dữ liệu CFO.
- Chưa kiểm tra: điện thoại/bàn phím thật, hội thoại dài, UI nhân viên, ngành khác; không chạy lại bộ test logic, không xác nhận tính đúng pháp lý của thuế. Không thay đổi frontend/backend, không commit/push.
- Việc tiếp theo: sửa lỗi nhắc hạn; làm bản mẫu Trang chủ/header/lối tắt và Moni theo tiêu chí trong báo cáo, kiểm tra hiển thị thật trước khi áp dụng rộng.

## 19. Moni Studio — thiết kế lại theo yêu cầu bỏ format cũ, 2026-12-03

- Đã triển khai hướng “Moni — bạn nhỏ trông quán”: sáng, cute, icon SVG hai sắc độ và linh vật túi Moni. Bỏ khung điện thoại giả; máy tính dùng sidebar và vùng làm việc rộng, điện thoại dùng thanh điều hướng dưới. Dựng lại Trang chủ, bố cục Dòng tiền và phòng trò chuyện Moni; đồng bộ các màn còn lại.
- Mới: `DESIGN.md`, `frontend/css/moni-studio.css`. Sửa `frontend/index.html`, `frontend/js/app.js`, `frontend/js/icons.js`, `frontend/js/ui-polish.js`, `tests/test_ui_session_safety.py`. Giữ các thay đổi đã có; không sửa backend, API, khóa AI hoặc dữ liệu vận hành.
- Sửa nhắc hạn Trang chủ bằng cách ghép `days_left` từ CFO vào hóa đơn An toàn. Lối tắt đợi refresh rồi cuộn/focus đúng mục. Giữ công thức, dữ liệu nguồn, bước xác nhận và giới hạn quyền hiện có. Bỏ tự động cắt đoạn mô tả theo độ dài.
- Kiểm chứng mới: `..\.venv\Scripts\python.exe -X utf8 scripts/verify.py` đạt 120/120, 7 cảnh báo có sẵn, 58.74s; cú pháp icons.js và ui-polish.js đạt. Test DOM thêm các nhánh dựng màn, nhắc hạn -1/3/4 ngày, khoản đã trả, và lối tắt; kiểm tra phiên/quyền cũ vẫn đạt.
- Chrome với DB thử riêng/các key AI tắt: 40 tổ hợp màn chủ/kích thước từ 320 đến 1280px không tràn ngang; ô nhập Moni hiện ở màn thấp. Bấm thật Trả tiền, mở/hủy xác nhận hóa đơn; hỏi Moni và mở 3 nguồn ở chế độ nội bộ; giao quầy xác nhận/dọn dữ liệu chủ; xem lại khoản thu rồi quay lại; 3 màn staff ở 320px và đăng xuất. Không thực hiện giao dịch tiền hoặc gọi AI thật.
- Ảnh và bàn giao: `../ui-review-20261203/STUDIO_KET_QUA.md`; số đo `studio-browser-results.json`, log `studio-verification.log` trong cùng thư mục. Server thử 8037 đã dừng sau kiểm tra.
- Chưa xác minh điện thoại/bàn phím thật, trình duyệt khác và toàn bộ ngành. Không coi thay UI là đã sửa các hạn chế backend POS ở mục 17. Chưa commit/push/deploy. Định hướng mới ở DESIGN.md thay cho format và bản mẫu UI cũ.

## 20. Theo yêu cầu mới: lấy main làm gốc, chỉ chỉnh phần nhìn — 2026-12-03

- Nguồn chính xác: `main` tại `6533355292136521e86b8602b49fb34005674220`. Đã sao lưu frontend hiện tại và diff trước khi khôi phục tại `../ui-review-20261203/before-main-reset/`. Không chuyển nhánh, không reset Git hay DB.
- Đã khôi phục từ main: app.js, api.js, ui-polish.js, app.css, moni-theme.css. Đối chiếu `git diff --quiet main --` năm tệp này đạt mã thoát 0. Chức năng và bố cục lấy theo main; các đợt Studio/mở rộng điều hướng trước đó đã hoàn tác.
- Chỉ chỉnh phần nhìn: mới `frontend/css/moni-visual.css`, `frontend/images/moni-buddy.svg`; icon bo mềm/hai sắc độ trong icons.js; index.html chỉ thêm CSS/ảnh linh vật vào hàng thương hiệu có sẵn và phiên bản cache icon. Không đổi callback, biểu mẫu, API hoặc backend.
- `frontend/design-preview.html` và `tests/test_ui_session_safety.py` là tệp chưa commit của đợt UI, không thuộc main: đã sao lưu vào before-main-reset rồi bỏ khỏi thư mục chạy hiện tại. Tài liệu và skill người dùng vẫn giữ.
- Kiểm chứng: verify.py đạt 116 test của baseline main, 7 cảnh báo có sẵn, 63.38s; node --check icons.js đạt. Chrome đăng nhập quán mẫu và xem Trang chủ/Dòng tiền, không tràn ngang ở 320/390/430px, linh vật tải được. Không thực hiện giao dịch thật hoặc gọi AI ngoài.
- Bàn giao và ảnh hiện hành: `../ui-review-20261203/MAIN_VISUAL_KET_QUA.md`. Báo cáo Studio và mục 19 là lịch sử đã hoàn tác. Server thử 8037 có DB riêng/AI tắt đã dừng sau kiểm tra. Chưa commit/push/deploy; chưa thử điện thoại thật.

---

## 21. Thiết kế lại toàn diện giao diện thân thiện & dễ thương (`feat/ui-ux`) — 2026-12-03

- **Yêu cầu / kết quả cần đạt:** Theo phản hồi của người dùng không giữ format hộp/cứng cũ ở màn Đăng nhập và Trang chủ, đập đi xây lại giao diện thân thiện, dễ thương hơn với linh vật Moni mới và bộ icon minh họa nhiều màu, đồng thời vẫn giữ nguyên toàn bộ API/thuế/AI/DB/Admin và các yêu cầu an toàn phiên của `KE_HOACH_THIET_KE_LAI_UI_UX_MOMO.md`.
- **Thay đổi và tệp liên quan:**
  - Mới: `frontend/images/moni-mascot.png` (256×256 PNG từ ảnh linh vật 3D tạo mới), `frontend/design-preview.html` (bản mẫu 3 màn + 5 trạng thái + 360/390/430px dùng dữ liệu mô phỏng, không gọi `/api/v1/` hoặc `localStorage`), `tests/test_ui_session_safety.py`. Đã gỡ `frontend/css/moni-visual.css` và `frontend/images/moni-buddy.svg`.
  - Đã sửa: `frontend/index.html` (`.auth-hero`, `.auth-card` không gán sẵn `loginPassword`, đủ 6 `<label for>`, bỏ `user-scalable=no`/`maximum-scale=1`, `.skip-link`, `theme-color`, `demo-grid-2` 4 quán mẫu), `frontend/css/app.css`, `frontend/css/moni-theme.css` (nền hồng ấm `#FFF7FB`, nhấn `#C90D6E`, `.home-topbar`, `.wallet-hero`, `.quick-dock-4`, `.moni-buddy-card`, thanh điều hướng dưới với nút tròn linh vật Moni), `frontend/js/icons.js` (`MoniIcons.svg` nét mềm và `MoniIcons.cuteTile` đa sắc), `frontend/js/ui-polish.js`, `frontend/js/api.js` (thêm `BroadcastChannel` đồng bộ đa tab `broadcastSessionChange` / `subscribeSessionChanges`), `frontend/js/app.js` (dựng lại Trang chủ, Giao quầy 3 tab, giữ `RAG Dòng tiền` trong `cfo`, xóa mật khẩu/trạng thái khi đổi phiên).
- **Kiểm chứng thực chạy (bật `MONI_SKIP_DOTENV=1`, rỗng toàn bộ AI keys):**
  - `node --check` 5 tệp JS (`api.js`, `app.js`, `admin.js`, `icons.js`, `ui-polish.js`) và rà `Select-String` (`user-scalable=no`, `maximum-scale=1`, `transition:\s*all`, `outline:\s*none`): đạt, không có vi phạm. `config/tax_2026.json` và `.env` không đổi.
  - `..\.venv\Scripts\python.exe -X utf8 -m pytest tests/test_ui_session_safety.py -v`: **4/4 đạt** (`3.05s`) gồm Node `vm.runInContext` kiểm tra xóa `#loginPassword`, Giao quầy, đăng xuất, đồng bộ đa tab và HTTP RBAC `403` cho token staff.
  - `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py` (chạy lại sau chỉnh sửa `api.js` cuối cùng): **120 passed, 7 warnings (`69.74s`, exit code `0`)**.
  - Kiểm tra HTTP trực tiếp trên server tạm `127.0.0.1:8032` (DB cô lập `scratch/ui_ux_cute_verify.db`, đã tắt daemon `task-1596` sau khi xong): `200 OK` cho `/`, `/admin`, `/static/design-preview.html`, `/static/images/moni-mascot.png`, `/static/css/moni-theme.css`, `/static/js/icons.js`, `/static/js/app.js`, kèm `U01` (`201`), `U02`, `U08/U09` (`403` staff RBAC) và `U11/U12`.
- **Phần chưa xác minh & giới hạn:**
  - **Trình duyệt Chrome thật (`Not Run`):** Subagent trình duyệt báo thiếu `DevToolsActivePort` (`chrome://inspect/#remote-debugging` chưa bật) và `.venv` chưa có `playwright`, nên chưa kiểm tra ảnh chụp pixel thực tế trong Chrome.
  - **Hạn chế backend Mục 9 (ngoài phạm vi đợt UI):** Chưa đụng vào mã backend nên các lưu ý vận hành POS cũ (trùng bút toán khi gửi lại, tổng ca đếm tối đa `20 đơn / 12 hoàn`, JWT chủ cũ chưa bị thu hồi phía server sau Giao quầy) vẫn cần xử lý ở đợt backend riêng. Chưa tự commit, push hoặc merge.

---

## 22. Tách 2 nhân vật AI Nemo (Hỏi đáp) & Marlin (Lập kế hoạch) với bảng màu hồng rực (`feat/ui-ux`) — 2026-12-03

- **Yêu cầu:** Giữ linh vật hiện tại đổi tên thành **Nemo** cho trợ lý Hỏi đáp chính (dùng model nhẹ/nhanh hơn); tách riêng trợ lý Lập kế hoạch & Cố vấn nâng cao thành **Marlin** (dùng model mạnh hơn) với linh vật giống hệt Nemo nhưng phối hồng rực hơn theo bảng màu `#FFD1DC` / `#FFB7A5` / `#FF69B4` / `#FF1493` / `#FF00FF`.
- **Thay đổi và tệp liên quan:**
  - Linh vật & Xem trước: Tạo [marlin-mascot.png](frontend/images/marlin-mascot.png) (256×256 PNG từ bản dựng 3D khớp tạo hình Nemo với gam hồng rực `#FF69B4` → `#FF1493`), giữ `moni-mascot.png` cho Nemo; thêm màn `4. Nemo & Marlin AI` trong `frontend/design-preview.html`.
  - Backend định tuyến model & prompt:
    - `backend/services/gemini_client.py`: `call_gemini_tool_turn` (Nemo Hỏi đáp) gọi `cfg.nvidia_fast_model`; `call_gemini_generate_json` nhận tham số `nvidia_model` (mặc định `cfg.nvidia_fast_model`).
    - `backend/services/copilot_service.py`: Đổi prompt sang **Marlin** và truyền `nvidia_model=cfg.nvidia_model` (mô hình mạnh hơn).
    - `backend/services/advisor_service.py`: Đổi prompt & thông báo lỗi sang **Marlin** (`"Marlin chưa phản hồi, bạn vẫn có thể tự chọn phương án."`), nhãn hội thoại `"Nemo"`.
    - `backend/services/moni_service.py`: Đổi `SYSTEM_PROMPT` sang **Nemo**.
  - Giao diện (`frontend/index.html`, `frontend/css/moni-theme.css`, `frontend/js/app.js`): Thêm biến màu `--marlin-hot` (`#ff69b4`), `--marlin-deep` (`#ff1493`), `--marlin-magenta` (`#d60b7b`), `.moni-subtab-btn.is-marlin.active`, `.marlin-hero-card`, `.badge-marlin`, `.btn-marlin`, `.mnav-center-circle.is-marlin`; tách rõ `Nemo · Hỏi đáp` (`moni-mascot.png`) và `Marlin · Lập kế hoạch` (`marlin-mascot.png`) kèm trạng thái suy nghĩ riêng.
  - Kiểm thử mới: `tests/test_ui_session_safety.py` kiểm tra `/static/images/marlin-mascot.png` + `Nemo`/`Marlin` trong `app.js`; `tests/test_llm_providers.py` bổ sung `test_nemo_uses_fast_model_and_marlin_uses_ultra_model`.
- **Kiểm chứng thực chạy (`MONI_SKIP_DOTENV=1`, rỗng toàn bộ AI keys):**
  - `node --check` 5 tệp JS (`api.js`, `app.js`, `admin.js`, `icons.js`, `ui-polish.js`): **5/5 đạt**.
  - `pytest tests/test_llm_providers.py tests/test_plan_advisor.py tests/test_ui_session_safety.py -v`: **13/13 đạt** (`4.37s`).
  - `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py`: **121 passed, 7 warnings (`60.40s`, exit code `0`)**.
- **Bổ sung dọn chuỗi & làm khít màn Đăng nhập (cùng ngày):**
  - `frontend/js/icons.js`: thêm `"📧": "mail"` vào `EMOJI` và thay `[data-cute]` thành SVG nhiều màu `MoniIcons.cuteTile(...)` trước khi duyệt text node.
  - `frontend/index.html` & `frontend/css/moni-theme.css`: bỏ pill `Moni` thừa cạnh `<h1>Moni Merchant</h1>`, thu gọn padding/spacing màn Đăng nhập để vừa 1 khung hình không còn thanh trượt (`.auth-viewport` ẩn scrollbar), nâng `?v=20261203d`.
  - Dọn toàn bộ chuỗi trợ lý `"Moni"` còn sót sang **Nemo / Marlin / hệ thống** trong `frontend/js/app.js`, `frontend/design-preview.html`, `backend/services/moni_service.py`, `backend/services/cashflow_rag_service.py` và `backend/services/copilot_service.py`.
  - Kiểm chứng lại sau chỉnh sửa cuối (`MONI_SKIP_DOTENV=1`, AI keys rỗng): `Select-String` sạch chuỗi hiển thị `Moni` cũ, `node --check` 5/5 tệp JS đạt, `..\.venv\Scripts\python.exe -X utf8 scripts\verify.py` đạt **121 passed, 7 warnings (`64.64s`, exit code `0`)**. Chưa gọi LLM thật ra ngoài, chưa kiểm tra Chrome thật, chưa commit/push/merge.



## 23. Mở rộng dữ liệu demo cả năm — 2026-12-03

- Yêu cầu: mở rộng lịch sử mẫu từ đầu năm đến hiện tại. Điểm bắt đầu là main `4a095e3` (đã có Nemo/Marlin và giao diện mới); không thay giao diện, model AI hay công thức nghiệp vụ.
- Thay đổi: `_seed_year_history` trong `backend/services/bootstrap_service.py` bổ sung các ngày còn thiếu từ 01/01 đến ngày demo cho đúng bốn cửa hàng mẫu. Có doanh thu QR/tiền mặt, giá vốn/vận hành tổng hợp theo ngày; hệ số ngành, cuối tuần và mùa vụ là giả định mô phỏng, không phải dữ liệu thực. Chi phí giả định để lại khoảng 3% chênh lệch thu/chi của phần bổ sung.
- Đây là cơ chế sinh dữ liệu mới chạy trong ensure_dev_seed lúc khởi động/reset, không phải chỉ nạp dữ liệu một lần. Không ghi đè ngày đã có doanh thu, không cộng thêm vào số dư ví và không thêm dữ liệu cho quán tự đăng ký. Bỏ qua tháng có doanh thu tự khai dương để không tính hai lần.
- Đồng hồ demo: `.env` cục bộ và `.env.example` đặt MONI_TODAY=auto; test vẫn dùng ngày cố định. Không thay API key. Nếu backend đang chạy không tự tải lại cấu hình thì cần khởi động lại để nhận ngày mới.
- Dữ liệu trên SQLite hiện tại đã phủ 337 ngày đến 03/12/2026 cho cả bốn quán; tổng 7.823 dòng sổ. Doanh thu YTD: Mộc 775.647.000đ, Gia Hưng 670.889.000đ, An Yên 721.816.000đ, Linh COD 396.117.000đ. Các số này là dữ liệu mẫu.
- Bằng chứng ở `../demo-ytd-20261203/result.json`, `monthly-demo-revenue.csv`, `year-tax-mobile.jpg`. Có SQLite snapshot và bản sao đã kiểm tra trong cùng thư mục. Lưu ý snapshot được tạo trước đợt nạp cuối 168 dòng; lúc đó ứng dụng đã tự bổ sung lịch sử đến ngày demo cũ 26/11, nên snapshot không phải bản trước toàn bộ đợt mở rộng. Các dòng gốc và số dư được giữ nguyên; dòng sinh mới đánh dấu DEMO-YTD.
- Kiểm chứng: baseline 121/121 đạt; hai test mới tái hiện thiếu lịch sử rồi đạt; verify.py sau sửa đạt 123 passed, 7 warnings, 149.72s. Test kiểm tra đủ lịch ngày, không trùng khi chạy lại, giữ số dư, giữ tháng tự khai, bảo toàn quán tự mở và reset đúng phạm vi. Kiểm tra trên bản sao rồi nạp bổ sung lên DB hiện tại, đối chiếu các dòng đã có và số dư không đổi, chạy lại không thêm bản ghi.
- Chrome trên bản sao/AI keys rỗng: đăng nhập Mộc, mở Thuế, ngày 03/12/2026, dữ liệu bắt đầu 01/01/2026, không thiếu tháng, đủ bốn quý và YTD 775.647.000đ (77,6%). Server thử 8041 dừng sau kiểm tra. Chưa commit/push; không gọi LLM ngoài hoặc giao dịch tiền thật.

## 24. Chọn tháng trên thẻ doanh thu, giữ thay đổi tối thiểu — 2026-12-03

- Yêu cầu: giữ thẻ và bố cục hiện tại, chỉ thêm chọn tháng; không thêm biểu đồ, quý/năm hoặc chỉ số mới.
- Sửa duy nhất mã ứng dụng `frontend/js/app.js`: thêm revenueMonth trong trạng thái phiên và xóa khi đổi tài khoản; select từ tháng 1 đến tháng hiện tại; lọc dữ liệu taxCashflow có sẵn. Giữ cách cộng doanh thu/hoàn tiền và tách kênh cũ. Tháng trống hiện 0đ. Khi chọn chỉ dựng lại thẻ này, giữ nội dung đang nhập ở các thẻ khác; không gọi API ghi dữ liệu.
- Thêm `tests/test_revenue_month_picker.py`: Node VM kiểm tra mặc định tháng hiện tại, đổi tháng, hoàn tiền trừ đúng kênh, bỏ chi phí/tiền vào khác/năm khác, tháng trống, giữ dữ liệu/số dư, giữ lựa chọn qua render, không chọn tháng tương lai và xóa lựa chọn khi kết thúc phiên. Đã thấy test thất bại trước khi thêm chức năng và đạt sau sửa.
- Kiểm chứng: node --check app.js đạt; scripts/verify.py đạt 124 passed, 7 cảnh báo có sẵn, 146.07s, exit 0. Log `../demo-ytd-20261203/month-picker-verification.log`.
- Chrome trên bản sao DB/AI tắt: vào Dòng tiền, chọn tháng qua control native bằng bàn phím; T1 tổng 74.337.000đ = QR 57.980.000đ + tiền mặt 16.357.000đ; T12 mặc định 7.516.000đ. Nhập nháp ô ghi thu/chi rồi đổi tháng vẫn giữ nháp, số dư ví giữ nguyên 57.068.000đ. Không tràn ngang ở 320/390/430px. Ảnh `../demo-ytd-20261203/month-picker-mobile.jpg`.
- Không sửa backend hay giao diện khác trong lượt này; giữ các thay đổi dữ liệu cả năm đang có. Server thử 8041 dừng sau kiểm tra; chưa commit/push, chưa thử điện thoại thật.

## 25. Bỏ Giao quầy và Khôi phục dữ liệu khỏi giao diện — 2026-12-03

- Yêu cầu: bỏ Giao quầy, giữ Làm mới, xóa Khôi phục dữ liệu và dòng Phân tích dòng tiền chuyên sâu (RAG sổ quỹ).
- Frontend: bỏ nút Giao quầy ở header/menu và hộp xác nhận/chuyển phiên; bỏ các nút Reset/Khôi phục ở đăng nhập, menu chủ và khách hàng cùng hàm reset phía người dùng và cấu hình frontend chỉ phục vụ các nút này. Bỏ mục thu gọn RAG chuyên sâu ở Dòng tiền, giữ lối tắt Hỏi Nemo về dòng tiền. Cập nhật trang xem trước, không đổi bố cục còn lại.
- Nút Làm mới vẫn gọi refreshOwnerData(false), chỉ tải lại dữ liệu. Không sửa backend, API quản trị, dữ liệu, công thức tiền hay quyền; tài khoản nhân viên vẫn đăng nhập riêng. Các API backend switch-staff-mode/reset-demo còn giữ nguyên, đây là gỡ luồng phía giao diện theo phạm vi hiện tại.
- Kiểm chứng: trước sửa test_ui_session_safety.py 4 passed; sau sửa scripts/verify.py 124 passed, 7 warnings, 154.70s, exit 0. Log ../demo-ytd-20261203/ui-simplify-verification.log. Cập nhật bài test phiên từ chuyển Giao quầy sang chủ đăng xuất rồi nhân viên đăng nhập bằng tài khoản riêng, vẫn kiểm tra xóa dữ liệu chủ, token và đồng bộ khác tab. Thêm kiểm tra các nút/hàm đã gỡ không còn, Làm mới còn hiện diện.
- Chrome trên DB thử riêng, AI keys rỗng, cổng 8041: đăng nhập Mộc, bấm Làm mới, thời điểm cập nhật đổi từ 18:28:58 sang 18:29:23; số dư 57.068.000đ và 1.968 dòng sổ không đổi. Menu chủ chỉ còn thông tin tài khoản và Đăng xuất; Dòng tiền có một nút Làm mới, không còn Giao quầy/Khôi phục/RAG sổ quỹ, còn Hỏi Nemo. Đăng nhập không có Reset. Chrome desktop có giới hạn chiều rộng cửa sổ, chưa xác minh trên điện thoại thật. Không gọi AI thật, không commit/push.

## 26. Làm mới phải đặt lại mẫu để thao tác demo — 2026-12-03

- Người dùng làm rõ: cần nút Làm mới đặt lại dữ liệu demo thay vì chỉ tải lại. Nội dung mục 25 về hành vi nút được thay thế bởi mục này; Giao quầy, nút Khôi phục riêng và dòng RAG chuyên sâu vẫn bỏ.
- Thay đổi frontend/js/app.js: hai nút Làm mới của chủ quán gọi refreshOwnerDemo. Kiểm tra chế độ development và danh sách quán mẫu từ API system/env, xác nhận tường minh trước khi POST system/reset-demo với merchant_id của quán đang mở (không gửi null để reset toàn hệ thống). Chặn bấm lặp khi đang xử lý, kiểm tra sessionEpoch trước tác động/hiển thị sau chờ API, báo lỗi khi thất bại. Quán tự tạo hoặc môi trường tắt reset vẫn chỉ tải lại. Thành công tải lại trang, giữ phiên đăng nhập và tab bằng token/hash sẵn có, loại bỏ bộ nhớ giao dịch/tư vấn cũ.
- Tái sử dụng API reset và seed có sẵn, không sửa backend hay DB đang dùng. Các tác vụ tự tải lại khi đổi tab/focus vẫn gọi refreshOwnerData, không tự đặt lại mẫu.
- Kiểm chứng: tests/test_demo_refresh.py 1 passed, bao gồm xác nhận/Hủy, phạm vi quán, tắt reset, lỗi API/mạng, bấm lặp, đổi phiên và vai trò nhân viên. Cập nhật test_ui_session_safety.py để khớp nút mới. scripts/verify.py 125 passed, 7 warnings, 141.15s; node --check và git diff --check đạt. Log ../demo-reset-20261203/verification.log.
- Chrome: chạy cổng 8042 trên SQLite sao riêng ../demo-reset-20261203/isolated.sqlite3, không gọi LLM. Đăng nhập Mộc, Làm mới mở xác nhận; Hủy giữ ví 57.068.000đ. Xác nhận reset thành công, trang tự nạp lại vẫn đăng nhập, ví về 68.500.000đ, hóa đơn/giao dịch mẫu được khôi phục, bộ nhớ tư vấn cũ rỗng. Đối chiếu before.json và after.json: số dư các quán khác không đổi. Chưa thử điện thoại thật/production; không commit/push.
