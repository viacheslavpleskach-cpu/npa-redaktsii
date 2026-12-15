"""v4.2.9: виноски верхнім індексом після слова і на початку рядка; ознака втрати символів формул.

Автор: В'ячеслав Плескач.

Реальний випадок (Податковий кодекс 2755-17, ed20261128; звірка в Chrome 15.12.2026): HTML API подає виноску
«води підземні¹⁾» як «води підземні - 1 )», а на початку рядка — «- 1) З 1 січня 2019 року …»; у TXT API —
«підземні1)», «1) З 1 січня …». Через це 4.2.7 зупинялася на першій виносці й не відновлювала ні 35 номерів
статей з індексами, ні символи «∑» (у TXT — «е»), «Σ» («S»), «×» («ґ»). Після 4.2.9 текст строго (з індексами)
збігається із сайтом у 315 статтях з 315.
Скан архіву 15.12.2026 (symbol_loss між сусідніми редакціями): інших втрат символів, крім 2755-17 ed20261128, немає;
1058-15 «х»/«⋅» — справжня зміна запису формули (сайт), звідси drop_confirmed_symbols.
"""
import unittest

from helpers import S
from test_v4_2_7_html_symvoly import page

ED = "20200101"


class TestFootnotes(unittest.TestCase):
    def test_footnote_after_word_and_line_start(self):
        txt = ("Стаття 391. Ставки\nкорисні копалини, води підземні1), води поверхневі\n"
               "{Примітку 1) пункту 252.20 виключено}\n1) З 1 січня 2019 року еподат.зобов = S ґ 2.\n")
        html = page(["Стаття 39 - 1. Ставки", "корисні копалини, води підземні - 1 ), води поверхневі",
                     "{Примітку - 1) пункту 252.20 виключено }", "- 1) З 1 січня 2019 року ∑подат.зобов = Σ × 2."])
        fixed, n, why, osn = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual((n, osn), (1, "txt"))
        self.assertIn("Стаття 39-1. Ставки", fixed)
        self.assertIn("води підземні-1), води", fixed)
        self.assertIn("{Примітку -1) пункту", fixed)  # пробіл з TXT зберігається
        self.assertIn("\n-1) З 1 січня 2019 року ∑подат.зобов = Σ × 2.", fixed)
        self.assertEqual(S._LAST_HTML_FIX["vynosky"], 3)
        self.assertEqual(S._LAST_HTML_FIX["symvoly"], {"е→∑": 1, "S→Σ": 1, "ґ→×": 1})

    def test_ordinary_dash_kept(self):
        # « - 10» після слова — звичайне тире: у TXT воно є, нічого не вставляється
        txt = "Стаття 151. Строки\nдля суб'єктів малого підприємництва - 10 робочих днів\n"
        html = page(["Стаття 15 - 1. Строки", "для суб'єктів малого підприємництва - 10 робочих днів"])
        fixed, n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertEqual(why, "")
        self.assertEqual(n, 1)
        self.assertIn("підприємництва - 10 робочих", fixed)
        self.assertEqual(S._LAST_HTML_FIX["vynosky"], 0)

    def test_different_digit_after_word_rejected(self):
        txt = "Стаття 151. Ставки\nводи підземні2), води\n"
        html = page(["Стаття 15 - 1. Ставки", "води підземні - 1 ), води"])
        fixed, _n, why, _o = S.restore_superscripts_from_html(txt, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertIn("зміст HTML відрізняється", why)


class TestSymbolLoss(unittest.TestCase):
    PREV = "Стаття 590. Умови\nкоефіцієнт (Кпокр) ≥ 0,2; сума ∑подат.зобов за рік.\n"

    def test_symbol_replaced_by_cp1251_char(self):
        new = "Стаття 590. Умови\nкоефіцієнт (Кпокр) і 0,2; сума еподат.зобов за рік.\n"
        self.assertEqual(S.symbol_loss(self.PREV, new), ["∑→е", "≥→і"])
        self.assertEqual(S.loss_label(S.text_loss(self.PREV, new)), "верхні індекси чи символи формул")

    def test_symbol_kept_or_text_amended(self):
        self.assertEqual(S.symbol_loss(self.PREV, self.PREV.replace("за рік", "за квартал")), [])
        # формулу вилучено законом (інший текст, а не один символ cp1251 на тому самому місці)
        self.assertEqual(S.symbol_loss(self.PREV, "Стаття 590. Умови\nкоефіцієнт не визначається.\n"), [])

    def test_label_for_indices_only(self):
        self.assertEqual(S.loss_label(["15-1"]), "верхні індекси")

    def test_issue_with_symbols_is_rechecked_like_indices(self):
        e = {"api_text_issue": "TXT API втрачає верхні індекси чи символи формул (∑→е)",
             "api_check": {"versiia": "4.2.8", "html": "зміст HTML відрізняється від TXT біля «…»"}}
        self.assertTrue(S.needs_issue_recheck(e))


class TestConfirmedByHtml(unittest.TestCase):
    """1058-15: «П = Зп х Кс» у редакціях до 2015 року, «Зп ⋅ Кс» після — так і на сайті (звірка 15.12.2026)."""
    PREV = "Стаття 27. Розмір\nП = Зп ⋅ Кс, де: П - розмір пенсії\n"
    NEW = "Стаття 27. Розмір\nП = Зп х Кс, де: П - розмір пенсії\n"

    def test_html_equal_to_txt_marks_confirmed(self):
        self.assertEqual(S.symbol_loss(self.PREV, self.NEW), ["⋅→х"])
        html = page(["Стаття 27. Розмір", "П = Зп х Кс, де: П - розмір пенсії"])
        fixed, _n, why, _o = S.restore_superscripts_from_html(self.NEW, html, nreg="a-1", ed=ED)
        self.assertIsNone(fixed)
        self.assertTrue(why.startswith("у HTML немає верхніх індексів чи символів"))

    def test_drop_confirmed_symbols(self):
        lost = ["15-1", "⋅→х"]
        self.assertEqual(S.drop_confirmed_symbols(lost, {"html_zbihaietsia_z_txt": True}), ["15-1"])
        self.assertEqual(S.drop_confirmed_symbols(lost, {"problem": "зміст HTML відрізняється"}), lost)


if __name__ == "__main__":
    unittest.main()
