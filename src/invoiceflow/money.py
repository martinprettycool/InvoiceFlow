import re
from decimal import Decimal

MAX_AMOUNT = Decimal("92233720368547758.07")

def to_cents(amount: str) -> int:
    if not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", amount):
        raise ValueError("Invalid monetary format")

    value = Decimal(amount)

    if value > MAX_AMOUNT:
        raise ValueError("Amount exceeds maximum allowed value")

    return int(value * 100)