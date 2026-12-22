"""v4.5.10 (22.12.2026): порожні, обрізані чи не того типу файли архіву і одночасний запис тексту редакції.

Автор: В'ячеслав Плескач. Офлайн, вигаданий акт. На 4.5.9 — traceback (JSONDecodeError, IndexError, AttributeError) або частина
тексту редакції в іншого процесу; тепер — зупинка з поясненням, а для perevirka.json — дата самої картки."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KORIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORIN / "skrypty"))
import npa  # noqa: E402
import skhovyshche as SKH  # noqa: E402

NREG, ED, ED2 = "9999-99", "20200101", "20210101"
TEKST = "ЗАКОН УКРАЇНИ\nПро приклад\nСтаття 1. Перша\n1. Норма перша.\nСтаття 2. Друга\n1. Норма друга.\n"
KARTKA = {"nreg": NREG, "nazva": "Про приклад", "stan": "Чинний", "rezhym": "povna", "dzherelo": "https://example.org", "perevireno": "2026-01-02T00:00:00+00:00", "podii": [], "bez_redaktsii": False,
          "redaktsii": [{"ed": e, "data": f"01.01.{e[:4]}", "umovna": False, "opys": "Редакція", "podid": "0", "pidstava": [], "pidstava_nreg": [], "tekst": True, "text_status": "verified", "source": "api"}
                        for e in (ED, ED2)]}
NE_TI = (b"", b'"text"', b"5", b"[1]", b"null")


class Poshkodzheni(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        shutil.copytree(KORIN / "skrypty", self.t / "skrypty", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(KORIN / "dani", self.t / "dani")
        (self.t / "perelik_aktiv.csv").write_text(f"nreg;skorocheno;nazva;rezhym;aliasy;vysnovkiv;prymitka\n{NREG};;Про приклад;povna;;1;\n", encoding="utf-8")
        self.d = self.t / "akty" / NREG
        self.d.mkdir(parents=True)
        (self.d / "kartka.json").write_text(json.dumps(KARTKA, ensure_ascii=False), encoding="utf-8")
        for e, x in ((ED, TEKST), (ED2, TEKST.replace("Норма друга", "Норма друга змінена"))):
            SKH.zapysaty(self.d, e, x.encode())
        self.assertEqual(SKH.format_akta(self.d), "abzatsy")

    def cli(self, *a):
        r = subprocess.run([sys.executable, "-I", str(self.t / "skrypty" / "npa.py"), *a], capture_output=True, encoding="utf-8", timeout=120)
        self.assertNotIn("Traceback", r.stderr, r.stderr[-800:])
        return r

    def stattia(self):
        return self.cli("stattia", NREG, "2", "--na", "01.06.2020")

    def test_faily_aktu(self):
        dobre = self.stattia()
        self.assertIn("1. Норма друга.\n", dobre.stdout)
        self.assertEqual(dobre.returncode, 0, dobre.stderr)
        sklad = json.loads((self.d / "sklad.json").read_text(encoding="utf-8"))
        zli = {"kartka.json": (*NE_TI, None, json.dumps({**KARTKA, "redaktsii": "x"}).encode(), json.dumps({**KARTKA, "redaktsii": ["x"]}).encode()),
               "sklad.json": (*NE_TI[:4], b"null", None, json.dumps(dict.fromkeys(sklad, "x")).encode(), json.dumps(dict.fromkeys(sklad, {})).encode()), "abzatsy.txt": (b"", None)}
        for f, vv in zli.items():
            b = (self.d / f).read_bytes()
            for v in vv:
                with self.subTest(f, vmist=(v or b"-")[:50]):
                    (self.d / f).write_bytes(b[:len(b) // 2] if v is None else v)
                    r = self.stattia()
                    self.assertNotEqual(r.returncode, 0)
                    self.assertNotIn("Норма друга", r.stdout)
                    self.assertIn("Відновіть архів" if f == "kartka.json" else "Текст в архіві пошкоджено", r.stderr)
            (self.d / f).write_bytes(b)

    def test_perevirka_json(self):
        """Файл перевірок пошкоджено — відповідь є, а дата перевірки — лише з картки (пізнішої не приписано)."""
        p = self.t / "dani" / "perevirka.json"
        p.write_text(json.dumps({NREG: {"checked_at": "2026-12-01T00:00:00+00:00"}}))
        with mock.patch.object(npa, "KORIN", str(self.t)):
            self.assertEqual(str(npa.data_perevirky(KARTKA)), "2026-12-01")
            for v in (*NE_TI, b'{"9999', *(json.dumps({NREG: x}).encode() for x in ("x", None, 5, {"checked_at": 5}, {"checked_at": None}))):
                with self.subTest(v[:40]):
                    p.write_bytes(v)
                    self.assertEqual(str(npa.data_perevirky(KARTKA)), "2026-01-02")
        p.write_bytes(b"")
        self.assertIn("1. Норма друга.\n", self.stattia().stdout)

    def test_fail_tekstu_odnochasno(self):
        """Поки інший процес пише той самий текст редакції, читач бачить увесь файл (до 4.5.10 — порожній чи частину)."""
        with mock.patch.object(npa, "KORIN", str(self.t)), mock.patch.object(tempfile, "tempdir", str(self.t)):
            f = Path(npa.fail_tekstu(NREG, ED))
            povnyi = f.read_bytes()
            self.assertEqual(povnyi, TEKST.encode())
            pobacheno = []
            write = Path.write_bytes

            def povilno(p, data):                         # запис двома частинами; між ними читає інший процес
                write(p, data[:20])
                pobacheno.append(f.read_bytes())
                return write(p, data)
            for staryi in (povnyi, b"staryi tekst"):
                write(f, staryi)
                pobacheno.clear()
                with mock.patch.object(Path, "write_bytes", povilno):
                    self.assertEqual(npa.fail_tekstu(NREG, ED), str(f))
                self.assertEqual((f.read_bytes(), set(pobacheno) <= {staryi}), (povnyi, True))
            self.assertEqual([x.name for x in f.parent.iterdir()], [f.name])


if __name__ == "__main__":
    unittest.main()
