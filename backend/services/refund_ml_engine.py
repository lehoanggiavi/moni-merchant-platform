"""Per-Merchant Tabular ML + Exact TreeSHAP Engine for Internal Refund Abuse & Mule-Trap Detection."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import xgboost as xgb
from sklearn.metrics import average_precision_score, roc_auc_score

from backend.core.config import ROOT_DIR

FEATURE_NAMES: List[str] = [
    "has_original_order",
    "amount_to_order_ratio",
    "dest_matches_source",
    "recent_refunds_1h",
    "smurfing_near_limit_cnt",
    "same_dest_repeat_cnt",
    "shift_refund_to_sales_ratio",
    "is_unusual_device",
]

FEATURE_LABELS_VI: Dict[str, str] = {
    "has_original_order": "Thiếu đơn gốc đối chiếu",
    "amount_to_order_ratio": "Tỷ lệ tiền hoàn / đơn gốc bất thường",
    "dest_matches_source": "Hoàn lệch nguồn tiền (Mule-Trap STK thứ 3 / tiền mặt)",
    "recent_refunds_1h": "Tần suất hoàn tiền dồn dập trong 1 giờ",
    "smurfing_near_limit_cnt": "Dấu hiệu chia nhỏ khoản hoàn sát ngưỡng (<500k)",
    "same_dest_repeat_cnt": "Lặp lại cùng 1 STK/ví nhận tiền hoàn",
    "shift_refund_to_sales_ratio": "Tỷ lệ hoàn tiền / doanh thu ca vượt baseline quán",
    "is_unusual_device": "Thực hiện từ thiết bị POS lạ của quán",
}


@dataclass
class RefundMlBundle:
    booster: xgb.Booster
    offline_metrics: Dict[str, Any]
    model_source: str = "in_memory_fallback"


def generate_refund_benchmark_dataset(seed: int = 2026) -> Dict[str, np.ndarray]:
    """Generate 90 days across 40 SMEs: normal baseline first, then Hard Negatives, then multi-signal fraud."""
    rng = np.random.default_rng(seed)
    n_merchants = 40
    n_days = 90

    rows: List[List[float]] = []
    labels: List[int] = []
    days: List[int] = []
    merchant_ids: List[int] = []
    is_hard_neg: List[int] = []

    for m_idx in range(n_merchants):
        # Shop-level heterogeneity (F&B, retail, service)
        shop_weekend_pos = rng.random() < 0.35
        for day in range(1, n_days + 1):
            # Normal day refunds: 0 to 2 valid events
            n_norm = int(rng.choice([0, 1, 1, 2], p=[0.38, 0.36, 0.16, 0.10]))
            for _ in range(n_norm):
                hard_neg = False
                r_type = rng.random()
                if r_type < 0.14:
                    # Hard Negative A: legitimate late-evening F&B refund or busy rainy-day burst
                    # Multiple refunds in 1h, maybe secondary weekend POS, BUT 100% original order & matched source STK
                    hard_neg = True
                    recent_1h = float(rng.integers(2, 5))
                    unusual_dev = 1.0 if (shop_weekend_pos and rng.random() < 0.55) else 0.0
                    ratio_sales = float(rng.uniform(0.06, 0.24))
                    near_lim = float(rng.choice([0, 1, 2], p=[0.72, 0.20, 0.08]))
                    repeat_cnt = float(rng.choice([0, 1, 2], p=[0.78, 0.17, 0.05]))
                else:
                    recent_1h = float(rng.choice([0, 1, 2], p=[0.72, 0.22, 0.06]))
                    unusual_dev = 1.0 if (shop_weekend_pos and rng.random() < 0.12) else 0.0
                    ratio_sales = float(rng.uniform(0.01, 0.15))
                    near_lim = float(rng.choice([0, 1], p=[0.90, 0.10]))
                    repeat_cnt = float(rng.choice([0, 1], p=[0.90, 0.10]))

                rows.append([
                    1.0,  # has_original_order
                    float(rng.uniform(0.25, 1.05)),  # amount_to_order_ratio
                    1.0,  # dest_matches_source
                    recent_1h,
                    near_lim,
                    repeat_cnt,
                    ratio_sales,
                    unusual_dev,
                ])
                labels.append(0)
                days.append(day)
                merchant_ids.append(m_idx)
                is_hard_neg.append(1 if hard_neg else 0)

            # Fraud injection (~4-5% overall): multi-signal abuse clusters (never time-of-day shortcut)
            if rng.random() < 0.055:
                pattern = rng.choice(["smurfing", "orphan", "mule_trap"], p=[0.42, 0.30, 0.28])
                if pattern == "smurfing":
                    rows.append([
                        float(rng.choice([0, 1], p=[0.35, 0.65])),
                        float(rng.uniform(0.75, 1.40)),
                        float(rng.choice([0, 1], p=[0.65, 0.35])),
                        float(rng.integers(2, 6)),
                        float(rng.integers(2, 5)),
                        float(rng.integers(1, 5)),
                        float(rng.uniform(0.18, 0.60)),
                        float(rng.choice([0, 1], p=[0.40, 0.60])),
                    ])
                elif pattern == "orphan":
                    rows.append([
                        0.0,
                        float(rng.uniform(1.4, 2.8)),
                        float(rng.choice([0, 1], p=[0.80, 0.20])),
                        float(rng.integers(1, 5)),
                        float(rng.integers(1, 4)),
                        float(rng.integers(1, 4)),
                        float(rng.uniform(0.14, 0.50)),
                        float(rng.choice([0, 1], p=[0.45, 0.55])),
                    ])
                else:  # mule_trap: 3rd-party STK / cash-out on QR
                    rows.append([
                        1.0,
                        float(rng.uniform(0.80, 1.05)),
                        0.0,
                        float(rng.integers(1, 4)),
                        float(rng.choice([0, 1, 2], p=[0.40, 0.35, 0.25])),
                        float(rng.integers(1, 4)),
                        float(rng.uniform(0.12, 0.42)),
                        float(rng.choice([0, 1], p=[0.55, 0.45])),
                    ])
                labels.append(1)
                days.append(day)
                merchant_ids.append(m_idx)
                is_hard_neg.append(0)

    return {
        "X": np.asarray(rows, dtype=np.float32),
        "y": np.asarray(labels, dtype=np.int32),
        "day": np.asarray(days, dtype=np.int32),
        "merchant_id": np.asarray(merchant_ids, dtype=np.int32),
        "is_hard_neg": np.asarray(is_hard_neg, dtype=np.int32),
    }


def _train_xgb(X_train: np.ndarray, y_train: np.ndarray) -> xgb.Booster:
    pos_cnt = max(1, int(np.sum(y_train == 1)))
    neg_cnt = max(1, int(np.sum(y_train == 0)))
    scale_pos = min(18.0, float(neg_cnt) / float(pos_cnt))
    dtrain = xgb.DMatrix(X_train, label=y_train, feature_names=FEATURE_NAMES)
    params = {
        "objective": "binary:logistic",
        "eval_metric": "aucpr",
        "max_depth": 4,
        "eta": 0.14,
        "subsample": 0.85,
        "colsample_bytree": 0.9,
        "scale_pos_weight": scale_pos,
        "seed": 2026,
        "nthread": 2,
    }
    return xgb.train(params, dtrain, num_boost_round=42)


def _eval_split(
    booster: xgb.Booster,
    X_test: np.ndarray,
    y_test: np.ndarray,
    hard_neg_mask: np.ndarray,
    threshold: float = 0.65,
) -> Dict[str, Any]:
    dtest = xgb.DMatrix(X_test, feature_names=FEATURE_NAMES)
    probs = booster.predict(dtest)
    preds = (probs >= threshold).astype(np.int32)

    pr_auc = float(average_precision_score(y_test, probs)) if len(np.unique(y_test)) > 1 else 0.0
    roc_auc = float(roc_auc_score(y_test, probs)) if len(np.unique(y_test)) > 1 else 0.0

    pos_mask = y_test == 1
    neg_mask = y_test == 0
    tp = int(np.sum((preds == 1) & pos_mask))
    fn = int(np.sum((preds == 0) & pos_mask))
    fp = int(np.sum((preds == 1) & neg_mask))
    tn = int(np.sum((preds == 0) & neg_mask))

    hn_total = int(np.sum(hard_neg_mask & neg_mask))
    hn_fp = int(np.sum((preds == 1) & hard_neg_mask & neg_mask))

    recall = tp / max(1, tp + fn)
    fnr = fn / max(1, tp + fn)
    fpr = fp / max(1, fp + tn)
    hn_fpr = hn_fp / max(1, hn_total)

    return {
        "test_samples": int(len(y_test)),
        "fraud_cases": int(np.sum(pos_mask)),
        "hard_negatives": hn_total,
        "threshold": threshold,
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "recall_pct": round(recall * 100.0, 2),
        "miss_rate_fnr_pct": round(fnr * 100.0, 2),
        "false_positive_rate_pct": round(fpr * 100.0, 2),
        "hard_negative_fpr_pct": round(hn_fpr * 100.0, 2),
    }


def evaluate_offline_splits(data: Dict[str, np.ndarray] | None = None) -> Dict[str, Any]:
    """Run strict Time-Based Split & Unseen-Merchant Split evaluations."""
    ds = data or generate_refund_benchmark_dataset()
    X, y, days, mids, hn = ds["X"], ds["y"], ds["day"], ds["merchant_id"], ds["is_hard_neg"]

    # 1. Time-based split: Days 1-60 train, Days 61-90 future test
    t_train = days <= 60
    t_test = days > 60
    t_model = _train_xgb(X[t_train], y[t_train])
    time_metrics = _eval_split(t_model, X[t_test], y[t_test], hn[t_test] == 1)

    # 2. Merchant-group split: Merchants 0-29 train, Merchants 30-39 unseen test
    m_train = mids < 30
    m_test = mids >= 30
    m_model = _train_xgb(X[m_train], y[m_train])
    merchant_metrics = _eval_split(m_model, X[m_test], y[m_test], hn[m_test] == 1)

    return {
        "dataset_summary": {
            "total_events": int(len(y)),
            "merchants": 40,
            "days": 90,
            "fraud_rate_pct": round(float(np.mean(y)) * 100.0, 2),
            "hard_negative_count": int(np.sum(hn)),
        },
        "time_split": time_metrics,
        "merchant_split": merchant_metrics,
        "fca_caveat": (
            "Số liệu trên đo trên tập benchmark tổng hợp (Normal-first + Hard Negatives theo phân phối SME & PaySim). "
            "Theo nguyên tắc kiểm định dữ liệu tổng hợp (FCA), kết quả này chỉ xác nhận tính hợp lý của đặc trưng và khả năng tránh báo nhầm các ca hợp lệ; "
            "khi triển khai thật trên MoMo Đối Tác cần chạy Shadow Mode thu nhãn thực tế từ chủ quán & Fraud Ops để hiệu chỉnh ngưỡng."
        ),
    }


@lru_cache(maxsize=1)
def get_refund_ml_bundle() -> RefundMlBundle:
    """Load pre-trained ml_pipeline artifact when present, else train fallback XGBoost model."""
    art_dir = ROOT_DIR / "ml_pipeline" / "artifacts"
    model_path = art_dir / "refund_xgb.json"
    report_path = art_dir / "evaluation_report.json"

    if model_path.exists() and report_path.exists():
        try:
            booster = xgb.Booster()
            booster.load_model(str(model_path))
            booster.feature_names = FEATURE_NAMES
            with open(report_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            refund_metrics = dict(report.get("refund_model") or {})
            refund_metrics["model_source"] = "ml_pipeline/artifacts/refund_xgb.json"
            return RefundMlBundle(
                booster=booster,
                offline_metrics=refund_metrics,
                model_source="ml_pipeline/artifacts/refund_xgb.json",
            )
        except Exception:
            pass

    ds = generate_refund_benchmark_dataset()
    offline = evaluate_offline_splits(ds)
    offline["model_source"] = "in_memory_fallback"
    full_booster = _train_xgb(ds["X"], ds["y"])
    return RefundMlBundle(booster=full_booster, offline_metrics=offline, model_source="in_memory_fallback")


def score_refund_features(features: Dict[str, float]) -> Dict[str, Any]:
    """Score a single refund event with XGBoost and extract top Exact TreeSHAP reasons."""
    bundle = get_refund_ml_bundle()
    vec = np.asarray([[float(features.get(name, 0.0)) for name in FEATURE_NAMES]], dtype=np.float32)
    dmat = xgb.DMatrix(vec, feature_names=FEATURE_NAMES)

    prob = float(bundle.booster.predict(dmat)[0])
    contribs = bundle.booster.predict(dmat, pred_contribs=True)[0]
    shap_vals = contribs[:-1]  # last column is expected bias term

    abs_sum = float(np.sum(np.abs(shap_vals))) or 1.0
    drivers: List[Tuple[float, str, float]] = []
    for idx, fname in enumerate(FEATURE_NAMES):
        sv = float(shap_vals[idx])
        fval = float(vec[0, idx])
        # Only report risk-increasing drivers when value actually exhibits risk, or top protective driver
        share_pct = round(abs(sv) / abs_sum * 100.0, 1)
        drivers.append((sv, fname, share_pct))

    # Sort descending by positive risk contribution first
    drivers.sort(key=lambda item: item[0], reverse=True)
    top_reasons: List[Dict[str, Any]] = []
    for sv, fname, share_pct in drivers[:3]:
        impact_dir = "increase" if sv >= 0 else "decrease"
        label = FEATURE_LABELS_VI[fname]
        if sv < 0 and fname == "has_original_order":
            label = "Có đơn gốc hợp lệ đối chiếu"
        elif sv < 0 and fname == "dest_matches_source":
            label = "Hoàn tiền về đúng nguồn khách đã trả"
        elif sv < 0:
            label = f"Tín hiệu bình thường: {FEATURE_LABELS_VI[fname]}"
        top_reasons.append({
            "feature": fname,
            "label": label,
            "value": round(float(features.get(fname, 0.0)), 3),
            "shap_value": round(sv, 4),
            "impact": impact_dir,
            "share_pct": share_pct,
        })

    return {
        "ml_score": round(prob * 100.0, 1),
        "raw_prob": round(prob, 4),
        "top_treeshap": top_reasons,
        "feature_vector": {k: round(float(features.get(k, 0.0)), 3) for k in FEATURE_NAMES},
    }
