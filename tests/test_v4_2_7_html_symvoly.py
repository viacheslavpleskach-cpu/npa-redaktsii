"""v4.2.7: відновлення індексів за HTML API, коли TXT втратив символи шрифту Symbol, а HTML — текст посилання.

Автор: В'ячеслав Плескач.

Реальні випадки (звірка в Chrome 13.12.2026):
* 4495-17 ed20261023: TXT API — «(Кпокр) і 0,2», «(Кфін) Ј 9» (коди Symbol 0xB3, 0xA3 прочитано як cp1251), HTML і сайт —
  «≥ 0,2», «≤ 9»; плюс 855 втрачених верхніх індексів;
* 3460-20 ed20240921: HTML API — «пунктів 1 і <a href="/go/2456-17">/go/2456-17 <i class="fa fa-external-link …"></i></a>
  <a href="/go/2456-17"> - 1</a>» (текст посилання «1» замінено адресою), сайт — «пунктів 1 і 1-1».
Після 4.2.7 обидва тексти строго (з індексами) збігаються із сайтом постатейно.
"""
import unittest

from helpers import S
from test_v4_1_9_html_superscripts import html_page

ED = "20200101"


def page(paras: list[str], ed: str = ED) -> str:
    """HTML API: абзаци як є (індекси вже у вигляді « - 1»)."""
    return html_page("\n".join(paras), ed).replace("Стаття 15 - 1 .", "Стаття 15 - 1.")


LINK = ('<a href="/go/2456-17">/go/2456-17 <i class="fa fa-external-link icon-info" aria-hidden="true" '
        'title="Вебсторінка"></i></a><a href="/go/2456-17"> - 1</a>')


class TestSymbolFont(unittest.TestCase):
    def test_symbol_chars_and_indices(self):
        txt = "Стаття 191. Умови\nкоефіцієнт покриття (Кпокр) і 0,2; коефіцієнт фінансування (Кфін) Ј 9.\n"
        html = page(["Стаття 19 - 1. Умови", "коефіцієнт покриття (Кпокр) ≥ 0,2; коефіцієнт фінансування (Кфін) ≤ 9."])
        fixed, n, why, osn = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual(osn, "txt")
        self.assertEqual(n, 1)
        self.assertIn("Стаття 19-1. Умови", fixed)
        self.assertIn("(Кпокр) ≥ 0,2", fixed)
        self.assertIn("(Кфін) ≤ 9.", fixed)
        self.assertEqual(S._LAST_HTML_FIX["symvoly"], {"і→≥": 1, "Ј→≤": 1})

    def test_cp1251_letter_difference_still_rejected(self):
        # «ї» є в cp1251 — це розбіжність змісту, а не втрата символу
        txt = "Стаття 191. Умови\nстрок і 0,2.\n"
        html = page(["Стаття 19 - 1. Умови", "строк ї 0,2."])
        fixed, _n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertIn("зміст HTML відрізняється", why)

    def test_symbols_without_lost_indices_accepted_since_4_2_9(self):
        # до 4.2.9 — відмова («немає верхніх індексів»); з 4.2.9 відновлення символів приймається й без індексів
        txt = "Стаття 1. Умови\n(Кпокр) і 0,2.\n"
        html = page(["Стаття 1. Умови", "(Кпокр) ≥ 0,2."])
        fixed, n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual((why, n), ("", 0))
        self.assertIn("(Кпокр) ≥ 0,2.", fixed)


class TestLinkAsUrl(unittest.TestCase):
    def test_link_text_taken_from_txt(self):
        txt = "Стаття 10. Доходи\nяк виняток з пунктів 1 і 11 частини першої статті 64 Кодексу.\n"
        html = page(["Стаття 10. Доходи", f"як виняток з пунктів 1 і {LINK} частини першої статті 64 Кодексу."])
        fixed, n, why, osn = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual((n, osn), (1, "txt"))
        self.assertIn("пунктів 1 і 1-1 частини", fixed)
        self.assertEqual(S._LAST_HTML_FIX["z_txt_zamist_posylan"], 1)

    def test_link_with_different_following_text_rejected(self):
        txt = "Стаття 10. Доходи\nз пунктів 1 і 11 частини другої статті 64.\n"
        html = page(["Стаття 10. Доходи", f"з пунктів 1 і {LINK} частини першої статті 64."])
        fixed, _n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertIn("зміст HTML відрізняється", why)

    def test_link_placeholder_only_for_url_text(self):
        lines, _m = S.html_text_lines(page(["Стаття 1. Текст", 'за <a href="/go/2456-17">пунктом 1</a> Кодексу']))
        self.assertNotIn("\x01", "\n".join(lines))
        lines, _m = S.html_text_lines(page(["Стаття 1. Текст", f"за пунктом {LINK} Кодексу"]))
        self.assertIn("\x01 - 1", "\n".join(lines))


class TestRecheck(unittest.TestCase):
    ISSUE = "TXT API втрачає верхні індекси (19-1 у попередній редакції записані через дефіс); номери …"

    def entry(self, versiia, html):
        return {"api_text_issue": self.ISSUE, "api_check": {"versiia": versiia, "html": html}}

    def test_html_mismatch_rechecked_once(self):
        h = "зміст HTML відрізняється від TXT біля «(Кпокр) і 0,2» (і поза примітками)"
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.6", h)))
        # 4.2.9 (виноски після слова) — ще одна повторна перевірка; 4.3.1 («[ image ]» у рядку, регістр) — ще одна;
        # позначка 4.3.1 — ні
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.7", h)))
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.9", h)))
        self.assertFalse(S.needs_issue_recheck(self.entry("4.3.1", h)))

    def test_other_reasons_not_rechecked(self):
        self.assertFalse(S.needs_issue_recheck(self.entry("4.2.6", "у HTML немає верхніх індексів, яких бракує в TXT")))
        # з 4.2.10 позначку без перевірки HTML перевіряють один раз (test_v4_2_10_nepereviryni)
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.6", "HTML не перевірявся: текст збережено перерваним запуском до v4.2.6")))


if __name__ == "__main__":
    unittest.main()
