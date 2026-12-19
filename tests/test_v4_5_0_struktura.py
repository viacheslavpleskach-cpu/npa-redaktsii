"""v4.5.0: втрата дефісів верхніх індексів у заголовках статей — за послідовністю заголовків, без іншої редакції.

Випадки з архіву (стрес-тест 19.12.2026): 2755-17 ed20261213 («Стаття 191» між 19 і 20 — на сайті «Стаття 19-1»),
265/95-вр ed20260626, 4452-17 ed20261004 — акти з одним текстом (режим chynna) або перша завантажена редакція, де
порівнювати не було з чим. Автор: В'ячеслав Плескач.
"""
import json
import unittest

from helpers import PODIA_TXT, PODIA_URL, S, FakeSession, act_card, card_url, http_date_for, make_archive, make_client, txt_url
from test_v4_1_9_html_superscripts import NREG, body_of, card, htm_url, html_page, repair

GOOD = ("ЗАКОН УКРАЇНИ\nПро тест\n(Відомості Верховної Ради (ВВР), 2016, № 31, ст. 545)\n"
        "Стаття 14. Нульова\n1. Текст.\nСтаття 15. Перша\n1. Текст.\n"
        "Стаття 15-1. Система\n1. Доповнити пунктом 21-1 такого змісту.\nСтаття 16. Друга\n1. Текст.\n")
LOST = GOOD.replace("Стаття 15-1.", "Стаття 151.").replace("пунктом 21-1", "пунктом 211")


class TestStrukturaLoss(unittest.TestCase):
    def test_lost_header(self):
        self.assertEqual(S.struktura_loss(LOST), ["15-1"])
        self.assertEqual(S.struktura_loss(GOOD), [])

    def test_chain_and_longest_prefix(self):
        t = "\n".join(f"Стаття {n}. Назва" for n in ["18", "19", "191", "192", "193", "20", "21", "211", "22"])
        self.assertEqual(S.struktura_loss(t), ["19-1", "19-2", "19-3", "21-1"])
        t = "\n".join(f"Стаття {n}. Назва" for n in ["199", "200", "2001", "201"])
        self.assertEqual(S.struktura_loss(t), ["200-1"])

    def test_ordinary_numbering_not_flagged(self):
        t = "\n".join(f"Стаття {n}. Назва" for n in range(1, 130))
        self.assertEqual(S.struktura_loss(t), [])
        # Зміст з однорядковими статтями (Конституція): повтори номерів не дають хибних підозр.
        zmist = "\n".join(f"Стаття {n}. Назва" for n in range(1, 25))
        self.assertEqual(S.struktura_loss(zmist + "\n" + zmist), [])


def world_odna(api_text, html_text=None, ed="20200101", flag=True):
    """Акт з одним текстом (як chynna): збережено текст TXT API з втраченими індексами, позначка від стрес-тесту."""
    root = make_archive([(NREG, "А", "Акт", "chynna")])
    d = root / "akty" / NREG
    (d / "red").mkdir(parents=True)
    e = {"ed": ed, "data": f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}", "opys": "Редакція", "pidstava": [], "tekst": True,
         "text_status": "verified", "text_source": "txt-api"}
    if flag:
        e["api_text_issue"] = "TXT API втрачає верхні індекси (15-1) — виявлено за послідовністю заголовків статей"
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "chynna", "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-11-24T00:00:00+00:00", "podii": [], "redaktsii": [e]}
    import hashlib
    digest = hashlib.sha256(LOST.encode("utf-8")).hexdigest()
    S.write_text_file(root, NREG, c, ed, LOST, e, ed, digest)
    e.update({"sha256": digest, "document_date": ed})
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    sess = FakeSession()
    sess.route(txt_url(NREG, ed), body=api_text, headers={"DocumentDate": http_date_for(ed)})
    if html_text is not None:
        sess.route(htm_url(NREG, ed), body=html_page(html_text, ed),
                   headers={"DocumentDate": http_date_for(ed), "Content-Type": "text/html; charset=utf-8"})
    return root, sess, make_client(root, sess)


class TestRepairOneText(unittest.TestCase):
    def test_flagged_single_text_restored(self):
        root, sess, client = world_odna(LOST, html_text=GOOD)
        rc, out = repair(root, client)
        e = card(root)["redaktsii"][0]
        self.assertNotIn("api_text_issue", e, out)
        self.assertEqual(e["text_source"], "txt-api+html-api")
        self.assertIn("Стаття 15-1.", body_of(root))
        self.assertIn("пунктом 21-1", body_of(root))

    def test_html_missing_keeps_flag_once(self):
        root, sess, client = world_odna(LOST)
        repair(root, client)
        e = card(root)["redaktsii"][0]
        self.assertIn("верхні індекси", e["api_text_issue"])
        self.assertEqual(e["api_check"]["versiia"], S.VERSION)
        self.assertFalse(S.needs_issue_recheck(e))  # наступна порція не повторює


class TestSyncFirstEdition(unittest.TestCase):
    def test_single_edition_restored_on_download(self):
        root = make_archive([(NREG, "А", "Акт", "povna")])
        sess = FakeSession()
        sess.route(card_url(NREG), body=act_card(NREG, ["20200101"], datred="20200101", edcnt=1))
        sess.route(PODIA_URL, body=PODIA_TXT)
        sess.route(txt_url(NREG, "20200101"), body=LOST, headers={"DocumentDate": http_date_for("20200101")})
        sess.route(htm_url(NREG, "20200101"), body=html_page(GOOD, "20200101"),
                   headers={"DocumentDate": http_date_for("20200101")})
        client = make_client(root, sess)
        res = S.sync_one(client, root, {"nreg": NREG, "rezhym": "povna", "nazva": "Тест"})
        self.assertFalse(any("втрачено верхні індекси" in w for w in res["warnings"]), res["warnings"])
        e = card(root)["redaktsii"][0]
        self.assertNotIn("api_text_issue", e)
        self.assertIn("Стаття 15-1.", body_of(root))


if __name__ == "__main__":
    unittest.main()
