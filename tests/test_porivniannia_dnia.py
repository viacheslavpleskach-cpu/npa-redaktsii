"""Постатейне порівняння дня NAS (tests/live/porivniannia_dnia.py, 23.12.2026): класифікація відмінностей.

Автор: В'ячеслав Плескач. Офлайн; архів і день NAS імітовано (старі тексти — у форматі txt і абзаців)."""
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("porivniannia_dnia", HERE / "live" / "porivniannia_dnia.py")
PD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PD)
SKH = PD.zavantazhyty_skhovyshche()

SHAPKA = "# Акт | Редакція\n# SHA-256: {h}\n\n"
STARYI = """ЗАКОН УКРАЇНИ
Про приклад
Стаття 1. Визначення
1. Суб'єкт оцінки — особа.
Стаття 141. Ставка
Податок — 10 відсотків (еНакл).
Стаття 2. Строки
Строк — 30 днів.
"""


def den(korin: Path, texty: dict, kartka: dict | None = None) -> Path:
    d = korin / "den"
    zm = d / "zmineni"
    changed = []
    for (akt, ed), t in texty.items():
        p = zm / "akty" / akt / "red" / f"{ed}.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        data = t.encode("utf-8")
        p.write_bytes(data)
        changed.append({"path": f"akty/{akt}/red/{ed}.txt", "sha256": hashlib.sha256(data).hexdigest(), "new": False})
    if kartka:
        for akt, k in kartka.items():
            (zm / "akty" / akt).mkdir(parents=True, exist_ok=True)
            (zm / "akty" / akt / "kartka.json").write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"date": "2026-12-23", "changed": changed, "deleted": []}),
                                     encoding="utf-8")
    return d


def arkhiv(korin: Path, akt: str, ed: str, tekst: str, abzatsy: bool = False):
    d = korin / "akty" / akt
    (d / "red").mkdir(parents=True, exist_ok=True)
    (d / "red" / f"{ed}.txt").write_text(tekst, encoding="utf-8")
    if abzatsy:
        SKH.konvertuvaty(d)


def zapusk(korin: Path, d: Path):
    buf = io.StringIO()
    out = korin / "rez.json"
    with mock.patch.object(PD, "KORIN", korin), mock.patch.object(PD, "zavantazhyty_skhovyshche", lambda: SKH), \
            redirect_stdout(buf):
        kod = PD.main([str(d), "--json", str(out)])
    rez = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    return kod, buf.getvalue(), rez


class Porivniannia(unittest.TestCase):
    def setUp(self):
        self.k = Path(tempfile.mkdtemp())

    def stan(self, rez, ed="20261213"):
        return next(t for t in rez["teksty"] if t["ed"] == ed)

    def test_novyi_tekst(self):
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): STARYI}))
        self.assertEqual(kod, 0, out)
        self.assertEqual(self.stan(rez)["stan"], "новий")

    def test_zbih_z_inshymy_apostrofamy_i_shapkoiu(self):
        arkhiv(self.k, "1-1", "20261213", SHAPKA.format(h="a") + STARYI)
        novyi = SHAPKA.format(h="b") + STARYI.replace("'", "’").replace("—", "-").replace("Строк —", "Строк  —")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 0, out)
        self.assertEqual(self.stan(rez)["stan"], "збіг", out)

    def test_tekhnichna_indeksy_i_symvoly_abzatsy(self):
        arkhiv(self.k, "1-1", "20261213", STARYI.replace("Стаття 141.", "Стаття 1041.") + "Розділ XVIII1. Кінець\n1) примітка\n",
               abzatsy=True)
        novyi = (STARYI.replace("Стаття 141.", "Стаття 104-1.").replace("еНакл", "∑Накл")
                 + "Розділ XVIII-1. Кінець\n-1) примітка\n")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 0, out)
        z = self.stan(rez)
        self.assertEqual(z["stan"], "технічна", out)
        self.assertIn("1041→104-1", z["tekhnichni"])

    def test_zmistovna_vidminnist(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): STARYI.replace("30 днів", "15 днів")}))
        self.assertEqual(kod, 1, out)
        z = self.stan(rez)
        self.assertEqual(z["stan"], "ЗМІСТОВНА")
        self.assertEqual(list(z["zmistovni"]), ["2"])
        self.assertIn("30", z["zmistovni"]["2"][0])

    def test_symvol_ne_z_pereliku_tse_zmist(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        kod, out, _ = zapusk(self.k, den(self.k, {("1-1", "20261213"): STARYI.replace("10 відсотків", "18 відсотків")}))
        self.assertEqual(kod, 1, out)

    def test_rizni_mnozhyny_statei(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): STARYI + "Стаття 3. Нова\nТекст.\n"}))
        self.assertEqual(kod, 1, out)
        self.assertEqual(self.stan(rez)["mnozhyny"], ["лише новий: 3"])

    def test_14_1_i_141_ne_zvodiatsia(self):
        """У новому тексті є і ст. 14-1, і ст. 141: ст. 14-1 не зіставляється зі ст. 141 старого тексту."""
        arkhiv(self.k, "1-1", "20261213", STARYI)
        novyi = STARYI.replace("Стаття 141.", "Стаття 14-1. Інша\nІнший текст.\nСтаття 141.")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 1, out)
        self.assertEqual(self.stan(rez)["mnozhyny"], ["лише новий: 14-1"])

    def test_dva_kandydaty_ne_zvodiatsia(self):
        """Два старі номери зводяться до того самого без дефіса («10-41», «104-1») — пару не вгадувати."""
        arkhiv(self.k, "1-1", "20261213", STARYI.replace("Стаття 141.", "Стаття 10-41. А\nТекст.\nСтаття 104-1."))
        novyi = STARYI.replace("Стаття 141.", "Стаття 1041.")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 1, out)
        self.assertEqual(self.stan(rez)["mnozhyny"], ["лише новий: 1041", "лише старий: 10-41", "лише старий: 104-1"])

    def test_neodnoznachnyi_staryi_nomer(self):
        """Старий текст: «Стаття 141.» двічі (утрачено індекс 14-1, і справжня ст. 141) — не нова стаття."""
        arkhiv(self.k, "1-1", "20261213", STARYI.replace("Стаття 141.", "Стаття 141. Інша\nІнший текст.\nСтаття 141."))
        novyi = STARYI.replace("Стаття 141.", "Стаття 14-1. Інша\nІнший текст.\nСтаття 141.")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 0, out)
        self.assertEqual(self.stan(rez)["neodnoznachni"], ["14-1"])

    def test_poshuk_saitu_i_poznachky_api(self):
        arkhiv(self.k, "1-1", "20261213", STARYI.replace("Строк — 30 днів.", "Строк — 30 днів. × Знайти: строк Пошук закрити"))
        novyi = STARYI.replace("Строк — 30 днів.", "/*Строк — 30 днів.*/")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 0, out)
        self.assertEqual(self.stan(rez)["stan"], "збіг", out)

    def test_preambula_okremo(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        novyi = STARYI.replace("Про приклад\n", "Про приклад\n{Із змінами, внесеними згідно із Законом № 5020-IX}\n")
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): novyi}))
        self.assertEqual(kod, 0, out)
        self.assertIn("до першої статті", out)
        self.assertTrue(self.stan(rez)["preambula"])

    def test_akt_bez_statei(self):
        stary = "ПОРЯДОК\n1. Пункт перший.\n2. Пункт другий.\n"
        arkhiv(self.k, "p-1", "20261213", stary)
        kod, out, rez = zapusk(self.k, den(self.k, {("p-1", "20261213"): stary.replace("другий", "третій")}))
        self.assertEqual(kod, 1, out)
        self.assertEqual(list(self.stan(rez)["zmistovni"]), ["преамбула"])

    def test_porozhnii_novyi(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        kod, out, rez = zapusk(self.k, den(self.k, {("1-1", "20261213"): "  \n"}))
        self.assertEqual(kod, 1, out)
        self.assertEqual(self.stan(rez)["stan"], "ПОРОЖНІЙ")

    def test_kartka_prijniato_vlasnykom(self):
        arkhiv(self.k, "1-1", "20261213", STARYI)
        kartka = {"1-1": {"redaktsii": [{"ed": "20261213", "text_source": "txt-api", "pryiniato_vlasnykom": "звірено"}]}}
        kod, out, _ = zapusk(self.k, den(self.k, {("1-1", "20261213"): STARYI.replace("30", "15")}, kartka))
        self.assertEqual(kod, 1)
        self.assertIn("прийнято власником", out)

    def test_nemaie_manifest(self):
        kod, out, _ = zapusk(self.k, self.k / "nemaie")
        self.assertEqual(kod, 2)
        self.assertIn("ПОМИЛКА ЗАПУСКУ", out)

    def test_fail_z_manifest_vidsutnii(self):
        d = den(self.k, {("1-1", "20261213"): STARYI})
        (d / "zmineni" / "akty" / "1-1" / "red" / "20261213.txt").unlink()
        kod, out, _ = zapusk(self.k, d)
        self.assertEqual(kod, 2, out)


if __name__ == "__main__":
    unittest.main()
