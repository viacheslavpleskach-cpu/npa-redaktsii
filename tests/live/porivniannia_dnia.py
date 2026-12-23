#!/usr/bin/env python3
"""Постатейне порівняння текстів дня NAS з архівом перед імпортом (крок 4 щотижневого надсилання НПА).

Автор: В'ячеслав Плескач. З 23.12.2026 (до того — разові скрипти в кожному запуску завдання). Без мережі; нічого не змінює.

Запуск (з іншої теки; корінь архіву — тека над tests/, тексти дня ще НЕ імпортовано):
  python3 -I <архів>/tests/live/porivniannia_dnia.py <тека дня npa-vkhid/dni/<день>> [--json out.json] [--prykladiv 3]

Для кожного тексту akty/*/red/*.txt з manifest.json дня старий текст береться з архіву (skhovyshche.chytaty), новий —
з <тека дня>/zmineni. Нормалізація (як у промті завдання): апострофи, лапки, тире, пробіли; без позначок /* */ і /-…-/,
без поля пошуку сайту «× Знайти: … Пошук закрити». Статті — за заголовками «Стаття N.» на початку рядка, текст статті —
до наступного заголовка, остання поява номера (у старих текстах зміст на початку дублює заголовки); текст до першої
статті — окремий блок «преамбула». Пари статей: спершу той самий номер, решта — за номером без дефіса індексу
(«1041» у старому = «104-1» у новому), лише якщо такий номер один з кожного боку (у ПК є і ст. 14-1, і ст. 141).
Якщо старий заголовок без індексу збігається з іншою статтею («Стаття 191.» — і ст. 19-1, і ст. 191 ПК), таку статтю
названо окремо як неоднозначну і не порівнюють (на підсумок не впливає).

Підсумок кожного тексту:
  новий       — старого тексту в архіві немає (дозавантаження);
  збіг        — після нормалізації тексти однакові;
  технічна    — різниця лише у відновлених верхніх індексах (дефіс перед цифрою: «1041» → «104-1», «XVIII1» → «XVIII-1»,
                «1)» → «-1)», «1Для» → «-1Для») і знаках, які TXT API передає іншими літерами (∑/Σ замість «е»/«S»,
                × замість «ґ»); пари номерів «1041→104-1» — серед технічних;
  ЗМІСТОВНА   — інші відмінності в статтях (для акта без статей — у тексті) або різні множини статей: статті й короткі
                приклади «було → стало»;
  ПОРОЖНІЙ    — новий текст порожній.
Відмінності тексту до першої статті (перелік законів про зміни, шапка сайту в старих текстах) показано окремо рядком
«до першої статті» і на підсумок не впливають; шапку файла архіву («# …») не порівнюють.
Поруч — відомості картки дня (text_source, api_text_fix, pryiniato_vlasnykom), щоб відрізнити прийняте власником.
Код виходу: 0 — змістовних відмінностей, різних множин статей і порожніх текстів немає; 1 — є (назвати у звіті);
2 — помилка запуску (немає manifest.json, тека дня неповна тощо).
"""
import argparse
import difflib
import importlib.util
import json
import re
import sys
from pathlib import Path

KORIN = Path(__file__).resolve().parents[2]

POSHUK_SAITU = re.compile(r"×\s*Знайти:.*?Пошук\s*закрити", re.S)
ZAHOLOVOK = re.compile(r"^[ \t]*Стаття\s+(\d+(?:[-–]\d+)*)\s*\.", re.M)
# Дозволені заміни символів у тексті з HTML API (старий → новий і навпаки).
SYMVOLY = {frozenset(p) for p in (("е", "∑"), ("S", "Σ"), ("е", "Σ"), ("S", "∑"), ("ґ", "×"))}


def zavantazhyty_skhovyshche():
    spec = importlib.util.spec_from_file_location("skhovyshche", KORIN / "skrypty" / "skhovyshche.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def norm(s: str) -> str:
    rr = s.splitlines()
    while rr and (rr[0].startswith("#") or not rr[0].strip()):   # шапка файла архіву («# …»: назва, SHA-256, джерело)
        rr.pop(0)
    s = "\n".join(rr)
    s = POSHUK_SAITU.sub(" ", s)
    s = s.replace("/*", " ").replace("*/", " ").replace("/-", " ").replace("-/", " ")
    s = re.sub(r"[’ʼ'`ʹ′]", "'", s)
    s = re.sub(r"[«»“”„\"]", '"', s)
    s = re.sub(r"[–—−‑]", "-", s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"\{\s+", "{", re.sub(r"\s+\}", "}", s))
    return "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in s.splitlines() if l.strip())


def bez_indeksiv(s: str) -> str:
    """Номер без дефіса верхнього індексу: «104-1» → «1041», «XVIII-1» → «XVIII1», «-1)» → «1)»."""
    s = re.sub(r"(?<=[\dIVXLCА-Яа-яІЇЄҐіїєґA-Za-z])-(?=\d)", "", s)
    return re.sub(r"(?:(?<=\s)|^)-(?=\d+[)А-Яа-яІЇЄҐіїєґA-Za-z])", "", s, flags=re.M)


def statti(t: str) -> dict:
    """{номер: текст статті}; «преамбула» — текст до першої статті; повторний номер — остання поява."""
    ms = list(ZAHOLOVOK.finditer(t))
    d = {"преамбула": t[:ms[0].start()] if ms else t}
    for i, m in enumerate(ms):
        kin = ms[i + 1].start() if i + 1 < len(ms) else len(t)
        d[m.group(1).replace("–", "-")] = t[m.start():kin]
    return d


def tekhnichna_para(a: str, b: str) -> bool:
    """Два слова відрізняються лише індексом чи дозволеним символом."""
    a, b = bez_indeksiv(a), bez_indeksiv(b)
    if a == b:
        return True
    if len(a) != len(b):
        return False
    return all(x == y or frozenset((x, y)) in SYMVOLY for x, y in zip(a, b))


def rizni_slova(a: str, b: str, prykladiv: int):
    """(технічна?, приклади змістовних відмінностей) для двох нормалізованих блоків тексту."""
    ra, rb = a.split("\n"), b.split("\n")
    zmist = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ra, rb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        sa, sb = " ".join(ra[i1:i2]).split(), " ".join(rb[j1:j2]).split()
        for op2, k1, k2, l1, l2 in difflib.SequenceMatcher(None, sa, sb, autojunk=False).get_opcodes():
            if op2 == "equal":
                continue
            if op2 == "replace" and k2 - k1 == l2 - l1 and all(tekhnichna_para(x, y) for x, y in zip(sa[k1:k2], sb[l1:l2])):
                continue
            if op2 == "replace" and bez_indeksiv(" ".join(sa[k1:k2])) == bez_indeksiv(" ".join(sb[l1:l2])):
                continue
            if len(zmist) < prykladiv:
                zmist.append(f"[{' '.join(sa[max(0, k1 - 3):k2])[:160]}] → [{' '.join(sb[max(0, l1 - 3):l2])[:160]}]")
            else:
                zmist.append(None)
    return not zmist, [z for z in zmist if z]


def porivniaty(stary: str, novyi: str, prykladiv: int = 3) -> dict:
    a, b = statti(norm(stary)), statti(norm(novyi))
    bez_statei = not ZAHOLOVOK.search(stary) and not ZAHOLOVOK.search(novyi)
    if bez_statei:
        a, b = {"преамбула": norm(stary)}, {"преамбула": norm(novyi)}
    # Пари статей: спершу той самий номер; решта — за номером без дефіса індексу («1041» у старому = «104-1» у новому),
    # лише коли такий номер один з кожного боку (у ПК є і ст. 14-1, і ст. 141 — їх не зводити).
    pary = [(k, k) for k in a if k in b]
    ra = [k for k in a if k not in b]
    rb = [k for k in b if k not in a]
    za = {}
    for k in ra:
        za.setdefault(bez_indeksiv(k), []).append(k)
    zb = {}
    for k in rb:
        zb.setdefault(bez_indeksiv(k), []).append(k)
    for kl in set(za) & set(zb):
        if len(za[kl]) == 1 and len(zb[kl]) == 1:
            pary.append((za[kl][0], zb[kl][0]))
    sparovani_a = {x for x, _ in pary}
    sparovani_b = {y for _, y in pary}
    # Старий текст з утраченими індексами: «Стаття 191.» — і ст. 19-1, і справжня ст. 191 (ПК), тож ст. 19-1 у словнику
    # старих статей не лишилося. Якщо в новому тексті є і «19-1», і «191», а в старому заголовок «191» трапляється
    # кілька разів, — це неоднозначність старого тексту, а не нова стаття (назвати окремо, на підсумок не впливає).
    stari_zaholovky = {}
    for m in ZAHOLOVOK.finditer(norm(stary)):
        stari_zaholovky[m.group(1)] = stari_zaholovky.get(m.group(1), 0) + 1
    neodnoznachni = sorted(k for k in b if k not in sparovani_b and "-" in k and bez_indeksiv(k) in b
                           and stari_zaholovky.get(bez_indeksiv(k), 0) > 1)
    rez = {"statei": max(len(b) - 1, 0), "mnozhyny": sorted([f"лише старий: {k}" for k in a if k not in sparovani_a]
                                                              + [f"лише новий: {k}" for k in b if k not in sparovani_b
                                                                 and k not in neodnoznachni]),
           "neodnoznachni": neodnoznachni, "tekhnichni": [], "zmistovni": {}, "preambula": []}
    for ka_, kb_ in sorted(pary, key=lambda x: (x[1] != "преамбула", x[1])):
        k = kb_
        if ka_ != kb_:
            rez["tekhnichni"].append(f"{ka_}→{kb_}")   # номер з відновленим індексом
        ta, tb = a[ka_], b[kb_]
        if ta == tb:
            continue
        tekhn, pryklady = rizni_slova(ta, tb, prykladiv)
        if tekhn:
            if ka_ == kb_:
                rez["tekhnichni"].append(k)
        elif k == "преамбула" and not bez_statei:
            rez["preambula"] = pryklady   # текст до першої статті: назва, перелік законів про зміни, шапка сайту
        else:
            rez["zmistovni"][k] = pryklady
    return rez


def kartka_info(kartka: dict, ed: str) -> str:
    x = next((r for r in kartka.get("redaktsii", []) if r.get("ed") == ed), None) or {}
    chastyny = []
    if x.get("text_source"):
        chastyny.append(f"джерело {x['text_source']}")
    if x.get("api_text_fix"):
        f = x["api_text_fix"]
        chastyny.append("api_text_fix" + (f" {f.get('osnova') or f.get('typ') or ''}".rstrip() if isinstance(f, dict) else ""))
    if x.get("pryiniato_vlasnykom"):
        chastyny.append("прийнято власником")
    if x.get("api_text_issue"):
        chastyny.append("позначка api_text_issue")
    return "; ".join(chastyny)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("den", help="тека дня NAS (manifest.json і zmineni/)")
    ap.add_argument("--json", help="записати результат у файл")
    ap.add_argument("--prykladiv", type=int, default=3, help="скільки прикладів змістовних відмінностей на статтю")
    a = ap.parse_args(argv)
    den = Path(a.den)
    try:
        manifest = json.loads((den / "manifest.json").read_text(encoding="utf-8"))
        skh = zavantazhyty_skhovyshche()
    except Exception as e:  # noqa: BLE001
        print(f"ПОМИЛКА ЗАПУСКУ: {type(e).__name__}: {e}")
        return 2
    zm = den / "zmineni"
    shliakhy = sorted(c["path"] for c in manifest.get("changed", [])
                      if re.fullmatch(r"akty/[^/]+/red/[^/]+\.txt", c.get("path", "")))
    pidsumok, vyhid, zvit = {}, 0, []
    for p in shliakhy:
        _, papka, _, f = p.split("/")
        ed = f[:-4]
        fn = zm / p
        if not fn.is_file():
            print(f"ПОМИЛКА ЗАПУСКУ: файла {p} з manifest немає в zmineni/")
            return 2
        novyi = fn.read_text(encoding="utf-8")
        kf = zm / "akty" / papka / "kartka.json"
        kartka = json.loads(kf.read_text(encoding="utf-8")) if kf.is_file() else {}
        info = kartka_info(kartka, ed)
        d = KORIN / "akty" / papka
        try:
            stary_b = skh.chytaty(d, ed) if d.is_dir() else None
        except Exception as e:  # noqa: BLE001 — пошкоджений старий текст: назвати, а не падати
            stary_b, info = None, (info + "; " if info else "") + f"старий текст не прочитано: {e}"
        zapys = {"akt": papka, "ed": ed, "kartka": info}
        if not novyi.strip():
            zapys["stan"] = "ПОРОЖНІЙ"
            vyhid = 1
        elif not stary_b or not stary_b.strip():
            zapys["stan"] = "новий"
        else:
            r = porivniaty(stary_b.decode("utf-8"), novyi, a.prykladiv)
            zapys.update(r)
            if r["zmistovni"] or r["mnozhyny"]:
                zapys["stan"] = "ЗМІСТОВНА"
                vyhid = 1
            elif r["tekhnichni"]:
                zapys["stan"] = "технічна"
            else:
                zapys["stan"] = "збіг"
        zvit.append(zapys)
        pidsumok[zapys["stan"]] = pidsumok.get(zapys["stan"], 0) + 1
    print(f"Порівняння дня {manifest.get('date', den.name)}: текстів {len(zvit)} — "
          + ", ".join(f"{k} {v}" for k, v in sorted(pidsumok.items())))
    novi = {}
    for z in zvit:
        if z["stan"] == "новий":
            novi.setdefault(z["akt"], []).append(z["ed"])
            continue
        ryadok = f"  {z['stan']}: {z['akt']} {z['ed']}"
        if "statei" in z:
            ryadok += f" (статей {z['statei']})"
        if z.get("tekhnichni"):
            ryadok += f"; технічні — {len(z['tekhnichni'])}: {', '.join(z['tekhnichni'][:8])}" + (" …" if len(z["tekhnichni"]) > 8 else "")
        if z.get("kartka"):
            ryadok += f" [{z['kartka']}]"
        print(ryadok)
        if z.get("preambula"):
            print("    до першої статті: " + " ; ".join(z["preambula"]))
        if z.get("neodnoznachni"):
            print("    у старому тексті номер без індексу збігається з іншою статтею (не порівнювалися): "
                  + ", ".join(z["neodnoznachni"]))
        if z.get("mnozhyny"):
            print(f"    РІЗНІ МНОЖИНИ СТАТЕЙ: {', '.join(z['mnozhyny'][:12])}")
        for st, pr in list(z.get("zmistovni", {}).items())[:20]:
            print(f"    ст. {st}: " + " ; ".join(pr))
        if len(z.get("zmistovni", {})) > 20:
            print(f"    … ще статей зі змістовними відмінностями: {len(z['zmistovni']) - 20}")
    for akt, eds in sorted(novi.items()):
        print(f"  новий: {akt} — {len(eds)} ({eds[0]}–{eds[-1]})" if len(eds) > 1 else f"  новий: {akt} {eds[0]}")
    if a.json:
        Path(a.json).write_text(json.dumps({"pidsumok": pidsumok, "teksty": zvit}, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    return vyhid


if __name__ == "__main__":
    sys.exit(main())
