"""Тести pdf_vrp.py: верхні індекси, абзаци, звірка з текстовим шаром, запис в архів (без PDF і pdfplumber).

Автор: В'ячеслав Плескач.
"""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skrypty"))
import pdf_vrp as P  # noqa: E402
import skhovyshche as SK  # noqa: E402


def symvoly(zapys):
    """«79^6^ Закону» → символи; між ^…^ — менші й підняті."""
    out, verkh = [], False
    for t in zapys:
        if t == "^":
            verkh = not verkh
            continue
        out.append({"text": t, "size": 9.0 if verkh else 14.0, "bottom": 95.0 if verkh else 100.0})
    return out


def r(x0, tekst, storinka=1):
    return {"storinka": storinka, "x0": x0, "top": 100, "tekst": tekst}


class Indeksy(unittest.TestCase):
    def t(self, zapys):
        return P.indeksy_v_ryadku(symvoly(zapys))[0]

    def test_indeks_cherez_defis(self):
        self.assertEqual(self.t("статті 79^6^ Закону"), "статті 79-6 Закону")
        self.assertEqual(self.t("5.3^1^. Подані"), "5.3-1. Подані")
        self.assertEqual(self.t("статей 29^2^–29^4^ Закону"), "статей 29-2–29-4 Закону")

    def test_dvi_tsyfry_i_hotovyi_defis(self):
        self.assertEqual(self.t("пункт 131^12^ та"), "пункт 131-12 та")
        self.assertEqual(self.t("статтею 188^-32^ Кодексу"), "статтею 188-32 Кодексу")

    def test_ne_indeks(self):
        self.assertEqual(self.t("(пункт 2) ^1^ примітка"), "(пункт 2) 1 примітка")      # не впритул до цифри
        drib = [dict(c, size=9.0) for c in symvoly("2026")]                             # увесь рядок дрібний
        self.assertEqual(P.indeksy_v_ryadku(drib), ("2026", []))


class Abzatsy(unittest.TestCase):
    def test_zvedennia(self):
        rows = [r(93, "2.1. Рада на засіданні обирає"), r(71, "Голову Ради."), r(93, "2.2. Головує"), r(71, "член Ради.", 2)]
        self.assertEqual(P.abzatsy(rows), ["2.1. Рада на засіданні обирає Голову Ради.", "2.2. Головує член Ради."])

    def test_prymitka_pro_zminu(self):
        rows = [r(71, "Ради."), r(354, "Пункт 5.1 в редакції рішення"), r(354, "від 29 травня 2025 року №"),
                r(354, "1162/0/15-25"), r(354, "Абзац другий виключено рішенням"), r(354, "№ 3621/0/15-24"), r(93, "5.2. Далі")]
        self.assertEqual(P.abzatsy(rows), [
            "Ради.", "Пункт 5.1 в редакції рішення від 29 травня 2025 року № 1162/0/15-25",
            "Абзац другий виключено рішенням № 3621/0/15-24", "5.2. Далі"])

    def test_dodatky_bez_zvedennia(self):
        rows = [r(93, "30.6. Зміни"), r(71, "затверджуються."), r(354, "Додаток 1"), r(71, "Кількість отриманих"), r(71, "Кількість дійсних")]
        self.assertEqual(P.abzatsy(rows)[-2:], ["Кількість отриманих", "Кількість дійсних"])


class Zvirka(unittest.TestCase):
    def test_zbih_i_vtrata(self):
        self.assertEqual(P.zviryty("статті 79-6\nЗакону", ["79-6"], "статті796Закону"), "статті 79-6\nЗакону")
        with self.assertRaises(SystemExit):
            P.zviryty("статті 79-6", ["79-6"], "статті796Закону")
        with self.assertRaises(SystemExit):
            P.zviryty("статті 7-9-6", ["79-6"], "статті796")


class Onovyty(unittest.TestCase):
    def zapusk(self, eds):
        with tempfile.TemporaryDirectory() as d:
            akt = Path(d) / "akty" / "vrp_1"
            akt.mkdir(parents=True)
            (akt / "kartka.json").write_text(json.dumps({"nreg": "vrp_1", "nazva": "Регламент", "dzherelo": "https://hcj.gov.ua/a.pdf",
                                                         "redaktsii": []}), encoding="utf-8")
            pdf = Path(d) / "a.pdf"
            pdf.write_bytes(b"%PDF")
            staryi = P.tekst_z_pdf
            try:
                for ed, t in eds:
                    P.tekst_z_pdf = lambda _p, t=t: (t, ["79-6"])
                    with contextlib.redirect_stdout(io.StringIO()):
                        P.onovyty(types.SimpleNamespace(pdf=str(pdf), nreg="vrp_1", ed=ed, pidstava="рішення № 1", url=None, korin=d))
            finally:
                P.tekst_z_pdf = staryi
            k = json.loads((akt / "kartka.json").read_text(encoding="utf-8"))
            self.riadky = (akt / "abzatsy.txt").read_text(encoding="utf-8")
            return k, {e["ed"]: SK.chytaty(akt, e["ed"]).decode("utf-8") for e in k["redaktsii"]}

    def test_zamina_i_nova_redaktsiia(self):
        k, t = self.zapusk([("20261105", "старий"), ("20261105", "статті 79-6"), ("20270110", "новий")])
        self.assertEqual([e["ed"] for e in k["redaktsii"]], ["20261105", "20270110"])
        self.assertTrue(t["20261105"].endswith("\n\nстатті 79-6\n"))
        self.assertIn("новий", t["20270110"])
        self.assertNotIn("старий", self.riadky)          # рядків заміненої редакції не лишилося

    def test_rannisha_redaktsiia(self):
        with self.assertRaises(SystemExit):
            self.zapusk([("20261105", "а"), ("20260101", "б")])


if __name__ == "__main__":
    unittest.main()
