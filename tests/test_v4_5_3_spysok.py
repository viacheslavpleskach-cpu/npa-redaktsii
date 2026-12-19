"""v4.5.3: verify --repair --spysok — лише редакції з переліку (без мережі).

Автор: В'ячеслав Плескач.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from helpers import S, FakeSession, http_date_for, make_archive, make_client, txt_url
from test_v4_1_9_html_superscripts import NREG, card, repair

EDS = ["20200101", "20200201", "20200301", "20200401"]


def tekst(ed):
    return f"Тестовий акт\nРедакція від {ed}\nСтаття 1. Перша\n1. Текст {ed}.\nСтаття 2. Друга\n2. Текст.\n"


def world():
    root = make_archive([(NREG, "А", "Акт", "povna")])
    d = root / "akty" / NREG
    d.mkdir(parents=True)
    eds = [{"ed": e, "data": f"{e[6:8]}.{e[4:6]}.{e[:4]}", "opys": "Редакція", "pidstava": [], "tekst": False,
            "text_status": "missing"} for e in EDS]
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "povna", "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-11-24T00:00:00+00:00", "podii": [], "api": {}, "redaktsii": eds}
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    sess = FakeSession()
    for e in EDS:
        sess.route(txt_url(NREG, e), body=tekst(e), headers={"DocumentDate": http_date_for(e)})
    return root, sess, make_client(root, sess)


def spysok_file(content):
    f = Path(tempfile.mkdtemp(prefix="npa_sp_")) / "spysok.json"
    f.write_text(content, encoding="utf-8")
    return str(f)


class TestSpysok(unittest.TestCase):
    def fetched(self, sess):
        return sorted({u.rsplit("/ed", 1)[-1][:8] for u, _ in sess.calls if "/ed" in u})

    def test_only_listed_restored(self):
        root, sess, client = world()
        sp = spysok_file(json.dumps({"nreg": NREG, "redaktsii": ["20200301", "20200401"]}))
        rc, out = repair(root, client, include_legacy=False, spysok=sp)
        self.assertEqual(self.fetched(sess), ["20200301", "20200401"], out)
        self.assertEqual(rc, 0, out)   # усі цілі переліку відновлено — повний успіх
        st = {e["ed"]: e["text_status"] for e in card(root)["redaktsii"]}
        self.assertEqual(st, {"20200101": "missing", "20200201": "missing",
                              "20200301": "verified", "20200401": "verified"})

    def test_text_list_and_rerun_skips_done(self):
        root, sess, client = world()
        sp = spysok_file("20200101, 20200201\n")
        repair(root, client, include_legacy=False, spysok=sp)
        n = len(sess.calls)
        rc, out = repair(root, client, include_legacy=False, spysok=sp)
        self.assertEqual(len(sess.calls), n, out)
        self.assertIn("Відновлювати нічого", out)

    def test_without_repair_problems_only_from_list(self):
        root, sess, client = world()
        sp = spysok_file(json.dumps(["20200101"]))
        rc, out = repair(root, client, repair=False, include_legacy=False, spysok=sp)
        self.assertIn("20200101: missing", out)
        self.assertNotIn("20200201: missing", out)
        self.assertEqual(sess.calls, [])

    def test_wrong_act_and_bad_id_rejected(self):
        root, sess, client = world()
        with self.assertRaises(S.SyncError):
            repair(root, client, spysok=spysok_file(json.dumps({"nreg": "1-11", "redaktsii": ["20200101"]})))
        with self.assertRaises(S.SyncError):
            repair(root, client, spysok=spysok_file('["2020-13-45x"]'))
        with self.assertRaises(S.SyncError):
            repair(root, client, nreg=None, spysok=spysok_file('["20200101"]'))
        self.assertEqual(sess.calls, [])


if __name__ == "__main__":
    unittest.main()
