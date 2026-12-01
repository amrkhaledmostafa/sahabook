"""models.py - the business rules of a halı saha: hours, prices, deposits, cancellations."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from saha.errors import InvalidInputError

OPEN_HOUR, CLOSE_HOUR = 9, 24          # pitches open 09:00 - 24:00
PEAK_FROM = 18                         # weekday evenings from 18:00 are peak
PEAK_MULTIPLIER = 1.30                 # peak hours and weekends cost 30 % more
DEPOSIT_RATE = 0.30                    # kapora: 30 % paid when booking
FREE_CANCEL_HOURS = 24                 # cancel 24 h before = deposit refunded
MAX_NO_SHOWS = 3                       # 3 no-shows = customer blocked
MAX_DAYS_AHEAD = 30

PHONE_RE = re.compile(r"^05\d{9}$")                     # Turkish mobile 05XXXXXXXXX
START_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}):00$")


def round_50(amount: float) -> float:
    """Prices are rounded to the nearest 50 TL."""
    return float(round(amount / 50) * 50)


def check_phone(phone: str) -> str:
    phone = phone.replace(" ", "")
    if not PHONE_RE.match(phone):
        raise InvalidInputError("Phone must be a Turkish mobile like 05321234567.")
    return phone


def parse_start(text: str) -> datetime:
    """Read 'YYYY-MM-DD HH:00'. Bookings start on the hour."""
    match = START_RE.match(text.strip())
    if not match:
        raise InvalidInputError("Start must look like 2026-12-05 20:00 (on the hour).")
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise InvalidInputError(f"'{text}' is not a real date and time.") from None


@dataclass
class Pitch:
    id: int
    name: str
    hourly_price: float

    def is_peak(self, hour: datetime) -> bool:
        return hour.weekday() >= 5 or hour.hour >= PEAK_FROM

    def price(self, start: datetime, hours: int) -> float:
        """Each hour is priced on its own: a 17:00-19:00 game is 1 normal + 1 peak hour."""
        total = 0.0
        for i in range(hours):
            hour = start + timedelta(hours=i)
            rate = PEAK_MULTIPLIER if self.is_peak(hour) else 1.0
            total += self.hourly_price * rate
        return round_50(total)


def deposit_for(price: float) -> float:
    return round_50(price * DEPOSIT_RATE)


def check_slot(start: datetime, hours: int, now: datetime) -> None:
    """Opening hours, length and booking window."""
    if hours not in (1, 2):
        raise InvalidInputError("A booking is 1 or 2 hours.")
    if start.hour < OPEN_HOUR or start.hour + hours > CLOSE_HOUR:
        raise InvalidInputError(f"Pitches are open {OPEN_HOUR:02d}:00-{CLOSE_HOUR:02d}:00.")
    if start <= now:
        raise InvalidInputError("You cannot book a time in the past.")
    if start > now + timedelta(days=MAX_DAYS_AHEAD):
        raise InvalidInputError(f"Bookings open at most {MAX_DAYS_AHEAD} days ahead.")


def refund_on_cancel(start: datetime, deposit: float, now: datetime) -> float:
    """Full deposit back if cancelled at least 24 h before; otherwise nothing."""
    return deposit if start - now >= timedelta(hours=FREE_CANCEL_HOURS) else 0.0
