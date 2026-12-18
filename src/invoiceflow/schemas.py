from pydantic import BaseModel, ConfigDict, Field

class Invoice(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    id : str 
    customer : str
    amount_cents: int = Field(ge=-(2**63), le=2**63 - 1)
    status : str

class InvoiceBatch(BaseModel):
    model_config = ConfigDict(strict=True)
    invoices : list[Invoice]

class InvoiceSummary(BaseModel):
    model_config = ConfigDict(strict=True)
    customers_cents : dict[str, int]
    total_revenue_cents : int
    processed_count : int

class DocumentRequest(BaseModel):
    text: str = Field(min_length=1)