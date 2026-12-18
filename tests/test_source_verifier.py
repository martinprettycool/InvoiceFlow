import pytest

from invoiceflow.exceptions import DocumentValidationError, ExtractorResponseError
from invoiceflow.schemas import Invoice
from invoiceflow.source_verifier import (
    extract_source_field,
    verify_amount,
    verify_customer,
    verify_id,
    verify_source,
    verify_status,
)


@pytest.fixture
def invoice():
    return Invoice(id="INV-001", customer="Acme", amount_cents=138025, status="paid")


def test_extract_source_field_strips_whitespace_and_preserves_embedded_colons():
    text = "Invoice: INV-001\nCustomer:  Acme: West  \nTotal: $1380.25"
    assert extract_source_field(text, "Customer") == "Acme: West"


@pytest.mark.parametrize(
    "text",
    [
        "Invoice: INV-001",
        "Customer",
        "Customer: Acme\nCustomer: Other",
        "Customer: Acme\nCustomer: Acme",
    ],
    ids=["missing", "no-separator", "different-duplicates", "identical-duplicates"],
)
def test_extract_source_field_requires_one_occurrence(text):
    with pytest.raises(DocumentValidationError, match="Missing or ambiguous field: Customer"):
        extract_source_field(text, "Customer")


@pytest.mark.parametrize("text", ["Customer:", "Customer:  \t"])
def test_extract_source_field_rejects_empty_value(text):
    with pytest.raises(DocumentValidationError, match="Empty field: Customer"):
        extract_source_field(text, "Customer")


@pytest.mark.parametrize(
    "label", ["customer", "Customer ID", "Billing Customer", " Customer", "Customer "]
)
def test_extract_source_field_requires_exact_label(label):
    with pytest.raises(DocumentValidationError, match="Missing or ambiguous field: Customer"):
        extract_source_field(f"{label}: Acme", "Customer")


@pytest.mark.parametrize("total", ["$1380.25", " $1380.25 "])
def test_verify_amount_matches_cents(invoice, total):
    verify_amount(f"Total: {total}", invoice)


@pytest.mark.parametrize(
    "total, message",
    [
        ("1380.25", "Missing currency symbol"),
        ("$1380.250", "Invalid monetary format"),
        ("$92233720368547758.08", "Amount exceeds maximum allowed value"),
    ],
)
def test_verify_amount_rejects_invalid_total(invoice, total, message):
    with pytest.raises(DocumentValidationError, match=message) as caught:
        verify_amount(f"Total: {total}", invoice)
    if total.startswith("$"):
        assert type(caught.value.__cause__) is ValueError


def test_verify_amount_rejects_mismatch(invoice):
    with pytest.raises(ExtractorResponseError, match="Extracted amount does not match source total"):
        verify_amount("Total: $1380.26", invoice)


def test_verify_id_accepts_match(invoice):
    verify_id("Invoice: INV-001", invoice)


@pytest.mark.parametrize("source_id", ["INV-002", "inv-001"])
def test_verify_id_rejects_mismatch(invoice, source_id):
    with pytest.raises(ExtractorResponseError, match="Extracted id does not match source id"):
        verify_id(f"Invoice: {source_id}", invoice)


def test_verify_customer_accepts_match(invoice):
    verify_customer("Customer: Acme", invoice)


@pytest.mark.parametrize("customer", ["Other", "ACME"])
def test_verify_customer_rejects_mismatch(invoice, customer):
    with pytest.raises(ExtractorResponseError, match="Extracted customer does not match source customer"):
        verify_customer(f"Customer: {customer}", invoice)


@pytest.mark.parametrize("status", ["paid", "PAID", "PaId"])
def test_verify_status_ignores_source_case(invoice, status):
    verify_status(f"Payment status: {status}", invoice)


def test_verify_status_rejects_unpaid_for_paid_invoice(invoice):
    with pytest.raises(ExtractorResponseError, match="Extracted status does not match source status"):
        verify_status("Payment status: UNPAID", invoice)


SOURCE = """Invoice: INV-001
Customer: Acme
Total: $1380.25
Payment status: PAID"""


def test_verify_source_accepts_matching_invoice(invoice):
    verify_source(SOURCE, invoice)


@pytest.mark.parametrize(
    "original, replacement, message",
    [
        ("INV-001", "INV-002", "id does not match source id"),
        ("Acme", "Other", "customer does not match source customer"),
        ("$1380.25", "$1380.24", "amount does not match source total"),
        ("PAID", "UNPAID", "does not match source"),
    ],
)
def test_verify_source_rejects_one_mismatch(invoice, original, replacement, message):
    with pytest.raises(ExtractorResponseError, match=message):
        verify_source(SOURCE.replace(original, replacement), invoice)
