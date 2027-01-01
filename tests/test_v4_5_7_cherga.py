"""v4.5.7 (20.12.2026): причини інших цілей черги і нечитані тексти структурної перевірки.

Автор: В'ячеслав Плескач.

Офлайн; мережеві запити імітовано (FakeSession) і не очікуються."""
import json
import unittest
from unittest import mock

from helpers import S
from test_v4_1_9_html_superscripts import repair, NREG
from test_v4_5_0_struktura import world_odna, GOOD, LOST

ED = "20200101"


def zvit(r, c):
    path = r / "report.json"
    repair(r, c, repair=False, json=path, include_conditional=True)
    return json.loads(path.read_text(encoding="utf-8"))


class Prychyny(unittest.TestCase):
    def test_struktura(self):
        r, s, c = world_odna(LOST, GOOD, flag=False)
        v = zvit(r, c)
        self.assertEqual(v["other_targets"], [[NREG, ED]])
        self.assertEqual(v["other_prychyny"], {"poshkodzheni": 0, "rishennia_vlasnyka": 0,
                                               "povtorna_perevirka": 0, "struktura": 1,
                                               "chynna": 0, "zadnim_chyslom": 0})
        self.assertEqual(v["nechytani"], [])
        self.assertEqual(s.calls, [])

    def test_povtorna(self):
        r, s, c = world_odna(LOST, GOOD, flag=True)
        v = zvit(r, c)
        self.assertEqual(v["other_prychyny"]["povtorna_perevirka"], 1)
        self.assertEqual(sum(v["other_prychyny"].values()), len(v["other_targets"]))

    def test_poshkodzhenyi(self):
        r, s, c = world_odna(GOOD, flag=False)
        f = r / "akty" / NREG / "red" / f"{ED}.txt"
        f.write_bytes(f.read_bytes() + b"\nzipsovano\n")
        v = zvit(r, c)
        self.assertEqual(v["other_prychyny"]["poshkodzheni"], 1, v["other_targets"])


class Nechytani(unittest.TestCase):
    def _nechytanyi(self):
        r, s, c = world_odna(GOOD, flag=False)   # збережений текст — LOST (з утратою індексів)
        with mock.patch.object(S.skh, "chytaty", side_effect=OSError("диск")):
            rc, out = repair(r, c)
        self.assertIn("текст не прочитано для структурної перевірки", out)
        return r, s, c

    def test_ne_trymaie_cherhu(self):
        r, s, c = self._nechytanyi()
        done = json.loads((r / "dani" / S.STRUKTURA_FILE).read_text(encoding="utf-8"))
        self.assertTrue(done[NREG][ED].startswith(S.NECHYTANYI))
        v = zvit(r, c)
        self.assertEqual(v["other_targets"], [])
        self.assertEqual(v["nechytani"], [[NREG, ED]])
        self.assertEqual(s.calls, [])
        # наступна порція не перечитує той самий текст
        with mock.patch.object(S.skh, "chytaty", side_effect=AssertionError("не мало читатися")):
            rc, out = repair(r, c)
        self.assertNotIn("не прочитано", out)

    def test_novyi_sha_perevirka_znovu(self):
        r, s, c = self._nechytanyi()
        p = r / "dani" / S.STRUKTURA_FILE
        done = json.loads(p.read_text(encoding="utf-8"))
        done[NREG][ED] = S.NECHYTANYI + "0" * 64   # текст відтоді замінено
        p.write_text(json.dumps(done), encoding="utf-8")
        self.assertEqual(zvit(r, c)["other_targets"], [[NREG, ED]])
        rc, out = repair(r, c)   # текст читається — перевіряється знову (у світі тесту він з утратою індексів)
        self.assertIn("структурна перевірка — імовірно втрачено", out)
        self.assertEqual(zvit(r, c)["other_targets"], [[NREG, ED]])


if __name__ == "__main__":
    unittest.main()
