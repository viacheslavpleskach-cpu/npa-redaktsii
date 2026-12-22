"""v4.5.9 (22.12.2026): редакції до 01.01.1970 — портал віддає правильний текст, а в DocumentDate ставить Last-Modified.

Автор: В'ячеслав Плескач.

Реальний випадок: 994_535 ed19520320 і 994_059 ed19630916 (протоколи № 1 і № 4 до ЄКПЛ). Офлайн, мережу імітовано."""
import hashlib
import json
import unittest

from helpers import (S, FakeSession, PODIA_TXT, PODIA_URL, act_card, card_url, http_date_for, make_archive, make_client,
                     txt_url)
from test_v4_1_9_html_superscripts import repair

N = "994_535"
PERSHA, DRUHA, CHYNNA = "19520320", "19940511", "19970717"
LM = "Fri, 28 Sep 2018 09:05:05 GMT"
T1 = "Перший Протокол до Конвенції про захист прав і основних свобод людини\nСтаття 1\nКожна особа має право володіти своїм майном."
T2 = "Протокол до Конвенції зі змінами, внесеними Протоколом N 11\nСтаття 1\nКожна особа має право мирно володіти своїм майном."
T3 = T2 + "\n( Протокол ратифіковано Законом N 475/97-ВР від 17.07.97 )"


def svit(persha=T1, dd=LM, lm=LM, eds=(PERSHA, DRUHA, CHYNNA)):
    root = make_archive([(N, "Перший протокол", "Протокол", "povna")])
    s = FakeSession()
    s.route(PODIA_URL, body=PODIA_TXT)
    s.route(card_url(N), body=act_card(N, list(eds)))
    for ed, t in ((DRUHA, T2), (CHYNNA, T3)):
        s.route(txt_url(N, ed), body=t, headers={"DocumentDate": http_date_for(ed), "Last-Modified": LM})
    h = {"DocumentDate": dd}
    if lm:
        h["Last-Modified"] = lm
    s.route(txt_url(N, PERSHA), body=persha, headers=h)
    return root, s, make_client(root, s)


def sync(root, client):
    return S.sync_one(client, root, {"nreg": N, "rezhym": "povna", "nazva": "Протокол"})


def zapys(root, ed=PERSHA):
    k = json.loads((root / "akty" / N / "kartka.json").read_text(encoding="utf-8"))
    return next(x for x in k["redaktsii"] if x["ed"] == ed)


class Pryiniato(unittest.TestCase):
    def test_sync_i_verify_bez_vidsutnikh(self):
        root, s, c = svit()
        res = sync(root, c)
        self.assertEqual(res.get("failed"), [], res)
        e = zapys(root)
        self.assertEqual((e["text_status"], e["document_date"]), ("verified", PERSHA))
        self.assertEqual(e["sha256"], hashlib.sha256(T1.encode("utf-8")).hexdigest())
        self.assertIn("28.09.2018", e["document_date_osnova"])
        self.assertIn(f"{DRUHA}, {CHYNNA}", e["document_date_osnova"])
        shapka = (root / "akty" / N / "red" / f"{PERSHA}.txt").read_text(encoding="utf-8")
        self.assertIn("# DocumentDate: редакція 20.03.1952 до 1970 року, дату портал не передає | SHA-256:", shapka)
        rc, out = repair(root, c, repair=False, nreg=N)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("missing 1", out)
        # інші редакції — звичайна дата, без позначки
        self.assertNotIn("document_date_osnova", zapys(root, CHYNNA))

    def test_repair_yak_na_nas(self):
        """Стан NAS 22.12.2026: дві редакції збережено, перша — «НЕ відновлено» щодня."""
        root, s, c = svit(dd="Fri, 28 Sep 2018 09:05:07 GMT")
        res = sync(root, c)
        self.assertEqual(len(res["failed"]), 1)
        s.route(txt_url(N, PERSHA), body=T1, headers={"DocumentDate": LM, "Last-Modified": LM})
        rc, out = repair(root, c, nreg=N)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"{PERSHA}: відновлено (missing → verified)", out)
        self.assertEqual(zapys(root)["text_status"], "verified")
        n = len(s.calls)
        repair(root, c, nreg=N)                       # наступної порції текст більше не запитується
        self.assertFalse([u for u, _ in s.calls[n:] if PERSHA in u])

    def test_osnova_zberihaietsia_pislia_sync(self):
        root, s, c = svit()
        sync(root, c)
        do = zapys(root)
        sync(root, c)
        self.assertEqual(zapys(root)["document_date_osnova"], do["document_date_osnova"])

    def test_iedyna_redaktsiia(self):
        root, s, c = svit(eds=(PERSHA,))
        sync(root, c)
        self.assertIn("інших редакцій акт не має", zapys(root)["document_date_osnova"])

    def test_portal_pochav_peredavaty_datu(self):
        root, s, c = svit(dd="Thu, 20 Mar 1952 09:00:00 GMT")
        sync(root, c)
        self.assertNotIn("document_date_osnova", zapys(root))
        self.assertEqual(zapys(root)["text_status"], "verified")


class Vidmova(unittest.TestCase):
    """Портал віддає іншу дату чи іншу редакцію — текст не зберігається."""

    def vidmova(self, **kw):
        root, s, c = svit(**kw)
        res = sync(root, c)
        self.assertEqual(len(res["failed"]), 1, res)
        self.assertFalse((root / "akty" / N / "red" / f"{PERSHA}.txt").exists())
        self.assertEqual(zapys(root)["text_status"], "missing")
        return str(res)

    def test_insha_redaktsiia_za_datoiu(self):
        self.assertIn("Сервер повернув редакцію від 17.07.1997",
                      self.vidmova(persha=T3, dd=http_date_for(CHYNNA)))

    def test_data_ne_last_modified(self):
        self.vidmova(dd="Fri, 28 Sep 2018 09:05:06 GMT")

    def test_bez_last_modified(self):
        self.vidmova(lm=None)

    def test_tekst_chynnoi_redaktsii(self):
        self.assertIn(f"збігається з редакцією {CHYNNA}", self.vidmova(persha=T3.replace(" ", "  ")))

    def test_tekst_promizhnoi_redaktsii(self):
        self.assertIn(f"збігається з редакцією {DRUHA}", self.vidmova(persha=T2))

    def test_nemaie_chynnoi_dlia_porivniannia(self):
        root, s, c = svit()
        s.routes.pop(txt_url(N, CHYNNA))
        res = sync(root, c)
        self.assertIn("чинної редакції для порівняння", str(res))
        self.assertFalse((root / "akty" / N / "red" / f"{PERSHA}.txt").exists())

    def test_pislia_1970_ne_pryimaietsia(self):
        h = {"DocumentDate": LM, "Last-Modified": LM}
        for ed in ("19700101", "19940511", "20180101"):
            with self.assertRaises(S.EditionDateMismatch):
                S.validate_document_date(h, requested_ed=ed)
        self.assertEqual(S.validate_document_date(h, requested_ed="19691231"), "19691231")

    def test_shapka_inshoi_redaktsii(self):
        """Позначка в шапці діє лише для своєї редакції і лише до 1970 року."""
        root, s, c = svit()
        sync(root, c)
        p = root / "akty" / N / "red" / f"{PERSHA}.txt"
        t = p.read_text(encoding="utf-8")
        p.write_text(t.replace("редакція 20.03.1952 до", "редакція 21.03.1952 до"), encoding="utf-8")
        self.assertEqual(S.classify_text_file(p, PERSHA, N)[0], "date_mismatch")
        p.write_text(t.replace("володіти", "користуватися"), encoding="utf-8")
        self.assertEqual(S.classify_text_file(p, PERSHA, N)[0], "corrupt")


if __name__ == "__main__":
    unittest.main()
