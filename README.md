# Moni Merchant Platform — Hệ thống Hoàn chỉnh (Modular FastAPI + SQLAlchemy 2.0)

> Thư mục dự án **sản phẩm hoàn chỉnh** độc lập hoàn toàn với bản demo `moni-merchant-cfo`.
> Thiết kế theo kiến trúc **Modular Monolith** để nhóm 3 người lắp ráp **từng chức năng một** mà không xung đột mã nguồn.

## Kiến trúc thư mục
- `config/tax_2026.json`: Chính sách thuế động 2026 (tách rời code).
- `backend/core/`: Cấu hình (`config.py`), SQLAlchemy 2.0 (`database.py` — hỗ trợ SQLite dev & PostgreSQL prod), xác thực JWT + phân quyền RBAC + PII Masking (`security.py`), chống trùng lặp giao dịch tài chính (`idempotency.py`).
- `backend/models/entities.py`: 10 bảng ORM chuẩn hóa (`merchants`, `users`, `ledger_entries`, `supplier_invoices`, `ttt_transfers`, `learned_senders`, `tax_filings`, `red_label_candidates`, `audit_logs`, `idempotency_records`).
- `backend/api/v1/`:
  - `auth.py` (**Đã hoàn thiện trong khung**): Đăng ký, đăng nhập JWT, xem hồ sơ `/me`.
  - `cfo.py` *(Khung — Bước lắp #1)*: Dòng tiền, Dự báo 14 ngày, Túi Thần Tài, Hóa đơn NCC.
  - `staff.py` *(Khung — Bước lắp #2)*: Thu ngân POS bảo mật ví chủ & kiểm soát hoàn tiền.
  - `b2b_shield.py` *(Khung — Bước lắp #3)*: Digital Pause B2B (Vendor RAG) & Quét Scam Thuế.
  - `ml_audit.py` *(Khung — Bước lắp #4)*: XGBoost + Exact TreeSHAP + IsolationForest & Khóa ca đêm.
  - `tax_2026.py` *(Khung — Bước lắp #5)*: Sổ Thuế Sạch 2026, ngưỡng 1 tỷ, tờ khai `01/CNKD`.
  - `admin.py` *(Khung — Bước lắp #6)*: Quản trị CASA, Duyệt Nhãn Đỏ toàn mạng, Cấu hình thuế động.
  - `copilot.py` *(Khung — Bước lắp #7)*: Ghi sổ giọng nói & Hỏi đáp RAG.
- `frontend/`: App Shell đăng nhập + phân luồng giao diện 3 vai trò (`Owner`, `Staff`, `Admin MoMo`) sẵn sàng gắn từng module.

## Khởi chạy nhanh
- Windows: nhấp đúp `CHAY_HE_THONG.bat` hoặc chạy:
  ```powershell
  python -m uvicorn backend.main:app --reload --port 8000
  ```
- Giao diện Web App Shell: `http://127.0.0.1:8000`
- Tài liệu API tương tác (Swagger UI): `http://127.0.0.1:8000/docs`
- Chạy kiểm thử: `pytest -v`

## Tài khoản dev mặc định (tự khởi tạo khi chạy lần đầu)
- **Chủ quán (`owner`):** `owner@moc.vn` / `Moni@2026`
- **Nhân viên (`staff`):** `staff@moc.vn` / `Moni@2026`
- **Admin MoMo (`admin`):** `admin@momo.vn` / `Admin@2026`

---

## Sổ Nợ Hai Phía (module `sono`, nhánh `feat/so-no-tich-hop`)

Bản nâng cấp của sổ nợ khách: **khách xác nhận khoản nợ trong ví của mình**, và **nợ tự gạch khi khách quét QR mua hàng** (khách tự chọn trả luôn nợ cũ). Chạy song song, không sửa luồng `customer_debts` hiện có.

- **Trang:** `/sono` (ví khách và quầy chủ quán đặt cạnh nhau, mỗi người xem có phiên dữ liệu riêng), `/thu-cau` (thu câu nói ở thực địa cho bộ đo).
- **API:** `/api/v1/sono/...` (`backend/api/v1/sono.py`, `sono_demo.py`); bảng `sn_*` (`backend/models/sono.py`).
- **Ghi nợ bằng giọng nói:** LLM (Gemini, cấu hình `SONO_LLM_*`) trả JSON theo schema cố định; code đọc lại số tiền, so bảng giá, khớp tên. LLM lỗi thì dùng bộ luật offline. Tên người được che trước khi gửi LLM.
- **Sổ chỉ ghi thêm:** mọi thay đổi là một sự kiện mới, có chuỗi băm (nhật ký chống sửa lén); `GET /sono/debts/{id}/verify` phát hiện sửa trực tiếp vào DB.
- **Tiền:** khách quét QR thì trừ `users.personal_balance`, cộng `merchants.wallet_balance`, ghi `ledger_entries` (phần trả nợ có `category = debt_collection`).
- **Vai:** chủ quán (`owner`), nhân viên (`staff`: chỉ ghi nợ, không thu/sửa/xóa), khách (`consumer`).
- **Tài khoản demo:** `coba@sono.vn` (chủ quán), `nv.coba@sono.vn` (nhân viên), `hoa@sono.vn` / `tuan@sono.vn` / `lan@sono.vn` (khách), mật khẩu `Moni@2026`.
- **Deploy:** xem `DEPLOY.md` (Fly.io, 1 máy, volume cho SQLite).
