"""Business rules: prices, deposits, opening hours, cancellations, formats."""
import unittest
from datetime import datetime

from saha.errors import InvalidInputError
from saha.models import (Pitch, check_phone, check_slot, deposit_for, parse_start,
                         refund_on_cancel)

NOW = datetime(2026, 12, 1, 12, 0)          # a Tuesday
PITCH = Pitch(1, "Saha A", 1500)


class PriceTests(unittest.TestCase):
    def test_weekday_afternoon_is_normal_price(self):
        self.assertEqual(PITCH.price(datetime(2026, 12, 2, 15, 0), 1), 1500)

    def test_weekday_evening_is_peak(self):
        self.assertEqual(PITCH.price(datetime(2026, 12, 2, 20, 0), 1), 1950)

    def test_weekend_is_peak_all_day(self):
        self.assertEqual(PITCH.price(datetime(2026, 12, 5, 10, 0), 1), 1950)

    def test_each_hour_is_priced_on_its_own(self):
        # 17:00 normal + 18:00 peak = 1500 + 1950
        self.assertEqual(PITCH.price(datetime(2026, 12, 2, 17, 0), 2), 3450)

    def test_deposit_is_30_percent_rounded_to_50(self):
        self.assertEqual(deposit_for(3900), 1150)


class SlotTests(unittest.TestCase):
    def test_valid_slot(self):
        check_slot(datetime(2026, 12, 2, 20, 0), 2, NOW)

    def test_rejected_slots(self):
        cases = [(datetime(2026, 12, 2, 8, 0), 1),     # before opening
                 (datetime(2026, 12, 2, 23, 0), 2),    # ends after midnight
                 (datetime(2026, 11, 30, 20, 0), 1),   # in the past
                 (datetime(2027, 2, 1, 20, 0), 1),     # more than 30 days ahead
                 (datetime(2026, 12, 2, 20, 0), 3)]    # 3 hours
        for start, hours in cases:
            with self.subTest(start=start, hours=hours), self.assertRaises(InvalidInputError):
                check_slot(start, hours, NOW)


class CancelTests(unittest.TestCase):
    def test_24_hours_before_gets_deposit_back(self):
        self.assertEqual(refund_on_cancel(datetime(2026, 12, 2, 12, 0), 450, NOW), 450)

    def test_late_cancel_keeps_deposit(self):
        self.assertEqual(refund_on_cancel(datetime(2026, 12, 2, 11, 0), 450, NOW), 0)


class FormatTests(unittest.TestCase):
    def test_phone(self):
        self.assertEqual(check_phone("0532 123 45 67"), "05321234567")
        for bad in ["0532", "02121234567", "phone", "+905321234567"]:
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                check_phone(bad)

    def test_start(self):
        self.assertEqual(parse_start("2026-12-05 20:00"), datetime(2026, 12, 5, 20, 0))
        for bad in ["2026-12-05 20:30", "05/12/2026 20:00", "2026-02-30 20:00", "tomorrow"]:
            with self.subTest(bad=bad), self.assertRaises(InvalidInputError):
                parse_start(bad)


if __name__ == "__main__":
    unittest.main()
