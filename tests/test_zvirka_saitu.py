"""zvirka_saitu.py 1.0: постатейна звірка редакції зі сторінкою сайту (браузер) — офлайн-частина.

Автор: В'ячеслав Плескач.

Еталонні хеші пораховано тією самою функцією JavaScript, що виконується на сторінці (node 22, 15.12.2026), — тест
перевіряє, що Python і браузер нормалізують і хешують текст однаково (включно з символом поза BMP).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skrypty", "zvirka_saitu.py")
_spec = importlib.util.spec_from_file_location("zvirka_saitu", _P)
Z = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Z)

ZRAZOK = ("Стаття 15-1. Строки\nз «1» січня — ’ʼ (254к/96-ВР) ( 4038-12 ) {Примітка {вкладена}} /* x */ | /-а-/ ∑ IV-2 𝔸")
TEKST = ("Стаття 1. Загальні\nТекст першої статті.\n"
         "Стаття 15-1. Строки\nсума ∑подат.зобов за рік.\n"
         "Стаття 16. Кінець\nОстання стаття.\n")
RED = "Редакція від 28.11.2026, підстава - 5064-IX"


class TestHashJsParity(unittest.TestCase):
    def test_same_as_browser(self):
        n = Z.norm(ZRAZOK)
        self.assertEqual(n, 'Стаття15-1.Строкиз"1"січня-\'\'xа∑IV-2𝔸')
        self.assertEqual(Z.fnv(n), "909b5f97")
        self.assertEqual(Z.fnv(Z.loose(n)), "4b200951")

    def test_markup_before_article(self):
        # 1.0.1: «/*Стаття 2.» у TXT API (3668-17) — окрема стаття, як і на сайті
        txt = "Стаття 1. Перша\nтекст.\n/*Стаття 2. Друга\nще текст.\n"
        self.assertEqual([l for l, _v in Z.statti(txt)], ["1", "2"])
        self.assertEqual(Z.norm(dict(Z.statti(txt))["2"]), "Стаття2.Другащетекст.")

    def test_articles_and_js(self):
        self.assertEqual([l for l, _v in Z.statti(TEKST)], ["1", "15-1", "16"])
        js = Z.js_statti(TEKST)
        self.assertTrue(js.startswith("await (async()=>{") and js.endswith("})()"))
        self.assertIn('["15-1","', js)
        self.assertIn('const L="16", Z=5, D=60', Z.js_fragment("16", 5, 60))


class TestZapys(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "akty", "2755-17", "red"))
        os.makedirs(os.path.join(self.root, "dani"))
        self.txt = os.path.join(self.root, "akty", "2755-17", "red", "20261128.txt")
        with open(self.txt, "w", encoding="utf-8") as f:
            f.write("# Джерело: test\n\n" + TEKST)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = Z.main(["--root", self.root, *args])
        return rc, out.getvalue()

    def vidpovid(self, x, red=RED):
        p = os.path.join(self.root, "v.json")
        res = {"red": red, "d": 100, "sup": 0, "n": 3, "s": 3 - len(x), "l": 3 - sum(1 for e in x if e.endswith("|0")),
               "xn": len(x), "x": x}
        with open(p, "w", encoding="utf-8") as f:
            json.dump(json.dumps(res, ensure_ascii=False), f, ensure_ascii=False)   # браузер повертає рядок JSON
        return p

    def test_zapysaty_and_perevirka(self):
        rc, out = self.run_cmd("zapysaty", "2755-17", "20261128", self.vidpovid(["1|15-1|15-1|0"]))
        self.assertEqual(rc, 0)
        self.assertIn("розбіжних 1", out)
        self.assertIn("архів 15-1 / сайт 15-1: зміст", out)
        with open(os.path.join(self.root, "dani", "zvirka_saitu.json"), encoding="utf-8") as f:
            z = json.load(f)["2755-17"]["20261128"]
        self.assertEqual((z["zbih_strohyi"], z["statei_sait"]), (2, 3))
        self.assertEqual(sorted(z["zbih"]), ["1", "16"])
        # той самий текст
        rc, out = self.run_cmd("perevirka", "2755-17", "20261128")
        self.assertIn("той самий текст", out)
        self.assertEqual(rc, 1)          # 2 з 3 — не повний збіг
        # текст замінено: стаття 15-1 виправлена, 16 змінилась
        with open(self.txt, "w", encoding="utf-8") as f:
            f.write("# Джерело: test\n\n" + TEKST.replace("Остання стаття", "Інша"))
        rc, out = self.run_cmd("perevirka", "2755-17", "20261128")
        self.assertEqual(rc, 1)
        self.assertIn("змінилися після звірки: 1 ['16']", out)

    def test_full_match(self):
        self.run_cmd("zapysaty", "2755-17", "20261128", self.vidpovid([]))
        rc, out = self.run_cmd("perevirka", "2755-17", "20261128")
        self.assertEqual(rc, 0)

    def test_other_edition_rejected(self):
        with self.assertRaises(SystemExit) as cm:
            self.run_cmd("zapysaty", "2755-17", "20261128", self.vidpovid([], red="Редакція від 01.11.2026"))
        self.assertIn("іншу редакцію", str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.root, "dani", "zvirka_saitu.json")))

    def test_rozkod(self):
        tn = dict((l, Z.norm(v)) for l, v in Z.statti(TEKST))["15-1"]
        sait = tn.replace("∑", "е")
        p = os.path.join(self.root, "f.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(json.dumps({"red": RED, "stattia": "15-1", "zsuv": 0,
                                  "kody": ".".join(_b36(ord(c)) for c in sait)}), f)
        rc, out = self.run_cmd("rozkod", "2755-17", "20261128", "15-1", p)
        self.assertIn("архів «∑» (U+2211), сайт «е» (U+0435)", out)


def _b36(n: int) -> str:
    d = "0123456789abcdefghijklmnopqrstuvwxyz"
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = d[r] + s
        if not n:
            return s


if __name__ == "__main__":
    unittest.main()
