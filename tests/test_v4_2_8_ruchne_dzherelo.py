"""v4.2.8: текст ручного джерела (не zakon/data.rada.gov.ua) перевіряється за SHA-256 з картки.

Автор: В'ячеслав Плескач.

Реальний випадок: Регламент ВРП (vrp_52-0-15-17) — актуалізований текст із PDF сайту ВРП станом на 05.11.2026; verify
вважав його date_mismatch, бо джерело в шапці не закінчується на «/ed20261105».
"""
import hashlib
import json
import unittest

from helpers import S, make_archive

PDF = "https://hcj.gov.ua/sites/default/files/field/reglament_vrp_05.11.2026_aktualizovanyy_tekst.pdf"
BODY = "ЗАТВЕРДЖЕНО\nРішення Вищої ради правосуддя\n1. Загальні положення.\n"


def write(root, nreg, ed, header_src, body=BODY, card_sha=None, with_sha_header=False):
    d = root / "akty" / S.slug(nreg)
    (d / "red").mkdir(parents=True, exist_ok=True)
    head = f"# Регламент | редакція від 05.11.2026 | актуалізований текст\n# Підстава: рішення ВРП\n# Джерело: {header_src}\n"
    if with_sha_header:
        head += f"# DocumentDate: 05.11.2026 | SHA-256: {hashlib.sha256(body.encode()).hexdigest()}\n"
    (d / "red" / f"{ed}.txt").write_text(head + "\n" + body, encoding="utf-8")
    card = {"nreg": nreg, "nazva": "Регламент", "rezhym": "chynna", "dzherelo": PDF,
            "redaktsii": [{"ed": ed, "data": "05.11.2026", "tekst": True, **({"sha256": card_sha} if card_sha else {})}]}
    (d / "kartka.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    return d / "red" / f"{ed}.txt"


class TestManualSource(unittest.TestCase):
    def setUp(self):
        self.root = make_archive([("vrp_52-0-15-17", "Регламент ВРП", "Регламент", "chynna")])

    def test_card_sha_with_final_newline_verified(self):
        p = write(self.root, "vrp_52-0-15-17", "20261105", PDF, card_sha=hashlib.sha256(BODY.encode()).hexdigest())
        st, why = S.classify_text_file(p, "20261105", "vrp_52-0-15-17",
                                       expected_sha=hashlib.sha256(BODY.encode()).hexdigest())
        self.assertEqual(st, "verified", why)
        res = S.audit_act(self.root, {"nreg": "vrp_52-0-15-17", "rezhym": "chynna"})
        self.assertEqual(res["counts"]["verified"], 1)
        self.assertEqual(res["counts"]["date_mismatch"], 0)

    def test_changed_text_corrupt(self):
        sha = hashlib.sha256(BODY.encode()).hexdigest()
        p = write(self.root, "vrp_52-0-15-17", "20261105", PDF, body=BODY.replace("1.", "2."), card_sha=sha)
        self.assertEqual(S.classify_text_file(p, "20261105", "vrp_52-0-15-17", expected_sha=sha)[0], "corrupt")

    def test_no_card_sha_legacy(self):
        p = write(self.root, "vrp_52-0-15-17", "20261105", PDF)
        self.assertEqual(S.classify_text_file(p, "20261105", "vrp_52-0-15-17")[0], "legacy_unverified")

    def test_rada_source_rules_unchanged(self):
        src = "https://zakon.rada.gov.ua/laws/show/a-1/ed20200101"
        p = write(self.root, "a-1", "20210101", src, card_sha=hashlib.sha256(BODY.encode()).hexdigest())
        st = S.classify_text_file(p, "20210101", "a-1", expected_sha=hashlib.sha256(BODY.encode()).hexdigest())[0]
        self.assertEqual(st, "date_mismatch")


if __name__ == "__main__":
    unittest.main()
