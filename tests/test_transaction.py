import pytest

from sqlalchemy import select, func

from invoiceflow import service
from invoiceflow.models import InvoiceRecord


def test_batch_rolls_back_on_summary_failure(db_session, test_session_factory, make_invoice, monkeypatch):

    first_invoice = make_invoice()
    second_invoice = make_invoice(invoice_id = "INV-002", customer = "Initech", amount_cents = 80000)
    
    def failing_summary(invoices):
        assert len(invoices) == 2
        raise RuntimeError("Simulated summary failure")
    monkeypatch.setattr(service, "summarize_invoices", failing_summary)

    with pytest.raises(RuntimeError, match = "Simulated summary failure"):
        service.process_batch(db_session, [first_invoice, second_invoice])



    with test_session_factory() as verification_session:
        stmt = select(func.count()).select_from(InvoiceRecord)
        count = verification_session.scalar(stmt)
    assert count == 0


def test_missing_stored_invoices_rolls_back(db_session, test_session_factory, make_invoice, monkeypatch):
    original = make_invoice(invoice_id="INV-001", amount_cents=150000)
    new_invoice = make_invoice(invoice_id="INV-002", amount_cents=80000)

    service.process_batch(db_session, [original])

    def failing_repository(session, invoice_ids):
        assert invoice_ids == {"INV-001"}
        return []

    monkeypatch.setattr(service, "get_invoices_by_ids", failing_repository)
    with pytest.raises(RuntimeError, match="Retrieved invoice IDs do not match skipped invoice IDs"):
        service.process_batch(db_session, [original, new_invoice])

    with test_session_factory() as verification_session:
        stored = verification_session.scalars(select(InvoiceRecord)).one()
        assert stored.invoice_id == original["id"]
        assert stored.customer == original["customer"]
        assert stored.amount_cents == original["amount_cents"]
        assert stored.status == original["status"]