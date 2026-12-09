from pydantic import BaseModel, ConfigDict

class Invoice(BaseModel):
    model_config = ConfigDict(strict=True)
    id : str 
    customer : str
    amount : int
    status : str

class InvoiceBatch(BaseModel):
    model_config = ConfigDict(strict=True)
    invoices : list[Invoice]

class InvoiceSummary(BaseModel):
    model_config = ConfigDict(strict=True)
    customers : dict[str, int]
    total_revenue : int
    processed_count : int 