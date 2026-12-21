"""Офлайн-перевірка звіту для планувальника та ручної міграції."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from helpers import S, SKRYPTY
from test_v4_1_9_html_superscripts import world, OLD, repair, NREG
from test_v4_5_0_struktura import world_odna, GOOD, LOST
from test_v4_5_3_spysok import world_two_future


def queue(r, c):
    path = r / "report.json"
    repair(r, c, repair=False, json=path, include_conditional=True)
    return json.loads(path.read_text())["other_targets"]


class Other(unittest.TestCase):
    def test_owner_only(self):
        ed = "20200101"
        changed = OLD.replace("15-17", "45-47").replace("Суддя", "Громадянин")
        r, s, c = world(changed, changed, ed=ed)
        repair(r, c)
        n = len(s.calls)
        self.assertEqual(queue(r, c), [])
        p = r / "dani" / "pryiniaty_api.json"
        for bad in (False, None, " "):
            p.write_text(json.dumps({NREG: {ed: bad}}))
            self.assertEqual(queue(r, c), [])
            self.assertFalse(S.load_pryiniaty_api(r))
        p.write_text(json.dumps({NREG: {ed: "звірено (тест)"}}))
        self.assertEqual(queue(r, c), [[NREG, ed]])
        self.assertEqual(len(s.calls), n)
        repair(r, c)
        self.assertEqual(json.loads((r/"akty"/NREG/"kartka.json").read_text())["redaktsii"][0]["text_status"], "verified")
        repair(r, c)  # локальна перевірка структури нового тексту
        self.assertEqual(queue(r, c), [])

    def test_structure_pending(self):
        r, s, c = world_odna(LOST, GOOD, flag=False)
        self.assertEqual(queue(r, c), [[NREG, "20200101"]])
        self.assertFalse((r/"dani"/S.STRUKTURA_FILE).exists())
        self.assertEqual(s.calls, [])

    def test_recheck_pending(self):
        r, s, c = world_odna(LOST, GOOD, flag=True)
        self.assertEqual(queue(r, c), [[NREG, "20200101"]])
        self.assertEqual(s.calls, [])

    def test_structure_cache(self):
        r, s, c, eds, mod = world_two_future()
        repair(r, c)
        self.assertEqual(queue(r, c), [])
        (r/"dani"/S.STRUKTURA_FILE).write_text(json.dumps({NREG: None}))
        self.assertEqual(queue(r, c), [[NREG, ed] for ed in eds])
        repair(r, c)
        self.assertEqual(queue(r, c), [])

    def test_isolated_migration(self):
        r, s, c, eds, mod = world_two_future()
        cmd = [sys.executable, "-I", "-B", str(SKRYPTY/"stari"/"plan_452.py"), str(r)]
        def run(*args):
            return subprocess.run(cmd+list(args), text=True, capture_output=True)
        err = run()
        self.assertEqual(err.returncode, 2, err.stderr)
        self.assertNotIn("Traceback", err.stderr)
        state = r / "dani" / S.MAIBUTNI_FILE
        original = json.dumps({NREG: mod})
        state.write_text(original)
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)/"plan.json"
            ok = run("--export-verified-legacy", dest)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(json.loads(dest.read_text())[NREG]["checked"], eds)
            self.assertEqual(run("--export-verified-legacy", dest).returncode, 2)
            self.assertEqual(run("--export-verified-legacy", r/"inside.json").returncode, 2)
            self.assertEqual(state.read_text(), original)
