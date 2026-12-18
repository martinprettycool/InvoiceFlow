import pytest
from pydantic import ValidationError

from invoiceflow.extraction_schemas import ExtractedInvoice


def test_complete_extraction():
    invoice = ExtractedInvoice(id="INV-001", customer="Acme", amount="1500", status="paid")
    assert invoice.id == "INV-001"
    assert invoice.customer == "Acme"
    assert invoice.amount == "1500"
    assert invoice.status == "paid"


def test_all_fields_explicitly_none():
    invoice = ExtractedInvoice(id=None, customer=None, amount=None, status=None)
    assert invoice.model_dump() == {"id": None, "customer": None, "amount": None, "status": None}


@pytest.mark.parametrize("field", ["id", "customer", "amount", "status"])
def test_omitted_field_is_required(field):
    data = {"id": "INV-001", "customer": "Acme", "amount": "1500", "status": "paid"}
    del data[field]

    with pytest.raises(ValidationError) as exc_info:
        ExtractedInvoice(**data)

    error, = exc_info.value.errors()
    assert error["loc"] == (field,)
    assert error["type"] == "missing"


@pytest.mark.parametrize("status", ["paid", "unpaid"])
def test_valid_status(status):
    invoice = ExtractedInvoice(id=None, customer=None, amount=None, status=status)
    assert invoice.status == status


@pytest.mark.parametrize("status", ["pending", "PAID", "probably_paid"])
def test_rejects_unsupported_status(status):
    with pytest.raises(ValidationError):
        ExtractedInvoice(id=None, customer=None, amount=None, status=status)


@pytest.mark.parametrize("amount", [1500, 1500.0, True])
def test_rejects_non_string_amount(amount):
    with pytest.raises(ValidationError):
        ExtractedInvoice(id=None, customer=None, amount=amount, status=None)
