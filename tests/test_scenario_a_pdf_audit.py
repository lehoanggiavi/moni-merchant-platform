"""PDF section 2.2 A: preserve fuzzy-duplicate review through invoice payment."""
import pytest

from tests.test_safety_followup_audit import audit


@pytest.mark.parametrize("period", ["", "2026-11"], ids=["blank-period", "explicit-november"])
def test_pdf_scenario_a_requires_duplicate_decision_before_payment(audit, period):
    headers = audit._login("owner@moc.vn", "Moni@2026")
    response = audit.client.post(
        "/api/v1/cfo/invoices", headers=headers,
        json={
            "expense_group": "nguyen_lieu", "supplier_name": "Cà Phê Đà Lạt Roastery",
            "amount": 11_500_000, "invoice_code": "NL-2610-RE", "billing_period": period,
            "account_number": "190344556677", "account_holder": "",
            "bank_name": "MoMo / VietQR", "due_date": None, "note": "Công nợ định kỳ",
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    invoice = next(row for row in created["dashboard"]["payables"] if row["invoice_code"] == "NL-2610-RE")
    assert (created.get("safety_alert") or {}).get("scenario_code") == "scenario_2_fuzzy_duplicate", (
        f"PDF permits period={period!r}; persisted period={invoice['billing_period']!r}, "
        f"safety_alert={created.get('safety_alert')}"
    )
    payload = {key: invoice[key] for key in (
        "supplier_name", "invoice_code", "billing_period", "account_number",
        "account_holder", "bank_name", "amount",
    )}
    payload.update(invoice_id=invoice["id"], payment_channel="momo_wallet", request_message="")
    checked = audit.client.post("/api/v1/shield/vendor-check", headers=headers, json=payload)
    assert checked.status_code == 200, checked.text
    event = checked.json()
    assert event["decision"] == "CAUTION" and event["scenario_code"] == "scenario_2_fuzzy_duplicate", (
        f"Opening an invoice with pending duplicate warning became {event['decision']}, "
        f"scenario={event['scenario_code']}"
    )
    assert event["can_reject_duplicate"] and event["can_confirm_new_obligation"], event
    assert not event["can_verify_and_pay"], event
