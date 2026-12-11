"""v4.2.3: розмітка TXT API, якої немає на сторінці сайту, не вважається розбіжністю змісту.

Автор: В'ячеслав Плескач.
"""
import json
import unittest

from helpers import S
from test_v4_1_9_html_superscripts import NREG, card, repair, world

OLD = ("Стаття 1. Визначення\n1. Розмір пенсії П = Зп⋅Кс.\n"
       "--------+--------\nАрмійські|Корабельні\n--------+--------\n"
       "2. Згідно з Конституцією України.\n{Примітка редакції}\nРозірвання договору.\n")
API = ("Стаття 1. Визначення\n1. Розмір пенсії П = Зп&sdot;Кс.\n"
       "|--------+--------|\n|Армійські|Корабельні|\n|--------+--------|\n"
       "2. Згідно з Конституцією України ( 254к/96-ВР ).\n/-{Примітка редакції}-/\n/-Розірвання договору.-/\n")


class TestMarkup(unittest.TestCase):
    def test_markup_only_matches(self):
        self.assertTrue(S.legacy_matches_api(OLD, S.clean_plain_text(API))[0])

    def test_real_difference_still_detected(self):
        self.assertFalse(S.legacy_matches_api(OLD, API.replace("договору", "контракту"))[0])

    def test_entities_unescaped_in_text(self):
        self.assertIn("Зп⋅Кс", S.clean_plain_text(API))
        self.assertEqual(S.clean_plain_text("A &amp; B"), "A & B")

    def test_recheck_rules(self):
        self.assertTrue(S.needs_issue_recheck({"api_text_issue": "зміст TXT API відрізняється …",
                                               "api_check": {}}))
        self.assertTrue(S.needs_issue_recheck({"api_text_issue": "TXT API втрачає верхні індекси (1-1)",
                                               "api_check": {"versiia": "4.2.2"}}))
        self.assertFalse(S.needs_issue_recheck({"api_text_issue": "TXT API втрачає верхні індекси (1-1)",
                                                "api_check": {"versiia": ".".join(map(str, S.API_ISSUE_RECHECK_FROM))}}))
        self.assertFalse(S.needs_issue_recheck({"api_text_issue": "TXT API містить главу 41-1"}))


class TestManualIssueKept(unittest.TestCase):
    def test_owner_text_not_overwritten(self):
        lost = OLD.replace("Стаття 1.", "Стаття 1. Відмінний текст.")
        root, sess, client = world(lost)  # .htm → 404, зміст відрізняється
        c = card(root)
        c["redaktsii"][0]["api_text_issue"] = "TXT API втрачає верхні індекси; ручна звірка власника 24.11.2026"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        rc, out = repair(root, client)
        e = card(root)["redaktsii"][0]
        self.assertEqual(e["api_text_issue"], "TXT API втрачає верхні індекси; ручна звірка власника 24.11.2026")
        self.assertEqual(e["api_check"]["versiia"], S.VERSION)


if __name__ == "__main__":
    unittest.main()
