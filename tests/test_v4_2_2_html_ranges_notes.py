"""v4.2.2: діапазони й римські номери з індексами; розбіжність TXT і HTML лише в примітках.

Автор: В'ячеслав Плескач.
"""
import unittest

from helpers import S
from test_v4_1_9_html_superscripts import NREG


def page(lines, ed="20200101"):
    d = f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}"
    body = "".join(f"<p>{x}</p>\n" for x in lines)
    return (f'<html><head><meta name="Nreg" content="{NREG}"></head><body><h3>Текст документа від {d}:</h3>\n'
            f"{body}<p>© Офіційний вебпортал парламенту України</p></body></html>")


HTML_LINES = ['Кодекс', '{Із змінами, внесеними згідно із Законом № 1 від 01.01.2013, ВВР, 2014, № 8, ст.90'
              '</p><p><a href="#">ВВР, 2014, № 12, ст.178</a> }',
              'Розділ <a href="#">XII</a> - 1', 'Провадження за статтями 43<a href="#n1"> - 1</a>-43<a> - 10</a>.',
              'Пункт 1-3 і роки 2013 - 2014.']
TXT = ("Кодекс\n{Із змінами, внесеними згідно із Законом № 1 від 01.01.2013, ВВР, 2014, № 8, ст.90}\n"
       "Розділ XII1\nПровадження за статтями 431-4310.\nПункт 1-3 і роки 2013-2014.\n")


class TestRangesRoman(unittest.TestCase):
    def test_range_and_roman_restored(self):
        doc = page(['Кодекс', 'Розділ XII - 1', 'Провадження за статтями 43 - 1-43 - 10.',
                    'Пункт 1-3 і роки 2013 - 2014.'])
        txt = "Кодекс\nРозділ XII1\nПровадження за статтями 431-4310.\nПункт 1-3 і роки 2013-2014.\n"
        fixed, n, why, osnova = S.restore_superscripts_from_html(txt, doc, nreg=NREG, ed="20200101")
        self.assertEqual(why, "")
        self.assertEqual(osnova, "txt")
        self.assertEqual(n, 3)
        self.assertIn("Розділ XII-1", fixed)
        self.assertIn("статтями 43-1-43-10.", fixed)
        self.assertIn("2013-2014", fixed)


class TestNotesOnly(unittest.TestCase):
    def test_notes_difference_takes_html(self):
        fixed, n, why, osnova = S.restore_superscripts_from_html(TXT, page(HTML_LINES), nreg=NREG, ed="20200101")
        self.assertEqual(why, "")
        self.assertEqual(osnova, "html")
        self.assertIn("ВВР, 2014, № 12, ст.178}", fixed)  # пробіл перед «}» прибрано
        self.assertIn("Розділ XII-1", fixed)
        self.assertIn("статтями 43-1-43-10.", fixed)

    def test_difference_outside_notes_rejected(self):
        txt = TXT.replace("Провадження", "Розгляд")
        fixed, _, why, _ = S.restore_superscripts_from_html(txt, page(HTML_LINES), nreg=NREG, ed="20200101")
        self.assertIsNone(fixed)
        self.assertIn("поза примітками", why)


class TestRecheckOnce(unittest.TestCase):
    def test_recheck_not_repeated_by_same_version(self):
        from test_v4_1_9_html_superscripts import LOST, card, repair, world
        root, sess, client = world(LOST)  # .htm → 404: позначка з versiia
        repair(root, client)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["api_check"]["versiia"], S.VERSION)
        n = len(sess.calls)
        rc, out = repair(root, client, api_text_issue=True, include_legacy=False)
        self.assertIn("Відновлювати нічого", out)  # цією версією вже перевірено
        self.assertEqual(len(sess.calls), n)
        # стара позначка (до 4.2.2, без versiia) — перевіряється повторно
        import json
        c = card(root)
        c["redaktsii"][0]["api_check"].pop("versiia")
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        rc, out = repair(root, client)  # щоденна порція: лише --include-legacy
        self.assertGreater(len(sess.calls), n)
        self.assertIn("залишено старий текст", out)
        n = len(sess.calls)
        rc, out = repair(root, client)  # наступного дня — вже не завантажує
        self.assertEqual(len(sess.calls), n)
        self.assertIn("пропущено", out)


if __name__ == "__main__":
    unittest.main()
