# Moni: Sổ Thuế 2026 và Chống lừa đảo cho hộ kinh doanh

Bài dự thi **MoMo Tech Contest 2026**, chủ đề "Imagine the Future Workspace (Human Centered. AI Powered)".
Track: **Trợ lý AI** và **Chống lừa đảo**.

> **Sổ sạch để không nộp oan, không bị lừa.** Năm 2026 hộ kinh doanh bỏ thuế khoán, chuyển sang tự kê khai với ngưỡng miễn thuế 1 tỷ đồng/năm. Moni bóc tách đúng doanh thu tính thuế từ chính giao dịch trong ví, rồi dùng chính con số đó để vạch mặt tin nhắn giả danh cơ quan thuế.

- **Sản phẩm chạy trực tuyến:** https://moni-merchant-d4aa9a.fly.dev
- **Trang quản trị (Admin MoMo):** https://moni-merchant-d4aa9a.fly.dev/admin
- **Tài liệu API (Swagger):** https://moni-merchant-d4aa9a.fly.dev/docs

> Đây là bản demo dự thi, **không phải ứng dụng chính thức của MoMo**. Ví, số dư, Túi Thần Tài và khoản vay đều là **giả lập**. Số thuế là **ước tính**, không phải tờ khai; Moni không nộp thay chủ quán.

---

## 1. Tài khoản thử

Trang đăng nhập có mục **Thử nhanh quán mẫu**: chạm một thẻ quán là vào, không cần gõ mật khẩu. Trong app, nút **↻ Làm mới** ở đầu trang đưa quán mẫu đang mở về dữ liệu ban đầu (chỉ chủ quán, chỉ quán của mình; bật bằng `DEMO_RESET_ENABLED=1`).

| Vai | Email | Mật khẩu |
|---|---|---|
| Chủ quán F&B (Mộc Specialty Café) | `owner@moc.vn` | `Moni@2026` |
| Chủ quán Tạp hóa (Gia Hưng) | `taphoa@giahung.vn` | `Moni@2026` |
| Chủ quán Dịch vụ (Spa An Yên) | `spa@anyen.vn` | `Moni@2026` |
| Chủ quán Bán online COD (Linh) | `online@linhcod.vn` | `Moni@2026` |
| Nhân viên thu ngân (quán Mộc) | `staff@moc.vn` | `Moni@2026` |
| Nhân viên lễ tân (Spa An Yên) | `staff@anyen.vn` | `Moni@2026` |
| Khách dùng ví | `user@momo.vn` | `Moni@2026` |
| Admin MoMo (trang `/admin`) | `admin@momo.vn` | `Admin@2026` |

Có thể tự tạo quán mới ở tab **Đăng ký**: chọn 1 trong 4 mô hình kinh doanh; quán mới bắt đầu không có dữ liệu.

## 2. Tính năng

**Sổ Thuế 2026 (tab Thuế)**
- Bóc tách doanh thu tính thuế từ giao dịch ví và máy POS. Tiền cọc, khoản vay, hoàn cọc không tính; hoàn tiền bán hàng thì trừ; mỗi khoản chỉ tính **một lần**, lúc tiền về.
- Bấm vào một con số để xem các bút gốc tạo nên nó.
- Ngưỡng 1 tỷ, dự báo cả năm, bảng theo quý, xuất CSV.
- Tự khai doanh thu các tháng trước khi dùng app (sổ giấy), có nhãn "tự khai".
- Lập nháp 01/CNKD để chủ quán tự nộp.

**Chống lừa đảo (tab An toàn)**
- Soi tin nhắn/link (giả cơ quan thuế kèm `.apk`, giả ngân hàng đòi OTP) và **đối chiếu với số liệu thật của quán**: tin "anh chị đã vượt ngưỡng" bị đối chiếu với doanh thu ước tính trong Sổ Thuế.
- 10 kịch bản B2B/POS: hóa đơn trùng, nhà cung cấp đổi số tài khoản, giả danh, xuất hóa đơn khống, hoàn tiền vượt mức.
- Digital Pause: giữ lệnh chi để xác minh; nghĩa vụ trả vẫn nằm trong dự báo dòng tiền.
- Luật cố định là lớp quyết định; mô hình ML và LLM chỉ được **nâng** mức cảnh báo, không tự chặn tiền.

**Dòng tiền (tab Dòng tiền)**
- Dự báo 14 ngày, tiền rảnh có thể gửi Túi Thần Tài (giả lập).
- Hóa đơn nhà cung cấp, công nợ hai chiều, chi cố định hằng tháng (lương, mặt bằng, điện nước).
- Thẻ Vay nhanh ghi rõ "vay X, trả Y mỗi tháng" kèm lãi suất và tổng phải trả (mô phỏng).

**Giao quầy (vai nhân viên)**
- Đồng bộ doanh thu từ file xuất của máy POS (định dạng kiểu KiotViet/Sapo), tự nhận kênh tiền mặt, QR, thẻ, chuyển khoản; nhập lại cùng file không bị tính trùng. Nhân viên không xem được số dư ví của chủ.

**Hai trợ lý AI: Nemo và Marlin (nút giữa thanh dưới)**
- **Nemo · Hỏi đáp:** trả lời bằng số liệu lấy qua công cụ (tool calling) từ các sổ của quán, có ghi nguồn.
- **Marlin · Lập kế hoạch:** đề xuất phương án xử lý thiếu tiền; code mô phỏng lại từng phương án trước khi hiển thị; Marlin đọc lại các phương án và chỉ ra rủi ro, không tự tạo con số mới.
- Mọi việc làm thay đổi tiền đều chỉ là **bản nháp**, chủ quán phải bấm Xác nhận.

**Admin MoMo:** chỉnh tham số thuế, xem cảnh báo toàn mạng, duyệt Nhãn Đỏ.

## 3. Cách chạy trên máy

Yêu cầu: Python 3.11 trở lên.

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # điền khóa AI nếu có (không bắt buộc)
python -m uvicorn backend.main:app --port 8000
```

- Mở http://127.0.0.1:8000 . Lần chạy đầu tự tạo CSDL SQLite ở `instance/` và dữ liệu mẫu.
- Windows có thể nhấp đúp `CHAY_HE_THONG.bat`.
- Chạy kiểm thử: `pytest -q` (128 test; một số test giao diện cần Node.js).
- **Không có khóa AI** thì app vẫn chạy đủ: trợ lý rơi về bộ luật có sẵn và hiện nhãn cho biết đang dùng chế độ luật.
- Deploy: xem `DEPLOY.md` (Fly.io, 1 máy, volume lưu SQLite) hoặc `Dockerfile` / `docker-compose.yml`.

Biến môi trường chính (xem `.env.example`): `JWT_SECRET_KEY`, `NVIDIA_API_KEY`, `NVIDIA_MODEL`, `NVIDIA_FAST_MODEL`, `GEMINI_API_KEY`, `MONI_TODAY` (ngày giả lập cho dữ liệu mẫu).

**Tài liệu kèm theo** (thư mục `docs/`):
- `Moni_Huong_dan_A4.pdf`: hướng dẫn dùng thử một trang (nguồn: `huong-dan-a4.html`).
- `Huong_dan_kiem_thu_An_toan.pdf`: kịch bản kiểm thử từng bước các tình huống An toàn B2B/POS (nguồn LaTeX: `.tex`).
- `ml_pipeline/README.md`: cách sinh dữ liệu và huấn luyện mô hình rủi ro.

## 4. Công nghệ và kiến trúc

```
Trình duyệt (HTML + JavaScript thuần, khung điện thoại)
   │  HTTPS / JSON (JWT, phân quyền theo vai)
FastAPI (Python) ── SQLAlchemy 2.0 ── SQLite (Fly volume)
   ├─ Sổ Thuế:      backend/services/tax_service.py + config/tax_2026.json
   ├─ An toàn:      backend/services/safety_service.py, refund_ml_engine.py (luật + XGBoost)
   ├─ Dòng tiền:    backend/services/cfo_service.py, recurring_service.py, cashflow_rag_service.py
   ├─ Giao quầy:    backend/services/staff_service.py, pos_import_service.py
   └─ Trợ lý Moni:  backend/services/moni_service.py, advisor_service.py, gemini_client.py
                    NVIDIA NIM (chính) → Google Gemini (dự phòng) → bộ luật offline
```

- **Nguyên tắc:** AI hiểu, luật quyết, người bấm. LLM chỉ đề xuất; code kiểm lại mọi con số; không có thao tác tiền nào chạy mà không có người xác nhận.
- **Tham số thuế** (ngưỡng, tỷ lệ theo ngành) nằm trong `config/tax_2026.json`, không viết cứng trong code.
- **Riêng tư:** trước khi gửi LLM, Moni thay tên khách và nhà cung cấp bằng bí danh, che số tài khoản, số điện thoại và email.

## 5. Thư viện mã nguồn mở

| Thư viện | Giấy phép | Dùng cho |
|---|---|---|
| FastAPI, Starlette | MIT / BSD-3 | Web API |
| Uvicorn, websockets | BSD-3 | Máy chủ ASGI |
| Pydantic | MIT | Kiểm tra dữ liệu vào/ra |
| SQLAlchemy | MIT | ORM, CSDL |
| PyJWT | MIT | Đăng nhập JWT |
| httpx | BSD-3 | Gọi API AI |
| NumPy | BSD-3 | Tính toán |
| scikit-learn | BSD-3 | Mô hình phân loại tin nhắn, IsolationForest |
| XGBoost | Apache-2.0 | Mô hình rủi ro hoàn tiền POS, đổi STK nhà cung cấp |
| pytest | MIT | Kiểm thử |
| Font Be Vietnam Pro, Bricolage Grotesque, Hanken Grotesk | SIL OFL 1.1 | Giao diện (tự host trong `frontend/fonts/`, kèm file giấy phép) |

Giao diện không dùng framework JavaScript hay thư viện CDN nào.

## 6. Mô hình AI dùng trong sản phẩm

| Việc | Mô hình | Ghi chú |
|---|---|---|
| Nemo (hỏi đáp nhanh) | NVIDIA Nemotron 3.5 Lightning (`nvidia/nemotron-3.5-lightning-30b-a3b`) qua NVIDIA NIM | Gọi API, không tự huấn luyện |
| Marlin (lập phương án, duyệt rủi ro) | NVIDIA Nemotron 3 Ultra (`nvidia/nemotron-3-ultra-550b-a55b`) | Mô hình lớn cho việc cần suy luận kỹ |
| Tìm đoạn kiến thức (RAG) | `nvidia/nemotron-3.5-embed-1b` hoặc `gemini-embedding-001` | |
| Dự phòng khi NVIDIA lỗi | Google Gemini (`gemini-3.5-flash`) | |
| Chấm rủi ro | XGBoost, scikit-learn | Huấn luyện trên **dữ liệu tự sinh** (mục 8) |

## 7. Công cụ AI dùng để làm sản phẩm

- **Claude Code** (Anthropic): hỗ trợ viết code, viết test, rà soát và viết tài liệu. Mọi thay đổi đều được người trong nhóm đọc, chạy thử và kiểm thử trước khi gộp.
- **Claude** (claude.ai): phác thảo giao diện.

## 8. Nguồn dữ liệu và cơ sở pháp lý

- **Không dùng API hay dữ liệu thật của MoMo.** Ví, giao dịch, quán, khách, hóa đơn nhà cung cấp đều là **dữ liệu mô phỏng** do nhóm tự tạo (`backend/services/bootstrap_service.py`).
  - 4 quán mẫu có doanh thu và chi phí tổng hợp từng ngày từ 01/01 đến hôm nay (ghi chú `DEMO-YTD`), theo mùa vụ, để Sổ Thuế có đủ 12 tháng. Hạn hóa đơn mẫu tính theo ngày hiện tại.
- **Dữ liệu huấn luyện ML** (`ml_pipeline/data/`): tự sinh bằng `ml_pipeline/generate_datasets.py` (seed 2026): 12.559 giao dịch hoàn tiền POS, 7.200 hóa đơn nhà cung cấp, 2.400 tin nhắn. Không chứa dữ liệu cá nhân thật.
  - Lưu ý trung thực: điểm đánh giá trong `ml_pipeline/artifacts/EVALUATION_REPORT.md` đo trên dữ liệu tự sinh nên **không** phản ánh hiệu năng trên dữ liệu thật. Cần chạy shadow mode trên dữ liệu thật trước khi dùng mô hình để chặn.
- **File POS mẫu:** tự tạo, mô phỏng định dạng xuất hóa đơn của phần mềm bán hàng; không lấy từ hệ thống của KiotViet hay Sapo.
- **Quy định thuế** dùng để dựng tham số trong `config/tax_2026.json`:
  - Nghị định 141/2026/NĐ-CP: ngưỡng doanh thu miễn thuế của hộ, cá nhân kinh doanh 1 tỷ đồng/năm (thay mức 500 triệu của NĐ 68/2026/NĐ-CP).
  - Thông tư 18/2026/TT-BTC, sửa đổi bởi Thông tư 50/2026/TT-BTC: mẫu 01/CNKD.
  - Tỷ lệ % GTGT/TNCN theo ngành và cách tính khi vượt ngưỡng đang để **ước tính** (`verified: false` trong config); cần đối chiếu văn bản gốc trước khi dùng thật.
- **Mẫu tin nhắn lừa đảo** trong app do nhóm viết lại theo các dạng lừa đảo được cảnh báo công khai (giả cơ quan thuế gửi file `.apk`, giả ngân hàng đòi OTP); không chứa số điện thoại hay tài khoản thật.

## 9. Tài sản có sẵn và phần làm mới

- Toàn bộ mã nguồn trong repo này được viết trong thời gian cuộc thi.
- **Sổ Ơi** là sản phẩm của thành viên nhóm, có trước cuộc thi. Ý tưởng ghi nợ hai phía được tham khảo từ đó; **bản nộp này không chứa mã nguồn của Sổ Ơi**.
- Không dùng logo, hình ảnh hay tài sản thương hiệu của MoMo.

## 10. Giới hạn đã biết

- Số thuế là ước tính; công thức và tỷ lệ theo ngành chưa đối chiếu hết với văn bản gốc.
- Trợ lý AI phụ thuộc hạn mức API miễn phí; khi hết hạn mức sẽ rơi về bộ luật.
- 4 quán mẫu dùng chung cho mọi người xem: một người bấm **↻ Làm mới** thì quán đó trở về dữ liệu ban đầu cho tất cả. Muốn dữ liệu riêng, hãy tự đăng ký quán mới.
