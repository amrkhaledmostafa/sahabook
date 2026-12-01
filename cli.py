"""cli.py - the command line (argparse sub-commands)."""
from __future__ import annotations

import argparse
import logging
import math
import sys
from datetime import date

from saha.booking import SahaBook
from saha.database import Database
from saha.errors import SahaError
from saha.models import parse_start


def price(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a number") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a number greater than 0")
    return value


def port(text: str) -> int:
    if not text.isdigit() or not 1024 <= int(text) <= 65535:
        raise argparse.ArgumentTypeError("must be a whole number from 1024 to 65535")
    return int(text)


def day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("use the format YYYY-MM-DD") from None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="main.py", description="SahaBook: halı saha bookings.")
    p.add_argument("--db", default="sahabook.db", help="database file (default sahabook.db)")
    p.add_argument("-v", "--verbose", action="store_true", help="show log messages")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add-pitch", help="add a pitch and its hourly price (TL)")
    a.add_argument("name")
    a.add_argument("price", type=price)

    c = sub.add_parser("add-customer", help="register a customer")
    c.add_argument("name")
    c.add_argument("phone", help="Turkish mobile, e.g. 05321234567")

    b = sub.add_parser("book", help="book a pitch")
    b.add_argument("pitch")
    b.add_argument("phone")
    b.add_argument("start", help="'YYYY-MM-DD HH:00', e.g. '2026-12-05 20:00'")
    b.add_argument("--hours", type=int, default=1, choices=[1, 2])

    x = sub.add_parser("cancel", help="cancel a booking (deposit back if 24 h before)")
    x.add_argument("booking_id", type=int)

    f = sub.add_parser("finish", help="after the game: played or no-show")
    f.add_argument("booking_id", type=int)
    f.add_argument("--no-show", action="store_true", help="the team did not come")

    s = sub.add_parser("schedule", help="free and booked hours for one day")
    s.add_argument("day", type=day, nargs="?", default=date.today())

    r = sub.add_parser("report", help="income and occupancy for a month")
    r.add_argument("month", help="YYYY-MM")

    k = sub.add_parser("backup", help="copy the database into backups/NAME.db")
    k.add_argument("name")

    w = sub.add_parser("serve", help="open the web schedule on http://127.0.0.1:PORT")
    w.add_argument("--port", type=port, default=5000, help="1024-65535 (default 5000)")
    return p


def run(args: argparse.Namespace, saha: SahaBook) -> None:
    if args.command == "add-pitch":
        print(f"Added {saha.add_pitch(args.name, args.price).name}")
    elif args.command == "add-customer":
        print(f"Customer #{saha.add_customer(args.name, args.phone)} added")
    elif args.command == "book":
        b = saha.book(args.pitch, args.phone, parse_start(args.start), args.hours)
        print(f"Booking #{b['id']}: {b['price']:.0f} TL, deposit now {b['deposit']:.0f} TL, "
              f"pay {b['pay_at_pitch']:.0f} TL at the pitch")
    elif args.command == "cancel":
        print(f"Cancelled. Refund: {saha.cancel(args.booking_id):.0f} TL")
    elif args.command == "finish":
        print(f"Booking #{args.booking_id}: {saha.finish(args.booking_id, not args.no_show)}")
    elif args.command == "schedule":
        for pitch, hours in saha.day_schedule(args.day).items():
            cells = "".join("#" if b else "." for b in hours.values())
            print(f"{pitch:<12} {cells}   (# booked, . free, from 09:00)")
    elif args.command == "report":
        r = saha.report(args.month)
        print(f"{r['month']}: income {r['income']:.0f} TL (games {r['played']:.0f}, "
              f"kept deposits {r['kept_deposits']:.0f}), no-shows {r['no_shows']}, "
              f"occupancy {r['occupancy']}%")
    elif args.command == "backup":
        print(f"Backup saved: {saha.db.backup(args.name)}")
    elif args.command == "serve":
        from saha.web import create_app
        create_app(args.db).run(port=args.port)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        db = Database(args.db)
    except Exception as error:
        print(f"Error: cannot open database '{args.db}': {error}", file=sys.stderr)
        return 1
    try:
        run(args, SahaBook(db))
        return 0
    except SahaError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled. Nothing was half-saved.", file=sys.stderr)
        return 130
    finally:
        db.close()
