from pydantic import BaseModel, ConfigDict
from typing import Literal

class ExtractedInvoice(BaseModel):
    model_config = ConfigDict(strict=True)
    id : str | None 
    customer : str | None 
    amount: str | None
    status : Literal["paid", "unpaid"] | None 