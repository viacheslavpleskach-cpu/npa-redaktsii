#!/usr/bin/env python3
"""Перетворення PDF актуалізованого тексту акта ВРП (сайт hcj.gov.ua) на текст архіву.

Автор: В'ячеслав Плескач
Версія 1.0.1 (22.12.2026)

Для актів, яких немає на zakon.rada.gov.ua (Регламент ВРП, Положення про службу дисциплінарних інспекторів,
Положення про автоматизовану систему розподілу справ). Мережі не використовує: PDF завантажує власник або
Claude у браузері власника. Потрібен pdfplumber (pip install pdfplumber); на NAS скрипт не запускається.

  pdf_vrp.py indeksy PDF                 верхні індекси, знайдені за розміром шрифту («статті 79⁶» → «79-6»)
  pdf_vrp.py tekst PDF                   текст: абзаци зібрано за відступами, номери сторінок прибрано
  pdf_vrp.py onovyty PDF --nreg НОМЕР --ed РРРРММДД --pidstava "рішення ВРП від … № …" [--url АДРЕСА]
             [--korin ТЕКА]              записати текст в архів: та сама редакція — замінити, новіша — додати

Звичайний текстовий шар PDF губить верхні індекси («статті 796», «пункт 5.11») — тому індекс визначається за
меншим шрифтом і піднятою базовою лінією цифри, що стоїть одразу після цифри, і записується через дефіс, як на
zakon.rada.gov.ua. `onovyty` не записує нічого, якщо текст без пробілів і дефісів індексів не збігається з
текстовим шаром PDF.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

VERSION = "1.0.1"
KIN_NOMERA = re.compile(r"№\s*\d+/0/15-\d\d$")                     # кінець примітки про зміну
POCHATOK_ZMINY = re.compile(r"^(Абзац|Пункт|Підпункт|Глав|Розділ|Назв|Додат|Преамбул|Речення)")
DODATOK = re.compile(r"^Додаток\s*\d*$")


# ---------- PDF → рядки ----------

def indeksy_v_ryadku(chars: list[dict]) -> tuple[str, list[str]]:
    """Текст рядка з символів (text, size, bottom) у порядку читання; верхні індекси цифр — через дефіс."""
    out, znaideno, osnova, v_indeksi = "", [], None, False
    for c in chars:
        t = c["text"]
        menshyi = (osnova is not None and (t.isdigit() or t == "-")
                   and c["size"] <= osnova["size"] * 0.8 and c["bottom"] < osnova["bottom"] - 1.5)
        if menshyi and v_indeksi:                                   # друга й наступні цифри того самого індексу
            out += t
        elif menshyi and out[-1:].isdigit():                        # індекс — лише впритул до цифри
            out += t if t == "-" else "-" + t                       # частина індексів у PDF уже має дефіс
            v_indeksi = True
        else:
            if v_indeksi:
                znaideno.append(out[-20:].strip())
            v_indeksi = False
            out += t
            if t.strip():
                osnova = c
    if v_indeksi:
        znaideno.append(out[-20:].strip())
    return out, znaideno


def ryadky(pdf: str) -> tuple[list[dict], list[str], str]:
    """(рядки, індекси, текстовий шар без пробілів). Рядок: storinka, x0, top, tekst."""
    import pdfplumber
    res, indeksy, shar = [], [], []
    with pdfplumber.open(pdf) as p:
        for n, pg in enumerate(p.pages, 1):
            for l in pg.extract_text_lines(return_chars=True, y_tolerance=5):
                # пробіли між словами pdfplumber відновлює сам; символи потрібні лише для індексів
                ch = l["chars"]
                slova, poper = [], None
                for c in ch:
                    if poper is not None and c["x0"] - poper["x1"] > 1.5 and c["text"].strip() and poper["text"].strip():
                        slova.append(dict(poper, text=" "))
                    slova.append(c)
                    poper = c
                t, z = indeksy_v_ryadku(slova)
                t = re.sub(r"\s+", " ", t).strip()
                if not t:
                    continue
                if re.fullmatch(r"\d{1,3}", t) and l["top"] < 60:    # номер сторінки у верхньому полі
                    continue
                res.append({"storinka": n, "x0": l["x0"], "top": l["top"], "tekst": t})
                indeksy += [f"с. {n}: {x}" for x in z]
                shar.append("".join(c["text"] for c in ch if c["text"].strip()))
    return res, indeksy, "".join(shar)


# ---------- рядки → абзаци ----------

def abzatsy(rows: list[dict]) -> list[str]:
    """Рядок із відступом починає абзац, рядок від поля — продовжує; додатки (форми) — без зведення."""
    if not rows:
        return []
    pole = min(r["x0"] for r in rows)
    out: list[str] = []
    cur, typ, dodatok = None, "", False
    for r in rows:
        s, v = r["tekst"], r["x0"] - pole
        if DODATOK.match(s) and v > 45:
            dodatok = True
        novyi = "c" if v > 45 else "a" if v > 8 else "p"
        if cur is None:
            cur, typ = s, novyi
            continue
        zmina = typ == "c" and POCHATOK_ZMINY.match(cur) and not KIN_NOMERA.search(cur)
        if not dodatok and ((novyi == "p" and typ != "c") or (novyi == "c" and zmina)):
            cur += ("" if re.search(r"\w-$", cur) else " ") + s
        else:
            out.append(cur)
            cur, typ = s, novyi
    out.append(cur)
    return out


def bez_probiliv(t: str) -> str:
    return re.sub(r"\s+", "", t)


def tekst_z_pdf(pdf: str) -> tuple[str, list[str]]:
    rows, ind, shar = ryadky(pdf)
    t = "\n".join(abzatsy(rows))
    return zviryty(t, ind, shar), ind


def zviryty(t: str, ind: list[str], shar: str) -> str:
    """Той самий вміст, що в текстовому шарі PDF; різниця — лише дефіси перед індексами."""
    z = bez_probiliv(t)
    dodano = z.count("-") - shar.count("-")
    if z.replace("-", "") != shar.replace("-", "") or not 0 <= dodano <= len(ind):
        raise SystemExit("ПОМИЛКА: зібраний текст не збігається з текстовим шаром PDF — в архів не записано")
    return t


# ---------- запис в архів ----------

def onovyty(a) -> int:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skhovyshche as SK
    import sync_api_v4_1 as S
    korin = Path(a.korin).resolve()
    d = korin / "akty" / a.nreg
    kf = d / "kartka.json"
    if not kf.exists():
        raise SystemExit(f"ПОМИЛКА: картки {kf} немає — новий акт додають після підтвердження власника")
    k = json.loads(kf.read_text(encoding="utf-8"))
    if not a.nreg.startswith("vrp_"):
        raise SystemExit("ПОМИЛКА: лише акти ВРП поза zakon.rada.gov.ua (номер починається з vrp_)")
    if not re.fullmatch(r"\d{8}", a.ed):
        raise SystemExit(f"ПОМИЛКА: --ed {a.ed} — потрібно РРРРММДД")
    data_s = datetime.datetime.strptime(a.ed, "%Y%m%d").strftime("%d.%m.%Y")
    naiavni = [r["ed"] for r in k["redaktsii"]]
    if a.ed not in naiavni and naiavni and a.ed < max(naiavni):
        raise SystemExit(f"ПОМИЛКА: редакція {a.ed} раніша за наявну {max(naiavni)}")
    t, ind = tekst_z_pdf(a.pdf)
    url = a.url or k["dzherelo"]
    shapka = (f"# {k['nazva']} | редакція від {data_s} | актуалізований текст (сайт ВРП), останні зміни — {a.pidstava}\n"
              f"# Підстава: {a.pidstava}\n"
              f"# Джерело: {url} (сайт Вищої ради правосуддя; на zakon.rada.gov.ua акта немає)\n")
    vmist = (shapka + "\n" + t + "\n").encode("utf-8")
    # сховище лише дописує рядки: щоб рядки заміненої редакції не лишалися в abzatsy.txt, акт записується заново
    vsi = {e: SK.chytaty(d, e) for e in naiavni if e != a.ed}
    if any(v is None for v in vsi.values()):
        raise SystemExit("ПОМИЛКА: текст наявної редакції не прочитано — нічого не змінено")
    # 1.0.1: новий вміст спершу повністю в тимчасовій теці — збій під час запису не лишає акт без текстів
    with tempfile.TemporaryDirectory(dir=d.parent, prefix=".pdf_vrp_") as tmp:
        nova = Path(tmp) / d.name
        for e, v in sorted({**vsi, a.ed: vmist}.items()):
            SK.zapysaty(nova, e, v)
        for f in ("abzatsy.txt", "sklad.json"):
            os.replace(nova / f, d / f)
    sha = hashlib.sha256(S.split_text_file(vmist.decode("utf-8"))[1].encode("utf-8")).hexdigest()
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    zapys = {"ed": a.ed, "data": data_s, "umovna": False, "data_na_saiti": data_s,
             "opys": f"Актуалізований текст ВРП, останні зміни — {a.pidstava}", "pidstava": [a.pidstava],
             "tekst": True, "bez_posylannia": True, "sha256": sha}
    k["redaktsii"] = sorted([r for r in k["redaktsii"] if r["ed"] != a.ed] + [zapys], key=lambda r: r["ed"])
    k["dzherelo"], k["perevireno"] = url, now
    pdf_sha = hashlib.sha256(Path(a.pdf).read_bytes()).hexdigest()
    k["ruchna_perevirka"] = dict(k.get("ruchna_perevirka") or {}, data=now, pdf_sha256=pdf_sha,
                                 sposib="PDF актуалізованого тексту зі сторінки «Локальні нормативні акти ВРП» сайту ВРП, "
                                        "завантажено в браузері власника (Chrome); текст — pdf_vrp.py, звірено з текстовим шаром PDF",
                                 rezultat=f"текст станом на {data_s}; верхніх індексів відновлено: {len(ind)}")
    nova_kf = kf.with_name("kartka.json.tmp")
    nova_kf.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(nova_kf, kf)
    print(f"{a.nreg}: редакцію {a.ed} {'замінено' if a.ed in naiavni else 'додано'}; абзаців {len(t.splitlines())}, "
          f"індексів {len(ind)}, sha256 {sha[:12]}…, PDF {pdf_sha[:12]}…")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PDF акта ВРП → текст архіву")
    sub = ap.add_subparsers(dest="kom", required=True)
    for n in ("indeksy", "tekst", "onovyty"):
        p = sub.add_parser(n)
        p.add_argument("pdf")
        if n == "onovyty":
            p.add_argument("--nreg", required=True)
            p.add_argument("--ed", required=True)
            p.add_argument("--pidstava", required=True)
            p.add_argument("--url")
            p.add_argument("--korin", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args(argv)
    if a.kom == "onovyty":
        return onovyty(a)
    t, ind = tekst_z_pdf(a.pdf)
    print("\n".join(ind) if a.kom == "indeksy" else t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
