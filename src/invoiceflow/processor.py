def process_invoices(invoices):
    approved_invoices = []
    seen = set()
    for invoice in invoices:
        if invoice["id"] in seen:
            continue
        if invoice["status"] == "paid" and invoice["amount"] > 0:
            approved_invoices.append(invoice)
            seen.add(invoice["id"])


    customers = {}
    total_revenue = 0
    for invoice in approved_invoices:
        customer = invoice["customer"]  
        customers[customer] = customers.get(customer, 0) + invoice["amount"]
        total_revenue += invoice["amount"]
        
    processed_inovices = {
        "customers": customers,
        "total_revenue": total_revenue,
        "processed_count": len(approved_invoices)
    }
    return processed_inovices