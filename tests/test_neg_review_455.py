"""Негативні тести рецензента до кандидата 4.5.5 (офлайн, FakeSession; у пакет не входять).

Автор: В'ячеслав Плескач (рецензію виконав Claude, 20.12.2026).
Кожен тест друкує фактичний результат рядком «NEG …» і перевіряє очікувану (правильну) поведінку.
"""
from __future__ import annotations

import json
import sys
import unittest
from unittest import mock

from helpers import S, SKRYPTY, http_date_for, txt_url
from test_v4_1_9_html_superscripts import NREG, card, repair, body_of
from test_v4_5_3_spysok import world_two_future, spysok_file, tekst

sys.path.insert(0, str(SKRYPTY / "stari"))
from plan_452 import plan  # noqa: E402
sys.path.pop(0)


def st(root):
    return json.loads((root / "dani" / S.MAIBUTNI_FILE).read_text(encoding="utf-8"))[NREG]


def write_state(root, obj):
    (root / "dani" / S.MAIBUTNI_FILE).write_text(json.dumps(obj), encoding="utf-8")


class StateNegative(unittest.TestCase):
    def test_date_mismatch_is_not_checked(self):
        root, sess, client, eds, mod = world_two_future()
        sess.route(txt_url(NREG, eds[0]), body=tekst(eds[0]), headers={"DocumentDate": http_date_for("20980101")})
        repair(root, client, include_legacy=True, include_conditional=True)
        s = st(root)
        print("NEG date-mismatch:", s)
        self.assertNotIn(eds[0], s["checked"])
        self.assertFalse(s["complete"])

    def test_budget_stop_is_not_checked(self):
        root, sess, client, eds, mod = world_two_future()
        client.daily_budget = 10
        repair(root, client, include_legacy=True, include_conditional=True)
        s = st(root)
        print("NEG budget:", s)
        self.assertEqual(s["checked"], [])
        self.assertFalse(s["complete"])

    def test_write_failure_mid_run_keeps_only_saved(self):
        """Перерваний запис: друга редакція падає на write_text_file; стан — лише перша."""
        root, sess, client, eds, mod = world_two_future()
        real = S.write_text_file
        calls = []

        def flaky(root_, nreg, card_, ed, *a, **k):
            calls.append(ed)
            if ed == eds[1]:
                raise OSError("диск переповнено (тест)")
            return real(root_, nreg, card_, ed, *a, **k)

        with mock.patch.object(S, "write_text_file", flaky):
            with self.assertRaises(OSError):
                repair(root, client, include_legacy=True, include_conditional=True)
        s = st(root)
        print("NEG interrupted write:", s)
        self.assertEqual(s["checked"], [eds[0]])
        self.assertFalse(s["complete"])

    def test_same_package_rerun_no_requests(self):
        root, sess, client, eds, mod = world_two_future()
        sp = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [eds[0]]}))
        repair(root, client, include_legacy=True, include_conditional=True, spysok=sp)
        n = len(sess.calls)
        repair(root, client, include_legacy=True, include_conditional=True, spysok=sp)
        print("NEG same package twice: extra requests =", len(sess.calls) - n, "state:", st(root))
        self.assertEqual(len(sess.calls), n)
        self.assertFalse(st(root)["complete"])

    def test_checked_then_text_corrupted_is_rechecked(self):
        """Тіло змінено зі збереженою шапкою SHA-256 → corrupt → відновлення, і лише тоді checked."""
        root, sess, client, eds, mod = world_two_future()
        repair(root, client, include_legacy=True, include_conditional=True)
        self.assertTrue(st(root)["complete"])
        f = root / "akty" / NREG / "red" / f"{eds[0]}.txt"
        f.write_text(f.read_text(encoding="utf-8").replace(f"Текст {eds[0]}.", "ЗІПСОВАНО"), encoding="utf-8")
        n = len(sess.calls)
        repair(root, client, include_legacy=True, include_conditional=True)
        print("NEG corrupted after complete: requests =", len(sess.calls) - n, "state:", st(root))
        self.assertEqual(len(sess.calls) - n, 1)
        self.assertTrue(st(root)["complete"])

    def test_header_lost_becomes_kept_not_checked(self):
        """Файл без шапки класифікується як legacy (поведінка до 4.5.5): не має стати checked."""
        root, sess, client, eds, mod = world_two_future()
        repair(root, client, include_legacy=True, include_conditional=True)
        (root / "akty" / NREG / "red" / f"{eds[0]}.txt").write_text("пошкоджено", encoding="utf-8")
        n = len(sess.calls)
        repair(root, client, include_legacy=True, include_conditional=True)
        s = st(root)
        print("NEG header lost after complete: requests =", len(sess.calls) - n, "state:", s)
        self.assertNotIn(eds[0], s["checked"])
        self.assertFalse(s["complete"])

    def test_old_string_same_modified_cost(self):
        """Міграція з рядка 4.5.2: без plan_452 — повторне завантаження всього (свідоме рішення кандидата)."""
        root, sess, client, eds, mod = world_two_future()
        write_state(root, {NREG: mod})
        repair(root, client, include_legacy=True, include_conditional=True)
        print("NEG old string, same modified, no plan: requests =", len(sess.calls), "of", len(eds))
        self.assertEqual(len(sess.calls), len(eds))

    def test_plan_rejects_mismatched_modified_and_dict_entries(self):
        root, sess, client, eds, mod = world_two_future()
        write_state(root, {NREG: "2020-01-01T00:00:00"})
        self.assertEqual(plan(root)[1], {})
        write_state(root, {NREG: {"modified": mod, "checked": []}})
        new, adopted = plan(root)
        print("NEG plan dict entry untouched:", new[NREG], adopted)
        self.assertEqual(adopted, {})
        self.assertEqual(new[NREG], {"modified": mod, "checked": []})

    def test_plan_does_not_inherit_flagged_text(self):
        root, sess, client, eds, mod = world_two_future()
        c = card(root)
        c["redaktsii"][0]["api_text_issue"] = "TXT API втрачає верхні індекси (тест)"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        write_state(root, {NREG: mod})
        adopted = plan(root)[1]
        print("NEG plan with flagged verified:", adopted)
        self.assertEqual(adopted[NREG], [eds[1]])

    def test_garbage_checked_types(self):
        root, sess, client, eds, mod = world_two_future()
        write_state(root, {NREG: {"modified": mod, "checked": "20990101"}})
        repair(root, client, include_legacy=True, include_conditional=True)
        print("NEG checked as string -> requests:", len(sess.calls))
        self.assertEqual(len(sess.calls), 2)

    def test_checked_not_in_expected_is_dropped(self):
        root, sess, client, eds, mod = world_two_future()
        write_state(root, {NREG: {"modified": mod, "checked": ["20990101", "20990201", "21000101"]}})
        repair(root, client, include_legacy=True, include_conditional=True)
        s = st(root)
        print("NEG foreign ed in checked:", s, "requests:", len(sess.calls))
        self.assertEqual(sess.calls, [])
        self.assertNotIn("21000101", s["checked"])


class Spysok453Bug(unittest.TestCase):
    """Підтвердження аргументу аудитора: 4.5.3 + --spysok писала рядок modified на весь акт після частини. Без reference/ тест пропускається."""

    def test_reference_453_behaviour(self):
        import importlib.util
        from pathlib import Path
        p = SKRYPTY.parent.parent / "reference" / "sync_api_v4_1.py"
        if not p.exists():
            self.skipTest("немає оригіналу 4.5.3")
        spec = importlib.util.spec_from_file_location("s453", p)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        root, sess, client, eds, mod = world_two_future()
        import argparse, io
        from contextlib import redirect_stdout
        for e in eds:
            sp = spysok_file(json.dumps({"nreg": NREG, "redaktsii": [e]}))
            a = argparse.Namespace(root=root, nreg=NREG, json=None, repair=True, include_legacy=True,
                                   include_conditional=True, force=False, api_text_issue=False, request_log=None,
                                   pause_min=5.0, pause_max=7.0, timeout=5.0, daily_budget_mb=150.0, spysok=sp)
            c2 = make = old.RadaHTTP(root, daily_budget=150 * 2**20, session=sess, sleep=lambda *_: None)
            with mock.patch.object(old, "make_client", lambda a_, r_: c2), redirect_stdout(io.StringIO()):
                old.run_verify(a)
        state = json.loads((root / "dani" / S.MAIBUTNI_FILE).read_text(encoding="utf-8"))
        print("NEG 4.5.3 two spysok packages: TXT requests =", len(sess.calls), "state:", state)
        self.assertEqual(len(sess.calls), 1)   # друга редакція так і не перевірена — вада 4.5.3


if __name__ == "__main__":
    unittest.main()


class KeptViaFile(unittest.TestCase):
    """Розв'язання kept через dani/pryiniaty_api.json (як у денній порції NAS), а не через CLI."""

    def test_kept_resolved_by_file(self):
        from test_v4_1_9_html_superscripts import world, OLD
        ed = "20990101"
        new = OLD.replace("15-17", "45-47").replace("Суддя", "Громадянин")
        r, s, c = world(new, new, ed=ed)
        obj = card(r)
        obj["api"] = {"doc_update_modified": "m"}
        (r / "akty" / NREG / "kartka.json").write_text(json.dumps(obj), encoding="utf-8")
        repair(r, c)
        self.assertEqual(st(r)["kept"], [ed])
        (r / "dani" / "pryiniaty_api.json").write_text(json.dumps({NREG: {ed: "звірено (тест)"}}), encoding="utf-8")
        repair(r, c)
        print("NEG kept resolved via pryiniaty_api.json:", st(r))
        self.assertTrue(st(r)["complete"])
        self.assertEqual(st(r)["kept"], [])
