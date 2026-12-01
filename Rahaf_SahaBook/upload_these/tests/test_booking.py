"""SahaBook actions on an in-memory database."""
import unittest
from datetime import date, datetime

from saha.booking import SahaBook
from saha.database import Database
from saha.errors import ConflictError, InvalidInputError, NotFoundError

NOW = datetime(2026, 12, 1, 12, 0)
PHONE = "05321234567"
EVENING = datetime(2026, 12, 2, 20, 0)


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.saha = SahaBook(Database(":memory:"))
        self.saha.add_pitch("Saha A", 1500)
        self.saha.add_customer("Galata FC", PHONE)

    def book(self, start=EVENING, hours=1):
        return self.saha.book("Saha A", PHONE, start, hours, now=NOW)

    def test_booking_price_and_deposit(self):
        b = self.book(hours=2)
        self.assertEqual((b["price"], b["deposit"], b["pay_at_pitch"]), (3900, 1150, 2750))

    def test_overlapping_booking_is_refused(self):
        self.book(hours=2)                                       # 20:00-22:00
        with self.assertRaises(ConflictError):
            self.book(datetime(2026, 12, 2, 21, 0))             # 21:00 is inside it

    def test_back_to_back_bookings_are_allowed(self):
        self.book(hours=2)
        self.book(datetime(2026, 12, 2, 22, 0))                 # starts when the other ends

    def test_cancelled_slot_can_be_booked_again(self):
        first = self.book()
        self.saha.cancel(first["id"], now=NOW)
        self.book()

    def test_cancel_refund_and_double_cancel(self):
        b = self.book()
        self.assertEqual(self.saha.cancel(b["id"], now=NOW), b["deposit"])
        with self.assertRaises(InvalidInputError):
            self.saha.cancel(b["id"], now=NOW)

    def test_three_no_shows_block_the_customer(self):
        for day in (2, 3, 4):
            b = self.book(datetime(2026, 12, day, 20, 0))
            self.saha.finish(b["id"], showed_up=False, now=datetime(2026, 12, 5, 0, 0))
        with self.assertRaises(InvalidInputError):
            self.book(datetime(2026, 12, 6, 20, 0))

    def test_cannot_finish_a_game_before_it_starts(self):
        b = self.book()
        with self.assertRaises(InvalidInputError):
            self.saha.finish(b["id"], showed_up=True, now=NOW)

    def test_unknown_pitch_customer_booking(self):
        with self.assertRaises(NotFoundError):
            self.saha.book("Saha Z", PHONE, EVENING, 1, now=NOW)
        with self.assertRaises(NotFoundError):
            self.saha.book("Saha A", "05559998877", EVENING, 1, now=NOW)
        with self.assertRaises(NotFoundError):
            self.saha.cancel(99)

    def test_day_schedule_marks_both_hours(self):
        self.book(hours=2)
        hours = self.saha.day_schedule(date(2026, 12, 2))["Saha A"]
        self.assertEqual(hours[20]["customer"], "Galata FC")
        self.assertIsNotNone(hours[21])
        self.assertIsNone(hours[22])

    def test_report_counts_games_and_kept_deposits(self):
        played = self.book()
        late = self.book(datetime(2026, 12, 3, 20, 0))
        self.saha.finish(played["id"], True, now=datetime(2026, 12, 3, 0, 0))
        self.saha.cancel(late["id"], now=datetime(2026, 12, 3, 19, 0))    # deposit kept
        r = self.saha.report("2026-12")
        self.assertEqual(r["played"], 1950)
        self.assertEqual(r["kept_deposits"], late["deposit"])
        self.assertEqual(r["income"], 1950 + late["deposit"])
        with self.assertRaises(InvalidInputError):
            self.saha.report("December")

    def test_duplicates_and_sql_text(self):
        with self.assertRaises(InvalidInputError):
            self.saha.add_pitch("saha a", 1000)
        with self.assertRaises(InvalidInputError):
            self.saha.add_customer("Other", PHONE)
        self.saha.add_pitch("x'); DROP TABLE pitches; --", 100)
        self.assertEqual(len(self.saha.pitches()), 2)

    def test_transaction_rolls_back(self):
        with self.assertRaises(RuntimeError):
            with self.saha.db.transaction() as conn:
                conn.execute("DELETE FROM customers")
                raise RuntimeError("power cut")
        self.assertEqual(self.saha.customer(PHONE)["name"], "Galata FC")


if __name__ == "__main__":
    unittest.main()
