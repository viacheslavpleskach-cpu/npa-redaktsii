"""zvirka_saitu.py 1.3: умовні редакції (3000xxxx) і звірка шапки та приміток.

Автор: В'ячеслав Плескач. Фрагмент JavaScript виконується в node на імітованій сторінці; без node ці перевірки пропускаються
(у процесі GitHub node є), тож пропуск видно."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from test_zvirka_saitu import Z

NREG = "580-19"
ED = "30000101"
RED = "Редакція від ??.??.????, підстава - 3841-IX"
TEKST = ("ЗАКОН УКРАЇНИ\n{Із змінами, внесеними згідно із Законом\n№ 3841-IX від 20.06.2024}\n"
         "Стаття 1. Загальні\nТекст «першої» статті.\n{Статтю 1 доповнено згідно із Законом № 3841-IX}\n"
         "Стаття 15-1. Строки\nстрок 5–7 днів; об’єкт.\n/*8. Знак розмітки.*/\n")

DOM = r"""
const fs=require('fs');const [js,txt,path]=[fs.readFileSync(process.argv[2],'utf8'),fs.readFileSync(process.argv[3],'utf8'),process.argv[4]];
const red=process.argv[5];
const C={querySelectorAll:()=>[],style:{},remove(){},innerText:txt};
global.document={readyState:'complete',querySelector:()=>({cloneNode:()=>C,querySelectorAll:()=>[]}),body:{appendChild(){},innerText:red+'\n'+txt}};
global.location={pathname:path};
const AF=Object.getPrototypeOf(async function(){}).constructor;
new AF('return '+js)().then(x=>console.log(x));
"""


class Umovni(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        d = os.path.join(self.root, "akty", NREG)
        os.makedirs(os.path.join(d, "red"))
        os.makedirs(os.path.join(self.root, "dani"))
        with open(os.path.join(d, "red", ED + ".txt"), "w", encoding="utf-8") as f:
            f.write("# Джерело: test\n\n" + TEKST)
        with open(os.path.join(d, "kartka.json"), "w", encoding="utf-8") as f:
            json.dump({"nreg": NREG, "redaktsii": [{"ed": ED, "pidstava": ["3841-IX"]}, {"ed": "30000102", "pidstava": []}]}, f)

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = Z.main(["--root", self.root, *args])
        return rc, out.getvalue()

    def storinka(self, tekst=TEKST, shliakh=f"/laws/show/{NREG}/ed{ED}", red=RED):
        if not shutil.which("node"):
            self.skipTest("немає node")
        p = {n: os.path.join(self.root, n) for n in ("f.js", "dom.js", "s.txt", "v.json")}
        self.run_cmd("skrypt", NREG, ED, "--vyhid", p["f.js"])
        for n, v in (("dom.js", DOM), ("s.txt", tekst)):
            with open(p[n], "w", encoding="utf-8") as f:
                f.write(v)
        r = subprocess.run(["node", p["dom.js"], p["f.js"], p["s.txt"], shliakh, red], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(p["v.json"], "w", encoding="utf-8") as f:
            f.write(r.stdout)
        return p["v.json"]

    def zapys(self):
        with open(os.path.join(self.root, "dani", "zvirka_saitu.json"), encoding="utf-8") as f:
            return json.load(f)[NREG][ED]

    def test_povnyi_zbih(self):
        # на сайті немає розмітки /* */, інші лапки й тире
        sait = TEKST.replace("/*", "").replace("*/", "").replace("«", '"').replace("»", '"').replace("’", "'")
        rc, out = self.run_cmd("zapysaty", NREG, ED, self.storinka(sait))
        self.assertEqual(rc, 0, out)
        self.assertIn("Шапка й примітки: збігаються", out)
        z = self.zapys()
        self.assertEqual((z["zbih_strohyi"], z["statei_sait"]), (2, 2))
        self.assertEqual(z["shapka_i_prymitky"], {"chastyn": 3, "rozbizhnykh": 0, "rozbizhni": []})
        self.assertEqual(self.run_cmd("perevirka", NREG, ED)[0], 0)

    def test_rizna_prymitka_i_shapka(self):
        sait = TEKST.replace("№ 3841-IX від 20.06.2024}", "№ 3841-IX від 20.06.2024, ВВР, 2024, № 47}").replace("Статтю 1 доповнено", "Статтю 1 змінено")
        rc, out = self.run_cmd("zapysaty", NREG, ED, self.storinka(sait))
        self.assertIn("збіг строго (з індексами) 2", out)     # текст статей той самий
        self.assertEqual(self.zapys()["shapka_i_prymitky"]["rozbizhni"], ["0|0", "1|1"])

    def test_zmist_statti(self):
        rc, out = self.run_cmd("zapysaty", NREG, ED, self.storinka(TEKST.replace("5–7 днів", "5–8 днів")))
        self.assertIn("архів 15-1 / сайт 15-1: зміст", out)

    def test_insha_storinka(self):
        for kw, chomu in ((dict(shliakh=f"/laws/show/{NREG}/ed30000102"), "Адреса сторінки"),
                          (dict(shliakh="/laws/show/1580-19/ed" + ED), "Адреса сторінки"),
                          (dict(red="Редакція від ??.??.????, підстава - 3760-IX"), "підстава редакції"),
                          (dict(red="Редакція від 24.11.2026, підстава - 4954-IX"), "умовну")):
            with self.assertRaises(SystemExit) as cm:
                self.run_cmd("zapysaty", NREG, ED, self.storinka(**kw))
            self.assertIn(chomu, str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.root, "dani", "zvirka_saitu.json")))


class Pravyla(unittest.TestCase):
    def test_ne_ta_umovna(self):
        dobra = {"red": RED, "u": f"/laws/show/{NREG}/ed{ED}"}
        self.assertEqual(Z.ne_ta_umovna(dobra, NREG, ED, ["3841-IX"]), "")
        self.assertEqual(Z.ne_ta_umovna({"red": RED, "u": "/laws/show/254%D0%BA/96-%D0%B2%D1%80/ed30000101"}, "254к/96-вр", ED, ["3841-IX"]), "")
        self.assertIn("немає підстави", Z.ne_ta_umovna(dobra, NREG, ED, []))
        self.assertIn("Адреса", Z.ne_ta_umovna({"red": RED}, NREG, ED, ["3841-IX"]))

    def test_bez_statei(self):
        # постанова з пунктами: весь текст — частина «0»
        self.assertEqual([l for l, _ in Z.chastyny("1. Пункт\n2. Пункт")], ["0"])
        self.assertEqual([l for l, _ in Z.chastyny(TEKST)], ["0", "1", "15-1"])

    def test_khesh_prymitok(self):
        self.assertIn("{Прим}", Z.norm("а {При м}", prymitky=True))
        self.assertEqual(Z.norm("а {При м}"), "а")


if __name__ == "__main__":
    unittest.main()
