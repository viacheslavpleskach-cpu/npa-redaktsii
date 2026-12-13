"""v4.2.6: перервані запуски на додаткових комп'ютерах (12–13.12.2026).

Автор: В'ячеслав Плескач.

Реальні випадки:
* пакет C: запуск 23:16–00:45 записав увесь трафік (150 MiB) на нову добу, і запуск 13.12 о 09:25 зупинився
  на першому ж запиті (залишок бюджету 0) — облік дня має переходити на нову добу посеред запуску;
* пакет A: вікно закрито посеред запуску 12.12 — журнал виводу порожній, журнал запитів не записано;
* пакети A і B: 92 + 73 тексти, збережені до зупинки за бюджетом, у картці наступного запуску — без SHA-256,
  DocumentDate і джерела; позначку про втрачені верхні індекси (2456-17 ed20150101) втрачено;
* пакет B: підсумок запуску, зупиненого посеред акта, показував «нових файлів: 0», хоча збережено 73 тексти.
"""
import argparse
import contextlib
import io
import json
import shutil
import unittest
from unittest import mock

from helpers import (S, DOC_UPDATE_URL, PODIA_TXT, PODIA_URL, FakeSession, act_card, card_url, doc_update,
                     http_date_for, make_archive, make_client, tmpdir, txt_url)

EDS = ["20200101", "20210101", "20220101"]
TEXTS = {
    "20200101": "Стаття 1. Загальні положення.\nСтаття 15-1. Нова стаття про тест.\n",
    "20210101": "Стаття 1. Загальні положення (зі змінами).\nСтаття 15-1. Нова стаття про тест.\n",
    # TXT API втратив дефіс верхнього індексу: «15-1» → «151»
    "20220101": "Стаття 1. Загальні положення (зі змінами).\nСтаття 151. Нова стаття про тест.\n",
}


def args_for(root, **kw):
    base = dict(root=root, nreg=None, all=True, changed=False, ed=None, force=False, dry_run=False,
                refresh_doc_update=False, include_conditional=False, request_log=None,
                pause_min=5.0, pause_max=7.0, timeout=5.0, daily_budget_mb=150.0, doc_update_max_age_days=0)
    base.update(kw)
    return argparse.Namespace(**base)


def world():
    root = make_archive([("a-1", "А", "Акт А", "povna")])
    s = FakeSession()
    s.route(PODIA_URL, body=PODIA_TXT)
    s.route(DOC_UPDATE_URL, body=doc_update([("2026-11-20 09:00:00", "a-1", ed) for ed in EDS]))
    s.route(card_url("a-1"), body=act_card("a-1", EDS))
    for ed in EDS:
        s.route(txt_url("a-1", ed), body=TEXTS[ed], headers={"DocumentDate": http_date_for(ed)})
    return root, s


def run(root, sess, budget=150 * 1024 * 1024, **kw):
    client = make_client(root, sess, budget=budget)
    out = io.StringIO()
    with mock.patch.object(S, "make_client", lambda a, r: client), contextlib.redirect_stdout(out):
        rc = S.run_sync(args_for(root, **kw))
    return rc, client, out.getvalue()


def card(root):
    return json.loads((root / "akty" / "a-1" / "kartka.json").read_text(encoding="utf-8"))


def by_ed(root):
    return {e["ed"]: e for e in card(root)["redaktsii"]}


class TestBudgetDayRollover(unittest.TestCase):
    def test_new_day_mid_run_starts_from_zero(self):
        root, sess = tmpdir(), FakeSession()
        sess.route(txt_url("a-1"), body="x" * 100)
        client = make_client(root, sess, budget=1000)
        # Стан, як у запуску, що почався вчора й вичерпав бюджет: доба в стані — минула.
        client.state["usage_date"] = "2000-01-01"
        client.bytes_today = 1000
        client.get(txt_url("a-1"))
        self.assertEqual(client.state["usage_date"], S.dt.date.today().isoformat())
        self.assertEqual(client.bytes_today, 100)
        saved = json.loads((root / ".npa_cache" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["bytes_today"], 100)

    def test_same_day_still_limited(self):
        root, sess = tmpdir(), FakeSession()
        sess.route(txt_url("a-1"), body="x" * 100)
        client = make_client(root, sess, budget=1000)
        client.bytes_today = 950
        client.state["bytes_today"] = 950
        with self.assertRaises(S.BudgetExceeded):
            client.get(txt_url("a-1"))


class TestRequestLogStreaming(unittest.TestCase):
    def test_each_request_written_immediately_once(self):
        root, sess = tmpdir(), FakeSession()
        sess.route(txt_url("a-1"), body="x")
        client = make_client(root, sess)
        log = root / "zhurnaly" / "zapyty.jsonl"
        client.request_log_path = log
        client.get(txt_url("a-1"))
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 1)   # до завершення запуску
        client.save_request_log(log)
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 1)   # без дублювання

    def test_make_client_sets_path(self):
        root = tmpdir()
        a = args_for(root, request_log=str(root / "z.jsonl"))
        self.assertEqual(S.make_client(a, root).request_log_path, root / "z.jsonl")


class TestInterruptedAct(unittest.TestCase):
    def test_full_run_keeps_flag_and_sidecar(self):
        root, sess = world()
        rc, _c, out = run(root, sess)
        e = by_ed(root)["20220101"]
        self.assertIn("api_text_issue", e, out)
        self.assertTrue((root / ".npa_cache" / "tekst_meta" / "a-1" / "20220101.json").exists())

    def test_card_lost_metadata_from_sidecar(self):
        root, sess = world()
        run(root, sess)
        before = by_ed(root)
        (root / "akty" / "a-1" / "kartka.json").unlink()       # як після перерваного запуску
        n = len(sess.calls)
        rc, _c, out = run(root, sess)
        self.assertEqual(rc, 0, out)
        after = by_ed(root)
        for ed in EDS:
            for k in ("sha256", "document_date", "text_source"):
                self.assertEqual(after[ed].get(k), before[ed].get(k), (ed, k))
        self.assertEqual(after["20220101"]["api_text_issue"], before["20220101"]["api_text_issue"])
        self.assertFalse(any(u.endswith(".txt") and "/ed" in u for u, _h in sess.calls[n:]),
                         "наявні тексти не мали завантажуватися повторно")

    def test_old_version_texts_header_and_offline_flag(self):
        root, sess = world()
        run(root, sess)
        before = by_ed(root)
        (root / "akty" / "a-1" / "kartka.json").unlink()
        shutil.rmtree(root / ".npa_cache" / "tekst_meta")   # тексти збережено версією до 4.2.6
        rc, _c, out = run(root, sess)
        self.assertEqual(rc, 0, out)
        after = by_ed(root)
        for ed in EDS:
            self.assertEqual(after[ed]["sha256"], before[ed]["sha256"])
            self.assertEqual(after[ed]["document_date"], ed)
            self.assertEqual(after[ed]["text_status"], "verified")
        self.assertIn("15-1", after["20220101"]["api_text_issue"])
        self.assertIn("HTML не перевірявся", after["20220101"]["api_check"]["html"])
        self.assertNotIn("api_text_issue", after["20210101"])
        self.assertIn("позначку api_text_issue відновлено офлайн", out)


class TestBudgetStopReport(unittest.TestCase):
    def test_report_names_act_and_saved_texts(self):
        root, sess = world()
        size = sum(len(t.encode("utf-8")) for t in TEXTS.values())
        doc = len(doc_update([("2026-11-20 09:00:00", "a-1", ed) for ed in EDS]))
        card_len = len(json.dumps(act_card("a-1", EDS), ensure_ascii=False).encode("utf-8"))
        first = len(TEXTS["20200101"].encode("utf-8"))
        budget = doc + card_len + len(PODIA_TXT) + first + 10   # вистачить лише на перший текст
        self.assertLess(budget, doc + card_len + len(PODIA_TXT) + size)
        rc, _c, out = run(root, sess, budget=budget)
        self.assertEqual(rc, 1)
        self.assertIn("a-1: зупинено за бюджетом — у теці акта 1 текстів", out)
        self.assertFalse((root / "akty" / "a-1" / "kartka.json").exists())


class TestDocUpdateMaxAge(unittest.TestCase):
    def setUp(self):
        self.root, self.sess = tmpdir(), FakeSession()
        self.sess.route(DOC_UPDATE_URL, body=doc_update([("2026-11-20 09:00:00", "a-1", "20200101")]))

    def calls(self):
        return sum(1 for u, _h in self.sess.calls if u == DOC_UPDATE_URL)

    def test_cache_reused_within_age(self):
        c = make_client(self.root, self.sess)
        c.fetch_doc_update()
        _m, st = make_client(self.root, self.sess).fetch_doc_update(max_age_days=7)
        self.assertEqual(self.calls(), 1)
        self.assertTrue(st["used_cache"])
        self.assertEqual(st["cache_age_days"], 0)

    def test_default_still_asks_server(self):
        make_client(self.root, self.sess).fetch_doc_update()
        make_client(self.root, self.sess).fetch_doc_update()
        self.assertEqual(self.calls(), 2)

    def test_old_cache_refetched(self):
        c = make_client(self.root, self.sess)
        c.fetch_doc_update()
        c.state["doc_update_fetched_on"] = "2000-01-01"
        c._save_state()
        make_client(self.root, self.sess).fetch_doc_update(max_age_days=7)
        self.assertEqual(self.calls(), 2)

    def test_not_used_for_changed(self):
        root, sess = world()
        run(root, sess)
        n = sum(1 for u, _h in sess.calls if u == DOC_UPDATE_URL)
        run(root, sess, changed=True, all=False, doc_update_max_age_days=7)
        self.assertEqual(sum(1 for u, _h in sess.calls if u == DOC_UPDATE_URL), n + 1)


if __name__ == "__main__":
    unittest.main()
