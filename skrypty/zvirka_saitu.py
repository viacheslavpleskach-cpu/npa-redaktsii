#!/usr/bin/env python3
"""zvirka_saitu.py — постатейна звірка тексту редакції з архіву зі сторінкою zakon.rada.gov.ua у браузері.

Автор: В'ячеслав Плескач. 15.12.2026; 1.0.1 — рядок статті з розміткою «/*» (3668-17).

Навіщо. Сторінки zakon.rada.gov.ua скриптами не завантажуються (robots.txt), тож звірку тексту архіву із сайтом
робить Claude у браузері власника (Claude in Chrome), разово відкривши сторінку редакції. Сторінка великого акта —
мільйони символів, а відповідь браузерного інструмента обрізається приблизно на 1 000 символах, тому порівнюються
хеші статей (FNV-1a 32 біти над нормалізованим текстом): скрипт готує фрагмент JavaScript із хешами архіву, на
сторінці фрагмент рахує ті самі хеші й повертає короткий підсумок (скільки статей збіглося, перелік розбіжних).
Звірка записується в dani/zvirka_saitu.json разом із хешами статей, що збіглися із сайтом, — пізніше новий текст тієї
самої редакції (наприклад, після заміни на NAS) можна перевірити без браузера командою perevirka.

Нормалізація (однакова в Python і JS): апострофи, лапки, тире; пробіли; «/* */», «|», межі «/-…-/»; номери актів у
посиланнях «( 254к/96-ВР )», «(4038-12)»; примітки у фігурних дужках; далі всі пробіли прибрано. Верхній індекс на
сайті перетворюється на «-N» (так його записує архів: «15-1»). «Строгий» хеш — з індексами; «без індексів» — дефіс
після цифри чи римського числа прибрано (щоб відрізнити втрату індексів від розбіжності змісту).

Порядок (команди — python3 -I <шлях>/skrypty/zvirka_saitu.py …; NREG — номер на сайті, ED — РРРРММДД):
  1. skrypt NREG ED [--tekst ФАЙЛ] [--vyhid ФАЙЛ.js] — фрагмент JS. Відкрити https://zakon.rada.gov.ua/laws/show/NREG/edED
     (постанови — /rada/show/…), виконати фрагмент на сторінці, відповідь (рядок JSON) зберегти у файл.
  2. zapysaty NREG ED ВІДПОВІДЬ.json [--tekst ФАЙЛ] [--prymitka ТЕКСТ] — підсумок і запис у dani/zvirka_saitu.json;
     відповідь з іншою редакцією («Редакція від …» не та) не записується.
  3. Для статті з розбіжністю змісту: sehmenty NREG ED СТАТТЯ → на сторінці → «zsuv» (перший розбіжний фрагмент
     500 символів); fragment NREG ED СТАТТЯ ЗСУВ [--dovzhyna 60] → на сторінці → rozkod NREG ED СТАТТЯ ВІДПОВІДЬ.json —
     архів і сайт поруч, перший різний символ з кодом.
  perevirka NREG ED [--tekst ФАЙЛ] — без браузера: той самий текст, що звірявся (SHA-256), або які статті змінилися.

--tekst — інший текст тієї самої редакції (напр. відновлений за HTML API до запису в архів); без нього — файл
текст редакції з архіву (txt чи абзаци — через skhovyshche.py).

Умовні редакції (3000xxxx, з 1.3): на сторінці замість дати — «Редакція від ??.??.????», тож редакція підтверджується
адресою сторінки (…/edED) і підставою з картки акта. Звірка охоплює й те, чого немає в хешах статей: шапку з переліком змін
і примітки у фігурних дужках (поля «pn», «px» відповіді; «0» — текст до першої статті або весь документ без статей).

Мережі скрипт не використовує. Для записаних у dani/zvirka_saitu.json звірок діють правила надсилання даних
скіла «npa-redaktsii».
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
from urllib.parse import unquote

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSIIA = "1.3"
SEHMENT = 500
ZAPYS = os.path.join("dani", "zvirka_saitu.json")

_TIGHT = re.compile(r"\(\s?\d{2,5}[а-яіїєґ]?(?:/\d{2}-(?:ВР|вр)|-\d{2})\s?\)")
# 1.0.1: у TXT API рядок статті може починатися з розмітки «/*» («/*Стаття 2.» у 3668-17) — на сайті її немає
_ART = re.compile(r"^\s*(?:/\*\s*)?Стаття (\d+(?:-\d+)*)\.")


# 1.2: слово-заголовок великими літерами («РОЗДІЛ VIII» у TXT API, «Розділ VIII» на сайті — 4061-17, ст. 62)
# порівнюється без регістру. Записи звірок версій до 1.2 перевіряються старою нормалізацією (без цього правила).
_ZAHOLOVOK_RE = re.compile(r"(?<![А-ЯІЇЄҐA-Zа-яіїєґ'])(РОЗДІЛ|ПІДРОЗДІЛ|ГЛАВА|ЧАСТИНА|КНИГА|ПАРАГРАФ)(?![А-ЯІЇЄҐA-Zа-яіїєґ'])")


def norm(s: str, reiestr: bool = True, prymitky: bool = False) -> str:
    """prymitky=True (1.3) — примітки у фігурних дужках залишаються."""
    if reiestr:
        s = _ZAHOLOVOK_RE.sub(lambda m: m.group(1)[0] + m.group(1)[1:].lower(), s)
    s = re.sub(r"[’ʼ`´']", "'", s)
    s = re.sub(r'[«»“”„"]', '"', s)
    s = re.sub(r"[–—−‑]", "-", s)
    s = re.sub(r"\s+", " ", s).replace("/*", "").replace("*/", "").replace("|", "")
    s = re.sub(r"(?<!\d)/-|-/(?!\d)", " ", s)
    s = re.sub(r"\( [^()\s]*\d[^()\s]* \)", "", s)
    s = _TIGHT.sub("", s)
    while not prymitky:
        p, s = s, re.sub(r"\{[^{}]*\}", "", s)
        if p == s:
            break
    return re.sub(r"\s+", "", s)


def loose(s: str) -> str:
    return re.sub(r"(?<=[\dIVXLC])-(?=\d)", "", s)


def fnv(s: str) -> str:
    h = 0x811C9DC5
    b = s.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return format(h, "08x")


def statti(text: str) -> list[tuple[str, str]]:
    out, cur, buf = [], None, []
    for ln in text.split("\n"):
        m = _ART.match(ln)
        if m:
            if cur:
                out.append((cur, "\n".join(buf)))
            cur, buf = m.group(1), [ln]
        elif cur:
            buf.append(ln)
    if cur:
        out.append((cur, "\n".join(buf)))
    return out


def chastyny(text: str) -> list[tuple[str, str]]:
    """1.3: увесь текст частинами: «0» — до першої статті, далі статті."""
    L = text.split("\n")
    k = next((i for i, ln in enumerate(L) if _ART.match(ln)), len(L))
    return [("0", "\n".join(L[:k]))] + statti("\n".join(L[k:]))


def tilo(text: str) -> str:
    """Тіло текстового файла архіву (без шапки «# …»)."""
    if text.startswith("#"):
        parts = text.split("\n\n", 1)
        return parts[1] if len(parts) == 2 else ""
    return text


def slug(nreg: str) -> str:
    return nreg.replace("/", "_")


def _skhovyshche():
    import importlib.util
    spec = importlib.util.spec_from_file_location("skhovyshche", os.path.join(os.path.dirname(os.path.abspath(__file__)), "skhovyshche.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tekst_redaktsii(nreg: str, ed: str, fail: str | None) -> tuple[str, str]:
    if fail:
        if not os.path.exists(fail):
            sys.exit(f"Немає файла {fail}")
        with open(fail, encoding="utf-8") as f:
            return tilo(f.read()), fail
    # 1.1: тексти архіву — через skhovyshche.py (txt або абзаци)
    from pathlib import Path
    skh = _skhovyshche()
    d = Path(KORIN) / "akty" / slug(nreg)
    data = skh.chytaty(d, ed)
    if data is None:
        sys.exit(f"Тексту {nreg} ed{ed} в архіві немає ({skh.tekst_path(d, ed)})")
    return tilo(data.decode("utf-8")), str(skh.tekst_path(d, ed))


def kheshi(body: str, reiestr: bool = True) -> list[list[str]]:
    return [[l, fnv(norm(v, reiestr)), fnv(loose(norm(v, reiestr)))] for l, v in statti(body)]


def kheshi_povni(body: str) -> list[list[str]]:
    """1.3: хеші частин разом із примітками (без верхніх індексів не порівнюються — для цього є хеші статей)."""
    return [[l, fnv(norm(v, prymitky=True))] for l, v in chastyny(body)]


def _stara_normalizatsiia(z: dict) -> bool:
    """Запис звірки зроблено версією до 1.2 — її хеші пораховано без правила регістру заголовків."""
    m = re.search(r"(\d+)\.(\d+)", z.get("instrument", ""))
    return bool(m) and (int(m.group(1)), int(m.group(2))) < (1, 2)


def data_red(ed: str) -> str:
    return f"{ed[6:8]}.{ed[4:6]}.{ed[0:4]}" if re.fullmatch(r"\d{8}", ed) else ed


# ---------------------------------------------------------------- JavaScript (та сама нормалізація)
JS_CORE = r"""
for(let i=0;i<60&&!(document.readyState==='complete'&&document.querySelector('#Text'));i++) await new Promise(r=>setTimeout(r,500));
const T=document.querySelector('#Text'); if(!T) throw new Error('на сторінці немає #Text');
const C=T.cloneNode(true);
const orig=[...T.querySelectorAll('span,sup')], cl=[...C.querySelectorAll('span,sup')];
let nsup=0;
orig.forEach((e,i)=>{ if(e.tagName==='SUP'||getComputedStyle(e).verticalAlign==='super'){ const c=cl[i]; const tx=c.textContent; if(/^\d/.test(tx)){c.textContent='-'+tx; nsup++;} } });
document.body.appendChild(C); C.style.position='absolute'; C.style.left='-99999px';
const t=C.innerText; C.remove();
function norm(s,prym){s=s.replace(/(?<![А-ЯІЇЄҐA-Zа-яіїєґ'])(РОЗДІЛ|ПІДРОЗДІЛ|ГЛАВА|ЧАСТИНА|КНИГА|ПАРАГРАФ)(?![А-ЯІЇЄҐA-Zа-яіїєґ'])/g,w=>w[0]+w.slice(1).toLowerCase());s=s.replace(/[’ʼ`´']/g,"'").replace(/[«»“”„"]/g,'"').replace(/[–—−‑]/g,'-');s=s.replace(/\s+/g,' ').split('/*').join('').split('*/').join('').split('|').join('');s=s.replace(/(?<!\d)\/-|-\/(?!\d)/g,' ');s=s.replace(/\( [^()\s]*\d[^()\s]* \)/g,'');s=s.replace(/\(\s?\d{2,5}[а-яіїєґ]?(?:\/\d{2}-(?:ВР|вр)|-\d{2})\s?\)/g,'');let p=prym?s:null;while(s!==p){p=s;s=s.replace(/\{[^{}]*\}/g,'');}return s.replace(/\s+/g,'');}
function loose(s){return s.replace(/(?<=[\dIVXLC])-(?=\d)/g,'');}
function fnv(s){let h=0x811c9dc5;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,0x01000193)>>>0;}return h.toString(16).padStart(8,'0');}
const ART=[],POV=[];{let cur=null,buf=[],sh=[];for(const ln of t.split('\n')){const m=ln.match(/^\s*Стаття (\d+(?:-\d+)*)\./);if(m){if(cur)ART.push([cur,buf.join('\n')]);cur=m[1];buf=[ln];}else if(cur)buf.push(ln);else sh.push(ln);}if(cur)ART.push([cur,buf.join('\n')]);POV.push(['0',sh.join('\n')],...ART);}
const RED=(document.body.innerText.match(/Редакція від[^\n]{0,60}/)||[''])[0];
"""

JS_STATTI = r"""
const E=__E__, P=__P__;
return (()=>{const S=ART.map(([l,v])=>{const n=norm(v);return [l,fnv(n),fnv(loose(n))];});
let s=0,lo=0;const x=[];const N=Math.max(S.length,E.length);
for(let i=0;i<N;i++){const a=S[i],e=E[i];if(a&&e&&a[0]===e[0]&&a[1]===e[1]){s++;lo++;continue;}
const L=(a&&e&&a[2]===e[2])?1:0;lo+=L;x.push(i+'|'+(e?e[0]:'-')+'|'+(a?a[0]:'-')+'|'+L);}
const y=[];for(let i=0;i<Math.max(POV.length,P.length);i++){const a=POV[i],e=P[i];if(!(a&&e&&a[0]===e[0]&&fnv(norm(a[1],true))===e[1]))y.push((e?e[0]:'-')+'|'+(a?a[0]:'-'));}
return JSON.stringify({red:RED,u:location.pathname,d:t.length,sup:nsup,n:S.length,s,l:lo,xn:x.length,x:x.slice(0,25),pn:y.length,px:y.slice(0,25)});})()
"""

JS_SEHMENTY = r"""
const L=__L__, H=__H__, SEG=__SEG__;
return (()=>{const a=ART.find(x=>x[0]===L);if(!a)return JSON.stringify({red:RED,u:location.pathname,pomylka:'статті '+L+' на сторінці немає'});
const n=norm(a[1]);let z=-1;for(let k=0;k<H.length;k++){if(fnv(n.slice(k*SEG,(k+1)*SEG))!==H[k]){z=k*SEG;break;}}
if(z<0&&n.length>H.length*SEG)z=H.length*SEG;
return JSON.stringify({red:RED,u:location.pathname,stattia:L,dovzhyna:n.length,zsuv:z});})()
"""

JS_FRAGMENT = r"""
const L=__L__, Z=__Z__, D=__D__;
return (()=>{const a=ART.find(x=>x[0]===L);if(!a)return JSON.stringify({red:RED,u:location.pathname,pomylka:'статті '+L+' на сторінці немає'});
const n=norm(a[1]);return JSON.stringify({red:RED,u:location.pathname,stattia:L,zsuv:Z,kody:[...n.slice(Z,Z+D)].map(c=>c.codePointAt(0).toString(36)).join('.')});})()
"""


def _obhortka(js: str) -> str:
    # в окремій функції — щоб повторний запуск на тій самій сторінці не давав «already declared»;
    # результат — рядок JSON до ~900 символів (довшу відповідь браузерний інструмент обрізає)
    return "await (async()=>{\n" + js.strip() + "\n})()"


def js_statti(body: str) -> str:
    def j(x) -> str:
        return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    return _obhortka(JS_CORE + JS_STATTI.replace("__E__", j(kheshi(body))).replace("__P__", j(kheshi_povni(body))))


def sehmenty(text_norm: str) -> list[str]:
    return [fnv(text_norm[k:k + SEHMENT]) for k in range(0, len(text_norm), SEHMENT)]


def js_sehmenty(body: str, stattia: str) -> str:
    tn = dict((l, norm(v)) for l, v in statti(body)).get(stattia)
    if tn is None:
        sys.exit(f"статті {stattia} в архіві немає")
    return _obhortka(JS_CORE + JS_SEHMENTY.replace("__L__", json.dumps(stattia, ensure_ascii=False))
                     .replace("__H__", json.dumps(sehmenty(tn))).replace("__SEG__", str(SEHMENT)))


def js_fragment(stattia: str, zsuv: int, dovzhyna: int) -> str:
    return _obhortka(JS_CORE + JS_FRAGMENT.replace("__L__", json.dumps(stattia, ensure_ascii=False))
                     .replace("__Z__", str(int(zsuv))).replace("__D__", str(int(dovzhyna))))


# ---------------------------------------------------------------- запис і повторна перевірка
def rozbir(x: str) -> dict:
    i, a, s, lo = x.split("|")
    vyd = "немає на сайті" if s == "-" else "немає в архіві" if a == "-" else \
          "лише верхні індекси" if lo == "1" else "зміст"
    return {"i": int(i), "arkhiv": None if a == "-" else a, "sait": None if s == "-" else s, "vyd": vyd}


def umovna(ed: str) -> bool:
    return ed.startswith("3000")


def pidstavy(nreg: str, ed: str) -> list[str]:
    """Підстави редакції з картки акта (порожньо — картки чи редакції немає)."""
    try:
        with open(os.path.join(KORIN, "akty", slug(nreg), "kartka.json"), encoding="utf-8") as f:
            return next((r.get("pidstava") or [] for r in json.load(f).get("redaktsii", []) if r.get("ed") == ed), [])
    except (OSError, ValueError):
        return []


def ne_ta_umovna(res: dict, nreg: str, ed: str, pidst: list[str]) -> str:
    """1.3: чому відповідь не є сторінкою умовної редакції ed ('' — це вона). Дати на сторінці немає, а номери
    3000xxxx мають усі умовні редакції акта, тож потрібні і адреса, і підстава."""
    red = res.get("red") or ""
    if "??.??.????" not in red:
        return f"Сторінка показує «{red}», а не умовну редакцію («??.??.????»)"
    shliakh = unquote(str(res.get("u") or "")).rstrip("/")
    if not re.search(rf"/show/{re.escape(nreg)}/ed{re.escape(ed)}$", shliakh, re.I):
        return f"Адреса сторінки «{shliakh or '—'}», а очікувалася …/show/{nreg}/ed{ed}"
    if not pidst:
        return f"У картці {nreg} немає підстави редакції {ed}: підтвердити, що це та сама умовна редакція, нічим"
    bez = [p for p in pidst if p not in red]
    return f"Сторінка показує «{red}», а підстава редакції {ed} за карткою — {', '.join(pidst)}" if bez else ""


def zapys_load(root: str) -> dict:
    p = os.path.join(root, ZAPYS)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def zapys_save(root: str, data: dict) -> None:
    p = os.path.join(root, ZAPYS)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, p)


def perevirka_offline(body: str, z: dict) -> dict:
    """Текст проти статей, що під час звірки збіглися із сайтом (їхні хеші = хеші сайту)."""
    zb = z.get("zbih", {})
    cur = {l: s for l, s, _lo in kheshi(body, reiestr=not _stara_normalizatsiia(z))}
    tak = [l for l, h in zb.items() if cur.get(l) == h]
    ni = [l for l, h in zb.items() if cur.get(l) != h]
    nevidomo = [l for l in cur if l not in zb]
    return {"zbih": tak, "zminylys": ni, "ne_zbihalysia_pid_chas_zvirky": nevidomo}


def main(argv=None) -> int:
    global KORIN
    ap = argparse.ArgumentParser(description="Постатейна звірка редакції з архіву зі сторінкою zakon.rada.gov.ua")
    ap.add_argument("--root", default=KORIN, help="корінь архіву (типово — тека над skrypty/)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("skrypt"); p.add_argument("nreg"); p.add_argument("ed")
    p.add_argument("--tekst"); p.add_argument("--vyhid")
    p = sub.add_parser("zapysaty"); p.add_argument("nreg"); p.add_argument("ed"); p.add_argument("rezultat")
    p.add_argument("--tekst"); p.add_argument("--prymitka", default="")
    p = sub.add_parser("perevirka"); p.add_argument("nreg"); p.add_argument("ed"); p.add_argument("--tekst")
    p = sub.add_parser("sehmenty"); p.add_argument("nreg"); p.add_argument("ed"); p.add_argument("stattia")
    p.add_argument("--tekst")
    p = sub.add_parser("fragment"); p.add_argument("nreg"); p.add_argument("ed"); p.add_argument("stattia")
    p.add_argument("zsuv", type=int); p.add_argument("--dovzhyna", type=int, default=60)
    p = sub.add_parser("rozkod"); p.add_argument("nreg"); p.add_argument("ed"); p.add_argument("stattia")
    p.add_argument("rezultat"); p.add_argument("--tekst")
    a = ap.parse_args(argv)
    KORIN = os.path.abspath(a.root)
    url = f"https://zakon.rada.gov.ua/laws/show/{a.nreg}/ed{a.ed}"

    def vyvid(js: str, opys: str) -> None:
        if getattr(a, "vyhid", None):
            with open(a.vyhid, "w", encoding="utf-8") as f:
                f.write(js)
            print(f"{opys} — {a.vyhid} ({len(js)} символів)")
        else:
            print(js)

    def rez(path: str) -> dict:
        with open(path, encoding="utf-8") as f:
            raw = f.read().strip()
        res = json.loads(raw)
        if isinstance(res, str):          # браузер повертає рядок JSON
            res = json.loads(res)
        if umovna(a.ed):
            problema = ne_ta_umovna(res, a.nreg, a.ed, pidstavy(a.nreg, a.ed))
            if problema:
                sys.exit(problema + " — результат не використано")
            if res.get("pomylka"):
                sys.exit(res["pomylka"])
            return res
        want = data_red(a.ed)
        if want not in (res.get("red") or ""):
            sys.exit(f"Сторінка показує «{res.get('red')}», а не редакцію від {want}: сайт мовчки показав іншу "
                     "редакцію — результат не використано")
        if res.get("pomylka"):
            sys.exit(res["pomylka"])
        return res

    if a.cmd == "fragment":
        print(js_fragment(a.stattia, a.zsuv, a.dovzhyna))
        return 0

    body, path = tekst_redaktsii(a.nreg, a.ed, a.tekst)

    if a.cmd == "skrypt":
        vyvid(js_statti(body), f"Фрагмент JS: {len(statti(body))} статей з {path}")
        print(f"Відкрити {url} (постанови — /rada/show/…), перевірити рядок «Редакція від {'??.??.????, підстава - ' + ', '.join(pidstavy(a.nreg, a.ed)) if umovna(a.ed) else data_red(a.ed)}», виконати "
              "фрагмент на сторінці, відповідь зберегти у файл і передати команді zapysaty.", file=sys.stderr)
        return 0

    if a.cmd == "sehmenty":
        print(js_sehmenty(body, a.stattia))
        return 0

    if a.cmd == "rozkod":
        res = rez(a.rezultat)
        if "kody" in res:
            sait = "".join(chr(int(c, 36)) for c in res["kody"].split(".") if c)
            z = int(res["zsuv"])
        else:
            sys.exit("це не відповідь фрагмента (немає «kody»)")
        tn = dict((l, norm(v)) for l, v in statti(body)).get(a.stattia)
        if tn is None:
            sys.exit(f"статті {a.stattia} в архіві немає")
        arkh = tn[z:z + len(sait)]
        print(f"стаття {a.stattia}, від символу {z} нормалізованого тексту (без пробілів і приміток):")
        print(f"  архів: {arkh}\n  сайт:  {sait}")
        k = next((i for i, (x, y) in enumerate(zip(arkh, sait)) if x != y), None)
        if k is None and len(arkh) == len(sait):
            print("  збігаються")
        elif k is None:
            print("  один текст коротший")
        else:
            print(f"  перша різниця — символ {z + k}: архів «{arkh[k]}» (U+{ord(arkh[k]):04X}), "
                  f"сайт «{sait[k]}» (U+{ord(sait[k]):04X})")
        return 0

    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()

    if a.cmd == "perevirka":
        z = zapys_load(KORIN).get(a.nreg, {}).get(a.ed)
        if not z:
            sys.exit(f"Звірки {a.nreg} ed{a.ed} у {ZAPYS} немає — спершу skrypt / zapysaty")
        print(f"Звірка від {z['data']} ({z['red']}): збіглися строго {z['zbih_strohyi']} з {z['statei_sait']} статей")
        if sha == z["tekst_sha256"]:
            print(f"{path}: той самий текст, що звірявся (SHA-256 збігається)")
            return 0 if z["zbih_strohyi"] == z["statei_sait"] == z.get("statei_arkhiv", z["statei_sait"]) else 1
        r = perevirka_offline(body, z)
        print(f"{path}: текст інший, ніж під час звірки. Статей, що й далі збігаються із сайтом: {len(r['zbih'])}; "
              f"змінилися після звірки: {len(r['zminylys'])} {r['zminylys'][:15]}; "
              f"не збігалися із сайтом і під час звірки (чи нові): {len(r['ne_zbihalysia_pid_chas_zvirky'])} "
              f"{r['ne_zbihalysia_pid_chas_zvirky'][:15]}")
        return 0 if not r["zminylys"] and not r["ne_zbihalysia_pid_chas_zvirky"] else 1

    # zapysaty
    res = rez(a.rezultat)
    arkh = kheshi(body)
    rozb = [rozbir(x) for x in res.get("x", [])]
    bad = {x["i"] for x in rozb}
    # перелік розбіжних обрізано (понад 25) — які саме статті збіглися, невідомо: хеші збігу не зберігаються
    zbih = {} if res.get("xn", 0) > len(rozb) else {arkh[i][0]: arkh[i][1] for i in range(len(arkh)) if i not in bad}
    print(f"{a.nreg} ed{a.ed} ({res['red']}): статей в архіві {len(arkh)}, на сайті {res['n']}; "
          f"збіг строго (з індексами) {res['s']}, без індексів {res['l']}; розбіжних {res.get('xn', 0)}")
    for x in rozb:
        print(f"  [{x['i']}] архів {x['arkhiv']} / сайт {x['sait']}: {x['vyd']}")
    if res.get("xn", 0) > len(rozb):
        print(f"  … показано {len(rozb)} з {res['xn']}")
    if any(x["vyd"] == "зміст" for x in rozb):
        print("Місце розбіжності в статті: sehmenty NREG ED СТАТТЯ → на сторінці → зсув; fragment … ЗСУВ → rozkod")
    povni = {}
    if "pn" in res:
        povni = {"chastyn": len(kheshi_povni(body)), "rozbizhnykh": res["pn"], "rozbizhni": res.get("px", [])}
        print("Шапка й примітки: " + ("збігаються" if not res["pn"] else
              f"розбіжних частин {res['pn']} (архів|сайт; «0» — до першої статті): " + ", ".join(res.get("px", []))))
    data = zapys_load(KORIN)
    data.setdefault(a.nreg, {})[a.ed] = {
        "data": dt.date.today().isoformat(), "red": res.get("red", ""), "url": url,
        "instrument": f"zvirka_saitu {VERSIIA}", "tekst_sha256": sha,
        "tekst": "архів" if not a.tekst else "інший файл тієї самої редакції (не з архіву)",
        "statei_arkhiv": len(arkh), "statei_sait": res["n"], "zbih_strohyi": res["s"], "zbih_bez_indeksiv": res["l"],
        "rozbizhni": [{k: v for k, v in x.items() if k != "i"} for x in rozb], "rozbizhnykh": res.get("xn", 0),
        **({"shapka_i_prymitky": povni} if povni else {}),
        "prymitka": a.prymitka, "zbih": zbih}
    zapys_save(KORIN, data)
    print(f"Записано: {ZAPYS} → {a.nreg} / {a.ed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
