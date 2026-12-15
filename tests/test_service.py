import pytest

from invoiceflow.models import InvoiceRecord
from invoiceflow.service import invoices_match

@pytest.mark.parametrize(
    "invoice_id, customer, amount, status, expected",
    [
        ("INV-001", "Acme", 1500, "paid", True),
        ("INV-002", "Acme", 1500, "paid", False),
        ("INV-001", "Globex", 1500, "paid", False),
        ("INV-001", "Acme", 3000, "paid", False),
        ("INV-001", "Acme", 1500, "pending", False),
    ]
)
def test_invoices_match(make_invoice, invoice_id, customer ,amount ,status, expected):
    stored = InvoiceRecord(
    invoice_id="INV-001",
    customer="Acme",
    amount=1500,
    status="paid"
    )
    incoming = make_invoice(invoice_id=invoice_id, customer=customer, amount =amount, status= status)

    assert invoices_match(incoming, stored) == expected

