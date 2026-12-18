from invoiceflow.exceptions import InvoiceConflictError

def filter_invoices(invoices : list[dict]) -> list[dict]:
    approved_invoices: list[dict] = []
    seen : dict[str,dict]= {}
    for invoice in invoices:
        if invoice["status"] == "paid" and invoice["amount_cents"] > 0:
            if invoice["id"] in seen:
                if seen[invoice["id"]] !=  invoice:
                    raise InvoiceConflictError(f"Conflicting invoice: {invoice['id']}")
                continue
            approved_invoices.append(invoice)
            seen[invoice["id"]] = invoice

    return approved_invoices

def summarize_invoices(approved_invoices : list[dict]) -> dict:
    customers_cents = {}
    total_revenue_cents = 0
    for invoice in approved_invoices:
        customer = invoice["customer"]  
        customers_cents[customer] = customers_cents.get(customer, 0) + invoice["amount_cents"]
        total_revenue_cents += invoice["amount_cents"]
        
    processed_invoices = {
        "customers_cents": customers_cents,
        "total_revenue_cents": total_revenue_cents,
        "processed_count": len(approved_invoices)
    }
    return processed_invoices


def process_invoices(invoices : list[dict]) -> dict:
    approved = filter_invoices(invoices)
    return summarize_invoices(approved)