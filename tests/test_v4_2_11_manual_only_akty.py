"""v4.2.11: реєстр ручних актів не втрачає причину власника; npa.py akty — дата перевірки з dani/perevirka.json.

Автор: В'ячеслав Плескач.

Реальні випадки (щотижневе опрацювання 16.12.2026):
* sync --changed замінив у dani/manual_only.json причину Регламенту ВРП (vrp_52-0-15-17), записану власником, на
  відповідь API «HTTP 302 → https://data.rada.gov.ua/go/a»;
* npa.py akty показував для 39 актів «перевірено 2026-11-24» (дата картки), хоча dani/perevirka.json — 16.12.2026.
"""
import importlib.util
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from helpers import S, SKRYPTY, make_archive

PDF = "https://hcj.gov.ua/sites/default/files/field/reglament_vrp_05.11.2026_aktualizovanyy_tekst.pdf"
HTTP_VRP = ["https://data.rada.gov.ua/laws/card/vrp_52-0-15-17.json: HTTP 404",
            "https://data.rada.gov.ua/rada/card/vrp_52-0-15-17.json: HTTP 302 → https://data.rada.gov.ua/go/a"]
EV_VRP = {"reason": "HTTP 302 → https://data.rada.gov.ua/go/a", "http": HTTP_VRP}


def card(root, nreg, **extra):
    d = root / "akty" / S.slug(nreg)
    d.mkdir(parents=True, exist_ok=True)
    k = {"nreg": nreg, "nazva": "Акт", "rezhym": "chynna", "perevireno": "2026-11-24T16:58:16+00:00",
         "redaktsii": [], **extra}
    (d / "kartka.json").write_text(json.dumps(k, ensure_ascii=False), encoding="utf-8")


class TestManualOnlyEntry(unittest.TestCase):
    def setUp(self):
        self.root = make_archive([("vrp_52-0-15-17", "Регламент ВРП", "Регламент", "chynna"),
                                  ("n0001415-13", "КСЕ", "Кодекс суддівської етики", "povna")])
        self.row = {"nreg": "vrp_52-0-15-17", "nazva": "Регламент"}

    def test_owner_reason_kept_api_answer_separate(self):
        prev = {"nazva": "Регламент ВРП", "reason": "актуалізований текст — сайт ВРП (PDF), надає власник архіву",
                "http": [], "checked_at": "2026-11-28T18:20:00+00:00", "dzherelo": PDF, "prymitka": "власника"}
        e = S.manual_only_entry(self.root, "vrp_52-0-15-17", self.row, prev, EV_VRP, "x")
        self.assertEqual(e["reason"], prev["reason"])
        self.assertEqual(e["api_reason"], EV_VRP["reason"])
        self.assertEqual(e["http"], HTTP_VRP)
        self.assertEqual(e["dzherelo"], PDF)
        self.assertEqual(e["prymitka"], "власника")           # інші поля не губляться
        self.assertNotEqual(e["checked_at"], prev["checked_at"])
        again = S.manual_only_entry(self.root, "vrp_52-0-15-17", self.row, e, EV_VRP, "x")
        self.assertEqual(again["reason"], prev["reason"])     # і наступного тижня теж

    def test_auto_reason_replaced_from_card_of_manual_source(self):
        card(self.root, "vrp_52-0-15-17", dzherelo=PDF, ruchna_perevirka={
            "sposib": "PDF актуалізованого тексту з сайту ВРП, наданий власником архіву",
            "chomu_vruchnu": "акта немає на zakon.rada.gov.ua і в API data.rada.gov.ua"})
        prev = {"nazva": "Регламент ВРП", "reason": EV_VRP["reason"], "http": HTTP_VRP,
                "checked_at": "2026-12-16T06:22:21+00:00", "dzherelo": PDF}
        e = S.manual_only_entry(self.root, "vrp_52-0-15-17", self.row, prev, EV_VRP, "x")
        self.assertEqual(e["reason"], "акта немає на zakon.rada.gov.ua і в API data.rada.gov.ua; "
                                      "PDF актуалізованого тексту з сайту ВРП, наданий власником архіву")
        self.assertEqual(e["api_reason"], EV_VRP["reason"])

    def test_api_act_reason_follows_api(self):
        url = "https://zakon.rada.gov.ua/rada/show/n0001415-13"
        card(self.root, "n0001415-13", dzherelo=url, ruchna_perevirka={"chomu_vruchnu": "акт не обслуговується API"})
        prev = {"nazva": "Кодекс суддівської етики", "reason": "HTTP 302 → /laws/show/n0001415-13",
                "http": ["https://data.rada.gov.ua/rada/card/n0001415-13.json: HTTP 302 → /laws/show/n0001415-13"],
                "checked_at": "2026-11-24T16:17:52+00:00", "dzherelo": url}
        ev = {"reason": "HTTP 404", "http": ["https://data.rada.gov.ua/rada/card/n0001415-13.json: HTTP 404"]}
        e = S.manual_only_entry(self.root, "n0001415-13", {"nreg": "n0001415-13"}, prev, ev, "x")
        self.assertEqual(e["reason"], "HTTP 404")              # причина з API, як і раніше
        self.assertNotIn("api_reason", e)
        self.assertEqual(e["dzherelo"], url)

    def test_new_entry(self):
        e = S.manual_only_entry(self.root, "n0001415-13", {"nreg": "n0001415-13", "nazva": "КСЕ"}, None,
                                {"reason": "HTTP 302 → /x", "http": ["u: HTTP 302 → /x"]}, "x")
        self.assertEqual((e["nazva"], e["reason"]), ("КСЕ", "HTTP 302 → /x"))
        self.assertEqual(e["dzherelo"], "https://zakon.rada.gov.ua/laws/show/n0001415-13")


class TestNpaAkty(unittest.TestCase):
    def test_akty_uses_perevirka_json(self):
        spec = importlib.util.spec_from_file_location("npa_t4211", SKRYPTY / "npa.py")
        npa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(npa)
        root = make_archive([("1798-19", "Закон про ВРП", "Про Вищу раду правосуддя", "povna"),
                             ("1402-19", "Закон про судоустрій", "Про судоустрій і статус суддів", "povna")])
        for n in ("1798-19", "1402-19"):
            card(root, n, rezhym="povna")
        (root / "dani" / "perevirka.json").write_text(json.dumps(
            {"1798-19": {"checked_at": "2026-12-16T06:20:20+00:00", "how": "doc-update: без змін"}}), encoding="utf-8")
        npa.KORIN = str(root)
        buf = io.StringIO()
        with redirect_stdout(buf):
            npa.cmd_akty(SimpleNamespace())
        rows = {l.split()[0]: l for l in buf.getvalue().splitlines() if l.strip()}
        self.assertIn("перевірено 2026-12-16", rows["1798-19"])
        self.assertIn("перевірено 2026-11-24", rows["1402-19"])   # без запису в perevirka.json — дата картки


if __name__ == "__main__":
    unittest.main()
