"""v4.2.4: текст HTML API замість неточного TXT API (за збігу зі старим текстом) і --pryiniaty-api.

Автор: В'ячеслав Плескач.
"""
import json
import unittest

from helpers import S, http_date_for
from test_v4_1_9_html_superscripts import (NREG, OLD, SAME, LOST, body_of, card, html_page, htm_url, repair,
                                           world)

# TXT API з текстом іншої редакції окремої статті (так у КАС, КУпАП, КПК 2012–2014) і втраченими індексами.
WRONG = LOST.replace("Суддя зобов'язаний діяти", "Особа може діяти")
# TXT API із зайвою закривальною лапкою перед наступною статтею (КК 2014, КУпАП 2012).
QUOTE = SAME.replace("15-17 днів.\n", "15-17 днів\".\n")


class TestHtmlInsteadOfTxt(unittest.TestCase):
    def test_wrong_txt_html_matches_old(self):
        root, sess, client = world(WRONG, SAME)
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn("збережено текст HTML API", out)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["text_status"], "verified")
        self.assertEqual(e["text_source"], "html-api")
        self.assertNotIn("api_text_issue", e)
        self.assertEqual(e["api_text_fix"]["osnova"], "html-zbih-zi-starym")
        self.assertIn("зміст відрізняється", e["api_text_fix"]["txt_api"]["problema"])
        self.assertIn("Стаття 15-1.", body_of(root))
        self.assertIn("Суддя зобов", body_of(root))
        p = root / "akty" / NREG / "red" / "20200101.txt"
        self.assertEqual(S.classify_text_file(p, "20200101", NREG)[0], "verified")
        # HTML завантажено один раз, хоча його використовували дві перевірки.
        self.assertEqual(sum(1 for u, _ in sess.calls if u == htm_url(NREG, "20200101")), 1)

    def test_stray_quote_in_txt(self):
        root, _, client = world(QUOTE, SAME)
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["text_source"], "html-api")
        self.assertNotIn('днів".', body_of(root))

    def test_html_also_differs_keeps_old(self):
        root, _, client = world(WRONG, WRONG.replace("Стаття 151.", "Стаття 15-1.").replace("пунктом 211", "пунктом 21-1"))
        p = root / "akty" / NREG / "red" / "20200101.txt"
        before = p.read_bytes()
        rc, out = repair(root, client)
        self.assertIn("залишено старий текст", out)
        self.assertEqual(p.read_bytes(), before)
        e = card(root)["redaktsii"][0]
        self.assertIn("зміст HTML теж відрізняється", e["api_check"]["html"])

    def test_html_wrong_date_keeps_old(self):
        root, _, client = world(WRONG, SAME, html_ed="20210101")
        p = root / "akty" / NREG / "red" / "20200101.txt"
        before = p.read_bytes()
        repair(root, client)
        self.assertEqual(p.read_bytes(), before)
        self.assertIn("api_text_issue", card(root)["redaktsii"][0])

    def test_manual_flag_rechecked_and_replaced(self):
        root, _, client = world(WRONG, SAME)
        c = card(root)
        c["redaktsii"][0]["api_text_issue"] = ("TXT API містить главу 41-1, якої немає в цій редакції на сайті, "
                                               "і втрачає верхні індекси; залишено текст браузерного імпорту")
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertEqual(card(root)["redaktsii"][0]["text_source"], "html-api")


class TestAcceptApi(unittest.TestCase):
    NEW = SAME.replace("у строк 15-17 днів.", "у строк 15-17 днів. Новий абзац закону про зміни.")

    def test_without_prychyna_refused(self):
        root, _, client = world(self.NEW, self.NEW)
        p = root / "akty" / NREG / "red" / "20200101.txt"
        before = p.read_bytes()
        rc, out = repair(root, client, pryiniaty_api=True, ed="20200101", prychyna=None)
        self.assertEqual(rc, 2)
        self.assertEqual(p.read_bytes(), before)

    def test_not_accepted_without_flag(self):
        root, _, client = world(self.NEW, self.NEW)
        rc, out = repair(root, client)
        self.assertIn("залишено старий текст", out)

    def test_accepted(self):
        root, _, client = world(self.NEW.replace("Стаття 15-1.", "Стаття 151.").replace("пунктом 21-1", "пунктом 211"),
                                self.NEW)
        rc, out = repair(root, client, pryiniaty_api=True, ed="20200101", prychyna="звірено із сайтом 11.12.2026")
        self.assertEqual(rc, 0, out)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["text_status"], "verified")
        self.assertEqual(e["pryiniato_vlasnykom"]["prychyna"], "звірено із сайтом 11.12.2026")
        self.assertNotIn("api_text_issue", e)
        self.assertIn("Новий абзац", body_of(root))
        self.assertIn("Стаття 15-1.", body_of(root))  # індекси — з HTML

    def test_wrong_edition_refused(self):
        root, _, client = world(self.NEW, self.NEW)
        rc, out = repair(root, client, pryiniaty_api=True, ed="20210101", prychyna="x")
        self.assertEqual(rc, 2)
        self.assertIn("не знайдено", out)


class TestRecheckThreshold(unittest.TestCase):
    def test_flags_of_4_2_3_rechecked(self):
        self.assertEqual(S.VERSION, "4.2.4")
        self.assertTrue(S.needs_issue_recheck({"api_text_issue": "зміст TXT API відрізняється …",
                                               "api_check": {"versiia": "4.2.3"}}))
        self.assertFalse(S.needs_issue_recheck({"api_text_issue": "зміст TXT API відрізняється …",
                                                "api_check": {"versiia": "4.2.4"}}))


if __name__ == "__main__":
    unittest.main()


class TestAcceptFromFile(unittest.TestCase):
    NEW = TestAcceptApi.NEW

    def _write(self, root, data):
        (root / "dani").mkdir(exist_ok=True)
        (root / "dani" / "pryiniaty_api.json").write_text(data, encoding="utf-8")

    def test_daily_portion_applies_owner_decision(self):
        root, _, client = world(self.NEW, self.NEW)
        c = card(root)
        c["redaktsii"][0]["api_text_issue"] = "зміст TXT API відрізняється від тексту браузерного імпорту"
        c["redaktsii"][0]["api_check"] = {"versiia": S.VERSION}
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        self._write(root, json.dumps({NREG: {"20200101": "звірено із сайтом 11.12.2026"}}, ensure_ascii=False))
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["pryiniato_vlasnykom"]["prychyna"], "звірено із сайтом 11.12.2026")
        self.assertEqual(e["text_status"], "verified")
        self.assertIn("Новий абзац", body_of(root))

    def test_broken_file_ignored(self):
        root, _, client = world(self.NEW, self.NEW)
        self._write(root, "{не json")
        p = root / "akty" / NREG / "red" / "20200101.txt"
        before = p.read_bytes()
        rc, out = repair(root, client)
        self.assertIn("не прочитано", out)
        self.assertEqual(p.read_bytes(), before)
