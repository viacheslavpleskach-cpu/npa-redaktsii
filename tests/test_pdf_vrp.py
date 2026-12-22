"""Тести pdf_vrp.py: верхні індекси, абзаци, звірка з текстовим шаром, запис в архів (без PDF і pdfplumber).

Автор: В'ячеслав Плескач.
"""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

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


def slovo(t, x, size=14.0, bottom=100.0):
    """Символи слова шириною 5 кожен, від x."""
    return [{"text": c, "x0": x + 5 * i, "x1": x + 5 * i + 5, "size": size, "bottom": bottom} for i, c in enumerate(t)]


class PidrobnyiPdf:
    """pdfplumber без PDF: сторінки — переліки рядків (x0, top, символи)."""

    def __init__(self, storinky):
        self.pages = [types.SimpleNamespace(extract_text_lines=lambda return_chars, y_tolerance, s=s: [
            {"x0": x, "top": top, "chars": ch} for x, top, ch in s]) for s in storinky]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Ryadky(unittest.TestCase):
    PDF = [[(300, 40, slovo("2", 300)), (93, 80, slovo("статті", 93) + slovo("79", 127) + slovo("6", 137, 9.0, 95.0) + slovo("Закону", 146)),
            (71, 100, slovo("7", 71)), (71, 110, slovo(" ", 71))],
           [(300, 59, slovo("1234", 300)), (71, 60, slovo("12", 71))]]

    def zapusk(self, *argv):
        P_ = types.SimpleNamespace(open=lambda pdf: PidrobnyiPdf(self.PDF))
        b = io.StringIO()
        with mock.patch.dict(sys.modules, {"pdfplumber": P_}), contextlib.redirect_stdout(b):
            return (P.main(list(argv)), b.getvalue()) if argv else P.ryadky("a.pdf")

    def test_ryadky(self):
        rows, ind, shar = self.zapusk()
        self.assertEqual([(r["storinka"], r["x0"], r["top"], r["tekst"]) for r in rows], [
            (1, 93, 80, "статті 79-6 Закону"), (1, 71, 100, "7"),      # номер сторінки (top 40) прибрано, «7» у тексті — ні
            (2, 300, 59, "1234"), (2, 71, 60, "12")])
        self.assertEqual(ind, ["с. 1: статті 79-6"])
        self.assertEqual(shar, "статті796Закону7123412")

    def test_probil_mizh_slovamy(self):
        self.PDF = [[(71, 100, slovo("а", 71) + slovo("б", 77.5) + slovo("в", 84.1))]]    # проміжок 1,5 — ще слово, 1,6 — пробіл
        self.assertEqual(self.zapusk()[0][0]["tekst"], "аб в")

    def test_komandy(self):
        self.assertEqual(self.zapusk("indeksy", "a.pdf"), (0, "с. 1: статті 79-6\n"))
        self.assertEqual(self.zapusk("tekst", "a.pdf"), (0, "статті 79-6 Закону 7\n1234\n12\n"))


class Mezhi(unittest.TestCase):
    def test_indeks_za_rozmirom_i_vysotoiu(self):
        def t(size, bottom, os=10.0):
            ch = [{"text": "9", "size": os, "bottom": 100.0}, {"text": "6", "size": size, "bottom": bottom}]
            return P.indeksy_v_ryadku(ch)[0]
        self.assertEqual(t(8.0, 98.4), "9-6")
        self.assertEqual(t(8.1, 98.4), "96")                          # шрифт завеликий
        self.assertEqual(t(8.0, 98.5), "96")                          # не піднятий

    def test_kilka_indeksiv(self):
        self.assertEqual(P.indeksy_v_ryadku(symvoly("29^2^–29^4^ т 5^1^")), ("29-2–29-4 т 5-1", ["29-2", "29-2–29-4", "29-2–29-4 т 5-1"]))
        self.assertEqual(P.indeksy_v_ryadku(symvoly("а" * 30 + "5^1^")), ("а" * 30 + "5-1", ["а" * 17 + "5-1"]))
        self.assertEqual(P.indeksy_v_ryadku(symvoly("5^а^")), ("5а", []))

    def test_abzatsy_vidstup(self):
        self.assertEqual(P.abzatsy([]), [])
        self.assertEqual(P.abzatsy([r(71, "А"), r(79, "б")]), ["А б"])                # 8 — ще продовження
        self.assertEqual(P.abzatsy([r(71, "А"), r(79.1, "Б")]), ["А", "Б"])
        self.assertEqual(P.abzatsy([r(116, "Додаток 1"), r(71, "x"), r(71, "y")]), ["Додаток 1 x y"])   # 45 — не заголовок
        self.assertEqual(P.abzatsy([r(71, "а"), r(116.1, "Додаток 1"), r(71, "x"), r(71, "y")]), ["а", "Додаток 1", "x", "y"])
        self.assertEqual(P.abzatsy([r(71, "соціально-"), r(71, "економічний")]), ["соціально-економічний"])
        self.assertEqual(P.abzatsy([r(71, "а"), r(300, "РОЗДІЛ I"), r(300, "НАЗВА"), r(71, "текст")]), ["а", "РОЗДІЛ I", "НАЗВА", "текст"])

    def test_zviryty_defisy(self):
        self.assertEqual(P.zviryty("а-б 1-2", ["1-2"], "а-б12"), "а-б 1-2")
        for t, ind, shar in (("аб", [], "а-б"), ("1-2", [], "12"), ("1-2-3", ["x"], "123")):
            with self.assertRaises(SystemExit):
                P.zviryty(t, ind, shar)


class OnovytyVidmovy(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name) / "akty" / "vrp_1"
        self.d.mkdir(parents=True)
        self.pdf = Path(self.t.name) / "a.pdf"
        self.pdf.write_bytes(b"%PDF")
        self.kartka(["20261105"])
        SK.zapysaty(self.d, "20261105", "старий\n".encode())

    def kartka(self, eds, n="vrp_1"):
        d = self.d.parent / n
        d.mkdir(exist_ok=True)
        (d / "kartka.json").write_text(json.dumps({"nreg": n, "nazva": "Р", "dzherelo": "https://hcj.gov.ua/a.pdf", "ruchna_perevirka": {
            "chomu_vruchnu": "немає в API"}, "redaktsii": [{"ed": e} for e in eds]}), encoding="utf-8")

    def on(self, nreg="vrp_1", ed="20270110", url=None):
        b = io.StringIO()
        argv = ["onovyty", str(self.pdf), "--nreg", nreg, "--ed", ed, "--pidstava", "№ 1", "--korin", self.t.name] + (["--url", url] if url else [])
        with mock.patch.object(P, "tekst_z_pdf", lambda _p: ("перший\nдругий", ["1-2"])), contextlib.redirect_stdout(b):
            return P.main(argv), b.getvalue()

    def znimok(self):
        return {str(p.relative_to(self.t.name)): p.read_bytes() for p in Path(self.t.name).rglob("*") if p.is_file()}

    def test_vidmovy_nichoho_ne_minaiut(self):
        self.kartka([], "1-20")
        do = self.znimok()
        for kw, slova in (({"nreg": "vrp_9"}, "картки"), ({"nreg": "1-20"}, "vrp_"), ({"ed": "2027110"}, "РРРРММДД"), ({"ed": "20261104"}, "раніша")):
            with self.assertRaises(SystemExit) as e:
                self.on(**kw)
            self.assertIn(slova, str(e.exception))
            self.assertEqual(self.znimok(), do)
        self.kartka(["20261105", "20261106"])                            # картка називає текст, якого у сховищі немає
        do = self.znimok()
        with self.assertRaises(SystemExit) as e:
            self.on()
        self.assertIn("не прочитано", str(e.exception))
        self.assertEqual(self.znimok(), do)

    def test_uspikh(self):
        rc, v = self.on(url="https://hcj.gov.ua/b.pdf")
        self.assertEqual(rc, 0)
        self.assertIn("vrp_1: редакцію 20270110 додано; абзаців 2, індексів 1", v)
        k = json.loads((self.d / "kartka.json").read_text(encoding="utf-8"))
        self.assertEqual(k["dzherelo"], "https://hcj.gov.ua/b.pdf")
        self.assertEqual(k["ruchna_perevirka"]["chomu_vruchnu"], "немає в API")
        self.assertIn("верхніх індексів відновлено: 1", k["ruchna_perevirka"]["rezultat"])
        z = k["redaktsii"][1]
        self.assertEqual((z["ed"], z["data"], z["umovna"], z["tekst"], z["bez_posylannia"], z["pidstava"]),
                         ("20270110", "10.01.2027", False, True, True, ["№ 1"]))
        self.assertEqual(z["sha256"], hashlib.sha256("перший\nдругий".encode()).hexdigest())
        self.assertRegex(k["perevireno"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
        self.assertEqual(SK.chytaty(self.d, "20261105"), "старий\n".encode())
        self.assertIn("замінено", self.on()[1])
        self.assertEqual(sorted(p.name for p in self.d.parent.iterdir()), ["vrp_1"])       # тимчасової теки немає

    def test_zbii_ne_vtrachaie_teksty(self):
        do = self.znimok()
        with mock.patch.object(SK, "_na_dysk", side_effect=OSError(28, "диск")):
            with self.assertRaises(OSError):
                self.on()
        self.assertEqual(self.znimok(), do)


if __name__ == "__main__":
    unittest.main()
