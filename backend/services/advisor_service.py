"""Moni cố vấn: mô hình mạnh (Nemotron Ultra) duyệt các phương án mô hình nhanh vừa lập.

Giống 'advisor' trong Claude Code: mô hình nhanh làm việc chính, mô hình mạnh xem toàn bộ ngữ cảnh
(số liệu quán + các phương án đã mô phỏng + vài câu Hỏi đáp gần nhất) rồi góp ý.
Nguyên tắc: cố vấn CHỈ góp ý bằng lời. Không đổi số, không tự áp dụng; số liệu vẫn lấy từ bộ mô phỏng.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.security import mask_pii
from backend.models.entities import Merchant, MoniConversation, MoniMessage, User
from backend.services.audit_service import write_audit_log
from backend.services.gemini_client import _gemini_generate_json, _nvidia_chat, extract_json_object

SYSTEM = (
    "Bạn là Marlin — Chuyên gia cố vấn & lập kế hoạch tài chính nâng cao duyệt lại các phương án dòng tiền cho chủ hộ kinh doanh.\n"
    "Nguyên tắc:\n"
    "- Chỉ dựa vào số liệu được cung cấp. KHÔNG tự tính ra con số mới (lãi, phí, phần trăm, tổng): chỉ được chép "
    "lại con số có sẵn trong dữ liệu. Nếu cần nói về chi phí vay thì nói 'xem lãi và tổng phải trả ở thẻ Vay nhanh'.\n"
    "- Chọn phương án phù hợp nhất (hoặc không chọn nếu không phương án nào ổn) và nói vì sao trong 1–2 câu.\n"
    "- Chỉ ra tối đa 3 rủi ro hoặc điều trợ lý bỏ sót, cụ thể theo quán này (tên khoản, ngày, số tiền có trong dữ liệu).\n"
    "- Nêu tối đa 2 việc chủ quán nên kiểm tra trước khi bấm Áp dụng.\n"
    "- Bám vào điều chủ quán đang lo trong các câu Hỏi đáp gần đây nếu có.\n"
    "- Không khuyên vay nếu còn cách khác rẻ hơn; nếu khuyên vay phải nói tổng chi phí.\n"
    "- Nếu dự báo 14 ngày KHÔNG âm quỹ: nói thẳng là chưa cần áp dụng phương án nào (recommended_option_id = null), "
    "chỉ nêu việc nên theo dõi. Không khuyên dời lương nhân viên hay trễ hạn nhà cung cấp khi không thiếu tiền.\n"
    "- Không nhắc tên phương pháp hay thuật ngữ kỹ thuật (EWMA, mô hình, thuật toán, API...).\n"
    "- Tiếng Việt, ngắn, lời thường, không dùng thuật ngữ tiếng Anh.\n"
    "Trả về đúng một đối tượng JSON: {\"recommended_option_id\": string|null, \"verdict\": string, "
    "\"risks\": [string], \"check_before\": [string]}"
)


def _recent_chat(db: Session, merchant: Merchant, user: User, conversation_id: Optional[str]) -> List[Dict[str, str]]:
    if not conversation_id:
        return []
    conv = db.query(MoniConversation).filter(MoniConversation.id == conversation_id,
                                             MoniConversation.merchant_id == merchant.id,
                                             MoniConversation.user_id == user.id).first()
    if conv is None:
        return []
    msgs = (db.query(MoniMessage).filter(MoniMessage.conversation_id == conv.id)
            .order_by(MoniMessage.id.desc()).limit(6).all())
    return [{"role": "chủ quán" if m.role == "user" else "Nemo", "text": mask_pii(m.content or "")[:600]}
            for m in reversed(msgs)]


def _clean_list(v: Any, n: int) -> List[str]:
    return [str(x).strip()[:240] for x in (v if isinstance(v, list) else []) if str(x).strip()][:n]


def advise_on_plan(db: Session, merchant: Merchant, user: User, question: str, options: List[Dict[str, Any]],
                   conversation_id: Optional[str] = None) -> Dict[str, Any]:
    from backend.services.copilot_service import _build_financial_snapshot

    if not options:
        return {"ok": False, "reason": "Chưa có phương án để góp ý."}
    snapshot, _ = _build_financial_snapshot(db, merchant)
    opts = []
    for o in options[:3]:
        sim = o.get("simulation") or {}
        opts.append({
            "option_id": str(o.get("option_id") or "")[:40],
            "title": str(o.get("title") or "")[:160],
            "summary": str(o.get("summary") or "")[:400],
            "steps": [str(s.get("impact_note") or s.get("action_type") or "")[:160] for s in (o.get("steps") or [])[:6]
                      if isinstance(s, dict)],
            "het_am_quy": bool(sim.get("solves_deficit")),
            "so_du_thap_nhat_truoc": (sim.get("before") or {}).get("min_projected_wallet"),
            "so_du_thap_nhat_sau": (sim.get("after") or {}).get("min_projected_wallet"),
        })
    user_prompt = (
        f"Câu hỏi của chủ quán: {mask_pii(question)[:400]}\n\n"
        f"Hỏi đáp gần đây: {json.dumps(_recent_chat(db, merchant, user, conversation_id), ensure_ascii=False)}\n\n"
        f"Số liệu quán (JSON): {json.dumps(snapshot, ensure_ascii=False, default=str)[:9000]}\n\n"
        f"Các phương án trợ lý vừa lập, đã mô phỏng lại bằng code (JSON): {json.dumps(opts, ensure_ascii=False)}"
    )
    cfg = get_settings()
    parsed: Optional[Dict[str, Any]] = None
    if cfg.nvidia_api_key:  # mô hình mạnh (NVIDIA_MODEL = Ultra)
        msg, _ = _nvidia_chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt}],
                              temperature=0.2, max_tokens=700, timeout=30.0)
        parsed = extract_json_object((msg or {}).get("content") or "") if msg else None
    if parsed is None and cfg.gemini_api_key:
        parsed, _ = _gemini_generate_json(SYSTEM, user_prompt, temperature=0.2, thinking_level="LOW", timeout=20.0)
    if not parsed or not str(parsed.get("verdict") or "").strip():
        return {"ok": False, "reason": "Marlin chưa phản hồi, bạn vẫn có thể tự chọn phương án."}
    ids = {o["option_id"] for o in opts}
    rec = parsed.get("recommended_option_id")
    out = {
        "ok": True,
        "recommended_option_id": rec if rec in ids else None,
        "verdict": str(parsed["verdict"]).strip()[:500],
        "risks": _clean_list(parsed.get("risks"), 3),
        "check_before": _clean_list(parsed.get("check_before"), 2),
        "used_chat_context": bool(conversation_id),
    }
    write_audit_log(db, user.email, user.role, "COPILOT_ADVISOR", "/api/v1/copilot/advise", 200, merchant.id,
                    f"rec={out['recommended_option_id']}")
    return out
