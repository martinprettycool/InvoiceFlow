import pytest
from sqlalchemy import func, select

from invoiceflow.document_service import extract_document
from invoiceflow.exceptions import DocumentValidationError, ExtractorResponseError
from invoiceflow.extraction_schemas import ExtractedInvoice
from invoiceflow.models import InvoiceRecord
from invoiceflow.source_verifier import process_document
from tests.fakes import FakeExtractor


DOCUMENT = """Invoice: INV-001
Customer: Acme
Total: $1500.25
Payment status: PAID"""

EXPECTED_SUMMARY = {
    "customers_cents": {"Acme": 150025},
    "total_revenue_cents": 150025,
    "processed_count": 1,
}


@pytest.fixture
def extraction():
    return ExtractedInvoice(id="INV-001", customer="Acme", amount="1500.25", status="paid")


def assert_one_invoice(test_session_factory):
    with test_session_factory() as verification_session:
        stored = verification_session.scalars(select(InvoiceRecord)).one()
        assert stored.invoice_id == "INV-001"
        assert stored.customer == "Acme"
        assert stored.amount_cents == 150025
        assert stored.status == "paid"


def assert_no_invoices(test_session_factory):
    with test_session_factory() as verification_session:
        assert verification_session.scalar(select(func.count()).select_from(InvoiceRecord)) == 0


def test_extract_document():
    response = ExtractedInvoice(id="INV-001", customer="Acme", amount="1500.25", status="paid")
    extractor = FakeExtractor(response)
    result = extract_document("Invoice text", extractor)
    assert result == response


def test_process_document_persists_invoice_and_returns_summary(
    db_session, test_session_factory, extraction
):
    summary = process_document(db_session, DOCUMENT, FakeExtractor(extraction))

    assert_one_invoice(test_session_factory)
    assert summary == EXPECTED_SUMMARY


@pytest.mark.parametrize(
    "field, value, error, message",
    [
        ("amount", "1500.26", ExtractorResponseError, "Extracted amount does not match source total"),
        ("customer", "Globex", ExtractorResponseError, "Extracted customer does not match source customer"),
        ("id", "INV-002", ExtractorResponseError, "Extracted id does not match source id"),
        ("status", "unpaid", DocumentValidationError, "Invoice payment status must be paid"),
        ("id", None, DocumentValidationError, "Missing or empty invoice ID"),
        ("customer", None, DocumentValidationError, "Missing or empty customer"),
        ("amount", None, DocumentValidationError, "Missing invoice amount"),
        ("status", None, DocumentValidationError, "Invoice payment status must be paid"),
    ],
)
def test_process_document_rejects_incorrect_or_incomplete_extraction(
    db_session, test_session_factory, extraction, field, value, error, message
):
    data = extraction.model_dump()
    data[field] = value
    extractor = FakeExtractor(ExtractedInvoice(**data))

    with pytest.raises(error, match=message):
        process_document(db_session, DOCUMENT, extractor)

    assert_no_invoices(test_session_factory)


def test_process_document_rejects_paid_extraction_for_unpaid_source(
    db_session, test_session_factory, extraction
):
    unpaid_document = DOCUMENT.replace("PAID", "UNPAID")

    with pytest.raises(ExtractorResponseError, match="Extracted status does not match source status"):
        process_document(db_session, unpaid_document, FakeExtractor(extraction))

    assert_no_invoices(test_session_factory)


def test_process_document_counts_revenue_only_once(
    db_session, test_session_factory, extraction
):
    extractor = FakeExtractor(extraction)
    first = process_document(db_session, DOCUMENT, extractor)
    second = process_document(db_session, DOCUMENT, extractor)

    assert_one_invoice(test_session_factory)
    assert first == EXPECTED_SUMMARY
    assert second == {
        "customers_cents": {},
        "total_revenue_cents": 0,
        "processed_count": 0,
    }


def test_process_document_propagates_extractor_failure(db_session, test_session_factory):
    failure = RuntimeError("Document extraction failed")

    class FailingExtractor:
        def extract(self, text: str) -> ExtractedInvoice:
            raise failure

    with pytest.raises(RuntimeError, match="Document extraction failed") as exc_info:
        process_document(db_session, DOCUMENT, FailingExtractor())

    assert exc_info.value is failure
    assert_no_invoices(test_session_factory)


