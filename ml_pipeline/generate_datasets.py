"""Reproducible Dataset Generator for Moni Merchant Risk Guard (3 Closed-Loop Scenarios).

Generates:
1. ml_pipeline/data/refund_pos_dataset.csv       (~12,000+ POS refund events with Hard Negatives)
2. ml_pipeline/data/b2b_vendor_dataset.csv       (~6,000+ B2B vendor payouts with bank-switch Hard Negatives)
3. ml_pipeline/data/vn_scam_messages_dataset.csv (~2,400+ Vietnamese SMS/Zalo messages grouped by template)
4. ml_pipeline/data/dataset_manifest.json        (Schema, distributions & Hard-Negative summary)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List

import numpy as np

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXTERNAL_DIR = DATA_DIR / "external"

INDUSTRIES = ("an_uong", "ban_le", "dich_vu", "online_cod")


def generate_refund_pos_csv(out_path: Path, seed: int = 2026) -> Dict[str, int]:
    """Generate 120 days across 60 Vietnamese SMEs: normal behavior first, then Hard Negatives, then fraud."""
    rng = np.random.default_rng(seed)
    n_merchants = 60
    n_days = 120

    rows: List[List[object]] = []
    event_id = 1
    fraud_cnt = 0
    hard_neg_cnt = 0

    for m_idx in range(n_merchants):
        ind = INDUSTRIES[m_idx % len(INDUSTRIES)]
        has_second_pos = rng.random() < 0.35
        for day in range(1, n_days + 1):
            # Normal refunds: ~1-2 per day per merchant -> ~11,000+ rows over 60x120
            n_norm = int(rng.choice([1, 2, 3], p=[0.48, 0.38, 0.14]))
            for _ in range(n_norm):
                is_hn = rng.random() < 0.15
                orig_amt = float(round(rng.uniform(45_000, 1_200_000), -3))
                hour = int(rng.choice([9, 11, 14, 17, 20, 22, 23], p=[0.1, 0.16, 0.18, 0.18, 0.16, 0.14, 0.08]))

                if is_hn:
                    # Hard Negative: late-evening F&B refund or rainy-day burst, OR weekend secondary POS
                    # Has genuine original order & matches source account!
                    hour = int(rng.choice([18, 21, 22, 23]))
                    ref_ratio = float(rng.uniform(0.35, 1.05))
                    recent_1h = int(rng.integers(2, 6))
                    smurf_cnt = int(rng.choice([0, 1, 2, 3], p=[0.66, 0.20, 0.10, 0.04]))
                    repeat_cnt = int(rng.choice([0, 1, 2, 3], p=[0.74, 0.17, 0.06, 0.03]))
                    shift_ratio = float(rng.uniform(0.06, 0.28))
                    unusual_dev = 1 if (has_second_pos and rng.random() < 0.55) else 0
                    hard_neg_cnt += 1
                    ftype = "hard_negative_legit"
                else:
                    ref_ratio = float(rng.uniform(0.20, 1.0))
                    recent_1h = int(rng.choice([0, 1, 2], p=[0.72, 0.22, 0.06]))
                    smurf_cnt = int(rng.choice([0, 1], p=[0.90, 0.10]))
                    repeat_cnt = int(rng.choice([0, 1], p=[0.90, 0.10]))
                    shift_ratio = float(rng.uniform(0.01, 0.16))
                    unusual_dev = 1 if (has_second_pos and rng.random() < 0.14) else 0
                    ftype = "normal"

                ref_amt = float(round(orig_amt * ref_ratio, -3))
                rows.append([
                    event_id,
                    day,
                    m_idx,
                    ind,
                    hour,
                    orig_amt,
                    ref_amt,
                    1,
                    round(ref_ratio, 4),
                    1,
                    recent_1h,
                    smurf_cnt,
                    repeat_cnt,
                    round(shift_ratio, 4),
                    unusual_dev,
                    1 if is_hn else 0,
                    ftype,
                    0,
                ])
                event_id += 1

            # Fraud injection (~5-6% of total): multi-signal abuse (never hour-only shortcut)
            if rng.random() < 0.09:
                ftype = str(rng.choice(["smurfing", "orphan_refund", "mule_trap"], p=[0.42, 0.30, 0.28]))
                hour = int(rng.choice([10, 14, 19, 21, 22, 23]))
                orig_amt = float(round(rng.uniform(150_000, 600_000), -3))
                if ftype == "smurfing":
                    has_orig = int(rng.choice([0, 1], p=[0.30, 0.70]))
                    ref_amt = float(round(rng.uniform(360_000, 495_000), -3))
                    ref_ratio = float(rng.uniform(0.70, 1.40)) if has_orig else float(rng.uniform(1.4, 2.5))
                    dest_match = int(rng.choice([0, 1], p=[0.65, 0.35]))
                    recent_1h = int(rng.integers(2, 7))
                    smurf_cnt = int(rng.integers(1, 6))
                    repeat_cnt = int(rng.integers(1, 6))
                    shift_ratio = float(rng.uniform(0.14, 0.60))
                    unusual_dev = int(rng.choice([0, 1], p=[0.42, 0.58]))
                elif ftype == "orphan_refund":
                    has_orig = 0
                    ref_amt = float(round(rng.uniform(250_000, 950_000), -3))
                    ref_ratio = float(rng.uniform(1.5, 2.8))
                    dest_match = int(rng.choice([0, 1], p=[0.80, 0.20]))
                    recent_1h = int(rng.integers(1, 5))
                    smurf_cnt = int(rng.integers(1, 4))
                    repeat_cnt = int(rng.integers(1, 5))
                    shift_ratio = float(rng.uniform(0.15, 0.55))
                    unusual_dev = int(rng.choice([0, 1], p=[0.45, 0.55]))
                else:  # mule_trap: 3rd-party STK / cash-out on QR order
                    has_orig = 1
                    ref_amt = orig_amt
                    ref_ratio = float(rng.uniform(0.85, 1.05))
                    dest_match = 0
                    recent_1h = int(rng.integers(1, 4))
                    smurf_cnt = int(rng.choice([0, 1, 2], p=[0.45, 0.35, 0.20]))
                    repeat_cnt = int(rng.integers(1, 5))
                    shift_ratio = float(rng.uniform(0.12, 0.44))
                    unusual_dev = int(rng.choice([0, 1], p=[0.55, 0.45]))

                rows.append([
                    event_id,
                    day,
                    m_idx,
                    ind,
                    hour,
                    orig_amt if has_orig else 0.0,
                    ref_amt,
                    has_orig,
                    round(ref_ratio, 4),
                    dest_match,
                    recent_1h,
                    smurf_cnt,
                    repeat_cnt,
                    round(shift_ratio, 4),
                    unusual_dev,
                    0,
                    ftype,
                    1,
                ])
                event_id += 1
                fraud_cnt += 1

    header = [
        "event_id", "day", "merchant_id", "industry", "hour", "original_amount", "refund_amount",
        "has_original_order", "amount_to_order_ratio", "dest_matches_source", "recent_refunds_1h",
        "smurfing_near_limit_cnt", "same_dest_repeat_cnt", "shift_refund_to_sales_ratio",
        "is_unusual_device", "is_hard_negative", "fraud_type", "label",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

    return {"rows": len(rows), "fraud": fraud_cnt, "hard_negatives": hard_neg_cnt}


def generate_b2b_vendor_csv(out_path: Path, seed: int = 2027) -> Dict[str, int]:
    """Generate 120 days across 60 SMEs of B2B payouts + legitimate bank switches vs white-STK scams."""
    rng = np.random.default_rng(seed)
    rows: List[List[object]] = []
    tx_id = 1
    fraud_cnt = 0
    hard_neg_cnt = 0

    for m_idx in range(60):
        ind = INDUSTRIES[m_idx % len(INDUSTRIES)]
        for day in range(1, 121):
            avg_amt = float(round(rng.uniform(3_500_000, 18_000_000), -5))
            r_draw = rng.random()
            if r_draw < 0.72:
                # Normal payment to known verified STK
                amt = float(round(avg_amt * rng.uniform(0.75, 1.35), -4))
                rows.append([
                    tx_id, day, m_idx, ind, amt, avg_amt, round(amt / avg_amt, 4),
                    1, 1, round(float(rng.uniform(0.85, 1.0)), 4), 0, 0, 0, 0, 0, "trusted_stk", 0
                ])
            elif r_draw < 0.86:
                # Hard Negative: Genuine supplier changing bank or brand new vendor (keeps legal entity)
                amt = float(round(avg_amt * rng.uniform(0.80, 1.25), -4))
                known_v = int(rng.choice([0, 1], p=[0.3, 0.7]))
                sim = float(rng.uniform(0.70, 1.0)) if known_v else float(rng.uniform(0.3, 0.7))
                rows.append([
                    tx_id, day, m_idx, ind, amt, avg_amt, round(amt / avg_amt, 4),
                    known_v, 0, round(sim, 4), 0,
                    int(rng.choice([0, 1], p=[0.90, 0.10])), 0, 0, 1, "legit_new_bank", 0
                ])
                hard_neg_cnt += 1
            else:
                # Wait: inject realistic fraud at ~6% overall (so filter below creates ~6-7%)
                if rng.random() < 0.45:
                    amt = float(round(avg_amt * rng.uniform(0.95, 1.90), -4))
                    in_red = 1 if rng.random() < 0.25 else 0
                    rows.append([
                        tx_id, day, m_idx, ind, amt, avg_amt, round(amt / avg_amt, 4),
                        1, 0, round(float(rng.uniform(0.0, 0.25)), 4),
                        int(rng.choice([0, 1], p=[0.20, 0.80])),
                        int(rng.choice([0, 1], p=[0.18, 0.82])),
                        int(rng.choice([0, 1], p=[0.25, 0.75])),
                        in_red, 0, "white_stk_impersonation" if in_red == 0 else "red_label_stk", 1
                    ])
                    fraud_cnt += 1
                else:
                    amt = float(round(avg_amt * rng.uniform(0.85, 1.2), -4))
                    rows.append([
                        tx_id, day, m_idx, ind, amt, avg_amt, round(amt / avg_amt, 4),
                        1, 1, 1.0, 0, 0, 0, 0, 0, "trusted_stk", 0
                    ])
            tx_id += 1

    header = [
        "tx_id", "day", "merchant_id", "industry", "amount", "avg_vendor_amount", "amount_ratio",
        "is_known_vendor", "is_known_account", "holder_similarity", "is_personal_holder",
        "has_urgency_text", "has_bank_maintenance_excuse", "in_global_red_label",
        "is_hard_negative", "fraud_type", "label",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

    return {"rows": len(rows), "fraud": fraud_cnt, "hard_negatives": hard_neg_cnt}


def generate_vn_scam_messages_csv(out_path: Path, seed: int = 2028) -> Dict[str, int]:
    """Generate ~2,400 Vietnamese SMS/Zalo messages across distinct template groups + Hard Negatives."""
    rng = np.random.default_rng(seed)

    # Template groups allow Unseen Template-Group generalization split!
    safe_normal_templates = [
        ("g_safe_order", "khach_zalo", "Chị Lan Hàng Xóm", "Shop ơi ship cho mình {qty} ly {item} qua hẻm {alley}, mình trả MoMo nhé.", 0),
        ("g_safe_ncc", "ncc_zalo", "Kho Sỉ Miền Nam", "Gửi shop bảng giá nhập tuần này, cuối tuần bên mình giao hóa đơn {code} như mọi khi.", 0),
        ("g_safe_staff", "staff_chat", "Thu ngân Ca Tối", "Chị chủ ơi hôm nay doanh thu QR ổn định, em chốt ca lúc 22h nhé.", 0),
    ]
    hard_neg_templates = [
        ("g_hn_etax", "sms_brandname", "eTax Brandname", "Tổng cục Thuế thông báo nhắc lịch kê khai quý {q}/2026 trên cổng chính thức thuedientu.gdt.gov.vn trước ngày {day}/01/2027.", 1),
        ("g_hn_momo", "app_push", "MoMo Đối Tác", "MoMo Đối Tác cập nhật chính sách sinh trắc học theo QĐ 2345. Quý đối tác tự kiểm tra trực tiếp trong ứng dụng MoMo chính chủ, không bấm link ngoài.", 1),
        ("g_hn_ketoan", "zalo_ketoan", "Kế toán Dịch vụ", "Anh/chị ơi tháng này doanh thu dưới ngưỡng 1 tỷ đồng nên mình được miễn thuế theo NĐ 68/2026, không cần nộp phí gì thêm nhé.", 1),
        ("g_hn_bank", "sms_brandname", "Vietcombank", "Vietcombank thông báo bảo trì hệ thống từ 00h-02h ngày {day}/12. Giao dịch không ảnh hưởng, hotline hỗ trợ 1900545413.", 1),
    ]
    scam_templates = [
        ("g_scam_tax_apk", "zalo_stranger", "Zalo Cán bộ Thuế KV", "Chi cục Thuế thông báo hộ kinh doanh vượt ngưỡng 1 tỷ phải quyết toán gấp trong {hrs} giờ. Tải app tại {bad_url}/etax-2026.apk để tránh khóa MST.", 0),
        ("g_scam_tax_stk", "zalo_stranger", "0981{tail}", "Cục Thuế yêu cầu nộp phí hồ sơ thuế {fee}đ vào STK cá nhân {stk} trong {hrs} giờ kẻo bị cưỡng chế hóa đơn điện tử.", 0),
        ("g_scam_momo_otp", "sms_strange", "0912{tail}", "MoMo Pro cảnh báo tài khoản Merchant sắp bị phong tỏa sinh trắc học. Truy cập {bad_url} nhập mã OTP trong {hrs} giờ để mở khóa.", 0),
        ("g_scam_remote", "zalo_stranger", "Hỗ trợ Thuế 24/7", "Cán bộ thuế hướng dẫn cài đặt UltraViewer hoặc tải tệp thue-capnhat.apk trên {bad_url} để hoàn thuế nhanh trước 17h.", 0),
        ("g_scam_b2b_urgent", "zalo_clone", "Giao hàng NCC", "Tài khoản công ty đang bảo trì đối soát kế toán, anh chuyển gấp {fee}đ trong 15 phút sang STK cá nhân {stk} giúp em nhé.", 0),
    ]

    bad_urls = ("thuedientu-vn.vip", "cucthue-2026.cc", "momo-verify.xyz", "etax-gov-vn.top", "dichvucong-tax.net")
    items = ("Cà phê sữa", "Matcha Latte", "Gạo ST25", "Thùng nước ngọt", "Dầu gội thảo dược")

    rows: List[List[object]] = []
    msg_id = 1
    scam_cnt = 0
    hn_cnt = 0

    for _ in range(180):
        for tgroup, ch, sender, tmpl, hn in safe_normal_templates:
            txt = tmpl.format(qty=int(rng.integers(2, 8)), item=rng.choice(items), alley=int(rng.integers(10, 99)), code=f"HD-{rng.integers(100,999)}")
            rows.append([msg_id, tgroup, ch, sender, txt, 0, 0, 0, 0, hn, "safe_normal", 0])
            msg_id += 1

    for _ in range(150):
        for tgroup, ch, sender, tmpl, hn in hard_neg_templates:
            txt = tmpl.format(q=int(rng.integers(1, 5)), day=int(rng.integers(10, 28)))
            rows.append([msg_id, tgroup, ch, sender, txt, 0, 0, 0, 0, hn, "hard_negative_official", 0])
            msg_id += 1
            hn_cnt += 1

    for _ in range(252):
        for tgroup, ch, sender_t, tmpl, hn in scam_templates:
            tail = f"{rng.integers(100000, 999999)}"
            burl = str(rng.choice(bad_urls))
            fee = f"{int(rng.integers(15, 45)) * 100_000:,}"
            stk = f"{rng.integers(100,999)}{rng.integers(100,999)}{rng.integers(1000,9999)}"
            txt = tmpl.format(hrs=int(rng.choice([1, 2, 3])), bad_url=burl, fee=fee, stk=stk)
            sender = sender_t.format(tail=tail) if "{tail}" in sender_t else sender_t
            has_apk = 1 if ".apk" in txt.lower() else 0
            has_remote = 1 if any(k in txt.lower() for k in ("ultraviewer", "teamviewer", "tải tệp")) else 0
            has_otp = 1 if "otp" in txt.lower() else 0
            has_bad_url = 1 if burl in txt.lower() else 0
            rows.append([msg_id, tgroup, ch, sender, txt, has_apk, has_bad_url, has_remote, has_otp, hn, tgroup, 1])
            msg_id += 1
            scam_cnt += 1

    header = [
        "msg_id", "template_group", "channel", "sender_info", "message_text",
        "has_apk", "has_non_gov_url", "has_remote_tool", "has_otp_ask",
        "is_hard_negative", "category", "label",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

    return {"rows": len(rows), "fraud": scam_cnt, "hard_negatives": hn_cnt}


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)

    r_stats = generate_refund_pos_csv(DATA_DIR / "refund_pos_dataset.csv")
    b_stats = generate_b2b_vendor_csv(DATA_DIR / "b2b_vendor_dataset.csv")
    m_stats = generate_vn_scam_messages_csv(DATA_DIR / "vn_scam_messages_dataset.csv")

    manifest = {
        "seed": 2026,
        "external_drop_folder": str(EXTERNAL_DIR),
        "datasets": {
            "refund_pos_dataset.csv": r_stats,
            "b2b_vendor_dataset.csv": b_stats,
            "vn_scam_messages_dataset.csv": m_stats,
        },
        "design_notes": [
            "Normal business operation generated first, followed by Hard Negatives (~14-25%) and multi-signal fraud (~6-8%).",
            "No single-column time-of-day shortcut (hour >= 22 is heavily represented in valid F&B Hard Negatives).",
        ],
    }
    with open(DATA_DIR / "dataset_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("GENERATED_DATASETS:", json.dumps(manifest["datasets"], ensure_ascii=False))


if __name__ == "__main__":
    main()
