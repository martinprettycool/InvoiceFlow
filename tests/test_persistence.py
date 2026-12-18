from sqlalchemy import select

from invoiceflow.models import InvoiceRecord


def test_invoice_is_persisted(client, db_session, make_invoice):

    invoice = make_invoice()

    response = client.post(
        "/invoices/process",
        json={"invoices": [invoice]}
    )

    assert response.status_code == 200

    statement = select(InvoiceRecord).where(
        InvoiceRecord.invoice_id == invoice["id"]
    )

    stored_invoice = db_session.scalars(statement).one()

    assert stored_invoice.invoice_id == invoice["id"]
    assert stored_invoice.customer == invoice["customer"]
    assert stored_invoice.amount_cents == invoice["amount_cents"]
    assert stored_invoice.status == invoice["status"]

def test_duplicate_invoice_across_requests(client, db_session, make_invoice):
    invoice =  make_invoice()
    payload = {
        "invoices" : [invoice]
    }
    firts_response = client.post("/invoices/process", json = payload)
    expected = {
        "customers_cents" : {
            "Acme" : 150000,
        },
        "total_revenue_cents": 150000,
        "processed_count" : 1
    }
    assert firts_response.status_code == 200
    assert firts_response.json() == expected


    second_response = client.post("/invoices/process", json = payload)
    assert second_response.status_code == 200
    expected = {
        "customers_cents" : {},
        "total_revenue_cents": 0,
        "processed_count" : 0
    }
    assert second_response.status_code == 200
    assert second_response.json() == expected

    
    stored_invoices = db_session.scalars(select(InvoiceRecord)).all()
    

    assert len(stored_invoices) == 1

    stored_invoice = stored_invoices[0]

    assert stored_invoice.invoice_id == invoice["id"]
    assert stored_invoice.customer == invoice["customer"]
    assert stored_invoice.amount_cents == invoice["amount_cents"]
    assert stored_invoice.status == invoice["status"]

def test_mixed_batch_invoices(client, db_session, make_invoice):
    payload = {
        "invoices" : [make_invoice(), make_invoice(invoice_id = "INV-002", status = "pending"),
                      make_invoice(invoice_id = "INV-003", customer = "Initech"), make_invoice(invoice_id = "INV-004", amount_cents = -120000),
                      make_invoice(invoice_id = "INV-005", amount_cents = 100,  customer = "Whaticket"), make_invoice()]
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers_cents" : {
            "Acme": 150000,
            "Initech":150000,
            "Whaticket": 100
        },
        "total_revenue_cents" : 300100,
        "processed_count" : 3
    }
    assert response.status_code == 200
    assert response.json() == expected
    persisted_invoices = db_session.scalars(select(InvoiceRecord)).all()
    persisted_data = {
    (
        invoice.invoice_id,
        invoice.customer,
        invoice.amount_cents,
        invoice.status
    )
    for invoice in persisted_invoices  
    }

    assert persisted_data == {
    ("INV-001", "Acme", 150000, "paid"),
    ("INV-003", "Initech", 150000, "paid"),
    ("INV-005", "Whaticket", 100, "paid")
    }
    assert len(persisted_invoices) == 3
    
