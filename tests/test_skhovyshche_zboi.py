"""skhovyshche.py 1.2: випадкові тексти, обрив запису на кожному кроці, пошкоджене сховище, повне відновлення.

Обрив моделюється винятком із кожного по черзі виклику, що змінює диск (запис файла, os.replace, unlink); запис
при цьому лишає половину байтів. Після обриву: усі попередні редакції читаються побайтово, а повтор тієї самої дії
доводить її до кінця. Зерно фіксоване — збій відтворюється.
Автор: В'ячеслав Плескач. 22.12.2026.
"""
import contextlib
import importlib.util
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import SKRYPTY

_spec = importlib.util.spec_from_file_location("skhovyshche_zboi", SKRYPTY / "skhovyshche.py")
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)

SHMATKY = ["", "", " ", "Стаття 1. Суд", "спільний рядок", "0-1", "# шапка", "\r", "рядок\r", "\t", "\ufeff", "\u2028", "\x0b", "\x85",
           "43\u20111", "е\u0301", "𝟙", "’«»", "{…}", "\x00"]


def vypadkovyi(r: random.Random) -> bytes:
    n = r.choice([0, 1, 2, 5, 40, 400])
    ryadky = [r.choice(SHMATKY) if r.random() < .6 else "".join(r.choice("абвгґ єії’\t-1") for _ in range(r.randint(0, 60)))
              for _ in range(n)]
    return ("\n".join(ryadky) + r.choice(["", "\n", "\n\n", "\r\n"])).encode("utf-8")


class Obryv(BaseException):
    """BaseException: жоден except Exception у коді не має його «з'їсти» — як зникнення живлення."""


class Zlam:
    """Перервати k-ту дію з диском; dii — скільки їх було."""

    def __init__(self, k):
        self.k, self.dii = k, 0

    def krok(self):
        self.dii += 1
        return self.dii == self.k

    def __enter__(self):
        repl, unl, wb, nd = os.replace, Path.unlink, Path.write_bytes, H._na_dysk
        z = self

        def replace(a, b):
            if z.krok():
                raise Obryv
            repl(a, b)

        def unlink(p, *a, **k):
            if z.krok():
                raise Obryv
            unl(p, *a, **k)

        def zapys(f):
            def g(p, data):
                if z.krok():
                    wb(p, data[:len(data) // 2])
                    raise Obryv
                return f(p, data)
            return g
        self.p = [mock.patch.object(H.os, "replace", replace), mock.patch.object(Path, "unlink", unlink),
                  mock.patch.object(Path, "write_bytes", zapys(wb)), mock.patch.object(H, "_na_dysk", zapys(nd))]
        for p in self.p:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self.p:
            p.stop()
        return False


def zapusk(*a):
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        rc = H.main([str(x) for x in a])
    return rc, o.getvalue() + e.getvalue()


class Baza(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def zvirka(self, d, teksty):
        H._CACHE.clear()
        self.assertEqual(H.redaktsii(d), set(teksty))
        for ed, b in teksty.items():
            self.assertEqual(H.chytaty(d, ed), b, ed)

    def obryvy(self, pidhotovka, diia, do, pislia):
        """Для кожного k: стан → обрив на k-й дії → do(стан) → повтор diia → pislia(стан)."""
        k = 0
        while True:
            k += 1
            root = self.tmp / f"k{k}"
            pidhotovka(root)
            H._CACHE.clear()
            obirvano = False
            with Zlam(k):
                try:
                    diia(root)
                except Obryv:
                    obirvano = True
            H._CACHE.clear()
            with self.subTest(krok=k):
                if obirvano:
                    do(root)
                    diia(root)
                pislia(root)
            if not obirvano:
                return k - 1


class TestVypadkovi(Baza):
    def test_zapys_i_zamina(self):
        for zerno in range(60):
            r = random.Random(zerno)
            d, ye = self.tmp / "akty" / str(zerno), {}
            for _ in range(12):
                ed = r.choice(["20200101", "20210101", "202201011", "30000001", "bez_redaktsii"])
                ye[ed] = vypadkovyi(r)
                pool = (d / H.POOL).read_bytes().split(b"\n") if (d / H.POOL).exists() else []
                H.zapysaty(d, ed, ye[ed])
                self.assertEqual((d / H.POOL).read_bytes().split(b"\n")[:len(pool)], pool)  # лише дописування
                with self.subTest(zerno=zerno, ed=ed):
                    self.zvirka(d, ye)

    def test_konvertuvaty_i_eksport(self):
        for zerno in range(60):
            r = random.Random(1000 + zerno)
            d, ye = self.tmp / "akty" / str(zerno), {f"2020010{i}": vypadkovyi(r) for i in range(1, 6)}
            (d / "red").mkdir(parents=True)
            for ed, b in ye.items():
                (d / "red" / f"{ed}.txt").write_bytes(b)
            with self.subTest(zerno=zerno):
                self.assertEqual(H.konvertuvaty(d), 5)
                self.zvirka(d, ye)
                out = self.tmp / "e" / str(zerno)
                H.eksport(d, out)
                self.assertEqual({p.stem: p.read_bytes() for p in (out / "red").iterdir()}, ye)

    def test_diapazony(self):
        r = random.Random(7)
        for _ in range(500):
            ids = [r.randint(0, 30) for _ in range(r.randint(0, 40))]
            self.assertEqual(H.unranges(H.ranges(ids)), ids)


class TestObryv(Baza):
    STARI = {"20200101": "# А\n\nСтаття 1\nтекст\n".encode(), "20210101": "# Б\n\nСтаття 1\nінше\r\n".encode()}
    NOVE = "# В\n\nСтаття 1\nзовсім нове\nтекст\n".encode()

    def akt(self, root):
        for ed, b in self.STARI.items():
            H.zapysaty(root / "akty" / "1-20", ed, b)

    def test_novyi_tekst_i_zamina(self):
        for ed in ("20220101", "20200101"):
            self.tmp = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, self.tmp)

            def do(root, ed=ed):   # або стан до запису, або вже після — нічого третього
                d = root / "akty" / "1-20"
                self.zvirka(d, {**self.STARI, ed: self.NOVE} if H.chytaty(d, ed) == self.NOVE else self.STARI)
                self.assertEqual(H.perevirka_akta(d)[1], [])
            n = self.obryvy(self.akt, lambda root, ed=ed: H.zapysaty(root / "akty" / "1-20", ed, self.NOVE), do,
                            lambda root, ed=ed: self.zvirka(root / "akty" / "1-20", {**self.STARI, ed: self.NOVE}))
            self.assertEqual(n, 4)

    def test_konvertuvaty(self):
        def pid(root):
            red = root / "akty" / "1-20" / "red"
            red.mkdir(parents=True)
            for ed, b in self.STARI.items():
                (red / f"{ed}.txt").write_bytes(b)

        def pislia(root):
            self.zvirka(root / "akty" / "1-20", self.STARI)
            self.assertFalse((root / "akty" / "1-20" / "red").exists())
            self.assertEqual(H.perevirka_akta(root / "akty" / "1-20"), (2, []))
        n = self.obryvy(pid, lambda root: H.konvertuvaty(root / "akty" / "1-20"),
                        lambda root: self.zvirka(root / "akty" / "1-20", self.STARI), pislia)
        self.assertEqual(n, 6)

    def test_konvertuvaty_chuzhyi_zalyshok(self):
        self.akt(self.tmp)
        d = self.tmp / "akty" / "1-20"
        (d / "red").mkdir()
        (d / "red" / "20200101.txt").write_bytes(b"inshe")
        self.assertIn("ЗАЛИШОК", H.perevirka_akta(d)[1][0])
        with self.assertRaises(H.SkhovyshcheError):
            H.konvertuvaty(d)
        self.assertTrue((d / "red" / "20200101.txt").exists())

    def test_import_dnia(self):
        def pid(root):
            self.akt(root)
            (root / "akty" / "2-20" / "red").mkdir(parents=True)           # акт ще в txt
            (root / "akty" / "2-20" / "red" / "20200101.txt").write_bytes(self.STARI["20200101"])
            for n in ("1-20", "2-20", "3-20"):                             # 3-20 — новий
                (root / "den" / "akty" / n / "red").mkdir(parents=True)
                for ed in ("20200101", "20220101"):
                    (root / "den" / "akty" / n / "red" / f"{ed}.txt").write_bytes(self.NOVE)

        def do(root):
            for n, stari in (("1-20", self.STARI), ("2-20", {"20200101": self.STARI["20200101"]}), ("3-20", {})):
                d = root / "akty" / n
                for ed in H.redaktsii(d) | set(stari):
                    self.assertIn(H.chytaty(d, ed), (stari.get(ed), self.NOVE))

        def pislia(root):
            N = {"20200101": self.NOVE, "20220101": self.NOVE}
            self.zvirka(root / "akty" / "1-20", {**self.STARI, **N})
            self.zvirka(root / "akty" / "2-20", N)
            self.zvirka(root / "akty" / "3-20", N)
        self.assertEqual(self.obryvy(pid, lambda root: H.import_txt(root, root / "den"), do, pislia), 20)

    def test_dani(self):
        name = "perevirka.json"

        def pid(root):
            for t, z in ((root, {"1-20": {"checked_at": "2026-12-01"}}), (root / "den", {"2-20": {"checked_at": "2026-12-02"}})):
                (t / "dani").mkdir(parents=True)
                (t / "dani" / name).write_text(json.dumps(z), encoding="utf-8")
        chyt = lambda root: set(json.loads((root / "dani" / name).read_text(encoding="utf-8")))  # noqa: E731
        n = self.obryvy(pid, lambda root: H.import_dani(root, root / "den"),
                        lambda root: self.assertIn(chyt(root), ({"1-20"}, {"1-20", "2-20"})),
                        lambda root: self.assertEqual(chyt(root), {"1-20", "2-20"}))
        self.assertGreaterEqual(n, 2)

    def test_ne_utf8_zupyniaie_do_zapysu(self):
        self.akt(self.tmp)
        for n, b in (("1-20", self.NOVE), ("9-20", b"\xff\xfe")):
            (self.tmp / "den" / "akty" / n / "red").mkdir(parents=True)
            (self.tmp / "den" / "akty" / n / "red" / "20220101.txt").write_bytes(b)
        rc, t = zapusk("import", self.tmp, self.tmp / "den")
        self.assertEqual(rc, 2, t)
        self.assertIn("9-20", t)
        self.zvirka(self.tmp / "akty" / "1-20", self.STARI)


class TestPoshkodzhennia(Baza):
    def test_kozhna_vada_nazvana(self):
        def sk(d, f):
            (d / H.SKLAD).write_text(f((d / H.SKLAD).read_text(encoding="utf-8")), encoding="utf-8")
        vady = {
            "пул обрізано": lambda d: (d / H.POOL).write_bytes((d / H.POOL).read_bytes()[:-30]),
            "пул порожній": lambda d: (d / H.POOL).write_bytes(b""),
            "пул не UTF-8": lambda d: (d / H.POOL).write_bytes(b"\xff" + (d / H.POOL).read_bytes()),
            "абзац змінено": lambda d: (d / H.POOL).write_bytes((d / H.POOL).read_bytes().replace("інше".encode(), "Інше".encode())),
            "немає пулу": lambda d: (d / H.POOL).unlink(),
            "немає складу": lambda d: (d / H.SKLAD).unlink(),
            "немає обох": lambda d: ((d / H.SKLAD).unlink(), (d / H.POOL).unlink()),
            "склад обрізано": lambda d: sk(d, lambda t: t[:-20]),
            "склад — список": lambda d: sk(d, lambda t: "[]"),
            "склад порожній об'єкт": lambda d: sk(d, lambda t: "{}"),
            "діапазон зіпсовано": lambda d: sk(d, lambda t: t.replace("0-", "x-", 1)),
            "немає поля riadky": lambda d: sk(d, lambda t: t.replace('"riadky"', '"inshe"', 1)),
        }
        for i, (nazva, f) in enumerate(vady.items()):
            root = self.tmp / str(i)
            for n in ("1-20", "2-20"):
                for ed, b in TestObryv.STARI.items():
                    H.zapysaty(root / "akty" / n, ed, b)
                (root / "akty" / n / "kartka.json").write_text(json.dumps(
                    {"nreg": n, "redaktsii": [{"ed": ed, "tekst": True} for ed in TestObryv.STARI]}), encoding="utf-8")
            self.assertEqual(zapusk("perevirka", root)[0], 0)
            f(root / "akty" / "1-20")
            H._CACHE.clear()
            with self.subTest(vada=nazva):
                rc, t = zapusk("perevirka", root)
                self.assertEqual(rc, 1, t)
                self.assertIn("1-20", t)
                self.assertNotIn("2-20", t)
                n = int(t.split("перевірено: ")[1].split(",")[0])
                self.assertGreaterEqual(n, 2)   # решту актів перевірено


    def test_abzatsy_bez_skladu_i_kartky(self):
        d = self.tmp / "akty" / "1-20"
        H.zapysaty(d, "20200101", b"x")
        (d / H.SKLAD).unlink()
        rc, t = zapusk("perevirka", self.tmp)
        self.assertEqual(rc, 1)
        self.assertIn("НЕМАЄ СКЛАДУ: 1-20", t)


class TestKomandy(Baza):
    """Команди й запобіжники, яких не перевіряв жоден тест (мутаційна перевірка 22.12.2026)."""

    def txt(self, n, **teksty):
        red = self.tmp / "akty" / n / "red"
        red.mkdir(parents=True)
        for ed, b in teksty.items():
            (red / f"{ed}.txt").write_bytes(b)

    def test_konvertuvaty_eksport_tekst_rozmir(self):
        self.txt("1-20", e20200101=b"a\nb", e20210101=b"a\nc")
        self.txt("2-20", e20200101=b"x" * 2000000)
        self.assertEqual(zapusk("konvertuvaty", self.tmp, "--akt", "1/20", "1-20")[0], 0)
        self.assertEqual(zapusk("rozmir", self.tmp), (0, "abzatsy: актів 1, редакцій 2, 0.0 МБ\ntxt: актів 1, редакцій 1, 1.9 МБ\n"))
        self.assertEqual(zapusk("konvertuvaty", self.tmp), (0, "Перетворено актів: 1, редакцій: 1\n"))
        self.assertEqual(zapusk("konvertuvaty", self.tmp), (0, "Перетворено актів: 0, редакцій: 0\n"))
        self.assertIn("abzatsy: актів 2, редакцій 3, 1.9 МБ\ntxt: актів 0", zapusk("rozmir", self.tmp)[1])
        self.assertEqual(zapusk("eksport", self.tmp / "akty" / "1-20", self.tmp / "o"), (0, "Розгорнуто редакцій: 2\n"))
        self.assertEqual((self.tmp / "o" / "red" / "e20210101.txt").read_bytes(), b"a\nc")
        cmd = [sys.executable, "-I", str(SKRYPTY / "skhovyshche.py"), "tekst", str(self.tmp), "1-20"]
        r = subprocess.run([*cmd, "e20210101"], capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"a\nc", b""))
        r = subprocess.run([*cmd, "e2099"], capture_output=True)
        self.assertEqual((r.returncode, r.stdout), (1, b""))
        self.assertIn("немає", r.stderr.decode())
        self.assertEqual(H.tekst_path(self.tmp / "akty" / "1-20", "e20210101").read_text(), "a\nc")

    def test_import_u_chastkovyi_klon(self):
        """Картка називає тексти, яких у робочій копії немає (частковий клон): запис затер би сховище — відмова."""
        d = self.tmp / "akty" / "1-20"
        d.mkdir(parents=True)

        def kartka(*eds):
            (d / "kartka.json").write_text(json.dumps({"redaktsii": [{"ed": e, "tekst": t} for e, t in eds]}), encoding="utf-8")
        den = self.tmp / "den" / "akty" / "1-20" / "red"
        den.mkdir(parents=True)
        (den / "20220101.txt").write_bytes(b"n")
        kartka(("20200101", True), ("20220101", True))
        rc, t = zapusk("import", self.tmp, self.tmp / "den")
        self.assertEqual(rc, 2)
        self.assertIn("ще 1 (напр. 20200101)", t)
        self.assertEqual([p.name for p in d.iterdir()], ["kartka.json"])
        kartka(("20200101", False), ("20220101", True))                  # решта текстів і так відсутня — можна
        self.assertEqual(zapusk("import", self.tmp, self.tmp / "den"), (0, "Імпортовано текстів: 1\n  1-20/20220101\n"))
        kartka(("20200101", True), ("20220101", True), ("20230101", True))   # акт розгорнуто — картка не заважає
        self.assertEqual(zapusk("import", self.tmp, self.tmp / "den")[0], 0)

    def test_import_dani_novyi_fail(self):
        (self.tmp / "den" / "dani").mkdir(parents=True)
        (self.tmp / "den" / "dani" / "perevirka.json").write_text('{"1-20": {}}', encoding="utf-8")
        self.assertEqual(zapusk("dani", self.tmp, self.tmp / "den"), (0, "perevirka.json: скопійовано\n"))
        (self.tmp / "den" / "dani" / "perevirka.json").write_text('{"2-20": {}}', encoding="utf-8")
        self.assertIn("perevirka.json: об'єднано, актів 2", zapusk("dani", self.tmp, self.tmp / "den")[1])

    def test_zapobizhnyky_zapysu(self):
        d = self.tmp / "akty" / "1-20"
        for ed in ("", "2020\n0101"):
            with self.assertRaises(H.SkhovyshcheError):
                H.zapysaty(d, ed, b"x")
        self.assertFalse(d.exists())
        self.txt("2-20", e2020=b"\xff")
        with self.assertRaises(H.SkhovyshcheError):
            H.konvertuvaty(self.tmp / "akty" / "2-20")
        self.assertEqual((self.tmp / "akty" / "2-20" / "red" / "e2020.txt").read_bytes(), b"\xff")
        self.assertIn("НЕМАЄ ТЕКИ: 7-20", zapusk("perevirka", self.tmp, "--akt", "7-20")[1])
        (self.tmp / "akty" / "2-20" / "kartka.json").write_text("{", encoding="utf-8")
        self.assertIn("КАРТКА НЕ ЧИТАЄТЬСЯ: 2-20", zapusk("perevirka", self.tmp)[1])

    def test_nevdale_peretvorennia_skasovuietsia(self):
        """Якщо відтворення не збіглося, склад і абзаци прибираються, а red/ лишається."""
        self.txt("1-20", e2020=b"a")
        with mock.patch.object(H, "_zibraty", lambda *a: b"inshe"), self.assertRaises(H.SkhovyshcheError):
            H.konvertuvaty(self.tmp / "akty" / "1-20")
        self.assertEqual([p.name for p in (self.tmp / "akty" / "1-20").iterdir()], ["red"])


class TestNpaPoshkodzheno(Baza):
    def test_prychyna_bez_trasuvannia(self):
        (self.tmp / "skrypty").mkdir()
        for f in ("npa.py", "skhovyshche.py"):
            shutil.copyfile(SKRYPTY / f, self.tmp / "skrypty" / f)
        d = self.tmp / "akty" / "1-20"
        H.zapysaty(d, "20200101", TestObryv.STARI["20200101"])
        (d / "kartka.json").write_text(json.dumps({
            "nreg": "1-20", "nazva": "Акт", "perevireno": "2026-12-01", "rezhym": "povna", "status": "чинний",
            "dzherelo": "https://zakon.rada.gov.ua/laws/show/1-20", "redaktsii": [
                {"ed": "20200101", "data": "2020-01-01", "tekst": True, "pidstavy": [], "podii": [], "pidstava": "",
                 "podia": "Прийняття", "opys": "Прийняття", "sha256": "x"}]}), encoding="utf-8")
        (self.tmp / "perelik_aktiv.csv").write_text("nreg;skorocheno;nazva;rezhym;aliasy;vysnovkiv;prymitka\n1-20;;Акт;povna;;;\n", encoding="utf-8")
        cmd = [sys.executable, "-I", str(self.tmp / "skrypty" / "npa.py"), "tekst", "1-20", "--ed", "20200101"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        (d / H.POOL).write_bytes((d / H.POOL).read_bytes()[:-8])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertIn("пошкоджено", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class TestVidnovyty(Baza):
    def setUp(self):
        super().setUp()
        self.root, self.out = self.tmp / "repo", self.tmp / "nas"
        for n in ("1-20", "2-20"):
            for ed, b in TestObryv.STARI.items():
                H.zapysaty(self.root / "akty" / n, ed, b)
            (self.root / "akty" / n / "kartka.json").write_text(json.dumps(
                {"nreg": n, "redaktsii": [{"ed": ed, "tekst": True} for ed in TestObryv.STARI]}), encoding="utf-8")
        (self.root / "akty" / "3-20").mkdir()    # акт без текстів
        (self.root / "akty" / "3-20" / "kartka.json").write_text('{"nreg": "3-20", "redaktsii": []}', encoding="utf-8")
        for t, f in (("skrypty", "sync_api_v4_1.py"), ("dani", "perevirka.json")):
            (self.root / t).mkdir()
            (self.root / t / f).write_text("{}", encoding="utf-8")
        (self.root / "skrypty" / "__pycache__").mkdir()
        (self.root / "perelik_aktiv.csv").write_text("nreg\n", encoding="utf-8")

    def test_povne(self):
        rc, t = zapusk("vidnovyty", self.root, self.out)
        self.assertEqual(rc, 0, t)
        self.assertIn("актів: 3, редакцій: 4", t)
        for n in ("1-20", "2-20"):
            self.assertEqual({p.stem: p.read_bytes() for p in (self.out / "akty" / n / "red").iterdir()}, TestObryv.STARI)
            self.assertFalse((self.out / "akty" / n / H.SKLAD).exists())
        for rel in ("akty/3-20/kartka.json", "dani/perevirka.json", "skrypty/sync_api_v4_1.py", "perelik_aktiv.csv"):
            self.assertEqual((self.out / rel).read_bytes(), (self.root / rel).read_bytes())
        self.assertFalse((self.out / "skrypty" / "__pycache__").exists())
        json.loads((self.out / ".npa_arkhiv.json").read_text(encoding="utf-8"))

    def test_obryv_ne_lyshaie_poznachky(self):
        k = 0
        while True:
            k += 1
            out = self.tmp / f"o{k}"
            with Zlam(k):
                try:
                    H.vidnovyty(self.root, out)
                    break
                except Obryv:
                    pass
            with self.subTest(krok=k):   # обрив на самій позначці — усі тексти вже на місці
                if (out / ".npa_arkhiv.json").exists():
                    self.assertEqual(len(list(out.glob("akty/*/red/*.txt"))), 4)
                self.assertEqual(zapusk("vidnovyty", self.root, out)[0], 2)   # напівготову теку не дописує
        self.assertEqual(k - 1, 9)

    def test_vidmovy(self):
        self.out.mkdir()
        (self.out / "x").write_text("chuzhe", encoding="utf-8")
        self.assertEqual(zapusk("vidnovyty", self.root, self.out)[0], 2)
        self.assertEqual([p.name for p in self.out.iterdir()], ["x"])
        self.assertEqual(zapusk("vidnovyty", self.root, self.root / "nas")[0], 2)
        self.assertFalse((self.root / "nas").exists())
        self.assertEqual(zapusk("vidnovyty", self.tmp / "nema", self.tmp / "n2")[0], 2)
        p = self.root / "akty" / "1-20" / H.POOL
        p.write_bytes(p.read_bytes()[:-10])
        H._CACHE.clear()
        rc, t = zapusk("vidnovyty", self.root, self.tmp / "n3")
        self.assertEqual(rc, 2)
        self.assertIn("1-20", t)
        self.assertFalse((self.tmp / "n3").exists())

    def test_zipsovanyi_zapys_vyiavleno(self):
        spravzhnii = H.eksport

        def psuie(d, o):
            n = spravzhnii(d, o)
            for p in sorted((o / "red").glob("*.txt"))[:1] if (o / "red").is_dir() else []:
                p.write_bytes(p.read_bytes() + b"x")
            return n
        with mock.patch.object(H, "eksport", psuie):
            rc, t = zapusk("vidnovyty", self.root, self.out)
        self.assertEqual(rc, 2, t)
        self.assertFalse((self.out / ".npa_arkhiv.json").exists())

    def test_dysk_zapovneno(self):
        with mock.patch.object(H, "eksport", side_effect=OSError(28, "No space left on device")):
            rc, t = zapusk("vidnovyty", self.root, self.out)
        self.assertEqual(rc, 2)
        self.assertIn("ПОМИЛКА ФАЙЛОВОЇ СИСТЕМИ", t)
        self.assertFalse((self.out / ".npa_arkhiv.json").exists())


if __name__ == "__main__":
    unittest.main()
