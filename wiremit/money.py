from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
MIN_FEE = Decimal("2.00")
FEE_RATE = Decimal("0.03")


def calculate_fee(amount: Decimal) -> Decimal:
    return max(MIN_FEE, amount * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
