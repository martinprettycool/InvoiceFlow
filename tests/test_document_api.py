import json

import httpx2
import pytest
from google.genai.errors import ServerError
from sqlalchemy import select

from invoiceflow.models import InvoiceRecord


URL = "/documents/process"
DOCUMENT = """Invoice: INV-001
Customer: Acme
Total: $1500.25
Payment status: PAID"""
EXTRACTION = {"id": "INV-001", "customer": "Acme", "amount": "1500.25", "status": "paid"}
SUMMARY = {"customers_cents": {"Acme": 150025}, "total_revenue_cents": 150025, "processed_count": 1}


@pytest.fixture
def generate_content(gemini_client):
    generate = gemini_client.models.generate_content
    generate.return_value.text = json.dumps(EXTRACTION)
    return generate


def assert_original_invoice(db_session):
    stored = db_session.scalars(select(InvoiceRecord)).one()
    assert stored.invoice_id == "INV-001"
    assert stored.customer == "Acme"
    assert stored.amount_cents == 150025
    assert stored.status == "paid"


def assert_no_invoices(db_session):
    assert db_session.scalars(select(InvoiceRecord)).all() == []


def test_process_and_repeat_document(client, generate_content, db_session):
    first = client.post(URL, json={"text": DOCUMENT})
    assert first.status_code == 200
    assert first.json() == SUMMARY
    assert generate_content.call_args.kwargs["contents"] == DOCUMENT

    repeat = client.post(URL, json={"text": DOCUMENT})
    assert repeat.status_code == 200
    assert repeat.json() == {"customers_cents": {}, "total_revenue_cents": 0, "processed_count": 0}
    assert_original_invoice(db_session)


def test_conflict_preserves_original_invoice(client, generate_content, db_session):
    first = client.post(URL, json={"text": DOCUMENT})
    assert first.status_code == 200
    generate_content.return_value.text = json.dumps({**EXTRACTION, "amount": "2000"})
    response = client.post(URL, json={"text": DOCUMENT.replace("1500.25", "2000")})
    assert response.status_code == 409
    assert response.json() == {"detail": "Invoice conflicts with an existing invoice"}
    assert_original_invoice(db_session)


@pytest.mark.parametrize("payload", [{}, {"text": ""}, {"text": None}, {"text": 123}])
def test_invalid_request_skips_extraction(client, generate_content, db_session, payload):
    response = client.post(URL, json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]
    generate_content.assert_not_called()
    assert_no_invoices(db_session)


@pytest.mark.parametrize(
    "text, changes",
    [
        (DOCUMENT.replace("Invoice: INV-001", ""), {}),
        (DOCUMENT + "\nCustomer: Acme", {}),
        (DOCUMENT.replace("Acme", " "), {}),
        (DOCUMENT.replace("$", ""), {}),
        (DOCUMENT.replace("$1500.25", "$1.234"), {}),
        (DOCUMENT.replace("PAID", "UNKNOWN"), {}),
        (DOCUMENT.replace("PAID", "UNPAID"), {"status": "unpaid"}),
        (DOCUMENT.replace("1500.25", "0"), {"amount": "0"}),
        (DOCUMENT, {"customer": None}),
        (DOCUMENT, {"amount": "bad amount"}),
    ],
)
def test_invalid_or_ineligible_document(client, generate_content, db_session, text, changes):
    generate_content.return_value.text = json.dumps({**EXTRACTION, **changes})
    response = client.post(URL, json={"text": text})
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Document must contain one complete, paid invoice with a positive total"
    }
    assert_no_invoices(db_session)


@pytest.mark.parametrize(
    "text, changes",
    [
        (DOCUMENT, {"id": "INV-002"}),
        (DOCUMENT, {"customer": "Globex"}),
        (DOCUMENT, {"amount": "1500.26"}),
        (DOCUMENT.replace("PAID", "UNPAID"), {}),
    ],
)
def test_extraction_contradicts_source(client, generate_content, db_session, text, changes):
    generate_content.return_value.text = json.dumps({**EXTRACTION, **changes})
    response = client.post(URL, json={"text": text})
    assert response.status_code == 502
    assert response.json() == {"detail": "Extraction service returned invalid invoice data"}
    assert_no_invoices(db_session)


@pytest.mark.parametrize(
    "output", [None, "", " ", "private provider message", "{}", json.dumps({**EXTRACTION, "amount": 42})]
)
def test_invalid_provider_response(client, generate_content, db_session, output):
    generate_content.return_value.text = output
    response = client.post(URL, json={"text": DOCUMENT})
    assert response.status_code == 502
    assert response.json() == {"detail": "Extraction service returned invalid invoice data"}
    assert_no_invoices(db_session)


@pytest.mark.parametrize("error", [
    ServerError(503, {"message": "private provider error"}),
    httpx2.ReadTimeout("private connection details"),
])
def test_unavailable_provider(client, generate_content, db_session, error):
    generate_content.side_effect = error
    response = client.post(URL, json={"text": DOCUMENT})
    assert response.status_code == 503
    assert response.json() == {"detail": "Extraction service temporarily unavailable"}
    assert_no_invoices(db_session)


@pytest.mark.parametrize("error", [ValueError("unexpected value"), RuntimeError("internal failure")])
def test_unexpected_error_propagates(client, generate_content, db_session, error):
    generate_content.side_effect = error
    with pytest.raises(type(error)) as caught:
        client.post(URL, json={"text": DOCUMENT})
    assert caught.value is error
    assert_no_invoices(db_session)
