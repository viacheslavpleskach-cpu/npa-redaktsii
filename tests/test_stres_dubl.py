"""Стрес-перевірка (23.12.2026): двічі виключена стаття — не дубль (ст. 219 ПК, редакції 2027–2028 років).

Автор: В'ячеслав Плескач. Офлайн; архів імітовано, заголовки — справжнім npa.zaholovky."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("stres_arkhiv", HERE / "live" / "stres_arkhiv.py")
ST = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ST)
NPA = ST.zavantazhyty_npa()


class FakeNpa:
    def __init__(self, texty):
        self.t = texty
        self.SKH = mock.Mock(redaktsii=lambda d: set(texty))

    def perelik(self):
        return [{"nreg": "1-1", "skorocheno": "А"}]

    def kartka(self, n):
        return {"redaktsii": [{"ed": e, "tekst": True} for e in sorted(self.t)]}

    def tekst(self, n, ed):
        return self.t[ed], ""

    zaholovky = staticmethod(NPA.zaholovky)
    _kintsevi = staticmethod(NPA._kintsevi)


def zapusk(texty, baza=None):
    p = Path(tempfile.mkdtemp()) / "baza.json"
    p.write_text(json.dumps(baza or {}), encoding="utf-8")
    buf = io.StringIO()
    with mock.patch.object(ST, "BAZA", p), mock.patch.object(ST, "zavantazhyty_npa", lambda: FakeNpa(texty)), \
            redirect_stdout(buf):
        return ST.main(["--akty", "1-1"]), buf.getvalue()


POCHATOK = ["Стаття 218. Коригування", "Текст статті 218."]
KINETS = ["Стаття 220. Особливості обчислення", "Текст статті 220."]


class DvichiVykliuchena(unittest.TestCase):
    def test_dva_zaholovky_lyshe_z_poznachkamy(self):
        kod, out = zapusk({"20270701": POCHATOK + [
            "Стаття 219. {Статтю 219 виключено на підставі Закону № 4915-VI від 07.06.2012}",
            "Стаття 219. {Статтю 219 виключено на підставі Закону № 71-VIII від 28.12.2014}"] + KINETS})
        self.assertEqual(kod, 0, out)
        self.assertNotIn("dubl_statti", out)

    def test_poznachka_v_nastupnomu_riadku(self):
        kod, out = zapusk({"20270701": POCHATOK + [
            "Стаття 219.", "{Статтю 219 виключено на підставі Закону № 4915-VI від 07.06.2012}",
            "Стаття 219.", "{Статтю 219 виключено на підставі Закону № 71-VIII від 28.12.2014}"] + KINETS})
        self.assertEqual(kod, 0, out)

    def test_vykliuchena_i_nova_stattia_tse_dubl(self):
        """Колізія нумерації («{виключено}» і нова стаття з тим самим номером) лишається вадою dubl_statti."""
        kod, out = zapusk({"20270701": POCHATOK + [
            "Стаття 219. {Статтю 219 виключено на підставі Закону № 4915-VI від 07.06.2012}",
            "Стаття 219. Нова норма", "Текст нової статті 219."] + KINETS})
        self.assertEqual(kod, 1, out)
        self.assertIn("1-1 20270701 219", out)

    def test_dvi_spravzhni_statti_tse_dubl(self):
        kod, out = zapusk({"20270701": POCHATOK + ["Стаття 219. Перша", "Текст.", "Стаття 219. Друга", "Текст."] + KINETS})
        self.assertEqual(kod, 1, out)

    def test_zaholovok_bez_poznachky_dali_tekst(self):
        """«Стаття 219.» + позначка виключення + звичайний текст — не лише виключення: лишається дублем."""
        kod, out = zapusk({"20270701": POCHATOK + [
            "Стаття 219.", "{Статтю 219 виключено}", "Але тут далі текст норми.",
            "Стаття 219. {Статтю 219 виключено}"] + KINETS})
        self.assertEqual(kod, 1, out)


class VidomaKoliziiaAkta(unittest.TestCase):
    """30.12.2026: колізія, уже відома в базі для акта, у новій (умовній) редакції — не нова вада."""
    TEKST = POCHATOK + ["Стаття 219. {Статтю 219 виключено на підставі Закону № 4915-VI від 07.06.2012}",
                        "Стаття 219. Нова норма", "Текст нової статті 219."] + KINETS

    def test_vidomyi_nomer_v_novii_redaktsii(self):
        kod, out = zapusk({"30000101": self.TEKST}, {"dubl_statti": ["1-1 20270701 219"]})
        self.assertEqual(kod, 0, out)
        self.assertNotIn("НОВЕ dubl_statti", out)

    def test_novyi_nomer_tse_nova_vada(self):
        kod, out = zapusk({"30000101": self.TEKST}, {"dubl_statti": ["1-1 20270701 218"]})
        self.assertEqual(kod, 1, out)
        self.assertIn("1-1 30000101 219", out)

    def test_inshyi_akt_ne_zarakhovuietsia(self):
        kod, out = zapusk({"30000101": self.TEKST}, {"dubl_statti": ["2-2 20270701 219"]})
        self.assertEqual(kod, 1, out)

    def test_chastkovo_vidomi_nomery(self):
        """Серед номерів є невідомий — уся знахідка нова (як 448/96-вр, коли до 12, 13, 17 додалася 18)."""
        tekst = self.TEKST[:-2] + ["Стаття 220. {Статтю 220 виключено}", "Стаття 220. Інша", "Текст."]
        kod, out = zapusk({"30000101": tekst}, {"dubl_statti": ["1-1 20270701 219"]})
        self.assertEqual(kod, 1, out)

    def test_nomery_dubl(self):
        self.assertEqual(ST.nomery_dubl(["448/96-вр 20280427 12,13,17,18", "зле"]),
                         {("448/96-вр", "12"), ("448/96-вр", "13"), ("448/96-вр", "17"), ("448/96-вр", "18")})


if __name__ == "__main__":
    unittest.main()
