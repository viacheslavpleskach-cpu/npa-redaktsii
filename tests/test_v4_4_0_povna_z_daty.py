"""v4.4.0: режим «povna:РРРР-ММ-ДД» — повна історія редакцій з дати (Податковий кодекс з 01.01.2021).

Автор: В'ячеслав Плескач.

Рішення власника 12.12.2026 («ПК — povna з 2021 року»), виконання — 18.12.2026: тексти редакцій з дати і редакції,
чинної на цю дату; раніші — лише в переліку картки. Дозавантажує NAS тим самим verify --repair (відсутні очікувані
тексти). Перша дозавантажена редакція (найстарша) звіряється на втрату верхніх індексів з найближчою наступною, що є
в архіві (у ПК — 2026 року, з відновленими індексами), бо попередньої в архіві немає.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import S, SKRYPTY


def eds(*ids):
    return [{"ed": x, "data": f"{x[6:8]}.{x[4:6]}.{x[:4]}", "opys": "Редакція", "pidstava": [], "tekst": True}
            for x in ids]


ED = eds("20191001", "20201223", "20210101", "20210515", "20261128", "30000101")


class TestChoose(unittest.TestCase):
    def test_rezhym_osnova(self):
        self.assertEqual(S.rezhym_osnova("povna:2021-01-01"), ("povna", "20210101"))
        self.assertEqual(S.rezhym_osnova("povna:20210101"), ("povna", "20210101"))
        self.assertEqual(S.rezhym_osnova("chynna"), ("chynna", None))
        self.assertEqual(S.rezhym_osnova("povna"), ("povna", None))

    def test_from_date_includes_edition_in_force(self):
        got = S.choose_editions("povna:2021-01-01", ED)
        self.assertEqual(got, ["20201223", "20210101", "20210515", "20261128"])
        self.assertEqual(S.choose_editions("povna:2021-02-01", ED), ["20210101", "20210515", "20261128"])

    def test_conditional_only_on_request(self):
        self.assertIn("30000101", S.choose_editions("povna:2021-01-01", ED, include_conditional=True))
        self.assertNotIn("30000101", S.choose_editions("povna:2021-01-01", ED))

    def test_plain_povna_unchanged(self):
        self.assertEqual(S.choose_editions("povna", ED), ["20191001", "20201223", "20210101", "20210515", "20261128"])


class Arch(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        d = self.root / "akty" / "2755-17"
        (d / "red").mkdir(parents=True)
        (d / "kartka.json").write_text(json.dumps({"nreg": "2755-17", "nazva": "ПК", "stan": "Чинний",
                                                   "rezhym": "povna:2021-01-01",
                                                   "dzherelo": "https://zakon.rada.gov.ua/laws/show/2755-17",
                                                   "redaktsii": ED[:-1], "podii": [], "api": {}, "perevireno": "2026-12-18"},
                                                  ensure_ascii=False), encoding="utf-8")
        (d / "red" / "20261128.txt").write_text("# ПК\n\nСтаття 14-1. Визначення\n", encoding="utf-8")
        (self.root / "perelik_aktiv.csv").write_text(
            "nreg;skorocheno;nazva;rezhym;aliasy;vysnovkiv;prymitka\n2755-17;ПК;ПК;povna:2021-01-01;;;\n",
            encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root)


class TestReference(Arch):
    def test_next_edition_is_reference_when_no_previous(self):
        body = S.previous_text(self.root, "2755-17", ED, "20201223")
        self.assertIn("Стаття 14-1", body)
        self.assertTrue(S.superscript_loss(body, "Стаття 141. Визначення\n"))

    def test_previous_still_preferred(self):
        (self.root / "akty" / "2755-17" / "red" / "20210101.txt").write_text("# ПК\n\nстарший\n", encoding="utf-8")
        self.assertIn("старший", S.previous_text(self.root, "2755-17", ED, "20210515"))


class TestAudit(Arch):
    def test_missing_expected_from_date(self):
        res = S.audit_act(self.root, {"nreg": "2755-17", "rezhym": "povna:2021-01-01"})
        missing = sorted(it["ed"] for it in res["items"] if it["state"] == "missing" and it["expected"])
        self.assertEqual(missing, ["20201223", "20210101", "20210515"])   # 20191001 не очікується

    def test_conditional_expected_with_flag(self):
        # v4.4.1: умовна редакція очікувана лише з include_conditional
        k = json.loads((self.root / "akty" / "2755-17" / "kartka.json").read_text(encoding="utf-8"))
        k["redaktsii"] = ED
        (self.root / "akty" / "2755-17" / "kartka.json").write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")
        row = {"nreg": "2755-17", "rezhym": "povna:2021-01-01"}
        miss = lambda res: [it["ed"] for it in res["items"] if it["state"] == "missing" and it["expected"]]
        self.assertNotIn("30000101", miss(S.audit_act(self.root, row)))
        self.assertIn("30000101", miss(S.audit_act(self.root, row, include_conditional=True)))
        self.assertNotIn("30000101", miss(S.audit_act(self.root, {"nreg": "2755-17", "rezhym": "chynna"},
                                                       include_conditional=True)))

    def test_npa_warns_before_date(self):
        shutil.copytree(SKRYPTY, self.root / "skrypty", ignore=shutil.ignore_patterns("__pycache__"))
        r = subprocess.run([sys.executable, "-I", str(self.root / "skrypty" / "npa.py"), "stattia", "2755-17", "14",
                            "--na", "01.06.2020"], capture_output=True, text=True, cwd=tempfile.gettempdir())
        self.assertIn("в архіві тексти редакцій з 01.01.2021", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
