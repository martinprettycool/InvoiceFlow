import pytest

from invoiceflow.money import to_cents


@pytest.mark.parametrize(
    "amount, expected",
    [
        ("1500", 150000),
        ("1380.25", 138025),
        ("0.01", 1),
        ("0.1", 10),
        ("0.00", 0),
        ("0", 0),
        ("92233720368547758.07", 9223372036854775807),
    ],
)
def test_to_cents(amount, expected):
    assert to_cents(amount) == expected


@pytest.mark.parametrize(
    "amount",
    [
        "10.999", "-100", "invalid", "NaN", "Infinity", "1e3", "1,500.25",
        "92233720368547758.08", "", " 1500 ", "+1500", "1_500", ".50", "1500.",
    ],
)
def test_to_cents_rejects_invalid_amount(amount):
    with pytest.raises(ValueError):
        to_cents(amount)
