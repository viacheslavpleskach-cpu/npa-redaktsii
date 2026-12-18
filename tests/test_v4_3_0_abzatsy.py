"""v4.3.0: сховище абзаців (skrypty/skhovyshche.py) і робота скриптів з ним.

Автор: В'ячеслав Плескач. 18.12.2026.
"""
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import S, SKRYPTY

_spec = importlib.util.spec_from_file_location("skhovyshche", SKRYPTY / "skhovyshche.py")
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)

TEKSTY = {
    "20200101": b"# \xd0\x90\xd0\xba\xd1\x82 | Redaktsiia\n# Pidstava: 1-IX\n\nStattia 1. A\nrow\n\nStattia 2. B\n",
    "20210101": b"# \xd0\x90\xd0\xba\xd1\x82 | Redaktsiia\n# Pidstava: 2-IX\n\nStattia 1. A\nrow\nrow\n\nStattia 2. B changed",
    "20220101": "# Акт\r\n\r\nСтаття 1. Ж\r\nрядок з ’ і «лапками»\r\n".encode("utf-8"),
    "bez_redaktsii": b"",
}


class Baza(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.d = self.root / "akty" / "1-20"
        (self.d / "red").mkdir(parents=True)
        for ed, b in TEKSTY.items():
            (self.d / "red" / f"{ed}.txt").write_bytes(b)

    def tearDown(self):
        shutil.rmtree(self.root)


class TestKonvertuvaty(Baza):
    def test_roundtrip_bytes(self):
        self.assertEqual(H.konvertuvaty(self.d), 4)
        self.assertEqual(H.format_akta(self.d), "abzatsy")
        self.assertFalse((self.d / "red").exists())
        self.assertEqual(H.redaktsii(self.d), set(TEKSTY))
        for ed, b in TEKSTY.items():
            self.assertEqual(H.chytaty(self.d, ed), b)
        sk = json.loads((self.d / "sklad.json").read_text(encoding="utf-8"))
        self.assertEqual(sk["20200101"]["sha256"], hashlib.sha256(TEKSTY["20200101"]).hexdigest())
        # спільні абзаци зберігаються один раз
        pool = (self.d / "abzatsy.txt").read_bytes().split(b"\n")
        self.assertEqual(pool.count(b"Stattia 1. A"), 1)

    def test_sha_mismatch_detected(self):
        H.konvertuvaty(self.d)
        sk = json.loads((self.d / "sklad.json").read_text(encoding="utf-8"))
        sk["20200101"]["sha256"] = "0" * 64
        (self.d / "sklad.json").write_text(json.dumps(sk), encoding="utf-8")
        with self.assertRaises(H.SkhovyshcheError):
            H.chytaty(self.d, "20200101")

    def test_zapysaty_appends_only(self):
        H.konvertuvaty(self.d)
        before = (self.d / "abzatsy.txt").read_bytes()
        new = TEKSTY["20210101"].replace(b"B changed", b"C")
        H.zapysaty(self.d, "20210101", new)
        after = (self.d / "abzatsy.txt").read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual(H.chytaty(self.d, "20210101"), new)
        self.assertEqual(H.chytaty(self.d, "20200101"), TEKSTY["20200101"])

    def test_eksport_and_import(self):
        H.konvertuvaty(self.d)
        out = self.root / "nas" / "akty" / "1-20"
        self.assertEqual(H.eksport(self.d, out), 4)
        for ed, b in TEKSTY.items():
            self.assertEqual((out / "red" / f"{ed}.txt").read_bytes(), b)
        # день NAS: змінений текст і новий акт
        (out / "red" / "20230101.txt").write_bytes(b"# new\n\nStattia 1. D\n")
        new_act = self.root / "nas" / "akty" / "2-20" / "red"
        new_act.mkdir(parents=True)
        (new_act / "20240101.txt").write_bytes(b"# x\n\ntext\n")
        (out / "red" / "20200101.txt").unlink()
        done = H.import_txt(self.root, self.root / "nas")
        self.assertIn("1-20/20230101", done)
        self.assertEqual(H.chytaty(self.d, "20230101"), b"# new\n\nStattia 1. D\n")
        self.assertEqual(H.format_akta(self.root / "akty" / "2-20"), "abzatsy")
        self.assertEqual(H.chytaty(self.root / "akty" / "2-20", "20240101"), b"# x\n\ntext\n")

    def test_import_refuses_unchecked_out_act(self):
        H.konvertuvaty(self.d)
        (self.d / "kartka.json").write_text(json.dumps({"redaktsii": [
            {"ed": ed, "tekst": True} for ed in TEKSTY]}), encoding="utf-8")
        before = (self.d / "abzatsy.txt").read_bytes()
        # частковий клон: картка є, а абзаців у робочій копії немає
        (self.d / "abzatsy.txt").unlink(); (self.d / "sklad.json").unlink()
        src = self.root / "den" / "akty" / "1-20" / "red"
        src.mkdir(parents=True)
        (src / "20230101.txt").write_bytes(b"x\n")
        with self.assertRaises(H.SkhovyshcheError):
            H.import_txt(self.root, self.root / "den")
        self.assertFalse((self.d / "sklad.json").exists())
        self.assertTrue(before)

    def test_txt_act_still_works(self):
        self.assertEqual(H.format_akta(self.d), "txt")
        self.assertEqual(H.chytaty(self.d, "20220101"), TEKSTY["20220101"])
        self.assertTrue(H.tekst_path(self.d, "20200101").exists())
        with self.assertRaises(H.SkhovyshcheError):
            H.zapysaty(self.d, "20200101", b"x")   # акт ще в txt — спершу konvertuvaty

    def test_ranges(self):
        self.assertEqual(H.ranges([0, 1, 2, 5, 7, 8]), "0-2,5,7-8")
        self.assertEqual(H.unranges("0-2,5,7-8"), [0, 1, 2, 5, 7, 8])
        self.assertEqual(H.unranges(""), [])


class TestSyncReadsAbzatsy(Baza):
    """Синхронізатор читає тексти в абзацах (verify, попередня редакція), а писати туди відмовляється."""

    def test_prev_body_and_existing(self):
        H.konvertuvaty(self.d)
        self.assertEqual(S.existing_text_editions(self.root, "1-20"), set(TEKSTY))
        p = S.skh.tekst_path(self.d, "20210101")
        self.assertTrue(p.exists())
        self.assertEqual(S.split_text_file(p.read_bytes().decode("utf-8"))[1],
                         S.split_text_file(TEKSTY["20210101"].decode("utf-8"))[1])

    def test_classify_same_as_txt(self):
        ed = "20200101"
        before = S.classify_text_file(self.d / "red" / f"{ed}.txt", ed, "1-20")
        H.konvertuvaty(self.d)
        after = S.classify_text_file(S.skh.tekst_path(self.d, ed), ed, "1-20")
        self.assertEqual(before, after)

    def test_write_refused(self):
        H.konvertuvaty(self.d)
        card = {"nazva": "Акт", "dzherelo": "https://zakon.rada.gov.ua/laws/show/1-20"}
        with self.assertRaises(S.SyncError):
            S.write_text_file(self.root, "1-20", card, "20250101", "x", None, "20250101", "0" * 64)
        self.assertFalse((self.d / "red").exists())


class TestNpaPy(Baza):
    """npa.py на архіві в абзацах: стаття на дату і файл повного тексту (tekst, --ed)."""

    def setUp(self):
        super().setUp()
        (self.root / "skrypty").mkdir()
        for f in ("npa.py", "skhovyshche.py"):
            shutil.copy(SKRYPTY / f, self.root / "skrypty" / f)
        (self.root / "perelik_aktiv.csv").write_text(
            "nreg;skorocheno;nazva;rezhym;aliasy;vysnovkiv;prymitka\n1-20;Тест;Акт;povna;;;\n", encoding="utf-8")
        reds = [{"ed": ed, "data": f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}", "opys": "Редакція", "tekst": True,
                 "text_status": "verified", "pidstava": []} for ed in ("20200101", "20210101", "20220101")]
        (self.d / "kartka.json").write_text(json.dumps({"nreg": "1-20", "nazva": "Акт", "stan": "Чинний",
                                                        "rezhym": "povna", "dzherelo": "https://zakon.rada.gov.ua/laws/show/1-20",
                                                        "redaktsii": reds, "podii": [], "perevireno": "2026-12-18"},
                                                       ensure_ascii=False), encoding="utf-8")
        H.konvertuvaty(self.d)

    def run_npa(self, *args):
        r = subprocess.run([sys.executable, "-I", str(self.root / "skrypty" / "npa.py"), *args],
                           capture_output=True, text=True, cwd=tempfile.gettempdir())
        return r.stdout + r.stderr

    def test_stattia(self):
        out = self.run_npa("stattia", "1-20", "1", "--na", "15.06.2022")
        self.assertIn("рядок з ’ і «лапками»", out)

    def test_tekst_file_and_ed(self):
        out = self.run_npa("tekst", "1-20", "--ed", "20200101")
        f = out.split("Файл: ")[1].split("\n")[0].strip()
        self.assertEqual(Path(f).read_bytes(), TEKSTY["20200101"])


if __name__ == "__main__":
    unittest.main()
