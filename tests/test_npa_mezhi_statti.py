"""npa.py: де закінчується стаття, що вважається прикінцевими положеннями, які примітки означають, що норма могла не діяти.

Автор: В'ячеслав Плескач. 22.12.2026 (штучні вади, mutatsii.py зі sdi-tools). Кожен тест ловить ваду, через яку в цитату статті
потрапив би чужий текст (наступний розділ, протокол, зміни до іншого акта), було б показано не ту статтю або попередження про
нечинність зникло б. Клас Poshuk4512 і тест test_stari_prymitky на npa.py 4.5.11 падають. Без мережі.
"""
import contextlib
import datetime as dt
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SKRYPTY = Path(__file__).resolve().parent.parent / "skrypty"
sys.path.insert(0, str(SKRYPTY))
_s = importlib.util.spec_from_file_location("npa_mezhi", SKRYPTY / "npa.py")
npa = importlib.util.module_from_spec(_s)
_s.loader.exec_module(npa)

ROZDILY = ("Розділ II ЗАГАЛЬНЕ", "РОЗДІЛ II", "Глава 2", "ГЛАВА 2", "Параграф 2", "§ 2", "§2. Назва", "Книга друга", "КНИГА ДРУГА", "ПРОТОКОЛ", "Протокол № 1", "Додатковий протокол")
PRYKINTSEVI = ("ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "ПЕРЕХІДНІ ПОЛОЖЕННЯ", "ПРИКІНЦЕВІ ТА ПЕРЕХІДНІ ПОЛОЖЕННЯ", "ПЕРЕХІДНІ І ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "ПРИКІНЦЕВІ, ПЕРЕХІДНІ ПОЛОЖЕННЯ", "Прикінцеві положення", "Перехідні положення",
               "Прикінцеві та перехідні положення", "Прикінцеві і перехідні положення", "Розділ VI ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "РОЗДІЛ VI. ПЕРЕХІДНІ ПОЛОЖЕННЯ", "Розділ 6. Прикінцеві та перехідні положення")


class MezhiStatti(unittest.TestCase):
    def test_kinets_statti(self):
        """Наступний розділ, протокол чи прикінцеві положення до тексту статті не входять — в обох способах вибору."""
        for h in ROZDILY + PRYKINTSEVI + ("Стаття 2. Б", "СТАТТЯ 2", "Стаття 2"):
            with self.subTest(h):
                r = ["Стаття 1. А", "Текст.", h, "Чуже."]
                self.assertEqual(npa.stattia_z(r, "1"), r[:2])
                self.assertEqual(npa.statti_z(r)["1"], r[:2])
        for x in ("Розділення суду.", "Главу держави обирають.", "Протокол складає секретар.", "Книгами є документи.", "Прикінцеві положення цього Закону діють.", "Стаття 24 цього Закону набирає чинності."):
            r = ["Стаття 1. А", "Текст.", x, "Далі."]
            self.assertEqual((npa.stattia_z(r, "1"), npa.statti_z(r)["1"]), (r, r), x)

    def test_kontekst(self):
        """Розділ, у якому стоїть стаття, — за найближчим заголовком (вибір місця й --rozdil)."""
        for h in ROZDILY + ("ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "ПЕРЕХІДНІ ПОЛОЖЕННЯ", "Прикінцеві положення", "Перехідні положення"):
            with self.subTest(h):
                r = ["Стаття 1. А", "Текст.", h, "Стаття 7. Б", "Норма."]
                self.assertEqual(npa.kandydaty_statti(r, "7")[0]["kontekst"], h)
                r = ["Розділ I", "Стаття 1. А", "Перша.", h, "Стаття 1. Б", "Друга."]
                self.assertEqual(npa.stattia_z(r, "1"), r[1:3])                       # однаковий номер у різних розділах — перше місце
                self.assertEqual(npa.statti_z(r)["1"], r[1:3])
        for h in ("ПРОТОКОЛ", "Протокол № 16", "Додатковий протокол"):               # назва протоколу в змісті — не розділ
            r = [h, "Стаття 1. А", "Перша.", "Стаття 2. Б", "Стаття 1. А (нова)", "Друга."]
            self.assertEqual(npa.kandydaty_statti(r, "2")[0]["kontekst"], "", h)
            self.assertEqual(npa.statti_z(r)["1"], npa.stattia_z(r, "1"), h)

    def test_prykintsevi(self):
        """Стаття з прикінцевих положень (зміни до іншого акта) не показується замість статті самого акта."""
        for h in PRYKINTSEVI:
            with self.subTest(h):
                r = [h, "Зміст.", "Стаття 5. Своя", "Норма.", h, "Стаття 5. Чужа", "Зміни.", "Стаття 9. Чужа", "Зміни."]
                self.assertEqual([c["kintsevi"] for c in npa.kandydaty_statti(r, "5")], [False, True])
                self.assertEqual((npa.stattia_z(r, "5"), npa.statti_z(r)["5"]), (r[2:4], r[2:4]))
                self.assertIn(f"знайдено лише після заголовка «{h}»", npa.lyshe_v_kintsevykh(r, "9"))
                self.assertEqual(npa.lyshe_v_kintsevykh(r, "5"), "")
        r = ["Прикінцеві положення " + "х" * 200, "Стаття 5. Своя", "Норма."]            # довгий рядок — речення, а не заголовок
        self.assertEqual(npa.lyshe_v_kintsevykh(r, "5"), "")

    def test_zmist(self):
        """Рядки змісту — не статті; «виключено» і стаття з приміткою — статті, хоч далі одразу інший заголовок."""
        for dali in ("Розділ II", "РОЗДІЛ II", "Глава 2", "ГЛАВА 2", "Параграф 2", "§ 2", "Книга 2", "КНИГА 2", "Стаття 2. Б", "Щось …"):
            r = ["Стаття 1. А", dali, "Стаття 1. А", "Норма."]
            self.assertEqual(npa.stattia_z(r, "1"), r[2:], dali)
        for x in ("Стаття 1. {Статтю 1 вилучено}", "Стаття 1. Виключено.", "Стаття 1. Втратила чинність", "Стаття 1. Втратило чинність"):
            r = [x, "Стаття 1. А (нова)", "Норма."]
            self.assertEqual(npa.stattia_z(r, "1"), r, x)
        r = ["Стаття 1. А", "Текст.", "", "Розділ II", "Стаття 1. Б", "Норма."]
        self.assertEqual(len(npa.zaholovky(r)), 2)                                     # заголовок через рядок від статті — не зміст

    def test_vtracheni_indeksy(self):
        """«Стаття 211» між 21 і 22 — це 21-1; звичайна нумерація не змінюється."""
        def n(*nomery):
            return [x[2] for x in npa.zaholovky([f"Стаття {i}. Н" for i in nomery])]
        self.assertEqual(n(20, 21, 211, 212, 22), ["20", "21", "21-1", "21-2", "22"])
        self.assertEqual(n(1, 11, 12, 2, 3), ["1", "1-1", "1-2", "2", "3"])
        self.assertEqual(n(19, 191, 1910, 20), ["19", "19-1", "19-10", "20"])
        self.assertEqual(n(9, 10, 11, 12), ["9", "10", "11", "12"])
        self.assertEqual(n(1, 2, 21, 3, 22), ["1", "2", "2-1", "3", "22"])
        self.assertEqual(n(209, 210, 211, 212), ["209", "210", "211", "212"])
        self.assertEqual(n(21, 211), ["21", "211"])                                    # наступного заголовка немає — не вгадувати
        self.assertEqual(n(21, 211, "21-2", 22), ["21", "21-1", "21-2", "22"])
        self.assertEqual(npa.pidozra_indeksiv(["Стаття 21. А", "Стаття 211. Б", "Стаття 22. В"]), [("211", "21-1")])

    def test_nomer_statti(self):
        for s in ("286", "ст. 286", "статті 286", "Стаття 286.", "ч. 3 ст. 286", "п. 1 ст 286", "пп. 2 статті 286", "абз. 2 ст. 286", "частина 3 статті 286", "пункт 1 статті 286", "підпункт 1 ст. 286", "абзац другий ст. 286",
                  "286 ч. 3", "286, п. 1", "286 пп. 2", "286 абз. 2", "286 частина 3", "286 пункт 1", "286 підпункт 1", "286 абзац другий"):
            self.assertEqual(npa.norm_nomer(s), "286", s)
        for s in ("289-3", "289–3", "289³", "ст. 289³", "ч. 1 ст. 289-3", "289-3 ч. 1"):
            self.assertEqual(npa.norm_nomer(s), "289-3", s)


class Prymitky(unittest.TestCase):
    def test_stari_prymitky(self):
        """Примітка в круглих дужках (старий запис) — не зміст норми, але видна як примітка; звичайні дужки — зміст."""
        for p in ("( Стаття 1 згідно з Законом N 5-VI )", "( Частину виключено N 5-VI )", "( Пункт в редакції Закону N 5-VI )", "( Статтю доповнено N 5-VI )", "( Стаття із змінами N 5-VI )", "( Пункт втратив чинність N 5-VI )",
                  "( Положення визнано неконституційним N 5-VI )"):
            with self.subTest(p):
                self.assertEqual((npa._bez_prymitok(["Норма. " + p]), npa._prymitky("Норма. " + p), npa._zakony([p])), (["Норма."], [p], {"5-VI"}))
        self.assertEqual(npa._bez_prymitok(["Суд ( суддя ) діє."]), ["Суд ( суддя ) діє."])

    def test_pro_diiu(self):
        """Нова примітка про неконституційність, втрату чинності чи зупинення: «лише примітки» не означає, що норма діяла."""
        for p in ("{Положення є неконституційним № 1-р}", "{Частина втратила чинність}", "{Пункт втрачає чинність}", "{Норма має втратити чинність}", "{Дію зупинено на 2015 рік}"):
            self.assertEqual(npa.prymitky_pro_diiu(["А."], ["А.", p]), [p], p)
        self.assertEqual(npa.prymitky_pro_diiu(["А."], ["А.", "{Із змінами № 5-VI}"]), [])

    def stattia(self, *radky, k=None):
        k = k or {"nreg": "1-20", "nazva": "Акт", "dzherelo": "https://zakon.rada.gov.ua/laws/show/1-20", "perevireno": "2026-12-22", "rezhym": "povna", "redaktsii": []}
        r = {"ed": "20200101", "opys": "Редакція", "text_status": "verified"}
        o = io.StringIO()
        with mock.patch.object(npa, "potribna_kartka", return_value=k), mock.patch.object(npa, "redaktsiia_na", return_value=(r, [])), mock.patch.object(npa, "tekst", return_value=(list(radky), "")), \
                contextlib.redirect_stdout(o):
            npa.cmd_stattia(SimpleNamespace(akt="А", na="22.12.2026", stattia="1", rozdil=None))
        return o.getvalue()

    def test_norma_mohla_ne_diiaty(self):
        """Кожен вид запису про неконституційність чи зупинення дії в статті дає попередження."""
        for p in ("{Частина є неконституційною}", "{Положення визнано неконституційними}", "{Положення не відповідають Конституції України}", "{Щодо зупинення дії частини див. Закон}", "{Про зупинення та відновлення дії див.}",
                  "{Дію статті зупинено}", "{Дія пункту зупиняється}", "{Дію частини другої зупинено згідно із Законом}", "{Зупинено дію статті}", "{Пункт зупинено на 2016 рік}"):
            with self.subTest(p):
                self.assertIn("приміток про неконституційність чи зупинення дії в статті: 1", self.stattia("Стаття 1. А", "Норма.", p))
        self.assertNotIn("приміток про", self.stattia("Стаття 1. А", "Норма.", "{Із змінами, внесеними Законом № 5-VI}"))
        self.assertIn("перша: {" + "я" * 219 + "…\n", self.stattia("Стаття 1. А", "{" + "я" * 219 + " є неконституційною}"))

    def test_konventsiia_bez_protokoliv(self):
        pop = "протоколів у тексті немає"
        k = {"nreg": "995_004", "nazva": "Конвенція", "dzherelo": "https://zakon.rada.gov.ua/laws/show/995_004", "perevireno": "2026-12-22", "rezhym": "povna", "redaktsii": []}
        dovhi = ["Стаття 1. А", *[f"{i}." for i in range(41)]]
        self.assertIn(pop, self.stattia(*dovhi, k=k))
        self.assertIn(pop, self.stattia(*dovhi, k={**k, "nreg": "1", "nazva": "Інша (з протоколами)"}))
        self.assertNotIn(pop, self.stattia(*dovhi, k={**k, "nreg": "1"}))
        for h in ("ПРОТОКОЛ", "Протокол № 1", "Додатковий протокол"):
            self.assertNotIn(pop, self.stattia(*dovhi, h, "Стаття 1. Власність", k=k), h)
            self.assertIn(pop, self.stattia("Стаття 1. А", h, "Стаття 2.", *dovhi[1:], k=k), h)       # лише в змісті


class Redaktsiia(unittest.TestCase):
    def test_znimok(self):
        """Один знімок тексту без історії — «на дату редакції в архіві немає», а не «акта ще не було»."""
        k = {"nreg": "1", "rezhym": "povna", "api": {"snapshot_only": True}, "redaktsii": [{"ed": "20200101", "opys": "", "pidstava": [], "tekst": True}], "perevireno": "2026-12-22"}
        r, pop = npa.redaktsiia_na(k, dt.date(2019, 1, 1))
        self.assertEqual((r, "лише один знімок тексту від 01.01.2020" in pop[0]), (None, True))
        r, pop = npa.redaktsiia_na(k, dt.date(2021, 1, 1))
        self.assertTrue(any("архівом не підтверджено" in p for p in pop))

    def test_rezhym_z_daty(self):
        """День початку режиму «povna:…» — уже в межах: попередження про відсутні тексти немає."""
        k = {"nreg": "нема", "rezhym": "povna:2021-01-01", "redaktsii": [{"ed": "20200101", "opys": "", "pidstava": [], "tekst": True}], "perevireno": "2026-12-22"}
        for d, ye in ((dt.date(2020, 12, 31), True), (dt.date(2021, 1, 1), False)):
            self.assertEqual(any("в архіві тексти редакцій з 01.01.2021" in p for p in npa.redaktsiia_na(k, d)[1]), ye)

    def test_zminy_povernennia(self):
        """Стаття зникла й з'явилася знову — «знову є в тексті», а не «додано»."""
        teksty = {"20200101": ["Стаття 1. А", "Б."], "20210101": ["Стаття 2. В", "Г."], "20220101": ["Стаття 1. А", "Б."]}
        k = {"nreg": "1", "rezhym": "povna", "perevireno": "2026-12-22", "redaktsii": [{"ed": e, "opys": "", "pidstava": ["5-VI"], "tekst": True, "data_na_saiti": ""} for e in teksty]}
        o = io.StringIO()
        with mock.patch.object(npa, "potribna_kartka", return_value=k), mock.patch.object(npa, "tekst", lambda n, e: (teksty[e], "")), mock.patch.object(npa, "perelik", return_value=[]), contextlib.redirect_stdout(o):
            npa.cmd_zminy(SimpleNamespace(akt="А", stattia="1", z=None, po=None))
        self.assertEqual([x.split(",")[0].split("   ")[-1].strip() for x in o.getvalue().splitlines()[:3]], ["стаття є в тексті (перша редакція в архіві)", "статті немає в тексті", "знову є в тексті"], o.getvalue())


class Poshuk4512(unittest.TestCase):
    def poshuk(self, fraza, *radky):
        k = {"nreg": "1-20", "nazva": "Акт", "dzherelo": "https://zakon.rada.gov.ua/laws/show/1-20", "perevireno": "2026-12-22", "rezhym": "povna", "redaktsii": []}
        r = {"ed": "20200101", "opys": "Редакція", "text_status": "verified"}
        o = io.StringIO()
        with mock.patch.object(npa, "znaity", return_value=["1-20"]), mock.patch.object(npa, "kartka", return_value=k), mock.patch.object(npa, "redaktsiia_na", return_value=(r, [])), \
                mock.patch.object(npa, "tekst", return_value=(list(radky), "")), contextlib.redirect_stdout(o):
            npa.cmd_poshuk(SimpleNamespace(akt="А", fraza=fraza, na="22.12.2026", max=9, slova=False))
        return [x for x in o.getvalue().splitlines() if x.startswith("[")]

    def test_obrizanyi_riadok(self):
        """Довгий рядок обривався на 400 знаках без жодної позначки — неповна норма виглядала як повна цитата."""
        for n, kin in ((399, "я"), (400, "… [рядок обрізано: повністю — npa.py stattia або tekst]")):
            self.assertEqual(self.poshuk("строк", "Стаття 1. А", "Строк " + "я" * (n - 5)), ["[Стаття 1] Строк " + "я" * 394 + ("" if n == 399 else kin)])

    def test_latynska_litera_v_slovi(self):
        """Латинська літера-двійник на початку, всередині чи в кінці слова (так у TXT API) — слово все одно знайдено."""
        for x in ("cтрок", "стpок", "відкликатu".replace("u", "a")):
            self.assertEqual(len(self.poshuk("строк" if "к" == x[-1] else "відкликата", "Стаття 1. А", x)), 1, x)

    def test_nomer_z_indeksom(self):
        """Втрачений дефіс індексу («Стаття 191» між 19 і 20): у пошуку — 19-1, як і в stattia; рядок змісту номера не змінює."""
        self.assertEqual(self.poshuk("норма", "Стаття 19. А", "Норма 1.", "Стаття 191. Б", "Норма 2.", "Стаття 20. В", "Норма 3.", "ПРИКІНЦЕВІ ПОЛОЖЕННЯ", "Норма 4."),
                         ["[Стаття 19] Норма 1.", "[Стаття 19-1] Норма 2.", "[Стаття 20] Норма 3.", "[ПРИКІНЦЕВІ ПОЛОЖЕННЯ] Норма 4."])


if __name__ == "__main__":
    unittest.main()
