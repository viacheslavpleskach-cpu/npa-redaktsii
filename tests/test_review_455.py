import json
import unittest
from test_v4_5_3_spysok import world_two_future, repair, NREG, card, S, world_conditional
from test_v4_1_9_html_superscripts import world, OLD
from test_sync_integration import World, DOC_UPDATE_URL
import sys
from helpers import SKRYPTY
sys.path.insert(0, str(SKRYPTY / "stari"))
from plan_452 import plan
sys.path.pop(0)


def path(root):
    return root / "dani" / S.MAIBUTNI_FILE


def state(root):
    return json.loads(path(root).read_text())[NREG]


class Review(unittest.TestCase):
    def test_weekly_txt_only(self):
        w = World()
        w.sess.route(DOC_UPDATE_URL.rsplit(".", 1)[0]+".zip", status=302)
        self.assertEqual(w.run(changed=True)[0], 0)
        urls = [u for u, _ in w.sess.calls]
        self.assertIn(DOC_UPDATE_URL, urls)
        self.assertFalse(any(".zip" in u for u in urls))

    def test_trusted_snapshot(self):
        r, s, c, eds, mod = world_two_future()
        old = json.dumps({NREG: mod})
        path(r).write_text(old)
        new, adopted = plan(r)
        self.assertEqual(path(r).read_text(), old)
        self.assertEqual(adopted[NREG], eds)
        path(r).write_text(json.dumps(new))
        repair(r, c)
        self.assertTrue(state(r)["complete"])
        self.assertEqual(s.calls, [])

    def test_changed_snapshot(self):
        r, s, c, eds, mod = world_two_future()
        path(r).write_text(json.dumps({NREG: "old"}))
        self.assertFalse(plan(r)[1])
        repair(r, c)
        self.assertEqual(len(s.calls), 2)

    def test_bad_file_not_inherited(self):
        r, s, c, eds, mod = world_two_future()
        path(r).write_text(json.dumps({NREG: mod}))
        (r/"akty"/NREG/"red"/(eds[0]+".txt")).write_text("broken")
        self.assertEqual(plan(r)[1][NREG], eds[1:])

    def test_kept_then_accepted(self):
        ed = "20990101"
        new = OLD.replace("15-17", "45-47").replace("Суддя", "Громадянин")
        r, s, c = world(new, new, ed=ed)
        obj = card(r)
        obj["api"] = {"doc_update_modified": "m"}
        (r/"akty"/NREG/"kartka.json").write_text(json.dumps(obj))
        repair(r, c)
        self.assertEqual(state(r)["kept"], [ed])
        self.assertFalse(state(r)["complete"])
        self.assertEqual(state(r)["checked"], [])
        n = len(s.calls)
        repair(r, c)
        self.assertEqual(len(s.calls), n)
        self.assertEqual(state(r)["kept"], [ed])
        repair(r, c, pryiniaty_api=True, ed=ed, prychyna="test")
        self.assertTrue(state(r)["complete"])
        self.assertEqual(state(r)["kept"], [])

    def test_bad_state(self):
        r, s, c, eds, mod = world_two_future()
        path(r).write_text(json.dumps({NREG: dict(modified=mod, checked=None)}))
        repair(r, c)
        self.assertEqual(len(s.calls), 2)

    def test_deferred(self):
        r, s, c, ed = world_conditional()
        repair(r, c)
        self.assertEqual(state(r)["deferred"], [ed])

    def test_pending_after_sync(self):
        r, s, c, eds, mod = world_two_future()
        report = r/"report.json"
        repair(r, c, repair=False, json=report)
        self.assertEqual(json.loads(report.read_text())["future_targets"], [[NREG, ed] for ed in eds])
        self.assertFalse(path(r).exists())
        self.assertEqual(s.calls, [])

    def test_missing_conditional_deferred(self):
        r, s, c, ed = world_conditional()
        (r/"akty"/NREG/"red"/(ed+".txt")).unlink()
        repair(r, c)
        self.assertEqual(state(r)["deferred"], [ed])
        self.assertFalse(state(r)["complete"])
        self.assertEqual(s.calls, [])
