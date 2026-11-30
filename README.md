# SahaBook — Halı Saha Booking Manager

**COE203 · Advanced Python · Project 3**

Halı saha (5-a-side football pitch) businesses in Istanbul still take bookings by phone and WhatsApp. That leads to double bookings, unclear prices, and teams that never show up. SahaBook is a booking manager for one pitch business. It has a command line and a web schedule, both built on the same rules and the same SQLite database.

![SahaBook day schedule](docs/schedule.png)

## Business rules (in `saha/models.py` and `saha/booking.py`)

| Rule | Value |
|---|---|
| Opening hours | 09:00–24:00; a booking is 1 or 2 hours and starts on the hour |
| Booking window | not in the past, at most 30 days ahead |
| Peak price | weekday evenings from 18:00 and all weekend: +30 %, priced hour by hour |
| Rounding | prices round to the nearest 50 TL |
| Deposit (kapora) | 30 % of the price, paid when booking |
| Cancellation | 24 h or more before the game: deposit refunded; later: deposit kept |
| No-shows | 3 no-shows block the customer from booking |
| Double booking | a pitch cannot have two overlapping bookings (checked inside a transaction) |
| Phone format | Turkish mobile, `05XXXXXXXXX` |

## Installation

Python 3.12 or newer.

```bash
pip install -r requirements.txt
```

## Usage

Run these in order on a new database:

```bash
python main.py add-pitch "Saha A" 1500                          # name, normal hourly price (TL)
python main.py add-customer "Galata FC" 05321234567
python main.py book "Saha A" 05321234567 "2026-12-20 20:00" --hours 2   # booking 1
python main.py book "Saha A" 05321234567 "2026-12-20 15:00"            # booking 2
python main.py schedule 2026-12-20                              # free and booked hours
python main.py cancel 2                                         # refund depends on timing
python main.py report 2026-12                                   # income, kept deposits, occupancy
python main.py backup friday                                    # copy to backups/friday.db
python main.py serve                                            # web schedule on http://127.0.0.1:5000
```

After a game has started, the owner closes it:

```bash
python main.py finish 1              # the team played
python main.py finish 1 --no-show    # the team did not come (3 no-shows = blocked)
```

Before the start time, `finish` refuses with "This game has not started yet."

Every command accepts `--db FILE` (default `sahabook.db`) and `-v` for log messages. `python main.py --help` lists all commands.

Bad input never shows a Python traceback. Wrong dates, negative or non-numeric prices, unknown pitches, overlapping bookings, backup names with `/` or `..`, and Ctrl+C all end with a one-line message and a non-zero exit code.

## Tests

```bash
python -m unittest -v        # 32 tests, no internet needed
```

## Project structure

| File | What it does |
|---|---|
| `main.py` | Starts the command line and handles Ctrl+C |
| `saha/models.py` | Business rules: prices, deposits, opening hours, cancellations, phone and date formats (regex) |
| `saha/booking.py` | `SahaBook` class: pitches, customers, bookings, schedule, monthly report |
| `saha/database.py` | `Database` class: SQLite schema (STRICT, CHECK, foreign keys), transactions, backups |
| `saha/errors.py` | Error classes that the CLI and web page show as messages |
| `saha/cli.py` | argparse command line with 10 sub-commands |
| `saha/web.py` | Flask web interface: day schedule, booking form, cancel buttons |
| `saha/templates/schedule.html`, `saha/static/style.css` | Web page and its style |
| `tests/` | 32 unit tests for the rules, the database actions, the CLI and the web page |
| `docs/schedule.png` | Screenshot used in this README |
| `contributions/` | One file per member: `NAME_STUDENTID_GITHUBUSERNAME.md` |

## Team

| Name | Student ID |
|---|---|
| Amr Khaled Mostafa Kamal | 220901707 |
| Rahaf Elnazier Ali | 2305025319 |
| Abdullah Al Shawaf | 2309116128 |
| Abdulaziz Alzomi | 2509111076 |
| Mohannad Turkman | 220911358 |
