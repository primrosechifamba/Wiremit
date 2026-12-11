import unittest
from decimal import Decimal

from wiremit.money import calculate_fee


class FeeTests(unittest.TestCase):
    def test_fee_examples_and_rounding(self):
        for amount, expected in (
            ("10.00", "2.00"),
            ("50.00", "2.00"),
            ("66.67", "2.00"),
            ("100.00", "3.00"),
            ("1000.00", "30.00"),
            ("66.84", "2.01"),
            ("100.50", "3.02"),
        ):
            with self.subTest(amount=amount):
                self.assertEqual(calculate_fee(Decimal(amount)), Decimal(expected))
