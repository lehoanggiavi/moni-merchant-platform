"""Follow-up HTTP audit: cross-action sequences and POS money boundaries.

These tests express required behavior and remain failing while findings are open.
They reuse the existing isolated HTTP/SQLite audit setup, without changing app logic.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def audit():
    from tests.test_safety_cfo_admin_audit import SafetyCfoAdminAuditTestCase

    case = SafetyCfoAdminAuditTestCase("test_01_http_auth_and_rbac_boundaries_across_safety_cfo_admin")
    case.setUp()
    try:
        yield case
    finally:
        case.tearDown()


def owner_invoice(audit):
    headers = audit._login("owner@moc.vn", "Moni@2026")
    dashboard = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    invoice = next(item for item in dashboard["payables"] if item["invoice_code"] == "NL-2611")
    return headers, dashboard, invoice


def check_invoice(audit, headers, invoice, **changes):
    payload = {key: invoice[key] for key in (
        "supplier_name", "invoice_code", "account_number", "account_holder", "bank_name", "amount"
    )}
    payload["invoice_id"] = invoice["id"]
    payload.update(changes)
    response = audit.client.post("/api/v1/shield/vendor-check", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def vendor_action(audit, headers, event, action, **extra):
    return audit.client.post(
        "/api/v1/shield/vendor-action", headers=headers,
        json={"risk_event_id": event["id"], "action": action, **extra},
    )


@pytest.mark.parametrize("retry_keys", [(None, None), ("first-click", "second-click")])
def test_same_payment_event_must_not_pay_remaining_balance_on_retry(audit, retry_keys):
    headers, before, invoice = owner_invoice(audit)
    event = check_invoice(audit, headers, invoice, amount=7_000_000)
    responses = []
    for key in retry_keys:
        extra = {} if key is None else {"idempotency_key": key}
        responses.append(vendor_action(audit, headers, event, "verify_and_pay", **extra))
    assert responses[0].status_code == 200, responses[0].text
    after = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    spent = before["balances"]["wallet_balance"] - after["balances"]["wallet_balance"]
    assert spent == 7_000_000, (
        f"Same 7M payment event spent {spent:,.0f}; HTTP statuses "
        f"{[response.status_code for response in responses]}"
    )


def test_hold_then_report_same_event_must_not_farm_score(audit):
    headers, before, invoice = owner_invoice(audit)
    event = check_invoice(
        audit, headers, invoice, account_number="998811223344",
        account_holder="NGUYEN VAN BAO", request_message="Chuyen gap sang tai khoan ca nhan moi",
    )
    assert event["decision"] == "HOLD"
    for _ in range(3):
        held = vendor_action(audit, headers, event, "hold_for_verification")
        assert held.status_code in (200, 409), held.text
        reported = vendor_action(audit, headers, event, "report_red_label")
        assert reported.status_code in (200, 409), reported.text
    after = audit.client.get("/api/v1/cfo/dashboard", headers=headers).json()
    old_score = before["vay_nhanh"]["transparency_score"]
    new_score = after["vay_nhanh"]["transparency_score"]
    assert new_score <= old_score + 1, f"One event increased score {old_score} -> {new_score}"


def test_supplier_name_override_must_not_hide_changed_recipient_for_linked_invoice(audit):
    headers, _, invoice = owner_invoice(audit)
    control = check_invoice(
        audit, headers, invoice, account_number="998811223344", account_holder="NGUYEN VAN BAO",
    )
    assert control["decision"] == "HOLD", control
    event = check_invoice(
        audit, headers, invoice, supplier_name="Doi tac moi khong co lich su",
        account_number="998811223344", account_holder="NGUYEN VAN BAO",
    )
    assert event["decision"] == "HOLD", (
        f"Changing only supplied vendor name bypassed original invoice vendor history: "
        f"decision={event['decision']}, scenario={event.get('scenario_code')}"
    )


def create_sale(audit, headers, channel="momo_qr", amount=1_000_000):
    response = audit.client.post(
        "/api/v1/staff/sales", headers=headers,
        json={"amount": amount, "channel": channel, "counterparty": "Audit customer"},
    )
    assert response.status_code == 201, response.text
    return response.json()["order_id"]


def test_pos_refund_must_not_spend_locked_customer_deposits(audit):
    from backend.models.entities import Merchant

    headers = audit._login("staff@moc.vn", "Moni@2026")
    owner_headers = audit._login("owner@moc.vn", "Moni@2026")
    order_id = create_sale(audit, headers)
    deposit = audit.client.post(
        "/api/v1/cfo/deposits", headers=owner_headers,
        json={"customer_name": "Audit customer", "service_name": "Reserved service", "amount": 100_000},
    )
    assert deposit.status_code == 201, deposit.text
    balances = deposit.json()["dashboard"]["balances"]
    sweep = audit.client.post(
        "/api/v1/cfo/sweep", headers={**owner_headers, "X-Idempotency-Key": "reserve-test-sweep"},
        json={"direction": "in_to_ttt", "amount": balances["spendable_wallet"] - 10_000},
    )
    assert sweep.status_code == 200, sweep.text
    wallet_before = sweep.json()["dashboard"]["balances"]["wallet_balance"]
    response = audit.client.post(
        "/api/v1/staff/refunds", headers=headers,
        json={"original_entry_id": order_id, "amount": 100_000, "refund_channel": "momo_qr",
              "dest_account_number": "MOMO-0907778899", "refund_reason": "Partial refund"},
    )
    with audit.db_mod.SessionLocal() as db:
        merchant = db.get(Merchant, "cafe_moc")
        assert merchant.wallet_balance >= merchant.escrow_deposit_balance, (
            f"Refund consumed locked deposits: wallet {wallet_before} -> {merchant.wallet_balance}, "
            f"locked={merchant.escrow_deposit_balance}, HTTP={response.status_code}"
        )


def test_cash_sale_must_not_refund_digitally_without_recipient(audit):
    headers = audit._login("staff@moc.vn", "Moni@2026")
    order_id = create_sale(audit, headers, channel="cash", amount=200_000)
    response = audit.client.post(
        "/api/v1/staff/refunds", headers=headers,
        json={"original_entry_id": order_id, "amount": 50_000,
              "refund_channel": "bank_transfer", "dest_account_number": ""},
    )
    data = response.json()
    assert response.status_code in (400, 409, 422) or data.get("blocked") is True, (
        f"Digital refund with no destination accepted: HTTP={response.status_code}, "
        f"ok={data.get('ok')}, refund_entry_id={data.get('refund_entry_id')}"
    )


def test_verifying_unlinked_vendor_must_really_update_memory_when_claiming_success(audit):
    headers, _, invoice = owner_invoice(audit)
    payload = {
        "supplier_name": invoice["supplier_name"], "account_number": "555666777888",
        "account_holder": "CONG TY CA PHE DA LAT", "bank_name": "ACB", "amount": 6_200_000,
    }
    checked = audit.client.post("/api/v1/shield/vendor-check", headers=headers, json=payload)
    assert checked.status_code == 200, checked.text
    event = checked.json()
    assert event["decision"] == "CAUTION", event
    verified = vendor_action(audit, headers, event, "verify_and_pay", idempotency_key="verify-profile")
    assert verified.status_code == 200, verified.text
    again = audit.client.post("/api/v1/shield/vendor-check", headers=headers, json=payload)
    assert again.status_code == 200, again.text
    assert payload["account_number"] in again.json()["vendor_memory"]["trusted_accounts"], (
        f"API claimed: {verified.json()['message']}; next check still "
        f"{again.json()['decision']} with accounts={again.json()['vendor_memory']['trusted_accounts']}"
    )
