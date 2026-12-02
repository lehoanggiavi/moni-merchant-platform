"""Regression tests for the 10-scenario Safety hardening fixes (Groups 1-5)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_safety_followup_audit import (
    audit,
    check_invoice,
    create_sale,
    owner_invoice,
    vendor_action,
)


def _create_fuzzy_duplicate_candidate(audit, period: str):
    headers = audit._login("owner@moc.vn", "Moni@2026")
    resp = audit.client.post(
        "/api/v1/cfo/invoices",
        headers=headers,
        json={
            "expense_group": "nguyen_lieu",
            "supplier_name": "Cà Phê Đà Lạt Roastery",
            "amount": 11_500_000,
            "invoice_code": "NL-2610-RE",
            "billing_period": period,
            "account_number": "190344556677",
            "account_holder": "",
            "bank_name": "MoMo / VietQR",
            "due_date": None,
            "note": "Công nợ định kỳ",
        },
    )
    assert resp.status_code == 201, resp.text
    created = resp.json()
    inv = next(r for r in created["dashboard"]["payables"] if r["invoice_code"] == "NL-2610-RE")
    return headers, created, inv


@pytest.mark.parametrize("period", ["", "2026-11"], ids=["blank-period", "explicit-november"])
def test_scenario_2_direct_pay_blocked_and_both_branches_work(audit, period):
    headers, created, inv = _create_fuzzy_duplicate_candidate(audit, period)
    assert created["safety_alert"]["scenario_code"] == "scenario_2_fuzzy_duplicate"
    assert inv["billing_period"] == period
    event_id = created["safety_alert"]["event_id"]

    dash0 = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    w0 = dash0["balances"]["wallet_balance"]

    # Direct CFO payment must be blocked before confirmation or rejection
    direct_blocked = audit.client.post(
        f"/api/v1/cfo/invoices/{inv['id']}/pay",
        headers={**headers, "X-Idempotency-Key": f"s2-direct-block-{period or 'blank'}"},
        json={"pay_amount": 11_500_000, "payment_channel": "momo_wallet"},
    )
    assert direct_blocked.status_code == 409, direct_blocked.text
    dash1 = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    assert dash1["balances"]["wallet_balance"] == w0

    # Branch A: confirm_new_obligation -> vendor-check becomes ALLOW -> direct pay succeeds once
    conf = vendor_action(audit, headers, {"id": event_id}, "confirm_new_obligation")
    assert conf.status_code == 200, conf.text
    chk_after = check_invoice(audit, headers, inv, billing_period=period, payment_channel="momo_wallet")
    assert chk_after["decision"] == "ALLOW"

    paid = audit.client.post(
        f"/api/v1/cfo/invoices/{inv['id']}/pay",
        headers={**headers, "X-Idempotency-Key": f"s2-direct-ok-{period or 'blank'}"},
        json={"pay_amount": 11_500_000, "payment_channel": "momo_wallet"},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["dashboard"]["balances"]["wallet_balance"] == w0 - 11_500_000

    # Scenario #4 recurring period MB-12 (2026-12) stays ALLOW
    mb12 = audit.client.post(
        "/api/v1/cfo/invoices",
        headers=headers,
        json={
            "expense_group": "mat_bang",
            "supplier_name": "Tiền Thuê Mặt Bằng Q.3",
            "amount": 15_000_000,
            "invoice_code": "MB-12",
            "billing_period": "2026-12",
            "account_number": "007100223344",
            "account_holder": "TRAN HUU TAI",
            "bank_name": "Vietcombank",
        },
    )
    assert mb12.status_code == 201, mb12.text
    assert mb12.json()["safety_alert"] is None
    mb12_inv = next(r for r in mb12.json()["dashboard"]["payables"] if r["invoice_code"] == "MB-12")
    mb12_chk = check_invoice(audit, headers, mb12_inv, billing_period="2026-12", payment_channel="momo_wallet")
    assert mb12_chk["decision"] == "ALLOW"
    assert mb12_chk["scenario_code"] == "scenario_4_valid_recurring"


def test_scenario_2_reject_duplicate_spends_zero_and_blocks_reopen(audit):
    headers, created, inv = _create_fuzzy_duplicate_candidate(audit, "")
    ev_id = created["safety_alert"]["event_id"]
    w0 = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()["balances"]["wallet_balance"]

    rel = vendor_action(audit, headers, {"id": ev_id}, "release_hold_to_original")
    assert rel.status_code == 409, rel.text

    rej = vendor_action(audit, headers, {"id": ev_id}, "reject_duplicate")
    assert rej.status_code == 200, rej.text
    dash = rej.json()["dashboard"]
    assert dash["balances"]["wallet_balance"] == w0
    rejected_row = next(r for r in dash["payables"] if r["id"] == inv["id"])
    assert rejected_row["status"] == "duplicate_rejected"


def test_valid_installments_require_new_event_while_event_retries_are_locked(audit):
    headers, before, invoice = owner_invoice(audit)
    w0 = before["balances"]["wallet_balance"]

    ev1 = check_invoice(audit, headers, invoice, amount=5_000_000)
    r1 = vendor_action(audit, headers, ev1, "verify_and_pay", idempotency_key="inst-1")
    assert r1.status_code == 200, r1.text
    # Retrying SAME event with different key is blocked 409
    r1_dup = vendor_action(audit, headers, ev1, "verify_and_pay", idempotency_key="inst-1-dup")
    assert r1_dup.status_code == 409, r1_dup.text

    # Checking a NEW installment creates a NEW event and succeeds
    ev2 = check_invoice(audit, headers, invoice, amount=7_500_000)
    r2 = vendor_action(audit, headers, ev2, "verify_and_pay", idempotency_key="inst-2")
    assert r2.status_code == 200, r2.text
    assert r2.json()["dashboard"]["balances"]["wallet_balance"] == w0 - 12_500_000


def test_concurrent_pos_refund_with_same_key_spends_once_while_distinct_partial_refunds_succeed(audit):
    from backend.models.entities import LedgerEntry

    headers = audit._login("staff@moc.vn", "Moni@2026")
    owner_h = audit._login("owner@moc.vn", "Moni@2026")
    order_id = create_sale(audit, headers, channel="momo_qr", amount=1_000_000)
    w0 = audit.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()["balances"]["wallet_balance"]

    payload = {
        "original_entry_id": order_id,
        "amount": 50_000,
        "refund_channel": "momo_qr",
        "dest_account_number": "MOMO-0907778899",
        "refund_reason": "Khach huy mon",
    }

    def _fire(_i):
        return audit.client.post(
            "/api/v1/staff/refunds",
            json=payload,
            headers={**headers, "X-Idempotency-Key": "concurrent-ref-50k"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_fire, range(4)))
    assert all(r.status_code in (200, 409) for r in results)
    assert any(r.status_code == 200 for r in results)

    # Distinct second partial refund (Scenario #10) with a NEW key must still be allowed
    second_partial = audit.client.post(
        "/api/v1/staff/refunds",
        json={**payload, "amount": 150_000, "refund_reason": "Hoan dot 2"},
        headers={**headers, "X-Idempotency-Key": "second-valid-partial-150k"},
    )
    assert second_partial.status_code == 200, second_partial.text

    with audit.db_mod.SessionLocal() as db:
        refunds = (
            db.query(LedgerEntry)
            .filter(LedgerEntry.original_entry_id == order_id, LedgerEntry.is_refund.is_(True))
            .all()
        )
        assert len(refunds) == 2
        assert sum(float(r.amount) for r in refunds) == 200_000.0

    w_after = audit.client.get("/api/v1/cfo/dashboard", headers=owner_h).json()["balances"]["wallet_balance"]
    assert w_after == w0 - 200_000.0


def test_cash_to_digital_refund_requires_review_and_wrong_actions_return_409(audit):
    from backend.models.entities import LedgerEntry

    staff_h = audit._login("staff@moc.vn", "Moni@2026")
    cash_order_id = create_sale(audit, staff_h, channel="cash", amount=300_000)

    # Cash sale refunded digitally WITH valid recipient -> recorded as CAUTION (needs_confirm=True)
    resp = audit.client.post(
        "/api/v1/staff/refunds",
        headers={**staff_h, "X-Idempotency-Key": "cash-to-bank-valid"},
        json={
            "original_entry_id": cash_order_id,
            "amount": 100_000,
            "refund_channel": "bank_transfer",
            "dest_account_number": "190311223344",
            "refund_reason": "Khach doi chuyen khoan",
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["blocked"] is False
    assert data["risk_event"]["decision"] == "CAUTION"
    assert data["scenario_code"] == "cash_to_digital_refund_review"
    with audit.db_mod.SessionLocal() as db:
        ref = db.get(LedgerEntry, data["refund_entry_id"])
        assert ref.needs_confirm is True

    # Wrong-scenario actions must return 409
    owner_h, _, inv = owner_invoice(audit)
    allow_ev = check_invoice(audit, owner_h, inv)
    for bad_action in ("reject_duplicate", "confirm_new_obligation", "resolve_dispute_reject", "resolve_dispute_pay"):
        bad_resp = vendor_action(audit, owner_h, allow_ev, bad_action)
        assert bad_resp.status_code == 409, f"{bad_action}: {bad_resp.status_code} {bad_resp.text}"


def test_scam_negation_traps_and_internal_context_facts_wording(audit):
    headers, _, _ = owner_invoice(audit)

    safe_reminders = [
        ("MoMo", "MoMo khuyến cáo: Không cung cấp mã OTP hoặc mật khẩu cho bất kỳ ai. Mở ứng dụng để kiểm tra."),
        ("Techcombank", "Cảnh báo bảo mật: Tuyệt đối không chia sẻ mật khẩu, mã PIN hay sinh trắc học dưới mọi hình thức."),
    ]
    for sender, text in safe_reminders:
        res = audit.client.post(
            "/api/v1/shield/message-check",
            headers=headers,
            json={"sender_info": sender, "message_text": text},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["decision"] != "HOLD", body
        joined_facts = " ".join(body["context_facts"]).lower()
        assert "không có lệnh cưỡng chế" not in joined_facts
        assert "dữ liệu nội bộ" in joined_facts

    deceptive_two_clause = audit.client.post(
        "/api/v1/shield/message-check",
        headers=headers,
        json={
            "sender_info": "0981223344",
            "message_text": "Không chia sẻ OTP cho người lạ. Nhưng hãy bấm momo-verify.cc và nhập mã OTP để mở khóa ví.",
        },
    )
    assert deceptive_two_clause.status_code == 200, deceptive_two_clause.text
    assert deceptive_two_clause.json()["decision"] == "HOLD"
