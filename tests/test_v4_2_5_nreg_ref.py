"""v4.2.5: номер акта в посиланні без пробілів у дужках не вважається розбіжністю змісту.

Автор: В'ячеслав Плескач.

Реальний випадок (NAS, 13.12.2026): 19 редакцій Закону 1058-15 (2008–2011) залишено зі старим текстом, бо в TXT і
HTML API після назви закону стоїть «(448/96-ВР)», а в старому тексті браузерного імпорту — ні (і навпаки: у старому
тексті «(4038-12)», якого немає в TXT API). Версія 4.2.3 пропускала лише форму з пробілами «( 254к/96-ВР )».
"""
import unittest

from helpers import S
from test_v4_1_9_html_superscripts import NREG, SAME, body_of, card, repair, world

OLD = ("Стаття 1. Визначення\n1. Відповідно до законів \"Про державне регулювання ринку цінних паперів в "
       "Україні\" та пов'язана з управлінням пенсійними активами.\n"
       "2. Закони \"Про статус суддів\", \"Про судову експертизу\" (4038-12), \"Про статус і соціальний захист\".\n")
API = ("Стаття 1. Визначення\n1. Відповідно до законів \"Про державне регулювання ринку цінних паперів в "
       "Україні\" (448/96-ВР) та пов'язана з управлінням пенсійними активами.\n"
       "2. Закони \"Про статус суддів\", \"Про судову експертизу\", \"Про статус і соціальний захист\".\n")


class TestTightNregRef(unittest.TestCase):
    def test_refs_without_spaces_ignored(self):
        self.assertTrue(S.legacy_matches_api(OLD, API)[0])

    def test_ref_with_spaces_still_ignored(self):
        self.assertTrue(S.legacy_matches_api(OLD, API.replace("(448/96-ВР)", "( 448/96-ВР )"))[0])

    def test_ordinary_brackets_still_compared(self):
        for a, b in [("законів", "законів (2)"), ("законів", "законів (1-3)"), ("законів", "законів (15 днів)")]:
            with self.subTest(b=b):
                self.assertFalse(S.legacy_matches_api(OLD, API.replace(a, b, 1))[0])

    def test_real_difference_still_detected(self):
        self.assertFalse(S.legacy_matches_api(OLD, API.replace("пенсійними", "страховими"))[0])


class TestSelectiveRecheck(unittest.TestCase):
    ISSUE = "зміст TXT API відрізняється від тексту браузерного імпорту; залишено текст браузерного імпорту"

    def entry(self, versiia, html):
        return {"api_text_issue": self.ISSUE, "api_check": {"versiia": versiia, "rozbizhnist": "старий: …",
                                                            "html": html}}

    def test_flags_with_ref_rechecked_once(self):
        snip = "HTML API: зміст HTML теж відрізняється; старий: …вУкраїні\"тапов'язана… / API: …вУкраїні\"(448/96-ВР)тапов'язана…"
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.4", snip)))
        self.assertFalse(S.needs_issue_recheck(self.entry("4.2.5", snip)))

    def test_other_4_2_4_flags_not_rechecked(self):
        self.assertFalse(S.needs_issue_recheck(self.entry("4.2.4", "HTML API: …пенсіїП=Зп⋅Кс… / API: …П=Зп(2)…")))

    def test_old_versions_still_rechecked(self):
        self.assertTrue(S.needs_issue_recheck(self.entry("4.2.3", "")))


class TestRepairWithRef(unittest.TestCase):
    def test_api_text_with_ref_replaces_old(self):
        api = SAME.replace("Про тест\n", "Про тест (448/96-ВР)\n")
        root, _, client = world(api, api)
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["text_status"], "verified")
        self.assertNotIn("api_text_issue", e)
        self.assertIn("(448/96-ВР)", body_of(root))


if __name__ == "__main__":
    unittest.main()
