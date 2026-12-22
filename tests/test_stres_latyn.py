"""Стрес-перевірка (22.12.2026): база latyn — за словом акта, а не за редакцією.

Автор: В'ячеслав Плескач. Офлайн; архів імітовано."""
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

    def zaholovky(self, radky):
        return []

    def _kintsevi(self, radky):
        return None


def zapusk(texty, baza):
    p = Path(tempfile.mkdtemp()) / "baza.json"
    p.write_text(json.dumps(baza), encoding="utf-8")
    buf = io.StringIO()
    with mock.patch.object(ST, "BAZA", p), mock.patch.object(ST, "zavantazhyty_npa", lambda: FakeNpa(texty)), \
            redirect_stdout(buf):
        return ST.main(["--akty", "1-1"]), buf.getvalue()


BAZA = {"latyn": ["1-1 бiльш"]}
STARE = {"20210101": ["не бiльш як 10", "a"]}


class Latyn(unittest.TestCase):
    def test_nova_redaktsiia_z_vidomym_slovom(self):
        kod, out = zapusk({**STARE, "20220101": ["не бiльш як 20", "b"], "20230101": ["Бiльш, ніж 20", "c"]}, BAZA)
        self.assertEqual(kod, 0, out)

    def test_nove_slovo(self):
        kod, out = zapusk({**STARE, "20220101": ["не бiльш як 20 газiв", "b"], "20230101": ["газiв", "c"]}, BAZA)
        self.assertEqual(kod, 1)
        self.assertIn("1-1 газiв — ред. 20220101 і ще 1", out)
        self.assertNotIn("1-1 бiльш —", out)

    def test_vidome_slovo_inshoho_aktu(self):
        self.assertEqual(zapusk(STARE, {"latyn": ["2-2 бiльш"]})[0], 1)

    def test_slova(self):
        self.assertEqual(ST.slova_latyn(["заcтупників. «пiд» — під; Coca-Cola, 5 м", "чисто"]), {"заcтупників", "пiд"})


if __name__ == "__main__":
    unittest.main()
