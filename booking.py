"""booking.py - the SahaBook class: every action the pitch business can take."""
from __future__ import annotations

import logging
import sqlite3
from datetime import date, datetime, timedelta

from saha.database import Database
from saha.errors import ConflictError, InvalidInputError, NotFoundError
from saha.models import (CLOSE_HOUR, MAX_NO_SHOWS, OPEN_HOUR, Pitch, check_phone,
                         check_slot, deposit_for, refund_on_cancel)

log = logging.getLogger(__name__)
FMT = "%Y-%m-%d %H:%M"


class SahaBook:
    """Pitches, customers and bookings for one halı saha business."""

    def __init__(self, db: Database) -> None:
        self.db = db

    # ---- pitches and customers ----------------------------------------
    def add_pitch(self, name: str, hourly_price: float) -> Pitch:
        if not name.strip():
            raise InvalidInputError("Pitch name is required.")
        if hourly_price <= 0:
            raise InvalidInputError("Hourly price must be greater than 0.")
        try:
            cur = self.db.conn.execute(
                "INSERT INTO pitches (name, hourly_price) VALUES (?, ?)",
                (name.strip(), hourly_price))
        except sqlite3.IntegrityError:
            raise InvalidInputError(f"A pitch called '{name}' already exists.") from None
        return Pitch(cur.lastrowid, name.strip(), hourly_price)

    def pitches(self) -> list[Pitch]:
        return [Pitch(**dict(r)) for r in self.db.all("SELECT * FROM pitches ORDER BY id")]

    def pitch(self, name: str) -> Pitch:
        row = self.db.one("SELECT * FROM pitches WHERE name = ?", (name.strip(),))
        if row is None:
            raise NotFoundError(f"No pitch called '{name}'.")
        return Pitch(**dict(row))

    def add_customer(self, name: str, phone: str) -> int:
        if not name.strip():
            raise InvalidInputError("Customer name is required.")
        phone = check_phone(phone)
        try:
            cur = self.db.conn.execute(
                "INSERT INTO customers (name, phone) VALUES (?, ?)", (name.strip(), phone))
        except sqlite3.IntegrityError:
            raise InvalidInputError(f"Phone {phone} is already registered.") from None
        return cur.lastrowid

    def customer(self, phone: str) -> sqlite3.Row:
        row = self.db.one("SELECT * FROM customers WHERE phone = ?", (check_phone(phone),))
        if row is None:
            raise NotFoundError(f"No customer with phone {phone}.")
        return row

    # ---- bookings -------------------------------------------------------
    def book(self, pitch_name: str, phone: str, start: datetime, hours: int,
             now: datetime | None = None) -> dict:
        """Book a pitch: rules first, then one transaction that re-checks the slot."""
        now = now or datetime.now()
        check_slot(start, hours, now)
        pitch = self.pitch(pitch_name)
        customer = self.customer(phone)
        if customer["no_shows"] >= MAX_NO_SHOWS:
            raise InvalidInputError(
                f"{customer['name']} is blocked after {MAX_NO_SHOWS} no-shows.")
        price = pitch.price(start, hours)
        deposit = deposit_for(price)
        with self.db.transaction() as conn:
            if self._overlaps(pitch.id, start, hours):
                raise ConflictError(f"{pitch.name} is already booked at that time.")
            cur = conn.execute(
                "INSERT INTO bookings (pitch_id, customer_id, start, hours, price, deposit) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (pitch.id, customer["id"], start.strftime(FMT), hours, price, deposit))
        log.info("Booking %s: %s %s", cur.lastrowid, pitch.name, start)
        return {"id": cur.lastrowid, "price": price, "deposit": deposit,
                "pay_at_pitch": price - deposit}

    def _overlaps(self, pitch_id: int, start: datetime, hours: int) -> bool:
        """Two bookings overlap when each one starts before the other ends."""
        end = start + timedelta(hours=hours)
        for row in self.db.all(
                "SELECT start, hours FROM bookings WHERE pitch_id = ? AND status = 'booked'",
                (pitch_id,)):
            other = datetime.strptime(row["start"], FMT)
            if start < other + timedelta(hours=row["hours"]) and other < end:
                return True
        return False

    def _booking(self, booking_id: int) -> sqlite3.Row:
        row = self.db.one("SELECT * FROM bookings WHERE id = ?", (booking_id,))
        if row is None:
            raise NotFoundError(f"No booking with id {booking_id}.")
        if row["status"] != "booked":
            raise InvalidInputError(f"Booking {booking_id} is already {row['status']}.")
        return row

    def cancel(self, booking_id: int, now: datetime | None = None) -> float:
        """Cancel; the deposit comes back only if it is 24 h or more before the game."""
        row = self._booking(booking_id)
        refund = refund_on_cancel(datetime.strptime(row["start"], FMT),
                                  row["deposit"], now or datetime.now())
        self.db.conn.execute(
            "UPDATE bookings SET status = 'cancelled', refund = ? WHERE id = ?",
            (refund, booking_id))
        return refund

    def finish(self, booking_id: int, showed_up: bool, now: datetime | None = None) -> str:
        """After the game: 'played', or 'no_show' which adds a strike to the customer."""
        row = self._booking(booking_id)
        if datetime.strptime(row["start"], FMT) > (now or datetime.now()):
            raise InvalidInputError("This game has not started yet.")
        status = "played" if showed_up else "no_show"
        with self.db.transaction() as conn:
            conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
            if not showed_up:
                conn.execute("UPDATE customers SET no_shows = no_shows + 1 WHERE id = ?",
                             (row["customer_id"],))
        return status

    # ---- views and reports ---------------------------------------------
    def day_schedule(self, day: date) -> dict:
        """{pitch name: {hour: booking info or None}} for one day."""
        rows = self.db.all("""
            SELECT b.id, b.start, b.hours, c.name AS customer, p.name AS pitch
            FROM bookings b JOIN customers c ON c.id = b.customer_id
            JOIN pitches p ON p.id = b.pitch_id
            WHERE b.status = 'booked' AND substr(b.start, 1, 10) = ?
        """, (day.isoformat(),))
        grid = {p.name: {h: None for h in range(OPEN_HOUR, CLOSE_HOUR)} for p in self.pitches()}
        for r in rows:
            first = int(r["start"][11:13])
            for h in range(first, first + r["hours"]):
                grid[r["pitch"]][h] = {"id": r["id"], "customer": r["customer"]}
        return grid

    def report(self, month: str) -> dict:
        """Income for one month (YYYY-MM): played games, kept deposits, occupancy."""
        try:
            first = datetime.strptime(month + "-01", "%Y-%m-%d")
        except ValueError:
            raise InvalidInputError("Month must look like 2026-12.") from None
        row = self.db.one("""
            SELECT
              COALESCE(SUM(CASE WHEN status = 'played' THEN price END), 0) AS played,
              COALESCE(SUM(CASE WHEN status IN ('cancelled', 'no_show')
                                THEN deposit - refund END), 0) AS kept,
              COALESCE(SUM(CASE WHEN status = 'played' THEN hours END), 0) AS hours,
              COUNT(CASE WHEN status = 'no_show' THEN 1 END) AS no_shows
            FROM bookings WHERE substr(start, 1, 7) = ?
        """, (month,))
        days = ((first.replace(day=28) + timedelta(days=4)).replace(day=1) - first).days
        open_hours = days * (CLOSE_HOUR - OPEN_HOUR) * max(len(self.pitches()), 1)
        return {"month": month, "income": row["played"] + row["kept"],
                "played": row["played"], "kept_deposits": row["kept"],
                "no_shows": row["no_shows"],
                "occupancy": round(100 * row["hours"] / open_hours, 1)}
