from invoiceflow.processor import process_invoices
import pytest 

    

def test_duplicated_invoice(make_invoice):
    duplicated_invoices = [make_invoice(),
                           make_invoice() ]
    result = process_invoices(duplicated_invoices)
    expected = {
        "customers" : {
            "Acme" : 1500,
        },
        "total_revenue": 1500,
        "processed_count" : 1
    }
    assert result == expected

@pytest.mark.parametrize(
    "status, amount",
    [
        ("pending", 120),
        ("paid", -132),
        ("paid", 0)
    ]
)
def test_reject_invalid_invoices(status, amount, make_invoice):
    invoice = [
        make_invoice(amount=amount, status=status)
    ]
    result = process_invoices(invoice)
    expected = {
        "customers" : {},
        "total_revenue":0,
        "processed_count" : 0
    }
    assert expected == result


def test_valid_invoice(make_invoice):
    valid_invoice = [make_invoice()]
    result = process_invoices(valid_invoice)
    expected = {
        "customers" : {
            "Acme" : 1500,
        },
        "total_revenue": 1500,
        "processed_count" : 1
    }
    assert result == expected



def test_same_client_invoices(make_invoice):
    valid_invoices = [make_invoice("INV-001", "Initech", 1200, "paid"),
                make_invoice("INV-002","Initech", 120, "paid"),
                make_invoice("INV-003", "Initech", 100, "paid") ]
    
    result = process_invoices(valid_invoices)
    expected = {
        "customers" : {
            "Initech" : 1420,
        },
        "total_revenue": 1420,
        "processed_count" : 3    
    }
    assert result == expected



def test_different_client_invoices(make_invoice):
    valid_invoices = [make_invoice("INV-001", "Neymatex", 1200, "paid"),
                make_invoice("INV-002","Dadiju", 120, "paid"),
                make_invoice("INV-003", "Initech", 100, "paid") ]

    result = process_invoices(valid_invoices)
    expected = {
        "customers" : {
            "Neymatex" : 1200,
            "Dadiju": 120,
            "Initech": 100
        },
        "total_revenue": 1420,
        "processed_count" : 3    
    }
    assert result == expected


def test_empty_list(make_invoice):
    invoices = []
    result = process_invoices(invoices)
    expected = {
        "customers" : {},
        "total_revenue": 0,
        "processed_count" : 0 
    }
    assert result == expected

def test_mixed_valid_invalid_invoices(make_invoice):
    invoices = [make_invoice(), 
                make_invoice("INV-002", "Initech", 800, "pending"),
                make_invoice("INV-003", amount=2500,),
                make_invoice("INV-004", "Globex", -200),
                make_invoice(),
                make_invoice("INV-005", "Initech", 1200),
                make_invoice("INV-006", "Globex", 0)]
    result = process_invoices(invoices)
    expected = {
        "customers" : {
            "Acme" : 4000,
            "Initech" : 1200
        },
        "total_revenue": 5200,
        "processed_count" : 3
    }
    assert result == expected
                

