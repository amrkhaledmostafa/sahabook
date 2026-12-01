"""The command line and the web page: clear messages, never a traceback."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

from saha.cli import main
from saha.web import create_app


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.old)
        shutil.rmtree(self.dir)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(args))
            except SystemExit as exit_:
                code = exit_.code
        return code, out.getvalue(), err.getvalue()

    def test_book_from_the_command_line(self):
        day = (date.today() + timedelta(days=2)).isoformat()
        self.run_cli("add-pitch", "Saha A", "1500")
        self.run_cli("add-customer", "Galata FC", "05321234567")
        code, out, _ = self.run_cli("book", "Saha A", "05321234567", f"{day} 15:00")
        self.assertEqual(code, 0)
        self.assertIn("1500 TL", out)

    def test_bad_numbers_and_dates_exit_cleanly(self):
        for args in [("add-pitch", "X", "-5"), ("add-pitch", "X", "nan"),
                     ("schedule", "05/12/2026"), ("serve", "--port", "80")]:
            with self.subTest(args=args):
                code, _, err = self.run_cli(*args)
                self.assertEqual(code, 2)
                self.assertNotIn("Traceback", err)
                self.assertIn("error: argument", err)

    def test_business_error_has_one_clear_line(self):
        code, _, err = self.run_cli("cancel", "99")
        self.assertEqual((code, err.strip()), (1, "Error: No booking with id 99."))

    def test_backup_stays_inside_backups_folder(self):
        code, _, err = self.run_cli("backup", "../../outside")
        self.assertEqual(code, 1)
        self.assertIn("only use letters", err)
        code, out, _ = self.run_cli("backup", "monday")
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(os.path.join("backups", "monday.db")))

    def test_ctrl_c(self):
        with mock.patch("saha.cli.run", side_effect=KeyboardInterrupt):
            code, _, err = self.run_cli("report", "2026-12")
        self.assertEqual(code, 130)
        self.assertIn("Cancelled", err)

    def test_database_in_missing_folder(self):
        code, _, err = self.run_cli("--db", "/no/such/folder/x.db", "report", "2026-12")
        self.assertEqual(code, 1)
        self.assertIn("cannot open database", err)


class WebTests(unittest.TestCase):
    def setUp(self):
        handle, self.db = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        app = create_app(self.db)
        self.client = app.test_client()
        self.day = (date.today() + timedelta(days=2)).isoformat()
        main(["--db", self.db, "add-pitch", "Saha A", "1500"])
        main(["--db", self.db, "add-customer", "Galata FC", "05321234567"])

    def tearDown(self):
        os.remove(self.db)

    def post_booking(self, hour="20:00", phone="05321234567"):
        return self.client.post("/book", data={"day": self.day, "pitch": "Saha A",
                                               "phone": phone, "hour": hour, "hours": "1"})

    def test_schedule_page_and_booking(self):
        self.assertEqual(self.client.get(f"/?day={self.day}").status_code, 200)
        self.assertEqual(self.post_booking().status_code, 302)
        self.assertIn(b"Galata FC", self.client.get(f"/?day={self.day}").data)

    def test_double_booking_shows_message(self):
        self.post_booking()
        response = self.post_booking()
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"already booked", response.data)

    def test_bad_phone_and_hours_show_message(self):
        self.assertEqual(self.post_booking(phone="123").status_code, 400)
        response = self.client.post("/book", data={"day": self.day, "pitch": "Saha A",
                                                   "phone": "05321234567", "hour": "20:00",
                                                   "hours": "abc"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
