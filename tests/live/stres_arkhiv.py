#!/usr/bin/env python3
"""Стрес-перевірка змісту архіву npa-redaktsii без мережі: нові вади даних у порівнянні з відомими (база).

Автор: В'ячеслав Плескач. З 19.12.2026 (npa-redaktsii 4.5.0; перевірки — зі стрес-тесту 19.12.2026).

Запуск (з іншої теки; корінь архіву — тека над tests/):
  python3 -I <архів>/tests/live/stres_arkhiv.py [--akty 2755-17 КАС …] [--json out.json] [--onovyty-bazu]

Що перевіряється в кожній редакції з текстом:
  vtracheni_indeksy — заголовок статті без дефіса верхнього індексу («Стаття 191» між 19 і 20; npa.zaholovky);
                      редакції з позначкою api_text_issue «верхні індекси» в картці вже відомі й не рахуються;
                      з sync_api_v4_1.py 4.5.1 такі тексти знаходить і відновлює денна порція NAS сама — нова знахідка
                      означає, що порція ще не дійшла до тексту (перевірити наступного тижня);
  smittia_*         — mojibake, символ заміни U+FFFD, теги й сутності HTML, керівні символи, рядки інтерфейсу сайту;
  latyn             — латинські літери-двійники всередині кириличних слів; з 22.12.2026 ключ — акт і слово, а не
                      редакція: описка тексту API переходить у кожну наступну редакцію акта, і нова редакція з тими
                      самими словами — не нова вада (22.12.2026: 66 хибних у 2755-17);
  dubl_statti       — номер статті двічі в основному тексті (поза змістом і прикінцевими положеннями); з 23.12.2026 не
                      рахується номер, усі заголовки якого — лише позначки «{Статтю … виключено …}» (двічі виключена
                      стаття, як ст. 219 ПК у редакціях 2027–2028 років: так подає її TXT API); з 30.12.2026 нова вада — лише
                      номер, якого в базі для цього акта ще не було: колізія «{виключено}» + нова стаття переходить у
                      кожну наступну редакцію акта (30.12.2026: 4 хибні в умовних редакціях 448/96-вр, 5067-17, 2269-19);
  identychna        — текст редакції збігається з попередньою (буває законно — тоді в базу);
  bez_tekstu        — у картці tekst=true, а тексту немає; tekst_bez_kartky — текст є, редакції в картці немає.
Також: npa.py stattia / zminy / chastota на кількох кодексах — без винятків.

База відомих вад — tests/live/stres_bazova.json ({"<код>": ["<акт> <ед> <деталь>", …]}; latyn — "<акт> <слово>"). Скрипт повідомляє лише
нові; базу оновлює лише власник (--onovyty-bazu після його рішення). Код виходу: 0 — нових вад немає; 1 — є;
2 — помилка запуску. Щотижневе завдання надсилання НПА запускає його після імпорту днів і перед push; нові вади —
у підсумок, надсилання не зупиняють (крім bez_tekstu і помилки запуску).
"""
import argparse
import collections
import hashlib
import importlib.util
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

KORIN = Path(__file__).resolve().parents[2]
BAZA = Path(__file__).resolve().parent / "stres_bazova.json"

SMITTIA = [("mojibake", re.compile(r"Ð[\x80-\xbf]|Ñ[\x80-\xbf]|â€|Ã[\x80-\xbf]")), ("zamina", re.compile("\ufffd")),
           ("html", re.compile(r"&(?:nbsp|amp|lt|gt|quot|#\d+);|</?(?:p|span|div|br|sup|sub|a|b|i)\b[^>]*>", re.I)),
           ("keruvalni", re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")),
           ("saity", re.compile(r"^\s*(?:Друкувати|Пошук|Перейти|Шрифт|Головна|Картка документа|Шукати в документі)\s*$"))]
LATYN = re.compile(r"[а-яіїєґА-ЯІЇЄҐ][aceiopxyKMHTBCEAOPX][а-яіїєґ]")
SLOVO = re.compile(r"[\w'’ʼ-]+")
VYKLIUCHENO = re.compile(r"^\s*\{[^{}]*\bвиключено\b[^{}]*\}\s*$", re.I)
NOMER_ZAHOLOVKA = re.compile(r"^\s*(?:Стаття|СТАТТЯ)\s+\d+(?:-\d+)*\.?")


def lyshe_vykliucheno(radky, i) -> bool:
    """23.12.2026: заголовок статті — лише позначка виключення: «Стаття 219. {Статтю 219 виключено …}» або
    «Стаття 219.» і наступний непорожній рядок — така позначка (а за нею — інший заголовок чи кінець тексту)."""
    m = NOMER_ZAHOLOVKA.match(radky[i])
    zalyshok = radky[i][m.end():] if m else radky[i]
    if zalyshok.strip():
        return bool(VYKLIUCHENO.match(zalyshok))
    dali = [j for j in range(i + 1, min(i + 4, len(radky))) if radky[j].strip()]
    if not dali or not VYKLIUCHENO.match(radky[dali[0]]):
        return False
    pislia = next((radky[j] for j in range(dali[0] + 1, len(radky)) if radky[j].strip()), "")
    return not pislia or bool(NOMER_ZAHOLOVKA.match(pislia))


def nomery_dubl(zapysy) -> set:
    """30.12.2026: записи dubl_statti «<акт> <ед> <номери через кому>» → {(акт, номер)}. Деталь обрізано до 8 номерів,
    тож номер поза першими вісьмома не порівнюється (вада лишається новою, доки її не внесено в базу)."""
    rez = set()
    for z in zapysy:
        chastyny = z.rsplit(" ", 2)
        if len(chastyny) == 3:
            rez.update((chastyny[0], n) for n in chastyny[2].split(",") if n)
    return rez


def slova_latyn(radky) -> set:
    """Слова з латинськими двійниками; регістр не розрізняється («Бiодизель» = «бiодизель»)."""
    return {s.strip("'’ʼ-").casefold() for l in radky if LATYN.search(l) for s in SLOVO.findall(l) if LATYN.search(s)}


def zavantazhyty_npa():
    spec = importlib.util.spec_from_file_location("npa", KORIN / "skrypty" / "npa.py")
    m = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["npa.py"]
    try:
        spec.loader.exec_module(m)
    finally:
        sys.argv = argv
    return m


def perevirka(npa, akty=None):
    rez = collections.defaultdict(list)
    latyn = collections.defaultdict(list)   # "<акт> <слово>" → редакції

    def dod(kod, nreg, ed, detal=""):
        rez[kod].append(f"{nreg} {ed} {detal}".strip())

    for r in npa.perelik():
        nreg = r.get("nreg")
        if not nreg or (akty and nreg not in akty and r.get("skorocheno") not in akty):
            continue
        k = npa.kartka(nreg)
        if not k:
            continue
        d = KORIN / "akty" / nreg.replace("/", "_")
        u_kartsi = {x["ed"] for x in k["redaktsii"]}
        try:
            texty = npa.SKH.redaktsii(d)
        except Exception:
            texty = set()
        for ed in sorted(texty - u_kartsi):
            dod("tekst_bez_kartky", nreg, ed)
        poperednii = None
        for x in k["redaktsii"]:
            ed = x["ed"]
            if not x.get("tekst"):
                continue
            radky = npa.tekst(nreg, ed)[0]
            if radky is None:
                dod("bez_tekstu", nreg, ed)
                continue
            z = npa.zaholovky(radky)
            vidomo = "верхні індекси" in (x.get("api_text_issue") or "")
            vtr = [t[2] for t in z if t[3]]
            if vtr and not vidomo:
                dod("vtracheni_indeksy", nreg, ed, ",".join(vtr[:8]) + (f" (+{len(vtr) - 8})" if len(vtr) > 8 else ""))
            kin = npa._kintsevi(radky)
            osnovni = [t for t in z if kin is None or t[0] < kin]
            nomery = collections.Counter(t[2] for t in osnovni)
            vykl = collections.Counter(t[2] for t in osnovni if lyshe_vykliucheno(radky, t[0]))
            dubl = sorted(n for n, c in nomery.items() if c > 1 and vykl[n] < c)
            if dubl:
                dod("dubl_statti", nreg, ed, ",".join(dubl[:8]))
            for kod, rx in SMITTIA:
                n = sum(1 for l in radky if rx.search(l))
                if n:
                    dod("smittia_" + kod, nreg, ed)
            for s in slova_latyn(radky):
                latyn[f"{nreg} {s}"].append(ed)
            h = hashlib.sha256("\n".join(radky).encode("utf-8")).hexdigest()
            if poperednii and poperednii[1] == h:
                dod("identychna", nreg, ed, f"= {poperednii[0]}")
            poperednii = (ed, h)
    if latyn:
        rez["latyn"] = sorted(latyn)
    return rez, latyn


def komandy(npa):
    """Команди npa.py на великих актах — без винятків і з непорожнім виводом."""
    zbii = []
    for argv in (["stattia", "КАС", "22"], ["stattia", "КК", "286-1", "--na", "01.06.2021"], ["zminy", "КАС", "22"],
                 ["chastota", "КАС", "--z", "2018", "--po", "2026", "--top", "3"], ["stattia", "Конституція", "131"],
                 ["poshuk", "КПК", "розумні строки"]):
        buf = io.StringIO()
        stari, sys.argv = sys.argv, ["npa.py"] + argv
        try:
            with redirect_stdout(buf):
                kod = npa.main()
        except SystemExit as e:
            kod = e.code
        except Exception as e:  # noqa: BLE001 — будь-який виняток — збій
            zbii.append(f"npa.py {' '.join(argv)}: {type(e).__name__}: {e}")
            continue
        finally:
            sys.argv = stari
        if kod not in (0, None) or not buf.getvalue().strip():
            zbii.append(f"npa.py {' '.join(argv)}: код {kod}, вивід {len(buf.getvalue())} знаків")
    return zbii


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--akty", nargs="*", help="лише ці акти (номер на сайті або скорочення)")
    ap.add_argument("--json", help="записати повний результат у файл")
    ap.add_argument("--onovyty-bazu", action="store_true", help="записати знайдене як базу (лише за рішенням власника)")
    a = ap.parse_args(argv)
    try:
        npa = zavantazhyty_npa()
        rez, latyn = perevirka(npa, set(a.akty) if a.akty else None)
        zbii = komandy(npa) if not a.akty else []
    except Exception as e:  # noqa: BLE001
        print(f"ПОМИЛКА ЗАПУСКУ: {type(e).__name__}: {e}")
        return 2
    if a.onovyty_bazu:
        BAZA.write_text(json.dumps({k: sorted(v) for k, v in sorted(rez.items())}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
        print(f"Базу записано: {BAZA.name} ({sum(len(v) for v in rez.values())} записів)")
        return 0
    baza = json.loads(BAZA.read_text(encoding="utf-8")) if BAZA.exists() else {}
    novi = {k: [x for x in v if x not in set(baza.get(k, []))] for k, v in rez.items()}
    if "dubl_statti" in novi:   # 30.12.2026: відомий номер акта в новій редакції — не нова вада
        vidomi = nomery_dubl(baza.get("dubl_statti", []))
        novi["dubl_statti"] = [x for x in novi["dubl_statti"] if not nomery_dubl([x]) <= vidomi]
    novi = {k: v for k, v in novi.items() if v}
    znykly = {k: [x for x in v if x not in set(rez.get(k, []))] for k, v in baza.items()} if not a.akty else {}
    znykly = {k: v for k, v in znykly.items() if v}
    print(f"Стрес-перевірка архіву ({'акти: ' + ', '.join(a.akty) if a.akty else 'усі акти'}); база: "
          f"{sum(len(v) for v in baza.values())} відомих вад")
    for k in sorted(rez):
        print(f"  {k}: {len(rez[k])}" + (f" (нових {len(novi[k])})" if k in novi else ""))
    for k, v in sorted(novi.items()):
        print(f"НОВЕ {k}:")
        for x in v[:20]:
            print(f"   {x}" + (f" — ред. {latyn[x][0]}" + (f" і ще {len(latyn[x]) - 1}" if len(latyn[x]) > 1 else "")
                             if k == "latyn" else ""))
        if len(v) > 20:
            print(f"   … ще {len(v) - 20}")
    for k, v in sorted(znykly.items()):
        print(f"Зникло з бази ({k}, {len(v)}): " + "; ".join(v[:5]) + " — виправлено? (база — за рішенням власника)")
    for z in zbii:
        print(f"ЗБІЙ КОМАНДИ: {z}")
    if a.json:
        Path(a.json).write_text(json.dumps({"vsi": rez, "novi": novi, "znykly": znykly, "zbii": zbii, "latyn_redaktsii": latyn},
                                           ensure_ascii=False, indent=1), encoding="utf-8")
    if not novi and not zbii:
        print("Нових вад немає.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
