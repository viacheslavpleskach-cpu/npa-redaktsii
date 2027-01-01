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
    digest = hashlib.sha256(LOST.rstrip().encode("utf-8")).hexdigest()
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


class TestStrukturnaPerevirkaZberezhenykh(unittest.TestCase):
    """4.5.1: verify --repair --include-legacy сам знаходить уже збережений текст без позначки й відновлює його."""

    def test_unflagged_verified_restored(self):
        root, sess, client = world_odna(LOST, html_text=GOOD, flag=False)
        rc, out = repair(root, client)
        self.assertIn("структурна перевірка", out)
        e = card(root)["redaktsii"][0]
        self.assertNotIn("api_text_issue", e, out)
        self.assertIn("Стаття 15-1.", body_of(root))
        # Наступна порція: текст уже без втрат — записано в dani/struktura.json, повторно не читається.
        rc, out = repair(root, client)
        self.assertNotIn("структурна перевірка —", out)
        done = json.loads((root / "dani" / S.STRUKTURA_FILE).read_text(encoding="utf-8"))
        self.assertEqual(done[NREG]["20200101"], card(root)["redaktsii"][0]["sha256"])

    def test_good_text_checked_once(self):
        root, sess, client = world_odna(GOOD, flag=False)
        # world_odna записує LOST — замінюємо цілим текстом
        import hashlib
        c = card(root); e = c["redaktsii"][0]
        digest = hashlib.sha256(GOOD.rstrip().encode("utf-8")).hexdigest()
        S.write_text_file(root, NREG, c, "20200101", GOOD, e, "20200101", digest)
        e["sha256"] = digest
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        rc, out = repair(root, client)
        self.assertEqual(sess.calls, [], out)
        done = json.loads((root / "dani" / S.STRUKTURA_FILE).read_text(encoding="utf-8"))
        self.assertEqual(done[NREG]["20200101"], digest)

    def test_html_missing_flag_not_rescanned(self):
        root, sess, client = world_odna(LOST, flag=False)
        repair(root, client)
        e = card(root)["redaktsii"][0]
        self.assertIn("верхні індекси", e["api_text_issue"])
        rc, out = repair(root, client)  # позначка з api_check — структурна перевірка її не повторює
        self.assertNotIn("структурна перевірка —", out)


def world_maibutnia(stored, api_text, ed="20990101", mod="2026-12-19T10:00:00"):
    """4.5.2: акт із редакцією, що ще не набрала чинності; у картці — modified з doc-update."""
    import hashlib
    root = make_archive([(NREG, "А", "Акт", "povna")])
    d = root / "akty" / NREG
    (d / "red").mkdir(parents=True)
    e = {"ed": ed, "data": f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}", "opys": "Редакція", "pidstava": [], "tekst": True,
         "text_status": "verified", "text_source": "txt-api"}
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "povna", "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-11-24T00:00:00+00:00", "podii": [], "api": {"doc_update_modified": mod}, "redaktsii": [e]}
    digest = hashlib.sha256(stored.rstrip().encode("utf-8")).hexdigest()
    S.write_text_file(root, NREG, c, ed, stored, e, ed, digest)
    e.update({"sha256": digest, "document_date": ed})
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    sess = FakeSession()
    sess.route(txt_url(NREG, ed), body=api_text, headers={"DocumentDate": http_date_for(ed)})
    return root, sess, make_client(root, sess)


class TestMaibutniRedaktsii(unittest.TestCase):
    """4.5.2: текст редакції, що ще не набрала чинності, змінився на порталі — verify --repair його оновлює."""

    def test_changed_future_text_replaced_once(self):
        new = GOOD.replace("Стаття 16. Друга\n1. Текст.", "Стаття 16. Друга\n1. Новий текст після зміни закону.")
        root, sess, client = world_maibutnia(GOOD, new)
        rc, out = repair(root, client)
        self.assertIn("[ЗМІНА]", out)
        self.assertIn("Новий текст після зміни закону", body_of(root, "20990101"))
        done = json.loads((root / "dani" / S.MAIBUTNI_FILE).read_text(encoding="utf-8"))
        self.assertEqual(done[NREG]["modified"], "2026-12-19T10:00:00")
        self.assertTrue(done[NREG]["complete"])
        self.assertEqual(done[NREG]["checked"], ["20990101"])
        n = len(sess.calls)
        rc, out = repair(root, client)  # modified той самий — повторно не завантажується
        self.assertEqual(len(sess.calls), n, out)

    def test_same_text_recorded(self):
        root, sess, client = world_maibutnia(GOOD, GOOD)
        rc, out = repair(root, client)
        self.assertNotIn("[ЗМІНА]", out)
        self.assertEqual(body_of(root, "20990101"), GOOD.rstrip())
        self.assertIn(NREG, json.loads((root / "dani" / S.MAIBUTNI_FILE).read_text(encoding="utf-8")))

    def test_new_modified_triggers_again(self):
        root, sess, client = world_maibutnia(GOOD, GOOD)
        repair(root, client)
        c = card(root); c["api"]["doc_update_modified"] = "2027-01-05T10:00:00"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        n = len(sess.calls)
        repair(root, client)
        self.assertGreater(len(sess.calls), n)

    def test_in_force_edition_not_future_target(self):
        # 4.6.0: чинну редакцію перевіряє окрема черга (chynni_targets); тут акт змінено до завантаження її тексту
        root, sess, client = world_maibutnia(GOOD, GOOD, ed="20200101")
        c = card(root); c["redaktsii"][0]["otrymano"] = "2099-01-01T00:00:00"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        rc, out = repair(root, client)
        self.assertEqual(sess.calls, [], out)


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
