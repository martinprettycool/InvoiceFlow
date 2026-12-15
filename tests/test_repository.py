from invoiceflow.repository import (
    insert_invoices,
    get_invoices_by_ids,
)
import pytest

def test_get_invoices_by_ids(db_session, make_invoice):
    invoice_a = make_invoice(invoice_id="INV-001")
    invoice_b = make_invoice(invoice_id="INV-002")
    invoice_c = make_invoice(invoice_id="INV-003")
    with db_session.begin():
        insert_invoices(db_session, [invoice_a, invoice_b, invoice_c])

    ids = set()
    ids.add("INV-001")
    ids.add("INV-002")

    result = get_invoices_by_ids(db_session, ids)
    retrived_ids = {invoice.invoice_id for invoice in result}

    assert len(result) == 2
    assert retrived_ids == ids

@pytest.mark.parametrize(
    "requested_ids, expected_ids",
    [
        ({"INV-001", "INV-002"}, {"INV-001", "INV-002"}),
        ({"INV-001", "INV-023"}, {"INV-001"} ),
        ({"INV-999", "INV-998"}, set()),
        (set(), set())
    ]
)
def test_get_invoices_by_ids(db_session, make_invoice, requested_ids, expected_ids):
    invoice_a = make_invoice(invoice_id="INV-001")
    invoice_b = make_invoice(invoice_id="INV-002")
    invoice_c = make_invoice(invoice_id="INV-003")

    with db_session.begin():
        insert_invoices(db_session, [invoice_a, invoice_b, invoice_c])

    result = get_invoices_by_ids(db_session, requested_ids)
    retrived_ids = {invoice.invoice_id for invoice in result}
    assert retrived_ids == expected_ids
    assert len(result) == len(expected_ids)