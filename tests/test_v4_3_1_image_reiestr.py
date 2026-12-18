"""v4.3.1: формула-зображення усередині рядка HTML і регістр заголовків не зупиняють відновлення індексів.

Автор: В'ячеслав Плескач.

Реальні випадки (звірка в Chrome 18.12.2026, позначки справжні — лише верхні індекси):
- 4061-17 ed20121202: у TXT API «РОЗДІЛ VIII», у HTML API і на сайті «Розділ VIII» — звірка TXT/HTML зупинялася
  на заголовку, тож у ст. 115 лишалися «пунктом 71», «71)» замість «7-1»;
- 1210-2011-п ed20250911: після формули-зображення HTML API має рядок «[ image ],» (у TXT — лише «,»), а
  html_text_lines прибирала тільки рядок, що складався з самого «[ image ]», — лишалися «Пункт 91», «151.».
Після 4.3.1 обидва тексти, відновлені за HTML API, відрізняються від сайту нічим (рядки 729, 1535–1536 у 4061-17;
77, 108–109 у 1210-2011-п).
"""
import unittest

from helpers import S
from test_v4_2_7_html_symvoly import page

ED = "20200101"


class TestImageInLine(unittest.TestCase):
    def test_image_with_comma(self):
        txt = ("Кзс, що визначається за формулою:\n,\n{Пункт 9 доповнено абзацом}\n"
               "{Пункт 91 виключено}\n151. Особам, які мають право\n")
        html = page(["Кзс, що визначається за формулою:", "[ image ],", "{Пункт 9 доповнено абзацом}",
                     "{Пункт 9 - 1 виключено}", "15 - 1. Особам, які мають право"])
        fixed, n, why, osn = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual((n, osn), (2, "txt"))
        self.assertIn("за формулою:\n,\n{Пункт 9 доповнено", fixed)
        self.assertIn("{Пункт 9-1 виключено}", fixed)
        self.assertIn("\n15-1. Особам", fixed)

    def test_image_lines_removed(self):
        lines, _m = S.html_text_lines(page(["перед", "[ image ]", "[ image ],", "текст [ image ] далі"]))
        self.assertEqual(lines, ["перед", ",", "текст далі"])


class TestHeadingCase(unittest.TestCase):
    def test_heading_case_taken_from_html(self):
        txt = ("Стаття 62. Визнання\n1. Вибори вважаються такими, що не відбулися.\nРОЗДІЛ VIII\n"
               "ІНФОРМАЦІЙНЕ ЗАБЕЗПЕЧЕННЯ\nСтаття 115. Зміни\nдоповнити пунктом 71 такого змісту:\n\"71) встановлює\n")
        html = page(["Стаття 62. Визнання", "1. Вибори вважаються такими, що не відбулися.", "Розділ VIII",
                     "ІНФОРМАЦІЙНЕ ЗАБЕЗПЕЧЕННЯ", "Стаття 115. Зміни", "доповнити пунктом 7 - 1 такого змісту:",
                     "\"7 - 1) встановлює"])
        fixed, n, why, osn = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual((n, osn), (2, "txt"))
        self.assertIn("\nРозділ VIII\nІНФОРМАЦІЙНЕ", fixed)
        self.assertIn("пунктом 7-1 такого", fixed)
        self.assertIn("\"7-1) встановлює", fixed)
        self.assertEqual(S._LAST_HTML_FIX["reiestr"], 5)

    def test_case_only_is_not_a_fix(self):
        # лише регістр, індексів немає — текст TXT не змінюється
        txt = "Стаття 1. Загальні\nРОЗДІЛ I\n"
        html = page(["Стаття 1. Загальні", "Розділ I"])
        fixed, n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertIn("немає верхніх індексів", why)

    def test_other_letter_still_rejected(self):
        txt = "Стаття 151. Строк\nдесять днів\n"
        html = page(["Стаття 15 - 1. Строк", "двадцять днів"])
        fixed, _n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertIn("зміст HTML відрізняється", why)


class TestRecheck(unittest.TestCase):
    def test_flags_before_431_rechecked(self):
        for html_note in ("зміст HTML відрізняється від TXT біля «зі вважаються такими, що не відбулися. РОЗДІЛ VIII»"
                          " (і поза примітками)",
                          "зміст HTML відрізняється від TXT біля «(Кзс), що визначається за формулою: ,»"):
            e = {"api_text_issue": "TXT API втрачає верхні індекси (7-1); номери з верхніми індексами і формули "
                                   "звіряти із сайтом",
                 "api_check": {"versiia": "4.2.10", "html": html_note}}
            self.assertTrue(S.needs_issue_recheck(e))

    def test_flags_from_431_not_rechecked(self):
        e = {"api_text_issue": "TXT API втрачає верхні індекси (7-1)",
             "api_check": {"versiia": "4.3.1", "html": "зміст HTML відрізняється від TXT біля «…»"}}
        self.assertFalse(S.needs_issue_recheck(e))


if __name__ == "__main__":
    unittest.main()
