"""Train & Rigorously Evaluate all 3 Models (Time-Split, Merchant-Split & Unseen Template-Group Split).

Outputs saved to ml_pipeline/artifacts/:
- refund_xgb.json
- b2b_xgb.json
- scam_text_clf.pkl
- evaluation_report.json
- EVALUATION_REPORT.md
"""
from __future__ import annotations

import csv
import json
import pickle
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import xgboost as xgb
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ARTIFACTS_DIR = BASE_DIR / "artifacts"

REFUND_FEATURES: List[str] = [
    "has_original_order",
    "amount_to_order_ratio",
    "dest_matches_source",
    "recent_refunds_1h",
    "smurfing_near_limit_cnt",
    "same_dest_repeat_cnt",
    "shift_refund_to_sales_ratio",
    "is_unusual_device",
]

B2B_FEATURES: List[str] = [
    "amount_ratio",
    "is_known_vendor",
    "is_known_account",
    "holder_similarity",
    "is_personal_holder",
    "has_urgency_text",
    "has_bank_maintenance_excuse",
    "in_global_red_label",
    "same_code_paid",
    "fuzzy_dup_within_10d",
    "is_new_billing_period",
    "is_partial_installment",
    "amount_exceeds_confirmed",
]


def _load_csv(path: Path) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _train_xgb(X: np.ndarray, y: np.ndarray, feat_names: List[str], num_rounds: int = 48) -> xgb.Booster:
    pos = max(1, int(np.sum(y == 1)))
    neg = max(1, int(np.sum(y == 0)))
    dtrain = xgb.DMatrix(X, label=y, feature_names=feat_names)
    params = {
        "objective": "binary:logistic",
        "eval_metric": "aucpr",
        "max_depth": 4,
        "eta": 0.12,
        "subsample": 0.85,
        "colsample_bytree": 0.9,
        "scale_pos_weight": min(18.0, float(neg) / float(pos)),
        "seed": 2026,
        "nthread": 2,
    }
    return xgb.train(params, dtrain, num_boost_round=num_rounds)


def _compute_metrics(y_true: np.ndarray, probs: np.ndarray, hn_mask: np.ndarray, threshold: float = 0.65) -> Dict[str, Any]:
    preds = (probs >= threshold).astype(np.int32)
    pr_auc = float(average_precision_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0
    roc_auc = float(roc_auc_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0

    pos_m = y_true == 1
    neg_m = y_true == 0
    tp = int(np.sum((preds == 1) & pos_m))
    fn = int(np.sum((preds == 0) & pos_m))
    fp = int(np.sum((preds == 1) & neg_m))
    tn = int(np.sum((preds == 0) & neg_m))
    hn_tot = int(np.sum((hn_mask == 1) & neg_m))
    hn_fp = int(np.sum((preds == 1) & (hn_mask == 1) & neg_m))

    return {
        "test_samples": int(len(y_true)),
        "fraud_cases": int(np.sum(pos_m)),
        "hard_negatives": hn_tot,
        "threshold": threshold,
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "recall_pct": round(tp / max(1, tp + fn) * 100.0, 2),
        "miss_rate_fnr_pct": round(fn / max(1, tp + fn) * 100.0, 2),
        "false_positive_rate_pct": round(fp / max(1, fp + tn) * 100.0, 2),
        "hard_negative_fpr_pct": round(hn_fp / max(1, hn_tot) * 100.0, 2),
    }


def _train_and_eval_tabular(
    rows: List[Dict[str, str]],
    feat_names: List[str],
    model_out: Path,
) -> Dict[str, Any]:
    X = np.asarray([[float(r[c]) for c in feat_names] for r in rows], dtype=np.float32)
    y = np.asarray([int(r["label"]) for r in rows], dtype=np.int32)
    days = np.asarray([int(r["day"]) for r in rows], dtype=np.int32)
    mids = np.asarray([int(r["merchant_id"]) for r in rows], dtype=np.int32)
    hn = np.asarray([int(r["is_hard_negative"]) for r in rows], dtype=np.int32)

    # 1. Time-based split: Days 1-85 train, Days 86-120 future test
    tr_t, te_t = days <= 85, days > 85
    m_t = _train_xgb(X[tr_t], y[tr_t], feat_names)
    probs_t = m_t.predict(xgb.DMatrix(X[te_t], feature_names=feat_names))
    time_metrics = _compute_metrics(y[te_t], probs_t, hn[te_t])

    # 2. Merchant-group split: Merchants 0-44 train, Merchants 45-59 unseen test
    tr_m, te_m = mids < 45, mids >= 45
    m_m = _train_xgb(X[tr_m], y[tr_m], feat_names)
    probs_m = m_m.predict(xgb.DMatrix(X[te_m], feature_names=feat_names))
    merchant_metrics = _compute_metrics(y[te_m], probs_m, hn[te_m])

    # Train final model on full benchmark & export JSON artifact
    final_model = _train_xgb(X, y, feat_names)
    final_model.save_model(str(model_out))

    return {
        "dataset_summary": {
            "total_events": int(len(y)),
            "merchants": int(len(np.unique(mids))),
            "days": int(np.max(days)),
            "fraud_rate_pct": round(float(np.mean(y)) * 100.0, 2),
            "hard_negative_count": int(np.sum(hn)),
        },
        "time_split": time_metrics,
        "merchant_split": merchant_metrics,
    }


def _train_and_eval_scam_text(rows: List[Dict[str, str]], model_out: Path) -> Dict[str, Any]:
    texts = np.asarray([f"{r['sender_info']} | {r['message_text']}" for r in rows])
    y = np.asarray([int(r["label"]) for r in rows], dtype=np.int32)
    hn = np.asarray([int(r["is_hard_negative"]) for r in rows], dtype=np.int32)
    groups = np.asarray([r["template_group"] for r in rows])

    # Unseen Template-Group Split (tests generalization to novel scam & official phrasings)
    test_groups = {"g_scam_remote", "g_scam_b2b_urgent", "g_hn_bank", "g_safe_staff"}
    te_mask = np.isin(groups, list(test_groups))
    tr_mask = ~te_mask

    def make_pipe() -> Pipeline:
        return Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=4500, sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=600, class_weight="balanced", random_state=2026)),
        ])

    split_pipe = make_pipe()
    split_pipe.fit(texts[tr_mask], y[tr_mask])
    probs = split_pipe.predict_proba(texts[te_mask])[:, 1]
    split_metrics = _compute_metrics(y[te_mask], probs, hn[te_mask], threshold=0.55)

    final_pipe = make_pipe()
    final_pipe.fit(texts, y)
    with open(model_out, "wb") as f:
        pickle.dump(final_pipe, f)

    return {
        "dataset_summary": {
            "total_messages": int(len(y)),
            "scam_rate_pct": round(float(np.mean(y)) * 100.0, 2),
            "hard_negative_count": int(np.sum(hn)),
        },
        "unseen_template_split": split_metrics,
    }


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    refund_csv = DATA_DIR / "refund_pos_dataset.csv"
    b2b_csv = DATA_DIR / "b2b_vendor_dataset.csv"
    msg_csv = DATA_DIR / "vn_scam_messages_dataset.csv"
    if not (refund_csv.exists() and b2b_csv.exists() and msg_csv.exists()):
        from ml_pipeline.generate_datasets import main as gen_main
        gen_main()

    refund_report = _train_and_eval_tabular(_load_csv(refund_csv), REFUND_FEATURES, ARTIFACTS_DIR / "refund_xgb.json")
    b2b_report = _train_and_eval_tabular(_load_csv(b2b_csv), B2B_FEATURES, ARTIFACTS_DIR / "b2b_xgb.json")
    msg_report = _train_and_eval_scam_text(_load_csv(msg_csv), ARTIFACTS_DIR / "scam_text_clf.pkl")

    fca_caveat = (
        "Cảnh báo hiệu lực dữ liệu tổng hợp (theo FCA): Các chỉ số trên xác nhận chất lượng đặc trưng, khả năng chống "
        "học thuộc quy tắc giả và tỷ lệ báo nhầm thấp trên Hard Negatives trong tập mô phỏng chuẩn SME/PaySim. "
        "Trước khi bật chặn tự động ở quy mô sản xuất MoMo, cần chạy Shadow Mode để thu thập nhãn phản hồi thực tế và hiệu chỉnh ngưỡng."
    )

    full_report = {
        "refund_model": {**refund_report, "fca_caveat": fca_caveat},
        "b2b_model": {**b2b_report, "fca_caveat": fca_caveat},
        "scam_text_model": {**msg_report, "fca_caveat": fca_caveat},
    }

    with open(ARTIFACTS_DIR / "evaluation_report.json", "w", encoding="utf-8") as f:
        json.dump(full_report, f, ensure_ascii=False, indent=2)

    rt, rm = refund_report["time_split"], refund_report["merchant_split"]
    bt, bm = b2b_report["time_split"], b2b_report["merchant_split"]
    ms = msg_report["unseen_template_split"]
    md = "\n".join([
        "# Báo cáo Huấn luyện & Kiểm định Mô hình An toàn (Moni Risk Guard)",
        "",
        "## 1. Kiểm toán Hoàn tiền POS (`refund_xgb.json`)",
        f"- Dữ liệu: `{refund_report['dataset_summary']['total_events']}` sự kiện / `60` hộ / `120` ngày (có `{refund_report['dataset_summary']['hard_negative_count']}` Hard Negatives).",
        f"- **Time-Split (Ngày 86–120):** PR-AUC `{rt['pr_auc']}` · Recall `{rt['recall_pct']}%` · FNR `{rt['miss_rate_fnr_pct']}%` · Hard-Neg FPR `{rt['hard_negative_fpr_pct']}%`",
        f"- **Merchant-Split (15 quán mới):** PR-AUC `{rm['pr_auc']}` · Recall `{rm['recall_pct']}%` · FNR `{rm['miss_rate_fnr_pct']}%` · Hard-Neg FPR `{rm['hard_negative_fpr_pct']}%`",
        "",
        "## 2. Chấm điểm Đổi STK B2B (`b2b_xgb.json`)",
        f"- Dữ liệu: `{b2b_report['dataset_summary']['total_events']}` giao dịch NCC (có `{b2b_report['dataset_summary']['hard_negative_count']}` Hard Negatives đổi NH hợp lệ).",
        f"- **Time-Split (Ngày 86–120):** PR-AUC `{bt['pr_auc']}` · Recall `{bt['recall_pct']}%` · Hard-Neg FPR `{bt['hard_negative_fpr_pct']}%`",
        f"- **Merchant-Split (15 quán mới):** PR-AUC `{bm['pr_auc']}` · Recall `{bm['recall_pct']}%` · Hard-Neg FPR `{bm['hard_negative_fpr_pct']}%`",
        "",
        "## 3. Phân loại Tin nhắn Lừa đảo Tiếng Việt (`scam_text_clf.pkl`)",
        f"- Dữ liệu: `{msg_report['dataset_summary']['total_messages']}` tin nhắn (có `{msg_report['dataset_summary']['hard_negative_count']}` tin eTax/Ngân hàng thật).",
        f"- **Unseen Template-Group Split:** PR-AUC `{ms['pr_auc']}` · Recall `{ms['recall_pct']}%` · Hard-Neg FPR `{ms['hard_negative_fpr_pct']}%`",
        "",
        "## 4. Lưu ý theo FCA",
        fca_caveat,
    ])
    (ARTIFACTS_DIR / "EVALUATION_REPORT.md").write_text(md, encoding="utf-8")
    print("TRAIN_COMPLETE:", json.dumps({
        "refund_time_pr_auc": rt["pr_auc"],
        "refund_hn_fpr": rt["hard_negative_fpr_pct"],
        "b2b_hn_fpr": bt["hard_negative_fpr_pct"],
        "text_pr_auc": ms["pr_auc"],
        "text_hn_fpr": ms["hard_negative_fpr_pct"],
    }))


if __name__ == "__main__":
    main()
