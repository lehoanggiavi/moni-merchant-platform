# Moni Risk Guard — ML Pipeline & Datasets

Thư mục này chứa toàn bộ quy trình sinh dữ liệu chuẩn hóa, huấn luyện mô hình và đánh giá tách tập nghiêm ngặt cho 3 kịch bản An toàn của **Moni Merchant Platform**.

## Cấu trúc
- `generate_datasets.py`: Sinh 3 bộ dữ liệu CSV có cấu trúc:
  - `data/refund_pos_dataset.csv`: Hành vi hoàn tiền tại quầy POS (gồm Hard Negatives bán tối / mưa / POS phụ hợp lệ và các cụm smurfing / hoàn không đơn / Mule-Trap).
  - `data/b2b_vendor_dataset.csv`: Giao dịch chi trả nhà cung cấp (gồm Hard Negatives đổi ngân hàng giữ nguyên pháp nhân vs. giả mạo STK trắng).
  - `data/vn_scam_messages_dataset.csv`: Tin nhắn SMS/Zalo tiếng Việt (gồm tin eTax `.gov.vn` / ngân hàng thật vs. link `.apk`, giả thuế, đòi OTP).
- `train_and_evaluate.py`: Huấn luyện 3 mô hình (`refund_xgb.json`, `b2b_xgb.json`, `scam_text_clf.pkl`) và đánh giá theo **Time-Split**, **Merchant-Split** và **Unseen Template-Group Split**, xuất báo cáo `artifacts/EVALUATION_REPORT.md`.

## Chạy nhanh
```bash
python -m ml_pipeline.generate_datasets
python -m ml_pipeline.train_and_evaluate
```

> Khi có dữ liệu mở bổ sung từ **PaySim** hoặc **Vietnamese SMS Scam**, đặt file CSV vào `ml_pipeline/data/external/` để tổng hợp và chạy lại `train_and_evaluate.py`.
