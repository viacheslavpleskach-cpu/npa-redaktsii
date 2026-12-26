"""npa.py 4.5.13: знаки «/*» і «*/» TXT API не ховають статтю й не вважаються зміною норми (реєстр пропозицій СДІ, № 513).

Автор: В'ячеслав Плескач. 26.12.2026. На npa.py 4.5.12 падають усі тести, крім test_zvychaina_statti. Без мережі.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

KORIN = Path(__file__).resolve().parent.parent
SKRYPTY = KORIN / "skrypty"
sys.path.insert(0, str(SKRYPTY))
_s = importlib.util.spec_from_file_location("npa_znaky", SKRYPTY / "npa.py")
npa = importlib.util.module_from_spec(_s)
_s.loader.exec_module(npa)

DO = ["Стаття 1. А", "Перша.", "Стаття 2. Б", "1. Норма.", "{Частина перша із змінами}", "Стаття 3. В", "Третя."]
PRYM = "{Статтю 2 визнано такою, що не відповідає Конституції України (є неконституційною), згідно з Рішенням Конституційного Суду № 9-р/2024}"
PISLIA = ["Стаття 1. А", "Перша.", "/*Стаття 2. Б", PRYM, "1. Норма.", "{Частина перша із змінами}*/", "Стаття 3. В", "Третя."]


class ZnakyApi(unittest.TestCase):
    def test_stattiu_vydno(self):
        for h in ("/*Стаття 2. Б", "/* Стаття 2. Б", " /*СТАТТЯ 2"):
            with self.subTest(h):
                r = PISLIA[:2] + [h] + PISLIA[3:]
                self.assertEqual(npa.stattia_z(r, "2"), r[2:6])
                self.assertEqual(npa.statti_z(r)["2"], r[2:6])
                self.assertEqual(npa.stattia_z(r, "1"), r[:2])          # чужий текст до статті 1 не потрапляє

    def test_lyshe_prymitka(self):
        """Додано знаки й примітку про неконституційність: норма та сама, але попередження лишається."""
        a, b = npa.stattia_z(DO, "2"), npa.stattia_z(PISLIA, "2")
        self.assertEqual(npa._norma(a), npa._norma(b))
        self.assertTrue(npa.vyd_zminy(a, b, [])[0])
        self.assertEqual(npa.prymitky_pro_diiu(a, b), [PRYM])

    def test_znaky_useredyni_riadka(self):
        self.assertEqual(npa._norma(["Стаття 3. В", "3. /*Окремий припис*/ діє."]), npa._norma(["Стаття 3. В", "3. Окремий припис діє."]))
        self.assertNotEqual(npa._norma(["3. /*Окремий припис*/ діє."]), npa._norma(["3. /*Інший припис*/ діє."]))

    def test_zvychaina_statti(self):
        self.assertEqual(npa.stattia_z(DO, "2"), DO[2:5])
        self.assertIsNone(npa.ZAHOLOVOK.match("/*Статтю 2 виключено*/"))


@unittest.skipUnless((KORIN / "akty" / "3668-17" / "kartka.json").exists(), "немає повного архіву")
class Arkhiv(unittest.TestCase):
    def test_st_2_zakonu_3668(self):
        k = npa.kartka("3668-17")
        for ed in ("20240101", "20240320"):
            st = npa.stattia_z(npa.tekst(k["nreg"], ed)[0], "2")
            self.assertTrue(st and "Максимальний розмір пенсії" in st[0], ed)


if __name__ == "__main__":
    unittest.main()
