import pytest

from invoiceflow.models import InvoiceRecord
from invoiceflow.service import invoices_match

@pytest.mark.parametrize(
    "invoice_id, customer, amount_cents, status, expected",
    [
        ("INV-001", "Acme", 150000, "paid", True),
        ("INV-002", "Acme", 150000, "paid", False),
        ("INV-001", "Globex", 150000, "paid", False),
        ("INV-001", "Acme", 300000, "paid", False),
        ("INV-001", "Acme", 150000, "pending", False),
    ]
)
def test_invoices_match(make_invoice, invoice_id, customer ,amount_cents ,status, expected):
    stored = InvoiceRecord(
    invoice_id="INV-001",
    customer="Acme",
    amount_cents=150000,
    status="paid"
    )
    incoming = make_invoice(invoice_id=invoice_id, customer=customer, amount_cents =amount_cents, status= status)

    assert invoices_match(incoming, stored) == expected

