from invoiceflow.processor import process_invoices
import pytest 

    

def test_duplicated_invoice(make_invoice):
    duplicated_invoices = [make_invoice(),
                           make_invoice() ]
    result = process_invoices(duplicated_invoices)
    expected = {
        "customers_cents" : {
            "Acme" : 150000,
        },
        "total_revenue_cents": 150000,
        "processed_count" : 1
    }
    assert result == expected

@pytest.mark.parametrize(
    "status, amount_cents",
    [
        ("pending", 12000),
        ("paid", -13200),
        ("paid", 0)
    ]
)
def test_reject_invalid_invoices(status, amount_cents, make_invoice):
    invoice = [
        make_invoice(amount_cents=amount_cents, status=status)
    ]
    result = process_invoices(invoice)
    expected = {
        "customers_cents" : {},
        "total_revenue_cents":0,
        "processed_count" : 0
    }
    assert expected == result


def test_valid_invoice(make_invoice):
    valid_invoice = [make_invoice()]
    result = process_invoices(valid_invoice)
    expected = {
        "customers_cents" : {
            "Acme" : 150000,
        },
        "total_revenue_cents": 150000,
        "processed_count" : 1
    }
    assert result == expected



def test_same_client_invoices(make_invoice):
    valid_invoices = [make_invoice("INV-001", "Initech", 120000, "paid"),
                make_invoice("INV-002","Initech", 12000, "paid"),
                make_invoice("INV-003", "Initech", 10000, "paid") ]
    
    result = process_invoices(valid_invoices)
    expected = {
        "customers_cents" : {
            "Initech" : 142000,
        },
        "total_revenue_cents": 142000,
        "processed_count" : 3    
    }
    assert result == expected



def test_different_client_invoices(make_invoice):
    valid_invoices = [make_invoice("INV-001", "Neymatex", 120000, "paid"),
                make_invoice("INV-002","Dadiju", 12000, "paid"),
                make_invoice("INV-003", "Initech", 10000, "paid") ]

    result = process_invoices(valid_invoices)
    expected = {
        "customers_cents" : {
            "Neymatex" : 120000,
            "Dadiju": 12000,
            "Initech": 10000
        },
        "total_revenue_cents": 142000,
        "processed_count" : 3    
    }
    assert result == expected


def test_empty_list(make_invoice):
    invoices = []
    result = process_invoices(invoices)
    expected = {
        "customers_cents" : {},
        "total_revenue_cents": 0,
        "processed_count" : 0 
    }
    assert result == expected

def test_mixed_valid_invalid_invoices(make_invoice):
    invoices = [make_invoice(), 
                make_invoice("INV-002", "Initech", 80000, "pending"),
                make_invoice("INV-003", amount_cents=250000,),
                make_invoice("INV-004", "Globex", -20000),
                make_invoice(),
                make_invoice("INV-005", "Initech", 120000),
                make_invoice("INV-006", "Globex", 0)]
    result = process_invoices(invoices)
    expected = {
        "customers_cents" : {
            "Acme" : 400000,
            "Initech" : 120000
        },
        "total_revenue_cents": 520000,
        "processed_count" : 3
    }
    assert result == expected
                

