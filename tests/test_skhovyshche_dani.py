"""skhovyshche.py 1.1 (22.12.2026): службові файли дня NAS — manual_only.json і perevirka.json об'єднуються.

Автор: В'ячеслав Плескач. Офлайн."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from helpers import S, HERE

SKH = S.skh
VRP = ("vrp_3713-0-15-24", "vrp_3689-0-15-17")


def teka(manual=None, perevirka=None, kartky=None):
    d = Path(tempfile.mkdtemp(prefix="npa_dani_"))
    (d / "dani").mkdir()
    for name, v in (("manual_only", manual), ("perevirka", perevirka)):
        if v is not None:
            (d / "dani" / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    for n, k in (kartky or {}).items():
        (d / "akty" / n).mkdir(parents=True)
        (d / "akty" / n / "kartka.json").write_text(json.dumps(k), encoding="utf-8")
    return d


def chyt(root, name="manual_only"):
    return json.loads((root / "dani" / f"{name}.json").read_text(encoding="utf-8"))


class ManualOnly(unittest.TestCase):
    def setUp(self):
        self.repo = json.loads((HERE.parent / "dani" / "manual_only.json").read_text(encoding="utf-8"))
        self.nas = copy.deepcopy(self.repo)

    def test_nas_bez_dvokh_aktiv(self):
        """Знахідка З3: версія NAS без двох положень ВРП — у репозиторії вони лишаються дослівно."""
        for n in VRP:
            del self.nas["akty"][n]
        for z in self.nas["akty"].values():
            z["checked_at"] = "2026-12-30T06:00:00+00:00"
        root = teka(self.repo)
        SKH.import_dani(root, teka(self.nas))
        out = chyt(root)
        self.assertEqual(set(out["akty"]), set(self.repo["akty"]))
        for n in VRP:
            self.assertEqual(out["akty"][n], self.repo["akty"][n])
        self.assertEqual(out["akty"]["n0001415-13"]["checked_at"], "2026-12-30T06:00:00+00:00")
        self.assertEqual(out["opys"], self.repo["opys"])

    def test_avtomatychnyi_zapys_ne_zatyraie_opysu_vlasnyka(self):
        n = VRP[0]
        self.nas["akty"][n] = {"nazva": "Положення про СДІ", "reason": "HTTP 302 → https://data.rada.gov.ua/go/a",
                               "http": ["https://data.rada.gov.ua/laws/card/x.json: HTTP 404"],
                               "checked_at": "2026-12-30T06:00:00+00:00",
                               "dzherelo": "https://zakon.rada.gov.ua/laws/show/x"}
        z = SKH.obiednaty_manual_only(self.repo, self.nas)[0]["akty"][n]
        for k in ("nazva", "reason", "dzherelo"):
            self.assertEqual(z[k], self.repo["akty"][n][k])
        self.assertEqual(z["api_reason"], "HTTP 302 → https://data.rada.gov.ua/go/a")
        self.assertEqual(z["checked_at"], "2026-12-30T06:00:00+00:00")
        self.assertEqual(len(z["http"]), 1)

    def test_starishyi_zapys_nas_nichoho_ne_zminiuie(self):
        self.nas["akty"][VRP[0]].update(checked_at="2026-12-01T00:00:00+00:00", reason="HTTP 404", nazva="?")
        self.assertEqual(SKH.obiednaty_manual_only(self.repo, self.nas)[0]["akty"], self.repo["akty"])

    def test_novyi_akt_nas_dodaietsia(self):
        self.nas["akty"]["v0001-26"] = {"reason": "HTTP 404", "checked_at": "2026-12-30T06:00:00+00:00"}
        self.assertIn("v0001-26", SKH.obiednaty_manual_only(self.repo, self.nas)[0]["akty"])

    def test_akt_teper_v_api_znimaietsia(self):
        """Синхронізатор знімає акт з реєстру, коли API почав його віддавати: доказ — картка з API, новіша за запис."""
        n = "v1200910-18"
        del self.nas["akty"][n]
        for chas, znykaie in (("2026-12-30T06:00:00+00:00", True), ("2026-11-01T00:00:00+00:00", False)):
            root = teka(self.repo)
            zvit = SKH.import_dani(root, teka(self.nas, kartky={n: {"api": {"source": "json-card", "checked_at": chas}}}))
            self.assertEqual(n not in chyt(root)["akty"], znykaie, chas)
            self.assertEqual("знято" in " ".join(zvit), znykaie)

    def test_oznaka_avtomatychnoi_prychyny_yak_u_synkhronizatori(self):
        zapysy = list(self.repo["akty"].values()) + [{}, {"reason": "Картка без даних"}, {"reason": "x", "api_reason": "x"},
                                                      {"reason": "endpoint недоступний"}, {"reason": "акта немає в API"}]
        for z in zapysy:
            self.assertEqual(SKH._avto_prychyna(z), S._auto_manual_reason(z), z)


class Perevirka(unittest.TestCase):
    def test_piznisha_data(self):
        root = teka(perevirka={"a": {"checked_at": "2026-12-16", "how": "1"}, "b": {"checked_at": "2026-12-21", "how": "1"}})
        SKH.import_dani(root, teka(perevirka={"a": {"checked_at": "2026-12-22", "how": "2"},
                                              "b": {"checked_at": "2026-12-20", "how": "2"},
                                              "c": {"checked_at": "2026-12-22", "how": "2"}}))
        self.assertEqual({k: v["how"] for k, v in chyt(root, "perevirka").items()}, {"a": "2", "b": "1", "c": "2"})

    def test_poshkodzhenyi_json_nichoho_ne_pyshe(self):
        root, src = teka({"akty": {}}, {"a": {"checked_at": "1"}}), teka({"akty": {"x": {}}})
        (src / "dani" / "perevirka.json").write_text("{", encoding="utf-8")
        with self.assertRaises(SKH.SkhovyshcheError):
            SKH.import_dani(root, src)
        self.assertEqual(chyt(root), {"akty": {}})
        self.assertEqual(SKH.main(["dani", str(root), str(src)]), 2)

    def test_reshta_pobaitovo(self):
        root, src = teka(), teka()
        (src / "dani" / "struktura.json").write_bytes(b'{"a":1}')
        SKH.import_dani(root, src)
        self.assertEqual((root / "dani" / "struktura.json").read_bytes(), b'{"a":1}')


if __name__ == "__main__":
    unittest.main()
