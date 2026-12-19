"""v4.5.3: verify --repair --spysok — лише редакції з переліку (без мережі).

Автор: В'ячеслав Плескач.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from helpers import S, FakeSession, conditional_stamp, http_date_for, make_archive, make_client, txt_url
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



def world_two_future():
    """Майбутні редакції одного акта для перевірки пакетного прогресу v4.5.4."""
    root = make_archive([(NREG, "А", "Акт", "povna")])
    d = root / "akty" / NREG
    (d / "red").mkdir(parents=True)
    mod = "2026-12-19T10:00:00"
    eds = ["20990101", "20990201"]
    entries = []
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "povna",
         "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-12-19T00:00:00+00:00", "podii": [],
         "api": {"doc_update_modified": mod}, "redaktsii": entries}
    sess = FakeSession()
    for ed in eds:
        body = tekst(ed)
        digest = hashlib.sha256(body.rstrip().encode("utf-8")).hexdigest()
        e = {"ed": ed, "data": f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}", "opys": "Редакція",
             "pidstava": [], "tekst": True, "text_status": "verified",
             "text_source": "txt-api", "sha256": digest, "document_date": ed}
        entries.append(e)
        S.write_text_file(root, NREG, c, ed, body, e, ed, digest)
        sess.route(txt_url(NREG, ed), body=body, headers={"DocumentDate": http_date_for(ed)})
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return root, sess, make_client(root, sess), eds, mod

def world_conditional():
    """Наявна умовна редакція 3000xxxx; без прапорця її не можна повторно завантажувати."""
    root = make_archive([(NREG, "А", "Акт", "povna")])
    d = root / "akty" / NREG
    (d / "red").mkdir(parents=True)
    mod = "2026-12-19T10:00:00"
    ed = "30000101"
    body = tekst("20270101")
    digest = hashlib.sha256(body.rstrip().encode("utf-8")).hexdigest()
    entry = {"ed": ed, "data": "01.01.3000", "opys": "Умовна редакція", "pidstava": [],
             "tekst": True, "text_status": "verified", "text_source": "txt-api",
             "sha256": digest, "document_date": "20270101"}
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "povna",
         "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-12-19T00:00:00+00:00", "podii": [],
         "api": {"doc_update_modified": mod}, "redaktsii": [entry]}
    S.write_text_file(root, NREG, c, ed, body, entry, "20270101", digest)
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    sess = FakeSession()
    sess.route(txt_url(NREG, ed), body=body, headers={"DocumentDate": conditional_stamp(ed)})
    return root, sess, make_client(root, sess), ed


def spysok_file(content):
    f = Path(tempfile.mkdtemp(prefix="npa_sp_")) / "spysok.json"
    f.write_text(content, encoding="utf-8")
    return str(f)


class TestSpysokMaibutniProgress(unittest.TestCase):
    def state(self, root):
        return json.loads((root / "dani" / S.MAIBUTNI_FILE).read_text(encoding="utf-8"))

    def test_two_packages_do_not_mark_whole_act_complete_early(self):
        root, sess, client, eds, mod = world_two_future()
        first = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[0]]}))
        second = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[1]]}))

        rc, out = repair(root, client, include_legacy=True, include_conditional=True, spysok=first)
        self.assertEqual(rc, 0, out)
        st = self.state(root)[NREG]
        self.assertEqual(st["modified"], mod)
        self.assertEqual(st["expected"], eds)
        self.assertEqual(st["checked"], [eds[0]])
        self.assertFalse(st["complete"])
        self.assertEqual([u.rsplit("/ed", 1)[-1][:8] for u, _ in sess.calls], [eds[0]])

        rc, out = repair(root, client, include_legacy=True, include_conditional=True, spysok=second)
        self.assertEqual(rc, 0, out)
        st = self.state(root)[NREG]
        self.assertEqual(st["checked"], eds)
        self.assertTrue(st["complete"])
        self.assertEqual([u.rsplit("/ed", 1)[-1][:8] for u, _ in sess.calls], eds)

        n = len(sess.calls)
        rc, out = repair(root, client, include_legacy=True, include_conditional=True, spysok=first)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(sess.calls), n, out)

    def test_legacy_string_state_is_migrated_by_rechecking(self):
        root, sess, client, eds, mod = world_two_future()
        (root / "dani" / S.MAIBUTNI_FILE).write_text(
            json.dumps({NREG: mod}), encoding="utf-8")
        first = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[0]]}))
        repair(root, client, include_legacy=True, include_conditional=True, spysok=first)
        st = self.state(root)[NREG]
        self.assertFalse(st["complete"])
        self.assertEqual(st["checked"], [eds[0]])
        self.assertEqual(st["expected"], eds)

    def test_changed_modified_resets_per_edition_progress(self):
        root, sess, client, eds, mod = world_two_future()
        first = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[0]]}))
        second = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[1]]}))
        repair(root, client, include_legacy=True, include_conditional=True, spysok=first)
        c = card(root)
        c["api"]["doc_update_modified"] = "2026-12-20T10:00:00"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        n = len(sess.calls)
        repair(root, client, include_legacy=True, include_conditional=True, spysok=second)
        st = self.state(root)[NREG]
        self.assertEqual(st["modified"], "2026-12-20T10:00:00")
        self.assertEqual(st["checked"], [eds[1]])
        self.assertFalse(st["complete"])
        self.assertEqual(len(sess.calls), n + 1)

    def test_conditional_is_not_fetched_without_explicit_flag(self):
        root, sess, client, ed = world_conditional()
        rc, out = repair(root, client, include_legacy=True, include_conditional=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(sess.calls, [])
        st = self.state(root)[NREG]
        self.assertEqual(st["expected"], [ed])
        self.assertEqual(st["checked"], [])
        self.assertFalse(st["complete"])

    def test_conditional_is_fetched_with_explicit_flag(self):
        root, sess, client, ed = world_conditional()
        rc, out = repair(root, client, include_legacy=True, include_conditional=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(sess.calls), 1)
        st = self.state(root)[NREG]
        self.assertEqual(st["checked"], [ed])
        self.assertTrue(st["complete"])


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
