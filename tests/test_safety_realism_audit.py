"""Realistic safety boundaries; HTTP requests use the existing isolated audit DB."""
from tests.test_safety_followup_audit import (
    audit, check_invoice, create_sale, owner_invoice, vendor_action,
)


def test_reject_duplicate_cannot_cancel_an_unrelated_valid_obligation(audit):
    headers, before, invoice = owner_invoice(audit)
    event = check_invoice(audit, headers, invoice)
    assert event.get("can_reject_duplicate") is False, event
    response = vendor_action(audit, headers, event, "reject_duplicate")
    after = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    assert after["formula"]["total_pending_payables"] == before["formula"]["total_pending_payables"], (
        f"An unavailable reject-duplicate action removed a valid obligation; HTTP={response.status_code}, "
        f"pending {before['formula']['total_pending_payables']} -> {after['formula']['total_pending_payables']}"
    )


def test_old_dispute_action_cannot_release_a_new_recipient_verification_hold(audit):
    headers, _, invoice = owner_invoice(audit)
    dispute = check_invoice(audit, headers, invoice, amount=invoice["amount"] + 2_500_000)
    assert dispute["scenario_code"] == "scenario_7_over_invoiced_dispute", dispute
    held = check_invoice(
        audit, headers, invoice, account_number="998811223344", account_holder="NGUYEN VAN BAO",
    )
    assert held["decision"] == "HOLD", held
    before = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    response = vendor_action(audit, headers, dispute, "resolve_dispute_pay")
    after = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    current = next(row for row in after["payables"] if row["id"] == invoice["id"])
    assert (after["balances"]["wallet_balance"], current["status"]) == (
        before["balances"]["wallet_balance"], "on_hold_verification",
    ), f"Stale dispute action spent money or removed hold: HTTP={response.status_code}, invoice={current}"


def test_retry_same_refund_with_same_idempotency_header_spends_once(audit):
    headers = audit._login("staff@moc.vn", "Moni@2026")
    order_id = create_sale(audit, headers, channel="cash", amount=200_000)
    payload = {"original_entry_id": order_id, "amount": 50_000, "refund_channel": "cash"}
    for _ in range(2):
        response = audit.client.post(
            "/api/v1/staff/refunds", json=payload,
            headers={**headers, "X-Idempotency-Key": "one-refund-after-timeout"},
        )
        assert response.status_code == 200, response.text
    from backend.models.entities import LedgerEntry
    with audit.db_mod.SessionLocal() as db:
        refunds = db.query(LedgerEntry).filter(
            LedgerEntry.original_entry_id == order_id, LedgerEntry.is_refund.is_(True),
        ).all()
        total = sum(row.amount for row in refunds)
    assert total == 50_000, f"Retry with the same key refunded {total} instead of 50000"


def test_legitimate_security_reminder_is_not_an_otp_request(audit):
    headers, _, _ = owner_invoice(audit)
    response = audit.client.post(
        "/api/v1/shield/message-check", headers=headers,
        json={"sender_info": "MoMo", "message_text":
              "MoMo khuyến cáo: Không cung cấp mã OTP hoặc mật khẩu cho bất kỳ ai. Mở ứng dụng để kiểm tra."},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["decision"] != "HOLD", (
        f"A warning NOT to disclose OTP was labeled scam: {data['decision']}, reasons={data['reasons']}"
    )
