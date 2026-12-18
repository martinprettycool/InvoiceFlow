import pytest

from invoiceflow.exceptions import DocumentValidationError
from invoiceflow.extraction_schemas import ExtractedInvoice
from invoiceflow.extraction_validator import validate_extraction
from invoiceflow.schemas import Invoice


@pytest.mark.parametrize(
    "amount, expected_cents",
    [("1380.25", 138025), ("0.01", 1), ("92233720368547758.07", 9223372036854775807)],
)
def test_validate_paid_invoice(amount, expected_cents):
    extracted = ExtractedInvoice(id="INV-001", customer="Acme", amount=amount, status="paid")
    invoice = validate_extraction(extracted)

    assert isinstance(invoice, Invoice)
    assert invoice.id == "INV-001"
    assert invoice.customer == "Acme"
    assert invoice.amount_cents == expected_cents
    assert invoice.status == "paid"


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("id", None, "Missing or empty invoice ID"),
        ("customer", None, "Missing or empty customer"),
        ("amount", None, "Missing invoice amount"),
        ("status", None, "Invoice payment status must be paid"),
        ("id", "", "Missing or empty invoice ID"),
        ("id", "  \t", "Missing or empty invoice ID"),
        ("customer", "", "Missing or empty customer"),
        ("customer", "  \t", "Missing or empty customer"),
        ("status", "unpaid", "Invoice payment status must be paid"),
    ],
)
def test_rejects_invalid_extraction_field(field, value, message):
    data = {"id": "INV-001", "customer": "Acme", "amount": "1380.25", "status": "paid"}
    data[field] = value
    extracted = ExtractedInvoice(**data)

    with pytest.raises(DocumentValidationError, match=message):
        validate_extraction(extracted)


@pytest.mark.parametrize(
    "amount",
    [
        "0", "0.00", "-100", "-0.01", "", "invalid", "NaN", "Infinity", "1e3",
        "1,500.25", " 1500 ", "+1500", "1_500", ".50", "1500.", "10.999", "1.000",
        "92233720368547758.08",
    ],
)
def test_rejects_invalid_amount(amount):
    extracted = ExtractedInvoice(id="INV-001", customer="Acme", amount=amount, status="paid")

    with pytest.raises(DocumentValidationError):
        validate_extraction(extracted)


def test_invalid_extracted_amount_preserves_conversion_error():
    extracted = ExtractedInvoice(id="INV-001", customer="Acme", amount="1.234", status="paid")
    with pytest.raises(DocumentValidationError, match="Invalid monetary format") as caught:
        validate_extraction(extracted)
    assert type(caught.value.__cause__) is ValueError
