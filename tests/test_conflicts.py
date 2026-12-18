from sqlalchemy import select
from invoiceflow.models import InvoiceRecord
import pytest
from invoiceflow.exceptions import InvoiceConflictError

from invoiceflow.processor import filter_invoices

def test_existing_conflicting_invoice(client,db_session,make_invoice):
    invoice_a = make_invoice(amount_cents=150000)
    invoice_b = make_invoice(amount_cents=300000)

    response_a = client.post("/invoices/process", json = {"invoices" : [invoice_a]})
    assert response_a.status_code == 200
    assert response_a.json()["processed_count"] == 1

    response_b = client.post("/invoices/process", json = {"invoices" : [invoice_b]})
    assert response_b.status_code == 409


    
    persisted = db_session.scalars(select(InvoiceRecord)).one()
    assert persisted.invoice_id == invoice_a["id"]
    assert persisted.customer == invoice_a["customer"]
    assert persisted.amount_cents == invoice_a["amount_cents"]
    assert persisted.status == invoice_a["status"]

def test_rejects_conflicting_invoice_amount(make_invoice):
    invoice_a = make_invoice(amount_cents=150000)
    invoice_b = make_invoice(amount_cents=300000)
    with pytest.raises(InvoiceConflictError):
        filter_invoices([invoice_a,invoice_b])

@pytest.mark.parametrize("customer, amount_cents", [("Acme", 300000), ("Globex", 150000), ("Globex", 300000)])
def test_rejects_conflicting_invoice(make_invoice,customer,amount_cents):
    invoce_a = make_invoice()
    invoce_b = make_invoice(customer = customer, amount_cents= amount_cents )
    with pytest.raises(InvoiceConflictError):
        filter_invoices([invoce_a, invoce_b])

@pytest.mark.parametrize(
    "invoice_id_b, status_a, status_b, expected",
    [
        ("INV-001", "paid", "paid", [{"id" : "INV-001", "customer" : "Acme", "status" : "paid", "amount_cents" : 150000}]),
        ("INV-001", "paid", "pending", [{"id" : "INV-001", "customer" : "Acme", "status" : "paid", "amount_cents" : 150000}] ),
        ("INV-001", "pending", "paid", [{"id" : "INV-001", "customer" : "Acme", "status" : "paid", "amount_cents" : 150000}]),
        ("INV-002", "paid", "paid", [{"id" : "INV-001", "customer" : "Acme", "status" : "paid", "amount_cents" : 150000},
                                     {"id" : "INV-002", "customer" : "Acme", "status" : "paid", "amount_cents" : 150000} ] )
    ]
)
def test_accepts_non_conflicting_invoices(make_invoice,invoice_id_b,status_a,status_b,expected):
    invoice_a = make_invoice(status = status_a)
    invoice_b = make_invoice(invoice_id = invoice_id_b,status =  status_b)
    result = filter_invoices([invoice_a, invoice_b])
    assert result == expected 

def test_conflicting_batch_rolls_back(client, db_session, make_invoice):
    original = make_invoice(invoice_id="INV-001",amount_cents=150000)

    invoice_a = make_invoice(invoice_id="INV-002",amount_cents=80000)

    invoice_b = make_invoice(invoice_id="INV-003",amount_cents=70000)

    conflicting = make_invoice(invoice_id="INV-001",amount_cents=300000)

    healty_batch = client.post("/invoices/process", json = {"invoices" : [original]})
    assert healty_batch.status_code == 200

    unhealty_batch = client.post("/invoices/process", json = {"invoices" : [invoice_a, invoice_b, conflicting]})
    assert unhealty_batch.status_code == 409
    assert "INV-001" in unhealty_batch.json()["detail"]

    persisted = db_session.scalars(select(InvoiceRecord)).one()

    assert persisted.invoice_id == original["id"]
    assert persisted.customer == original["customer"]
    assert persisted.amount_cents == original["amount_cents"]
    assert persisted.status == original["status"]


def test_internal_conflict_rejects_batch(client, db_session, make_invoice):
    original = make_invoice(invoice_id="INV-001", amount_cents=150000)
    new_invoice = make_invoice(invoice_id="INV-002", amount_cents=80000)
    conflicting = make_invoice(invoice_id="INV-001", amount_cents=300000)

    response = client.post("/invoices/process", json = {"invoices" : [original, new_invoice, conflicting]})

    assert response.status_code == 409
    assert "INV-001" in response.json()["detail"]

    persisted = db_session.scalars(select(InvoiceRecord)).all()
    assert persisted == []

    