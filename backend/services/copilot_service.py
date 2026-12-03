"""Hybrid Qwen Structured CFO Planner + Deterministic Re-Simulator + Vietnamese Quick Cash Parser."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import mask_pii
from backend.models.entities import LedgerEntry, Merchant, RiskEvent, User
from backend.schemas.copilot import ApplyPlanRequest, CopilotAskRequest, QuickCashRequest
from backend.services.audit_service import write_audit_log
from backend.services.cfo_service import apply_approved_plan, get_cfo_dashboard, simulate_cashflow_plan
from backend.services.gemini_client import call_gemini_generate_json, extract_json_object


def _build_financial_snapshot(db: Session, merchant: Merchant) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    dash = get_cfo_dashboard(db, merchant)
    pending_risk_cnt = (
        db.query(RiskEvent)
        .filter(
            RiskEvent.merchant_id == merchant.id,
            RiskEvent.decision == "HOLD",
            RiskEvent.owner_feedback == "pending",
        )
        .count()
    )
    f = dash["formula"]
    fc = dash["forecast"]
    ag = dash["agent_action"]

    snapshot = {
        "merchant_name": dash["merchant"]["name"],
        "industry": dash["profile"]["short_label"],
        "wallet_balance": dash["balances"]["wallet_balance"],
        "spendable_wallet": dash["balances"]["spendable_wallet"],
        "ttt_balance": dash["balances"]["ttt_balance"],
        "escrow_deposit_locked": f["escrow_deposit_locked"],
        "safety_buffer": f["safety_buffer"],
        "idle_cash_available": f["idle_cash_available"],
        "forecast_14d": {
            "min_projected_wallet": fc["min_projected_wallet"],
            "negative_days": fc["negative_days"],
            "first_negative_date": fc["first_negative_date"],
            "deficit_amount": ag.get("deficit_amount", 0.0),
            "model_meta": fc.get("model_meta", {}),
        },
        "vay_nhanh": dash["vay_nhanh"],
        "pending_payables": [
            {
                "id": p["id"],
                "supplier_name": mask_pii(p["supplier_name"]),
                "expense_group": p["expense_group"],
                "amount": p["amount"],
                "due_date": p["due_date"],
                "days_left": p["days_left"],
            }
            for p in dash["payables"]
            if p["status"] == "pending"
        ],
        "unpaid_customer_debts": [
            {
                "id": d["id"],
                "customer_name": f"Khách #{d['id']}",  # tên khách không gửi ra LLM bên ngoài
                "amount": d["amount"],
                "due_date": d["due_date"],
            }
            for d in dash["customer_debts"]
            if d["status"] == "unpaid"
        ],
        "pending_cod_batches": [
            {"platform_name": c["platform_name"], "net_amount": c["net_amount"], "expected_date": c["expected_date"]}
            for c in dash["cod_batches"]
            if c["status"] == "pending"
        ],
        "pending_high_risk_alerts": pending_risk_cnt,
    }
    dash["_copilot_pseudonyms"] = {f"Khách #{d['id']}": str(d["customer_name"]) for d in dash["customer_debts"]}
    return snapshot, dash


def _call_llm_structured(snapshot: Dict[str, Any], question: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
    cfg = get_settings()
    qwen_key = cfg.llm_api_key
    gemini_key = cfg.ai_available  # NVIDIA (chính) hoặc Gemini (dự phòng), qua gemini_client
    if not qwen_key and not gemini_key:
        return None, "deterministic_fallback", "Chưa cấu hình NVIDIA_API_KEY / GEMINI_API_KEY hoặc DASHSCOPE_API_KEY — đang dùng bộ lập kế hoạch đối chiếu nội bộ."

    system_prompt = (
        "Bạn là Marlin — Trợ lý AI lập kế hoạch & Giám đốc Tài chính nâng cao trên Moni Merchant hỗ trợ hộ kinh doanh Việt Nam trên MoMo.\n"
        "NHIỆM VỤ: Dựa CHÍNH XÁC vào snapshot JSON số liệu thật (không bịa ID, không bịa số dư), trả lời câu hỏi của chủ quán "
        "và đề xuất 2 đến 3 phương án hành động có thể kiểm chứng lại bằng máy tính dòng tiền.\n"
        "Chỉ dùng các action_type sau:\n"
        "- withdraw_ttt: rút tiền từ Túi Thần Tài (amount <= ttt_balance)\n"
        "- collect_debt: thu hồi nợ khách mua chịu (target_id = ID trong unpaid_customer_debts)\n"
        "- reschedule_invoice: thương lượng giãn hạn hóa đơn (target_id = ID trong pending_payables, defer_days = 15..21 để dời hẳn qua cửa sổ 14 ngày)\n"
        "- split_invoice: chia kỳ trả 1 phần đúng hạn, phần còn lại giãn sau (target_id, amount = số tiền trả đợt 1, defer_days = 15..21)\n"
        "- cut_optional_expense: cắt/hoãn khoản chi không thiết yếu (target_id, amount)\n"
        "- vay_nhanh: dùng hạn mức MoMo Vay Nhanh (amount <= vay_nhanh.unlocked_limit)\n"
        "LUÔN xuất JSON hợp lệ đúng cấu trúc:\n"
        "{\n"
        '  "direct_answer": "Trả lời thẳng câu hỏi bằng tiếng Việt kèm số liệu thật",\n'
        '  "diagnosis": "Tóm tắt nguyên nhân gốc rễ (khoản nào làm âm, vào ngày nào)",\n'
        '  "options": [\n'
        "    {\n"
        '      "option_id": "opt_1",\n'
        '      "title": "Tên phương án ngắn gọn",\n'
        '      "summary": "Ý tưởng chính & đánh đổi",\n'
        '      "steps": [\n'
        "        {\n"
        '          "priority": 1,\n'
        '          "action_type": "reschedule_invoice",\n'
        '          "target_id": 12,\n'
        '          "amount": 0,\n'
        '          "defer_days": 14,\n'
        '          "deadline": "Trước 28/11/2026",\n'
        '          "why": "Lý do ưu tiên & căn cứ"\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    user_prompt = (
        f"Câu hỏi của chủ quán: {mask_pii(question)}\n\n"
        f"Snapshot tài chính thật hiện tại (JSON):\n{json.dumps(snapshot, ensure_ascii=False)}"
    )

    if gemini_key and not qwen_key:
        parsed, note = call_gemini_generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            nvidia_model=cfg.nvidia_model,
            temperature=0.2,
            thinking_level="LOW",
            timeout=35.0,
        )
        if parsed and isinstance(parsed.get("options"), list) and parsed["options"]:
            return parsed, "gemini_structured", f"{note} Structured Output + Bộ tính CFO kiểm chứng."
        return None, "deterministic_fallback", f"{note} Đã chuyển sang bộ lập kế hoạch dự phòng."

    try:
        resp = httpx.post(
            cfg.llm_base_url,
            headers={"Authorization": f"Bearer {qwen_key}", "Content-Type": "application/json"},
            json={
                "model": cfg.llm_model,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=18.0,
        )
        if resp.status_code != 200:
            return None, "deterministic_fallback", f"Qwen API trả HTTP {resp.status_code} — đã chuyển sang bộ lập kế hoạch dự phòng."
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
        parsed = extract_json_object(content)
        if not parsed or not isinstance(parsed.get("options"), list) or not parsed["options"]:
            return None, "deterministic_fallback", "Qwen trả JSON chưa đúng định dạng — đã chuyển sang bộ lập kế hoạch dự phòng."
        return parsed, "qwen_structured", f"Đang chạy {cfg.llm_model} (Structured Output) + Bộ tính CFO kiểm chứng."
    except Exception as exc:
        return None, "deterministic_fallback", f"Không kết nối được Qwen API ({type(exc).__name__}) — đã chuyển sang bộ lập kế hoạch dự phòng."


def _build_deterministic_candidate_options(dash: Dict[str, Any], question: str) -> Dict[str, Any]:
    """Structured multi-option CFO planner built from real pending payables, debts, TTT & Vay Nhanh."""
    q_low = question.lower()
    f = dash["formula"]
    fc = dash["forecast"]
    ag = dash["agent_action"]
    ttt = float(dash["balances"]["ttt_balance"])
    spendable = float(dash["balances"]["spendable_wallet"])
    unlocked = float(dash["vay_nhanh"]["unlocked_limit"])
    min_proj = float(fc["min_projected_wallet"])
    deficit = max(0.0, -min_proj)

    pending = sorted([p for p in dash["payables"] if p["status"] == "pending"], key=lambda x: (-float(x["amount"]), x["days_left"]))
    debts = [d for d in dash["customer_debts"] if d["status"] == "unpaid"]

    payroll_invs = [p for p in pending if p["expense_group"] in ("luong", "luong_tho")]
    material_invs = [p for p in pending if p["expense_group"] in ("nguyen_lieu", "moi_si", "nhap_hang", "vat_tu", "bao_bi")]
    deferrable = [p for p in pending if p["expense_group"] not in ("luong", "luong_tho")] or pending

    payroll_total = sum(float(p["amount"]) for p in payroll_invs)
    mat_total = sum(float(p["amount"]) for p in material_invs)
    rec_total = sum(float(d["amount"]) for d in debts)

    if any(k in q_low for k in ("lương", "nhân viên", "nhập hàng")):
        after_payroll = spendable + ttt - payroll_total
        if after_payroll >= mat_total and min_proj >= 0:
            direct_answer = (
                f"Có: Sau khi trả {payroll_total:,.0f}đ quỹ lương, thanh khoản khả dụng còn {after_payroll:,.0f}đ, "
                f"đủ trang trải {mat_total:,.0f}đ tiền nhập hàng (thấp nhất 14 ngày là {min_proj:,.0f}đ)."
            )
        else:
            direct_answer = (
                f"Chưa đủ an toàn nếu giữ nguyên lịch chi hiện tại: Lương ({payroll_total:,.0f}đ) + Nhập hàng ({mat_total:,.0f}đ) "
                f"cùng các hóa đơn khác khiến dự báo âm {deficit:,.0f}đ vào {fc['first_negative_date']}."
            )
    elif deficit > 0:
        direct_answer = (
            f"Dự báo dòng tiền 14 ngày tới âm thấp nhất {deficit:,.0f}đ ({fc['negative_days']} ngày âm, từ {fc['first_negative_date']}). "
            f"Nếu ưu tiên trả lương/nguyên liệu thiết yếu trước, cần cơ cấu lại khoảng {deficit:,.0f}đ thanh khoản."
        )
    else:
        direct_answer = (
            f"Dòng tiền 14 ngày tới luôn dương (thấp nhất {min_proj:,.0f}đ). "
            f"Bạn đang có {f['idle_cash_available']:,.0f}đ tiền thảnh thơi và {rec_total:,.0f}đ công nợ khách có thể thu thêm."
        )

    diagnosis = (
        f"Ví khả dụng: {spendable:,.0f}đ · Túi Thần Tài: {ttt:,.0f}đ · Tổng phải trả: {f['total_pending_payables']:,.0f}đ · "
        f"Hạn mức Vay Nhanh: {unlocked:,.0f}đ."
    )

    options: List[Dict[str, Any]] = []

    if deficit > 0:
        # Option 1: Zero-interest rescue (Withdraw TTT + Collect Debts + Split/Reschedule biggest deferrable invoice)
        steps_1: List[Dict[str, Any]] = []
        prio = 1
        covered = 0.0
        if ttt > 0:
            steps_1.append({
                "priority": prio,
                "action_type": "withdraw_ttt",
                "target_id": None,
                "amount": ttt,
                "defer_days": None,
                "deadline": "Ngay hôm nay",
                "why": f"Rút toàn bộ {ttt:,.0f}đ từ Túi Thần Tài về Ví để giảm thiếu hụt tức thì (0đ lãi).",
            })
            covered += ttt
            prio += 1

        for d in debts[:2]:
            steps_1.append({
                "priority": prio,
                "action_type": "collect_debt",
                "target_id": d["id"],
                "amount": float(d["amount"]),
                "defer_days": None,
                "deadline": f"Trước {d['due_date']}",
                "why": f"Gửi link MoMo nhắc thu {float(d['amount']):,.0f}đ từ {d['customer_name']}.",
            })
            covered += float(d["amount"])
            prio += 1

        remaining_need = max(0.0, deficit - covered)
        for inv in deferrable:
            if remaining_need <= 0:
                break
            inv_amt = float(inv["amount"])
            if inv_amt <= remaining_need * 1.15:
                steps_1.append({
                    "priority": prio,
                    "action_type": "reschedule_invoice",
                    "target_id": inv["id"],
                    "amount": inv_amt,
                    "defer_days": 14,
                    "deadline": f"Thương lượng trước {inv['due_date']}",
                    "why": f"Ưu tiên giữ tiền mặt trả lương/hàng thiết yếu; dời '{inv['supplier_name']}' ({inv_amt:,.0f}đ) sang kỳ sau (+14 ngày).",
                })
                remaining_need = max(0.0, remaining_need - inv_amt)
            else:
                pay_now = max(0.0, round(inv_amt - remaining_need - 5_000_000.0, -5))
                steps_1.append({
                    "priority": prio,
                    "action_type": "split_invoice",
                    "target_id": inv["id"],
                    "amount": pay_now,
                    "defer_days": 14,
                    "deadline": f"Chốt trước {inv['due_date']}",
                    "why": f"Chia kỳ '{inv['supplier_name']}': trả trước {pay_now:,.0f}đ giữ uy tín, giãn {inv_amt - pay_now:,.0f}đ sang sau 14 ngày.",
                })
                remaining_need = 0.0
            prio += 1

        if steps_1:
            options.append({
                "option_id": "opt_reschedule_zero_interest",
                "title": "Phương án 1: Thu hồi nợ & Thương lượng giãn/chia kỳ (0đ lãi vay)",
                "summary": "Bảo toàn dòng tiền hoạt động, ưu tiên lương & nguyên liệu thiết yếu, không phát sinh lãi vay.",
                "steps": steps_1,
            })

        # Option 2: Keep supplier schedule intact using TTT + MoMo Vay Nhanh bridge (+ split remainder if > limit)
        steps_2: List[Dict[str, Any]] = []
        prio2 = 1
        cov2 = 0.0
        if ttt > 0:
            steps_2.append({
                "priority": prio2,
                "action_type": "withdraw_ttt",
                "target_id": None,
                "amount": ttt,
                "defer_days": None,
                "deadline": "Ngay hôm nay",
                "why": f"Huy động {ttt:,.0f}đ vốn tự có từ Túi Thần Tài.",
            })
            cov2 += ttt
            prio2 += 1

        need_loan = min(unlocked, max(0.0, round(deficit - cov2 + 3_000_000.0, -5)))
        if need_loan > 0:
            steps_2.append({
                "priority": prio2,
                "action_type": "vay_nhanh",
                "target_id": None,
                "amount": need_loan,
                "defer_days": None,
                "deadline": f"Trước {fc['first_negative_date']}",
                "why": f"Giải ngân cầu nối {need_loan:,.0f}đ từ hạn mức MoMo Vay Nhanh ({dash['vay_nhanh']['apr_pct']}%/năm) để trả đúng hẹn NCC.",
            })
            cov2 += need_loan
            prio2 += 1

        still_short = max(0.0, deficit - cov2)
        if still_short > 0 and deferrable:
            top_inv = deferrable[0]
            pay_now = max(0.0, round(float(top_inv["amount"]) - still_short - 4_000_000.0, -5))
            steps_2.append({
                "priority": prio2,
                "action_type": "split_invoice",
                "target_id": top_inv["id"],
                "amount": pay_now,
                "defer_days": 14,
                "deadline": f"Thương lượng trước {top_inv['due_date']}",
                "why": f"Hạn mức Vay Nhanh chưa đủ toàn bộ {deficit:,.0f}đ — cần chia kỳ thêm khoản '{top_inv['supplier_name']}'.",
            })

        if steps_2:
            options.append({
                "option_id": "opt_vay_nhanh_bridge",
                "title": "Phương án 2: Giữ đúng hẹn NCC bằng Rút Túi TT + MoMo Vay Nhanh",
                "summary": "Tránh cắt chiết khấu hoặc chậm hàng khi NCC không đồng ý giãn hết công nợ.",
                "steps": steps_2,
            })

        # Option 3: Debt collection + Vay Nhanh only (lets simulator show if still short!)
        if debts and deferrable:
            steps_3: List[Dict[str, Any]] = []
            for idx_d, d in enumerate(debts[:2], start=1):
                steps_3.append({
                    "priority": idx_d,
                    "action_type": "collect_debt",
                    "target_id": d["id"],
                    "amount": float(d["amount"]),
                    "defer_days": None,
                    "deadline": f"Hạn {d['due_date']}",
                    "why": f"Thu nợ khách '{d['customer_name']}'.",
                })
            if unlocked > 0:
                steps_3.append({
                    "priority": len(steps_3) + 1,
                    "action_type": "vay_nhanh",
                    "target_id": None,
                    "amount": min(unlocked, max(0.0, deficit - ttt - rec_total)),
                    "defer_days": None,
                    "deadline": f"Trước {fc['first_negative_date']}",
                    "why": "Bù thêm bằng MoMo Vay Nhanh.",
                })
            options.append({
                "option_id": "opt_collect_and_credit_only",
                "title": "Phương án 3: Chỉ thu nợ khách & Vay Nhanh (Không đàm phán NCC)",
                "summary": "Kiểm chứng xem nếu không xin giãn NCC thì có đủ bù phần thiếu không.",
                "steps": steps_3,
            })
    else:
        # Healthy cashflow scenario -> actionable optimization options
        opt_steps: List[Dict[str, Any]] = []
        if debts:
            opt_steps.append({
                "priority": 1,
                "action_type": "collect_debt",
                "target_id": debts[0]["id"],
                "amount": float(debts[0]["amount"]),
                "defer_days": None,
                "deadline": f"Trước {debts[0]['due_date']}",
                "why": f"Thu sớm {float(debts[0]['amount']):,.0f}đ từ {debts[0]['customer_name']} để tăng vùng đệm tiền mặt.",
            })
        elif pending:
            top_p = pending[0]
            opt_steps.append({
                "priority": 1,
                "action_type": "split_invoice",
                "target_id": top_p["id"],
                "amount": round(float(top_p["amount"]) * 0.5, -5),
                "defer_days": 10,
                "deadline": f"Hạn {top_p['due_date']}",
                "why": f"Giả lập tách đôi kỳ thanh toán '{top_p['supplier_name']}' để giữ thêm thanh khoản sinh lời.",
            })
        if opt_steps:
            options.append({
                "option_id": "opt_healthy_buffer",
                "title": "Phương án tăng vùng đệm thanh khoản an toàn",
                "summary": "Duy trì dòng tiền dương và chuẩn bị vốn dự phòng cho nhập hàng tuần tới.",
                "steps": opt_steps,
            })

    return {"direct_answer": direct_answer, "diagnosis": diagnosis, "options": options}


def ask_cfo_planner(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: CopilotAskRequest,
) -> Dict[str, Any]:
    snapshot, dash = _build_financial_snapshot(db, merchant)

    # Câu hỏi về thuế / ngưỡng 1 tỷ: trả lời bằng đúng con số của Sổ Thuế (không để LLM tự tính thuế).
    from backend.services.tax_service import is_tax_question, tax_brief

    if is_tax_question(payload.question):
        brief = tax_brief(db, merchant)
        write_audit_log(db, user.email, user.role, "COPILOT_TAX_BRIEF", "/api/v1/copilot/ask", 200, merchant.id,
                        mask_pii(payload.question)[:200])
        return {
            "ok": True,
            "engine_mode": "tax_book",
            "llm_status_note": "Trả lời từ Sổ Thuế 2026 (tính bằng code, không qua LLM).",
            "question": payload.question,
            "direct_answer": brief["text"],
            "diagnosis": "Nguồn: tab Thuế 2026, bóc tách doanh thu từ sổ quỹ của quán.",
            "snapshot_summary": {
                "spendable_wallet": snapshot["spendable_wallet"],
                "ttt_balance": snapshot["ttt_balance"],
                "min_projected_wallet": snapshot["forecast_14d"]["min_projected_wallet"],
                "negative_days": snapshot["forecast_14d"]["negative_days"],
                "deficit_amount": snapshot["forecast_14d"]["deficit_amount"],
                "vay_nhanh_limit": snapshot["vay_nhanh"]["unlocked_limit"],
            },
            "tax": {k: brief["summary"][k] for k in ("annualized_revenue_est", "threshold_usage", "est_quarter_total_tax",
                                                      "current_period", "estimate_verified")},
            "options": [],
        }

    llm_parsed, llm_engine_mode, status_note = _call_llm_structured(snapshot, payload.question)
    if llm_parsed is not None:
        engine_mode = llm_engine_mode
        from backend.services.cashflow_rag_service import _unmask_codes

        plan_raw = _unmask_codes(llm_parsed, dash.get("_copilot_pseudonyms", {}))
    else:
        engine_mode = "deterministic_fallback"
        plan_raw = _build_deterministic_candidate_options(dash, payload.question)

    # Mandatory Calculator Re-Simulation Gate across EVERY option!
    def _simulate_options(raw_opts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for idx, opt in enumerate(raw_opts[:3]):
            raw_steps = opt.get("steps") or []
            sim = simulate_cashflow_plan(db, merchant, raw_steps)
            out.append({
                "option_id": opt.get("option_id") or f"opt_{idx + 1}",
                "title": opt.get("title") or f"Phương án {idx + 1}",
                "summary": opt.get("summary") or "",
                "steps": sim["validated_steps"],
                "simulation": {
                    "before": sim["before"],
                    "after": sim["after"],
                    "solves_deficit": sim["solves_deficit"],
                    "improvement_amount": sim["improvement_amount"],
                },
            })
        return out

    verified_options = _simulate_options(plan_raw.get("options", []))

    has_deficit = float(dash["forecast"]["min_projected_wallet"]) < 0.0
    if engine_mode != "deterministic_fallback" and has_deficit and not any(o["simulation"]["solves_deficit"] for o in verified_options):
        det_opts = _simulate_options(_build_deterministic_candidate_options(dash, payload.question).get("options", []))
        verified_options = (det_opts + verified_options)[:3]

    # Rank solutions that actually solve the deficit first
    verified_options.sort(key=lambda o: (o["simulation"]["solves_deficit"], o["simulation"]["after"]["min_projected_wallet"]), reverse=True)

    write_audit_log(
        db,
        user.email,
        user.role,
        f"COPILOT_PLAN_{engine_mode.upper()}",
        "/api/v1/copilot/ask",
        200,
        merchant.id,
        mask_pii(payload.question)[:200],
    )

    return {
        "ok": True,
        "engine_mode": engine_mode,
        "llm_status_note": status_note,
        "question": payload.question,
        "direct_answer": plan_raw.get("direct_answer", ""),
        "diagnosis": plan_raw.get("diagnosis", ""),
        "snapshot_summary": {
            "spendable_wallet": snapshot["spendable_wallet"],
            "ttt_balance": snapshot["ttt_balance"],
            "min_projected_wallet": snapshot["forecast_14d"]["min_projected_wallet"],
            "negative_days": snapshot["forecast_14d"]["negative_days"],
            "deficit_amount": snapshot["forecast_14d"]["deficit_amount"],
            "vay_nhanh_limit": snapshot["vay_nhanh"]["unlocked_limit"],
        },
        "options": verified_options,
    }


def apply_copilot_plan(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: ApplyPlanRequest,
) -> Dict[str, Any]:
    steps_dicts = [s.model_dump() for s in payload.steps]
    return apply_approved_plan(db, merchant, user, steps_dicts, option_title=payload.option_title)


def _parse_vn_amount(text: str) -> float:
    low = text.lower().replace(",", ".")
    m_tr = re.search(r"(\d+(?:\.\d+)?)\s*(?:tr|triệu)\s*(\d{1,2})?", low)
    if m_tr:
        whole = float(m_tr.group(1))
        frac = m_tr.group(2)
        if frac and "." not in m_tr.group(1):
            return round((whole + float(frac) / (10 ** len(frac))) * 1_000_000.0)
        return round(whole * 1_000_000.0)

    m_k = re.search(r"(\d+(?:\.\d+)?)\s*(?:k|nghìn|ngàn)", low)
    if m_k:
        return round(float(m_k.group(1)) * 1_000.0)

    m_num = re.search(r"(\d[\d\.\s]{3,})", low)
    if m_num:
        digits = re.sub(r"\D", "", m_num.group(1))
        if digits:
            return float(int(digits))
    return 0.0


def parse_and_record_quick_cash(
    db: Session,
    merchant: Merchant,
    user: User,
    payload: QuickCashRequest,
) -> Dict[str, Any]:
    text = payload.utterance.strip()
    amt = _parse_vn_amount(text)
    if amt <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không nhận diện được số tiền (VD: 'Bán cà phê 1tr8 QR' hoặc 'Chi mua sữa 650k').",
        )

    low = text.lower()
    is_out = any(k in low for k in ("chi ", "mua ", "nhập ", "trả ", "nộp "))
    direction = "out" if is_out else "in"

    channel = payload.channel
    if not channel:
        if any(k in low for k in ("qr", "momo", "chuyển khoản", "ck")):
            channel = "momo_qr" if direction == "in" else "bank_transfer"
        else:
            channel = "cash"

    if channel in ("momo_qr", "bank_transfer"):
        if direction == "out":
            spendable = max(0.0, float(merchant.wallet_balance) - float(merchant.escrow_deposit_balance or 0.0))
            if spendable < amt:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Ví khả dụng chỉ còn {spendable:,.0f}đ, không đủ để ghi chi {amt:,.0f}đ.",
                )
            merchant.wallet_balance = float(merchant.wallet_balance) - amt
        else:
            merchant.wallet_balance = float(merchant.wallet_balance) + amt

    today_iso = get_settings().today.isoformat()
    now_hhmm = datetime.now().strftime("%H:%M")

    cash_limit = 5_000_000.0
    try:
        with open(get_settings().tax_config_path, "r", encoding="utf-8") as f:
            cash_limit = float(json.load(f).get("cash_expense_limit", 5_000_000.0))
    except Exception:
        cash_limit = 5_000_000.0
    tax_status = "cash_over_5m_warn" if (direction == "out" and channel == "cash" and amt >= cash_limit) else "tax_eligible"
    entry = LedgerEntry(
        merchant_id=merchant.id,
        entry_date=today_iso,
        entry_time=now_hhmm,
        direction=direction,
        amount=amt,
        channel=channel,
        counterparty="Ghi nhanh Nemo" if direction == "in" else "Chi vặt tại quán",
        note=text,
        flow_type="cogs" if direction == "out" else "sales_rev",
        category="quick_cash",
        tax_doc_status=tax_status,
        created_by_user_id=user.id,
    )
    db.add(entry)
    db.flush()

    if direction == "out" and amt >= 15_000_000.0:
        db.add(
            RiskEvent(
                merchant_id=merchant.id,
                scenario="b2b_impersonation",
                decision="CAUTION",
                risk_score=55.0,
                layer_triggered="rule_l1",
                title=f"Khoản chi nhanh giá trị lớn: {amt:,.0f}đ",
                summary=text,
                reasons_json=json.dumps(
                    [f"Khoản chi ghi nhanh {amt:,.0f}đ ('{text}') có giá trị lớn và chưa gắn hóa đơn nhà cung cấp."],
                    ensure_ascii=False,
                ),
                context_json=json.dumps(
                    {
                        "scenario_code": "high_value_quick_expense",
                        "ledger_entry_id": entry.id,
                        "amount": amt,
                        "supplier_name": text,
                        "payment_channel": channel,
                        "tax_doc_status": tax_status,
                    },
                    ensure_ascii=False,
                ),
                created_by_user_id=user.id,
            )
        )

    db.commit()
    db.refresh(merchant)

    dir_label = "Thu" if direction == "in" else "Chi"
    ch_label = "MoMo/CK" if channel in ("momo_qr", "bank_transfer") else "Tiền mặt"
    msg = f"Đã ghi sổ {dir_label} {amt:,.0f}đ ({ch_label}): '{text}'."
    write_audit_log(db, user.email, user.role, "COPILOT_QUICK_CASH", "/api/v1/copilot/quick-cash", 201, merchant.id, msg)
    return {"ok": True, "entry_id": entry.id, "amount": amt, "direction": direction, "channel": channel, "message": msg, "dashboard": get_cfo_dashboard(db, merchant)}
