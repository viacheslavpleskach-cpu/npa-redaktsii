"""v4.2.10: позначки «HTML не перевірявся» (офлайн-відновлення карток перерваного запуску, 4.2.6) — повторна перевірка.

Автор: В'ячеслав Плескач. Випадки: 2456-17 ed20150101 (основний архів), 2464-17 ed20121119 (пакет A, 15.12.2026) —
позначку поставлено без перевірки HTML API, і needs_issue_recheck її не повертав, тож вона лишалася назавжди.
"""
import unittest

from helpers import S

ISSUE = ("TXT API втрачає верхні індекси (1-1 у попередній редакції записані через дефіс); номери з верхніми "
         "індексами звіряти із сайтом")
HTML = "HTML не перевірявся: текст збережено перерваним запуском до v4.2.6"


class TestUncheckedRecheck(unittest.TestCase):
    def e(self, ver, html=HTML, issue=ISSUE):
        return {"api_text_issue": issue, "api_check": {"versiia": ver, "html": html}}

    def test_rechecked_once(self):
        self.assertTrue(S.needs_issue_recheck(self.e("4.2.7")))
        self.assertTrue(S.needs_issue_recheck(self.e("4.2.9")))
        self.assertFalse(S.needs_issue_recheck(self.e("4.2.10")))

    def test_version_order(self):
        self.assertGreater(S._version_tuple("4.2.10"), S._version_tuple("4.2.9"))

    def test_html_confirmed_not_rechecked(self):
        # HTML перевірено й він збігся з TXT — як і раніше, без повторної перевірки
        self.assertFalse(S.needs_issue_recheck(self.e("4.2.7", html="у HTML немає верхніх індексів, яких бракує в TXT")))


if __name__ == "__main__":
    unittest.main()
