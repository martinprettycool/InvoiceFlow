import pytest

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from invoiceflow.models import InvoiceRecord


def test_database_rejects_negative_amount(
    db_session,
    test_session_factory
):
    invoice = InvoiceRecord(
        invoice_id="INV-001",
        customer="Acme",    
        amount=-1500,
        status="paid"
    )

    with pytest.raises(IntegrityError) as exc_info:
        with db_session.begin():
            db_session.add(invoice)
            db_session.flush()

    with test_session_factory() as verification_session:
        stmt = select(func.count()).select_from(InvoiceRecord)
        count = verification_session.scalar(stmt)

    assert count == 0
    assert exc_info.value.orig.sqlstate == "23514"


@pytest.mark.parametrize(
    "amount, status, expected_constraint",
    [
        (-1500, "paid", "ck_invoices_amount_positive"),
        (0, "paid", "ck_invoices_amount_positive"),
        (1500, "pending", "ck_invoices_status_paid")
    ]
)
def test_database_rejects_invalid_invoices(db_session, test_session_factory, amount, status, expected_constraint):
    # Arrange: create InvoiceRecord
    invoice = InvoiceRecord(
        invoice_id = "INV-001",
        customer = "Acme",
        amount = amount,
        status = status
    )
    with pytest.raises(IntegrityError) as exc_info:
        with db_session.begin():
            db_session.add(invoice)
            db_session.flush()

    assert exc_info.value.orig.sqlstate == "23514"
    assert (
        exc_info.value.orig.diag.constraint_name
        == expected_constraint
    )

    with test_session_factory() as verification_session:
        stmt = select(func.count()).select_from(InvoiceRecord)
        count = verification_session.scalar(stmt)
    assert count == 0


def test_database_rejects_duplicate_invoice_id(db_session, test_session_factory):

    invoice = InvoiceRecord(
        invoice_id = "INV-001",
        customer = "Acme",
        amount = 1500,
        status = "paid"
    )
    second_invoice = InvoiceRecord(
        invoice_id = "INV-001",
        customer = "Acme",
        amount = 3000,
        status = "paid"
    )
    with db_session.begin():
        db_session.add(invoice)
    
    with pytest.raises(IntegrityError) as exc_info:
        with db_session.begin():
                db_session.add(second_invoice)
                db_session.flush()

    assert exc_info.value.orig.sqlstate == "23505"

    with test_session_factory() as verification_session:
        stored = verification_session.scalars(select(InvoiceRecord)).one()

    assert stored.invoice_id == "INV-001"
    assert stored.customer == "Acme"
    assert stored.amount == 1500
    assert stored.status == "paid"

def test_customer_not_null_constraint(db_session):
    invoice = InvoiceRecord(invoice_id="INV-001", customer=None, amount=1500, status="paid")
    with pytest.raises(IntegrityError) as exc_info:
        with db_session.begin():
            db_session.add(invoice)
    assert exc_info.value.orig.sqlstate == "23502"
    assert exc_info.value.orig.diag.column_name == "customer"

    persisted = db_session.scalars(select(InvoiceRecord)).all()
    assert persisted == []

    