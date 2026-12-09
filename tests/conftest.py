import pytest
from fastapi.testclient import TestClient
from invoiceflow.main import app

@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client

@pytest.fixture
def make_invoice():
    def factory(invoice_id = "INV-001", customer = "Acme", amount= 1500, status = "paid"):
        return {
            "id" : invoice_id,
            "customer" : customer,
            "amount" : amount,
            "status" : status 
        }
    return factory
