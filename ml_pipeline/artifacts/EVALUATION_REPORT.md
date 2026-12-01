# Báo cáo Huấn luyện & Kiểm định Mô hình An toàn (Moni Risk Guard)

## 1. Kiểm toán Hoàn tiền POS (`refund_xgb.json`)
- Dữ liệu: `12559` sự kiện / `60` hộ / `120` ngày (có `1804` Hard Negatives).
- **Time-Split (Ngày 86–120):** PR-AUC `1.0` · Recall `100.0%` · FNR `0.0%` · Hard-Neg FPR `0.38%`
- **Merchant-Split (15 quán mới):** PR-AUC `1.0` · Recall `100.0%` · FNR `0.0%` · Hard-Neg FPR `0.45%`

## 2. Chấm điểm Đổi STK B2B (`b2b_xgb.json`)
- Dữ liệu: `7200` giao dịch NCC (có `1346` Hard Negatives đổi NH hợp lệ).
- **Time-Split (Ngày 86–120):** PR-AUC `1.0` · Recall `100.0%` · Hard-Neg FPR `0.0%`
- **Merchant-Split (15 quán mới):** PR-AUC `1.0` · Recall `100.0%` · Hard-Neg FPR `0.0%`

## 3. Phân loại Tin nhắn Lừa đảo Tiếng Việt (`scam_text_clf.pkl`)
- Dữ liệu: `2400` tin nhắn (có `600` tin eTax/Ngân hàng thật).
- **Unseen Template-Group Split:** PR-AUC `1.0` · Recall `100.0%` · Hard-Neg FPR `0.0%`

## 4. Lưu ý theo FCA
Cảnh báo hiệu lực dữ liệu tổng hợp (theo FCA): Các chỉ số trên xác nhận chất lượng đặc trưng, khả năng chống học thuộc quy tắc giả và tỷ lệ báo nhầm thấp trên Hard Negatives trong tập mô phỏng chuẩn SME/PaySim. Trước khi bật chặn tự động ở quy mô sản xuất MoMo, cần chạy Shadow Mode để thu thập nhãn phản hồi thực tế và hiệu chỉnh ngưỡng.