"""v4.2.0: дата DocumentDate — за київським часом.

Автор: В'ячеслав Плескач.

Портал повертає DocumentDate як «дата редакції + поточний час доби за Києвом» у GMT; з 00:00 до ~03:00
за Києвом дата за GMT — попередній день (заміри 28–29.11.2026).
"""
import datetime as dt
import unittest
from unittest import mock

from helpers import S, http_date_for

CASES = [
    # (заголовок, очікувана дата редакції)
    ("Thu, 14 Nov 2024 23:00:00 GMT", "20241115"),   # 01:00 EET — заміряно 29.11.2026 для ed20241115
    ("Thu, 22 Oct 2026 22:00:00 GMT", "20261023"),   # 01:00 EEST — заміряно для ed20261023
    ("Fri, 15 Nov 2024 08:00:00 GMT", "20241115"),   # 10:00 EET — заміряно 28.11.2026
    ("Sun, 27 Mar 2022 07:25:00 GMT", "20220327"),   # день переходу на літній час
    ("Fri, 15 Nov 2024 21:30:00 GMT", "20241115"),   # 23:30 EET — пізній вечір лишається тим самим днем
    ("Fri, 23 Oct 2026 20:30:00 GMT", "20261023"),   # 23:30 EEST
    ("Sat, 28 Mar 2026 22:30:00 GMT", "20260329"),   # 00:30 EET 29.03 (до переходу о 01:00 UTC)
    ("Sun, 29 Mar 2026 21:30:00 GMT", "20260330"),   # 00:30 EEST 30.03 (після переходу)
    ("Sat, 24 Oct 2026 21:30:00 GMT", "20261025"),   # 00:30 EEST 25.10 (до переходу о 01:00 UTC)
    ("Sun, 25 Oct 2026 22:30:00 GMT", "20261026"),   # 00:30 EET 26.10 (після переходу)
]


class KyivDate(unittest.TestCase):
    def test_header_cases(self):
        for raw, expected in CASES:
            with self.subTest(raw=raw):
                self.assertEqual(S._date_from_http_header(raw), expected)

    def test_header_cases_without_tz_database(self):
        with mock.patch.object(S, "KYIV_TZ", None):
            for raw, expected in CASES:
                with self.subTest(raw=raw):
                    self.assertEqual(S._date_from_http_header(raw), expected)

    def test_fallback_matches_zoneinfo(self):
        if S.KYIV_TZ is None:
            self.skipTest("немає бази часових поясів")
        t = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
        end = dt.datetime(2031, 1, 1, tzinfo=dt.timezone.utc)
        while t < end:
            with mock.patch.object(S, "KYIV_TZ", None):
                fb = S.kyiv_date(t)
            self.assertEqual(fb, S.kyiv_date(t), t.isoformat())
            t += dt.timedelta(hours=7, minutes=13)

    def test_helper_format_and_plain_dates_unchanged(self):
        self.assertEqual(S._date_from_http_header(http_date_for("20200101")), "20200101")
        self.assertEqual(S._date_from_http_header("15.11.2024"), "20241115")
        self.assertEqual(S._date_from_http_header("2024-11-15"), "20241115")
        self.assertIsNone(S._date_from_http_header("не дата"))

    def test_validate_accepts_night_response(self):
        headers = {"DocumentDate": "Thu, 14 Nov 2024 23:00:00 GMT"}
        self.assertEqual(S.validate_document_date(headers, requested_ed="20241115"), "20241115")
        self.assertEqual(S.validate_document_date(headers, expected_current_ed="20241115"), "20241115")
        with self.assertRaises(S.EditionDateMismatch):
            S.validate_document_date(headers, requested_ed="20241114")


if __name__ == "__main__":
    unittest.main()
