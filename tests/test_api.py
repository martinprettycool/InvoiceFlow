import pytest

def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_process_valid_invoice(client, make_invoice):
    payload = {
        "invoices": [make_invoice()]
    }
    response = client.post("/invoices/process", json = payload)

    expected = {
    "customers": {"Acme": 1500},
    "total_revenue": 1500,
    "processed_count": 1
    }
    assert response.status_code == 200
    assert response.json() == expected



def test_missing_requiered_field(client, make_invoice):
    invoice = make_invoice()
    invoice.pop("amount")
    payload = {"invoices" : [invoice]
    }
    response = client.post("/invoices/process", json = payload)
    assert response.status_code == 422

@pytest.mark.parametrize("invoice_id, amount", [(1, 1200), ("INV-001", "1200")])
def test_incorrect_data_type(make_invoice, client, invoice_id, amount):
    payload = { "invoices": [make_invoice(invoice_id=invoice_id, amount=amount)]}
    response = client.post("/invoices/process", json = payload)
    assert response.status_code == 422

def test_identical_duplicates(client, make_invoice):
    payload = {"invoices" : [make_invoice(), make_invoice()]}
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers" : {
            "Acme" : 1500
        },
        "total_revenue" : 1500,
        "processed_count" : 1
    }
    assert response.status_code == 200
    assert response.json() ==  expected

def test_mixed_invoice_batch(client, make_invoice):
    payload = {
        "invoices" : [ make_invoice(), make_invoice(invoice_id = "INV-002",status = "pending"), make_invoice(invoice_id = "INV-003", customer = "Neymatex"),
                      make_invoice(invoice_id = "INV-004",amount= -1222), make_invoice(invoice_id = "INV-005", amount = 1)]
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers" : {
            "Acme": 1501,
            "Neymatex": 1500
        },
        "total_revenue" : 3001,
        "processed_count" : 3
    }
    assert response.status_code == 200
    assert response.json() == expected

def test_empty_batch(client):
    payload = {
        "invoices" : []
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers" : {},
        "total_revenue": 0,
        "processed_count": 0
    }
    assert response.status_code == 200
    assert response.json() == expected


def test_negative_amount(client, make_invoice):
    payload = {
        "invoices" : [ make_invoice(amount=-29)]
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers" : {},
        "total_revenue": 0,
        "processed_count": 0
    }
    assert response.status_code == 200
    assert response.json() == expected
    

    