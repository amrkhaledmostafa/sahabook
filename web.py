"""web.py - the Flask user interface: a day schedule you can book and manage."""
from __future__ import annotations

from datetime import date

from flask import Flask, redirect, render_template, request, url_for

from saha.booking import SahaBook
from saha.database import Database
from saha.errors import SahaError
from saha.models import CLOSE_HOUR, OPEN_HOUR, PEAK_FROM, parse_start


def create_app(db_path: str = "sahabook.db") -> Flask:
    app = Flask(__name__)
    saha = SahaBook(Database(db_path))

    def page(day: date, message: str = "", error: str = "", status: int = 200):
        return render_template("schedule.html", day=day, grid=saha.day_schedule(day),
                               pitches=saha.pitches(), peak_from=PEAK_FROM,
                               hours=range(OPEN_HOUR, CLOSE_HOUR),
                               weekend=day.weekday() >= 5,
                               message=message, error=error), status

    def chosen_day() -> date:
        try:
            return date.fromisoformat(request.values.get("day", ""))
        except ValueError:
            return date.today()

    @app.get("/")
    def schedule():
        return page(chosen_day(), message=request.args.get("msg", ""))

    @app.post("/book")
    def book():
        day = chosen_day()
        try:
            hours = int(request.form.get("hours", "1"))
            start = parse_start(f"{day.isoformat()} {request.form.get('hour', '')}")
            b = saha.book(request.form.get("pitch", ""), request.form.get("phone", ""),
                          start, hours)
        except (SahaError, ValueError) as error:
            return page(day, error=str(error), status=400)
        msg = (f"Booking #{b['id']} confirmed: {b['price']:.0f} TL, "
               f"deposit {b['deposit']:.0f} TL")
        return redirect(url_for("schedule", day=day.isoformat(), msg=msg))

    @app.post("/cancel/<int:booking_id>")
    def cancel(booking_id: int):
        day = chosen_day()
        try:
            refund = saha.cancel(booking_id)
        except SahaError as error:
            return page(day, error=str(error), status=400)
        msg = f"Booking #{booking_id} cancelled, refund {refund:.0f} TL"
        return redirect(url_for("schedule", day=day.isoformat(), msg=msg))

    return app
