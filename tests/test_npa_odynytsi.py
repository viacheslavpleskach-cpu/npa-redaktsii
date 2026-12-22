"""npa.py: межі й рідкісні гілки окремих функцій — прогалини, які показала мутаційна перевірка 22.12.2026.

Автор: В'ячеслав Плескач. 22.12.2026.
"""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_npa_etalon import _modul  # noqa: E402

npa = _modul("npa")


def nomery(*zag):
    return [x[2] for x in npa.zaholovky([l for z in zag for l in (f"Стаття {z}. Назва", "текст")])]


class Indeksy(unittest.TestCase):
    """Втрачений дефіс верхнього індексу: «Стаття 191» між 19 і 20 — це 19-1."""

    def test_vidnovliuietsia(self):
        self.assertEqual(nomery("19", "191", "192", "1910", "20"), ["19", "19-1", "19-2", "19-10", "20"])
        self.assertEqual(nomery("1", "11", "2"), ["1", "1-1", "2"])
        self.assertEqual(nomery("212", "2121", "2122", "213"), ["212", "212-1", "212-2", "213"])   # найдовший початок, не «21»
        self.assertEqual(nomery("21", "211", "212", "213", "22"), ["21", "21-1", "21-2", "21-3", "22"])

    def test_ne_chipaiemo(self):
        self.assertEqual(nomery("19", "191"), ["19", "191"])                      # далі заголовків немає — доказу немає
        self.assertEqual(nomery("19", "191", "200"), ["19", "191", "200"])        # наступний більший за 191
        self.assertEqual(nomery("19", "191", "191-1", "20"), ["19", "19-1", "191-1", "20"])
        self.assertEqual(nomery("19", "18", "191", "20"), ["19", "18", "191", "20"])   # між ними чужий номер
        self.assertEqual(nomery("191", "20"), ["191", "20"])                      # попередника «19» немає
        self.assertEqual(nomery("9", "10", "11", "12"), ["9", "10", "11", "12"])
        self.assertEqual(nomery("19", "191", "20-1", "21"), ["19", "191", "20-1", "21"])
        self.assertEqual(nomery("20", "201", "19"), ["20", "201", "19"])          # наступний менший за основу
        self.assertEqual(nomery("19", "191", "19", "20"), ["19", "191", "19", "20"])

    def test_pidozra(self):
        self.assertEqual(npa.pidozra_indeksiv(["Стаття 19. А", "т", "Стаття 191. Б", "т", "Стаття 20. В"]), [("191", "19-1")])


class Zmist(unittest.TestCase):
    def test_zmist_propuskaietsia(self):
        r = ["Стаття 1. А", "Стаття 2. Б", "", "Розділ I", "Стаття 1. А", "текст", "Стаття 2. Б", "текст"]
        self.assertEqual([x[0] for x in npa.zaholovky(r)], [4, 6])
        self.assertEqual(npa.zaholovky(["Стаття 1. А …", "Стаття 1. А", "текст"])[0][0], 1)
        self.assertEqual([x[0] for x in npa.zaholovky(["Стаття 1. А", "", "Стаття 2. Б", "т", "Стаття 1. А", "т"])], [2, 4])

    def test_odnoriadkovi_statti_lyshaiutsia(self):
        self.assertEqual(len(npa.zaholovky(["Стаття 1. А", "Стаття 2. Б", "Стаття 3. В"])), 3)
        self.assertEqual(len(npa.zaholovky(["Стаття 1. {Виключено}", "Стаття 2. Б", "Стаття 1. А", "т"])), 3)
        d = "Стаття 1. " + "а" * 190                                             # 200 знаків — уже не рядок змісту
        self.assertEqual((len(d), len(npa.zaholovky([d, "Стаття 2. Б", "Стаття 1. А", "т"]))), (200, 3))
        self.assertEqual(len(npa.zaholovky([d[:-1], "Стаття 2. Б", "Стаття 1. А", "т"])), 2)


class Mezhi(unittest.TestCase):
    def test_statti_z_te_same_shcho_stattia_z(self):
        """Дві реалізації (одна стаття й усі одразу) мають збігатися — на протоколах, колізіях, прикінцевих."""
        for r in (["Стаття 1. А", "а", "Стаття 2. Б", "б"],
                  ["Протокол № 16", "Розділ I", "Стаття 1. А", "а", "ПРОТОКОЛ", "Стаття 1. П", "п", "Розділ II", "Стаття 3. В", "в"],
                  ["Розділ I", "Стаття 1. А", "а", "Стаття 1. А2", "а2", "Розділ II", "Стаття 1. А3", "а3"],
                  ["Розділ I", "Стаття 1. А", "а", "ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "1. Зміни:", "Стаття 1. Чужа", "ч", "Стаття 9. Чужа", "ч", "Стаття 9. Ще", "ч"]):
            usi = npa.statti_z(r)
            self.assertEqual(set(usi), {x[2] for x in npa.zaholovky(r)})
            for n, t in usi.items():
                self.assertEqual(t, npa.stattia_z(r, n), n)

    def test_zmist_protokoliv(self):
        r = ["ПРОТОКОЛ", "Стаття 6. Суд", "с", "ПРОТОКОЛ", "Стаття 1. Власність", "в"]
        self.assertEqual([c["kontekst"] for c in npa.kandydaty_statti(r, "6")], [""])     # назва в змісті — не розділ
        self.assertEqual([c["kontekst"] for c in npa.kandydaty_statti(r, "1")], ["ПРОТОКОЛ"])
        self.assertEqual(npa.kandydaty_statti(["Стаття 1. А"], "1")[0]["kontekst"], "")

    def test_zaholovok_prykintsevykh(self):
        for l in ("ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "Прикінцеві положення ", "ПРИКІНЦЕВІ ТА ПЕРЕХІДНІ ПОЛОЖЕННЯ", "Розділ X ПЕРЕХІДНІ ПОЛОЖЕННЯ"):
            self.assertTrue(npa.je_mezha(l), l)
        for l in ("Прикінцеві положення цього Закону набирають чинності", "1. Прикінцеві положення", "у Прикінцеві положення",
                  "Перехідні положення: пункт 3"):
            self.assertFalse(npa.je_mezha(l), l)
        r = ["Стаття 1. А", "ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "x", "ПРИКІНЦЕВІ ПОЛОЖЕННЯ " + "я" * 200, "Стаття 2. Б"]
        self.assertEqual(npa._kintsevi(r), 1)                                    # довгий рядок — не заголовок
        self.assertEqual(npa.lyshe_v_kintsevykh(r, "1"), "")
        self.assertIn("«ПРИКІНЦЕВІ ПОЛОЖЕННЯ»", npa.lyshe_v_kintsevykh(r, "2"))


class Dribne(unittest.TestCase):
    def test_norm_nomer(self):
        for s, n in (("ч. 3 ст. 289²", "289-2"), ("289³ ч. 1", "289-3"), ("15¹²", "15-12"), ("286, пункт 3", "286"), ("286ч", "286ч")):
            self.assertEqual(npa.norm_nomer(s), n, s)

    def test_slova_poshuku(self):
        self.assertTrue(npa.vyraz_poshuku("строк")("прострокований"))             # без «*» — частина слова, як раніше
        self.assertFalse(npa.vyraz_poshuku("строк*")("прострокований"))
        self.assertTrue(npa.vyraz_poshuku("*строк*")("прострокований"))
        self.assertTrue(npa.vyraz_poshuku("а б")("а б"))
        self.assertFalse(npa.vyraz_poshuku("а б")("б а"))
        self.assertEqual(npa.osnovy_slov("суд строк строки наказ* №5 2020рік"), "суд стро* стро* наказ* 5 2020рік")

    def test_prymitky_kilkist(self):
        do = ["1. Т.", "{Частина втратила чинність на підставі Закону № 1-IX}"]
        self.assertEqual(npa.prymitky_pro_diiu(do, ["1. Т.", "{Частина втратила чинність на підставі Закону № 2-IX}"]), [])

    def test_prymitky_ne_diie(self):
        for x in ("{Статтю 375 визнано такою, що не відповідає Конституції України (є неконституційною), згідно з Рішенням № 7-р/2020}",
                  "{Дію частини третьої статті 5 зупинено на 2015 рік згідно із Законом № 1-IX}", "{Щодо зупинення дії пункту 1 див. Закон № 2-IX}",
                  "{Щодо зупинення та відновлення дії пункту 6 додатково див. Закони № 489-V}", "{Дія пункту 9 зупиняється на період воєнного стану}",
                  "{Положення частини другої визнано неконституційним}"):
            self.assertTrue(npa._NE_DIIE.search(x), x)
        for x in ("{Частина третя втратила чинність на підставі Закону № 1-IX}", "{Статтю 1 доповнено згідно із Законом № 2-IX}",
                  "{Зміни щодо зупинення реєстрації податкових накладних див. Закон № 3-IX}"):
            self.assertFalse(npa._NE_DIIE.search(x), x)

    def test_bez_skhovyshcha(self):
        """npa.py без skhovyshche.py поруч: формат txt читається, абзаци — зрозуміла відмова."""
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            staryi, npa.__file__ = npa.__file__, str(t / "npa.py")
            try:
                S = npa._skhovyshche()
            finally:
                npa.__file__ = staryi
            (t / "red").mkdir()
            (t / "red" / "20200101.txt").write_bytes(b"x")
            self.assertEqual((S.format_akta(t), S.chytaty(t, "20200101"), S.chytaty(t, "1")), ("txt", b"x", None))
            self.assertEqual(S.tekst_path(t, "20200101"), t / "red" / "20200101.txt")
            (t / "sklad.json").write_text("{}", encoding="utf-8")
            self.assertEqual(S.format_akta(t), "abzatsy")
            with self.assertRaises(SystemExit) as e:
                S.chytaty(t, "20200101")
            self.assertIn("skhovyshche.py", str(e.exception))

    def test_rezhym_z_daty(self):
        self.assertEqual(npa.rezhym_z_daty({"rezhym": "povna:2021-02-03"}), dt.date(2021, 2, 3))


if __name__ == "__main__":
    unittest.main()
