"""v4.6.0: повторна перевірка чинної редакції після зміни акта на порталі, зміни заднім числом, відхилений текст API.

Автор: В'ячеслав Плескач. Офлайн; мережу імітовано (FakeSession).

Випадок, з якого виникла зміна: 2704-19 ed20261013 — перевірений текст від 07.12.2026 містив пп. 10 п. 7 розд. IX, а портал
16.12.2026 замінив його приміткою про втрату чинності (Закон № 463-IX від 16.01.2020)."""
import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

from helpers import S, SKRYPTY, FakeSession, http_date_for, make_archive, make_client, txt_url
from test_v4_1_9_html_superscripts import NREG, OLD, card, html_page, htm_url, repair, world as world_staryi
from test_v4_5_0_struktura import GOOD, LOST

MOD = "2026-12-16T17:10:15"
PP10 = '10) частину першу статті 7 Закону "Про загальну середню освіту" замінити двома новими частинами;'
PRYM = "{Підпункт 10 пункту 7 втратив чинність на підставі Закону № 463-IX від 16.01.2020}"


def tekst(ed, pp10=PP10, dodatok=""):
    return (f"Тестовий акт\n{{Із змінами, внесеними згідно із Законами\n№ 113-IX від 19.09.2019}}\nСтаття 1. Перша\n"
            f"1. Текст першої статті, редакція {ed}.\nСтаття 2. Зміни\n9) пункт дев'ятий цього переліку змін;\n{pp10}\n"
            f"11) пункт одинадцятий цього переліку змін;\n{dodatok}")


def sha(t):
    return hashlib.sha256(t.rstrip().encode("utf-8")).hexdigest()


def svit(arkhiv, api, mod=MOD, polia=None):
    """arkhiv, api — {ед: текст}; polia — {ед: додаткові поля картки}."""
    root = make_archive([(NREG, "А", "Акт", "povna")])
    d = root / "akty" / NREG
    (d / "red").mkdir(parents=True)
    entries = []
    c = {"nreg": NREG, "nazva": "Тест", "rezhym": "povna", "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{NREG}",
         "perevireno": "2026-12-19T00:00:00+00:00", "podii": [], "api": {"doc_update_modified": mod}, "redaktsii": entries}
    for ed, t in arkhiv.items():
        e = {"ed": ed, "data": S.date_display(ed), "opys": "Редакція", "pidstava": [], "tekst": True, "text_status": "verified",
             "text_source": "txt-api", "sha256": sha(t), "document_date": ed, **((polia or {}).get(ed) or {})}
        entries.append(e)
        S.write_text_file(root, NREG, c, ed, t, e, ed, sha(t))
    (d / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    # структурну перевірку вже зроблено — щоб у черзі були лише цілі 4.6.0
    (root / "dani" / S.STRUKTURA_FILE).write_text(json.dumps({NREG: {e: sha(t) for e, t in arkhiv.items()}}), encoding="utf-8")
    sess = FakeSession()
    for ed, t in api.items():
        sess.route(txt_url(NREG, ed), body=t, headers={"DocumentDate": http_date_for(ed)})
    return root, sess, make_client(root, sess)


def tilo(root, ed):
    return S.split_text_file((root / "akty" / NREG / "red" / f"{ed}.txt").read_text(encoding="utf-8"))[1]


def red(root, ed):
    return next(e for e in card(root)["redaktsii"] if e["ed"] == ed)


def cherha(root, client):
    p = root / "zvit.json"
    repair(root, client, repair=False, json=p)
    v = json.loads(p.read_text(encoding="utf-8"))
    return v["other_targets"], v["other_prychyny"]


A, B, C = "20190425", "20200318", "20261013"


class Chynna(unittest.TestCase):
    def test_bez_zmin_odyn_raz(self):
        t = {e: tekst(e) for e in (A, C)}
        root, sess, client = svit(t, t)
        self.assertEqual(cherha(root, client)[1]["chynna"], 1)
        self.assertEqual(sess.calls, [])
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn("текст на порталі не змінився", out)
        self.assertNotIn("→ verified", out)
        self.assertEqual([u for u, _ in sess.calls], [txt_url(NREG, C)])   # лише чинна, не історична
        self.assertTrue(red(root, C)["otrymano"])
        self.assertEqual(cherha(root, client)[0], [])
        n = len(sess.calls)
        repair(root, client)
        self.assertEqual(len(sess.calls), n)
        # акт знову змінено на порталі — ще раз
        c = card(root); c["api"]["doc_update_modified"] = "2099-01-05T10:00:00"
        (root / "akty" / NREG / "kartka.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(cherha(root, client)[0], [[NREG, C]])

    def test_zminy_zadnim_chyslom(self):
        arkh = {A: tekst(A), B: tekst(B), C: tekst(C)}
        api = {A: arkh[A], B: tekst(B, PRYM), C: tekst(C, PRYM)}
        root, sess, client = svit(arkh, api)
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn("[ЗМІНА]", out)
        self.assertIn(PRYM, tilo(root, C))
        self.assertEqual(red(root, C)["sha256"], sha(api[C]))
        # попередні редакції з тим самим рядком — у черзі, текст поки старий
        cili, prychyny = cherha(root, client)       # C — лише офлайн-перевірка структури нового тексту
        self.assertEqual(cili, [[NREG, A], [NREG, B], [NREG, C]])
        self.assertEqual(prychyny, {**{k: 0 for k in S.OTHER_PRYCHYNY}, "zadnim_chyslom": 2, "struktura": 1})
        self.assertEqual(red(root, B)["zadnim_chyslom"]["za_redaktsiieiu"], C)
        self.assertIn(PP10, tilo(root, B))
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn(PRYM, tilo(root, B))       # виправлено
        self.assertEqual(tilo(root, A), arkh[A].rstrip())   # у 2019 році підпункт діяв — без змін
        for ed in (A, B):
            self.assertNotIn("zadnim_chyslom", red(root, ed))
        repair(root, client)
        self.assertEqual(cherha(root, client)[0], [])

    def test_lyshe_prymitka_ne_poznachaie(self):
        arkh = {B: tekst(B), C: tekst(C)}
        api = dict(arkh, **{C: tekst(C).replace("№ 113-IX від 19.09.2019", "№ 113-IX від 19.09.2019, ВВР, 2019, № 42, ст.238")})
        root, _, client = svit(arkh, api)
        rc, out = repair(root, client)
        self.assertIn("лише примітки чи реквізити", out)
        self.assertIn("ст.238", tilo(root, C))
        self.assertNotIn("zadnim_chyslom", red(root, B))

    def test_zmina_vlasna_dlia_chynnoi(self):
        # рядок, якого в попередніх редакціях немає, їх не зачіпає
        arkh = {B: tekst(B), C: tekst(C, dodatok="12) новий пункт, доданий самою цією редакцією;\n")}
        api = dict(arkh, **{C: tekst(C, dodatok="12) новий пункт, виправлений порталом згодом;\n")})
        root, _, client = svit(arkh, api)
        repair(root, client)
        self.assertNotIn("zadnim_chyslom", red(root, B))

    def test_vstavka_riadka(self):
        arkh = {B: tekst(B), C: tekst(C)}
        api = dict(arkh, **{C: tekst(C).replace("11) пункт", "10-1) пропущений порталом рядок;\n11) пункт")})
        root, _, client = svit(arkh, api)
        repair(root, client)
        self.assertIn("zadnim_chyslom", red(root, B))

    def test_zavantazheno_pislia_zminy(self):
        t = {C: tekst(C)}
        for otrymano, n in (("2026-12-16T21:00:00", 0), ("2026-12-16T18:00:00", 1), ("2026-12-07T08:24:20", 1)):
            root, sess, client = svit(t, t, polia={C: {"otrymano": otrymano}})
            self.assertEqual(len(cherha(root, client)[0]), n, otrymano)

    def test_bez_chasu_i_davnia_zmina(self):
        t = {C: tekst(C)}
        root, sess, client = svit(t, t, mod="2026-11-23T10:00:00")
        self.assertEqual(cherha(root, client)[0], [])
        root, sess, client = svit(t, t, mod="")     # акт поза API
        self.assertEqual(cherha(root, client)[0], [])

    def test_portal_ne_vidpoviv(self):
        root, sess, client = svit({C: tekst(C)}, {})
        rc, out = repair(root, client)
        self.assertEqual(rc, 1)
        self.assertIn("НЕ відновлено", out)
        self.assertEqual(tilo(root, C), tekst(C).rstrip())
        self.assertNotIn("otrymano", red(root, C))
        self.assertEqual(len(cherha(root, client)[0]), 1)

    def test_maibutnia_ne_chynna(self):
        t = {B: tekst(B), "20990101": tekst("20990101"), "30000101": tekst("30000101")}
        root, _, client = svit(t, t)
        self.assertEqual(cherha(root, client)[0], [[NREG, B]])


class Indeksy(unittest.TestCase):
    """Збережений текст з відновленими індексами: TXT API й далі без них."""

    def svit(self, api, html=None, polia=None):
        root, sess, client = svit({C: GOOD}, {C: api}, polia={C: {"text_source": "txt-api+html-api",
                                                                 "api_text_fix": {"txt_sha256": sha(LOST)}, **(polia or {})}})
        if html is not None:
            sess.route(htm_url(NREG, C), body=html_page(html, C),
                       headers={"DocumentDate": http_date_for(C), "Content-Type": "text/html; charset=utf-8"})
        return root, sess, client

    def test_toi_samyi_txt_bez_html(self):
        root, sess, client = self.svit(LOST)
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn("не змінився", out)
        self.assertEqual(len(sess.calls), 1)          # HTML не завантажувався
        self.assertEqual(tilo(root, C), GOOD.rstrip())
        self.assertEqual(red(root, C)["text_source"], "txt-api+html-api")

    def test_html_ne_vidpoviv_tekst_lyshaietsia(self):
        root, _, client = self.svit(LOST.replace("Стаття 16.", "Стаття 16. Нова назва."))
        rc, out = repair(root, client)
        self.assertEqual(rc, 1)
        self.assertIn("залишено збережений текст", out)
        self.assertEqual(tilo(root, C), GOOD.rstrip())
        self.assertNotIn("api_text_issue", red(root, C))

    def test_tekst_html_api(self):
        # текст узято з HTML API, бо TXT був неточний: зміна TXT сама по собі його не замінює
        polia = {"text_source": "html-api", "api_text_fix": {"osnova": "html-zbih-zi-starym", "txt_api": {"sha256": "0" * 64}}}
        root, _, client = svit({C: OLD}, {C: OLD.replace("Суддя", "Особа")}, polia={C: polia})
        sess = client.session
        sess.route(htm_url(NREG, C), body=html_page(OLD, C),
                   headers={"DocumentDate": http_date_for(C), "Content-Type": "text/html; charset=utf-8"})
        rc, out = repair(root, client)
        self.assertEqual(rc, 0, out)
        self.assertIn("не змінився", out)
        self.assertEqual(tilo(root, C), OLD.rstrip())
        self.assertEqual(red(root, C)["api_text_fix"]["txt_api"]["sha256"], sha(OLD.replace("Суддя", "Особа")))
        # змінилися і TXT, і HTML — потрібна звірка
        nova = OLD.replace("Суддя", "Громадянин")
        root, _, client = svit({C: OLD}, {C: nova}, polia={C: polia})
        client.session.route(htm_url(NREG, C), body=html_page(nova, C),
                             headers={"DocumentDate": http_date_for(C), "Content-Type": "text/html; charset=utf-8"})
        teka = Path(tempfile.mkdtemp())
        rc, out = repair(root, client, vidkhyleni=teka)
        self.assertIn("залишено старий текст — TXT і HTML API змінилися", out)
        self.assertEqual(tilo(root, C), OLD.rstrip())
        self.assertIn("звірити із сайтом", red(root, C)["api_text_issue"])
        self.assertEqual(len(list(teka.iterdir())), 1)
        self.assertEqual(cherha(root, client)[0], [])


class Mezha(unittest.TestCase):
    def test_porcia_poznachenykh(self):
        eds = [f"20{y}0101" for y in range(10, 20)]
        t = {e: tekst(e) for e in eds + [C]}
        root, _, client = svit(t, t, polia={**{e: {"zadnim_chyslom": {"mistse": "x"}} for e in eds}, C: {"otrymano": "2099-01-01T00:00:00"}})
        rep = [S.audit_act(root, {"nreg": NREG, "rezhym": "povna"})]
        self.assertEqual(len(S.chynni_targets(root, rep, set())), 10)
        rozmir = (root / "akty" / NREG / "red" / f"{eds[0]}.txt").stat().st_size
        chast = S.chynni_targets(root, rep, set(), mezha_mib=3.5 * rozmir / 2**20)
        self.assertEqual([it["ed"] for _, it in chast], eds[::-1][:3])      # новіші — першими
        self.assertEqual(len(S.chynni_targets(root, rep, set(), mezha_mib=0.0001)), 1)   # хоч одна — завжди


class Kartka(unittest.TestCase):
    def test_polia_ne_hubliatsia(self):
        new = {"ed": C, "opys": "Редакція", "podid": "0"}
        old = {"ed": C, "otrymano": "2026-12-20T08:00:00", "zadnim_chyslom": {"mistse": "x"}, "opys": "Редакція"}
        root = make_archive([(NREG, "А", "Акт", "povna")])
        k = S.normalized_card(root, NREG, {"nreg": NREG, "rezhym": "povna"}, {"redaktsii": [new], "nazva": "Тест"},
                              "2026-12-21T00:00:00+00:00", {"redaktsii": [old]})
        self.assertEqual(k["redaktsii"][0]["otrymano"], old["otrymano"])
        self.assertEqual(k["redaktsii"][0]["zadnim_chyslom"], old["zadnim_chyslom"])

    def test_npa_poperedzhaie(self):
        spec = importlib.util.spec_from_file_location("npa_460", SKRYPTY / "npa.py")
        npa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(npa)
        self.assertEqual(npa.zadnim_chyslom({"ed": B}), [])
        t = npa.zadnim_chyslom({"ed": B, "zadnim_chyslom": {"vyiavleno": "2027-01-07", "za_redaktsiieiu": C, "mistse": "пп. 10"}})[0]
        self.assertIn("звірити із сайтом", t)
        self.assertIn("2027-01-07", t)


class Vidkhylenyi(unittest.TestCase):
    def test_zberihaietsia_toi_shcho_v_kartci(self):
        nova = OLD.replace("15-17", "45-47").replace("Суддя", "Громадянин")
        root, _, client = world_staryi(nova, nova)
        teka = Path(tempfile.mkdtemp()) / "den"
        rc, out = repair(root, client, vidkhyleni=teka)
        self.assertIn("залишено старий текст", out)
        ac = card(root)["redaktsii"][0]["api_check"]
        f = teka / ac["vidkhylenyi"]
        self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), ac["api_sha256"])
        self.assertIn("Громадянин", f.read_text(encoding="utf-8"))

    def test_bez_parametra_nichoho(self):
        nova = OLD.replace("Суддя", "Громадянин")
        root, _, client = world_staryi(nova, nova)
        rc, out = repair(root, client)
        self.assertNotIn("vidkhylenyi", card(root)["redaktsii"][0]["api_check"])
        self.assertNotIn("відхилений текст", out)

    def test_parametr_komandy(self):
        a = S.build_parser().parse_args(["--vidkhyleni", "/x/den", "verify"])
        self.assertEqual(a.vidkhyleni, Path("/x/den"))


if __name__ == "__main__":
    unittest.main()
