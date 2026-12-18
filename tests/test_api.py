import pytest


@pytest.mark.parametrize("include_cents", [False, True])
def test_rejects_legacy_amount(client, make_invoice, include_cents):
    invoice = make_invoice()
    if not include_cents:
        invoice.pop("amount_cents")
    invoice["amount"] = 1500
    response = client.post("/invoices/process", json={"invoices": [invoice]})
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(e["loc"] == ["body", "invoices", 0, "amount"] and e["type"] == "extra_forbidden" for e in errors)


@pytest.mark.parametrize("amount_cents", [True, 2**63, -(2**63) - 1])
def test_rejects_invalid_cents(client, make_invoice, amount_cents):
    invoice = make_invoice(amount_cents=amount_cents)
    response = client.post("/invoices/process", json={"invoices": [invoice]})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "invoices", 0, "amount_cents"]


def test_bigint_boundaries_and_exact_cent_totals(client, make_invoice):
    invoices = [
        make_invoice("INV-001", amount_cents=2**63 - 1),
        make_invoice("INV-002", amount_cents=1),
        make_invoice("INV-003", amount_cents=-(2**63)),
    ]
    response = client.post("/invoices/process", json={"invoices": invoices})
    assert response.status_code == 200
    assert response.json() == {
        "customers_cents": {"Acme": 2**63},
        "total_revenue_cents": 2**63,
        "processed_count": 2,
    }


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
    "customers_cents": {"Acme": 150000},
    "total_revenue_cents": 150000,
    "processed_count": 1
    }
    assert response.status_code == 200
    assert response.json() == expected



def test_missing_requiered_field(client, make_invoice):
    invoice = make_invoice()
    invoice.pop("amount_cents")
    payload = {"invoices" : [invoice]
    }
    response = client.post("/invoices/process", json = payload)
    assert response.status_code == 422

@pytest.mark.parametrize("invoice_id, amount_cents", [(1, 120000), ("INV-001", "120000")])
def test_incorrect_data_type(make_invoice, client, invoice_id, amount_cents):
    payload = { "invoices": [make_invoice(invoice_id=invoice_id, amount_cents=amount_cents)]}
    response = client.post("/invoices/process", json = payload)
    assert response.status_code == 422

def test_identical_duplicates(client, make_invoice):
    payload = {"invoices" : [make_invoice(), make_invoice()]}
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers_cents" : {
            "Acme" : 150000
        },
        "total_revenue_cents" : 150000,
        "processed_count" : 1
    }
    assert response.status_code == 200
    assert response.json() ==  expected

def test_mixed_invoice_batch(client, make_invoice):
    payload = {
        "invoices" : [ make_invoice(), make_invoice(invoice_id = "INV-002",status = "pending"), make_invoice(invoice_id = "INV-003", customer = "Neymatex"),
                      make_invoice(invoice_id = "INV-004",amount_cents= -122200), make_invoice(invoice_id = "INV-005", amount_cents = 100)]
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers_cents" : {
            "Acme": 150100,
            "Neymatex": 150000
        },
        "total_revenue_cents" : 300100,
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
        "customers_cents" : {},
        "total_revenue_cents": 0,
        "processed_count": 0
    }
    assert response.status_code == 200
    assert response.json() == expected


def test_negative_amount(client, make_invoice):
    payload = {
        "invoices" : [ make_invoice(amount_cents=-2900)]
    }
    response = client.post("/invoices/process", json = payload)
    expected = {
        "customers_cents" : {},
        "total_revenue_cents": 0,
        "processed_count": 0
    }
    assert response.status_code == 200
    assert response.json() == expected
