#!/usr/bin/env python3
"""skhovyshche.py — сховище текстів редакцій акта: звичайні файли або абзаци.

Автор: В'ячеслав Плескач. 18.12.2026, версія 1.1 (22.12.2026 — команда dani).

Два формати теки акта `akty/<номер>/` (формат визначається за наявністю `sklad.json`):

* **txt** — `red/<ед>.txt`, по файлу на редакцію (так зберігають тексти NAS і комп'ютери пакетів);
* **абзаци** (репозиторій npa-redaktsii з 18.12.2026) —
  `abzatsy.txt`: унікальні рядки всіх текстів акта, по одному в рядку, лише дописуються
  (номер рядка від 0 = ідентифікатор абзацу; символ «\\n» усередині абзацу неможливий, «\\r» зберігається як є);
  `sklad.json`: для кожної редакції — SHA-256 повного файла (разом із шапкою «# …») і склад абзаців діапазонами
  («0-344,9001,346-799»). Відтворення побайтове: файл = абзаци складу, з'єднані «\\n».

Однакові абзаци сусідніх редакцій зберігаються один раз, тож архів займає в десятки разів менше місця
(прототип 12.12.2026: 52 акти, 2 261 МБ → 64 МБ абзаців + 17 МБ складу).

Скрипти (`npa.py`, `sync_api_v4_1.py` — читання, `zvirka_saitu.py`) звертаються до текстів лише через цей модуль:
`redaktsii()`, `chytaty()`, `tekst_path()`. Запис синхронізатора в акт у форматі абзаців заборонено: синхронізатор
працює на NAS (і на ПК) з форматом txt; у абзаци тексти переводить той, хто надсилає дані в репозиторій
(`import`), а NAS розгортає абзаци з GitHub у txt (`eksport`).

Команди (python3 -I <шлях>/skrypty/skhovyshche.py …):
  konvertuvaty <корінь> [--akt НОМЕР …]   txt → абзаци; кожну редакцію відтворено й звірено побайтово до видалення red/
  eksport <тека акта> <тека-вихід>          абзаци → red/<ед>.txt у теці-вихід (NAS)
  import <корінь> <тека з akty/…/red/*.txt> тексти дня NAS (txt) → абзаци відповідних актів репозиторію
  dani <корінь> <тека з dani/*.json>         службові файли дня NAS → dani/ репозиторію: perevirka.json і
                                             manual_only.json об'єднуються, решта копіюється побайтово
  tekst <корінь> <номер> <ед>                текст редакції у stdout (побайтово)
  perevirka <корінь> [--akt НОМЕР …]         відтворити всі редакції і звірити SHA-256 зі складом
  rozmir <корінь>                            розмір сховища за форматами
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

VERSIIA = "1.1"
POOL = "abzatsy.txt"
SKLAD = "sklad.json"


class SkhovyshcheError(Exception):
    pass


def slug(nreg: str) -> str:
    return nreg.replace("/", "_")


def akt_dir(root: Path | str, nreg: str) -> Path:
    return Path(root) / "akty" / slug(nreg)


def format_akta(d: Path) -> str:
    return "abzatsy" if (d / SKLAD).exists() else "txt"


# ---------------------------------------------------------------- діапазони
def ranges(ids: list[int]) -> str:
    out: list[str] = []
    s = p = None
    for i in ids:
        if s is None:
            s = p = i
        elif i == p + 1:
            p = i
        else:
            out.append(f"{s}-{p}" if p != s else str(s))
            s = p = i
    if s is not None:
        out.append(f"{s}-{p}" if p != s else str(s))
    return ",".join(out)


def unranges(r: str) -> list[int]:
    out: list[int] = []
    for part in r.split(",") if r else []:
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


# ---------------------------------------------------------------- читання / запис абзаців
_CACHE: dict[str, tuple[float, float, list[str], dict]] = {}


def _load(d: Path) -> tuple[list[str], dict]:
    pp, sp = d / POOL, d / SKLAD
    key = str(d.resolve())
    try:
        mt = (pp.stat().st_mtime_ns, sp.stat().st_mtime_ns)
    except FileNotFoundError:
        raise SkhovyshcheError(f"{d}: немає {POOL} чи {SKLAD}")
    c = _CACHE.get(key)
    if c and (c[0], c[1]) == mt:
        return c[2], c[3]
    lines = pp.read_bytes().decode("utf-8").split("\n")
    sklad = json.loads(sp.read_text(encoding="utf-8"))
    _CACHE[key] = (mt[0], mt[1], lines, sklad)
    return lines, sklad


def _dump_sklad(sklad: dict) -> str:
    # одна редакція — один рядок: зміни видно в diff
    items = [json.dumps(k, ensure_ascii=False) + ":" + json.dumps(sklad[k], ensure_ascii=False, separators=(",", ":"),
                                                                  sort_keys=True) for k in sorted(sklad)]
    return "{\n" + ",\n".join(items) + "\n}\n"


def _save(d: Path, lines: list[str], sklad: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    tmp_p, tmp_s = d / (POOL + ".tmp"), d / (SKLAD + ".tmp")
    tmp_p.write_bytes("\n".join(lines).encode("utf-8"))
    tmp_s.write_text(_dump_sklad(sklad), encoding="utf-8")
    os.replace(tmp_p, d / POOL)
    os.replace(tmp_s, d / SKLAD)
    _CACHE.pop(str(d.resolve()), None)


def _zibraty(lines: list[str], entry: dict) -> bytes:
    return "\n".join(lines[i] for i in unranges(entry["riadky"])).encode("utf-8")


def redaktsii(d: Path) -> set[str]:
    """Ключі редакцій, що мають текст (ед або bez_redaktsii)."""
    if format_akta(d) == "abzatsy":
        return set(_load(d)[1])
    red = d / "red"
    return {p.stem for p in red.glob("*.txt")} if red.is_dir() else set()


def chytaty(d: Path, ed: str, perevirka: bool = True) -> bytes | None:
    """Текст редакції побайтово; None — тексту немає. У форматі абзаців SHA-256 звіряється зі складом."""
    if format_akta(d) == "abzatsy":
        lines, sklad = _load(d)
        e = sklad.get(ed)
        if e is None:
            return None
        data = _zibraty(lines, e)
        if perevirka and hashlib.sha256(data).hexdigest() != e.get("sha256"):
            raise SkhovyshcheError(f"{d.name} {ed}: відтворений текст не збігся з SHA-256 складу")
        return data
    p = d / "red" / f"{ed}.txt"
    return p.read_bytes() if p.exists() else None


class TekstAbzatsiv:
    """Замінник Path для тексту у форматі абзаців (exists, read_bytes, read_text, stem, name)."""

    def __init__(self, d: Path, ed: str):
        self.d, self.stem, self.name = d, ed, f"{ed}.txt"

    def exists(self) -> bool:
        return self.stem in redaktsii(self.d)

    def read_bytes(self) -> bytes:
        data = chytaty(self.d, self.stem)
        if data is None:
            raise FileNotFoundError(str(self))
        return data

    def read_text(self, encoding: str = "utf-8") -> str:
        return self.read_bytes().decode(encoding)

    def stat(self):
        raise SkhovyshcheError(f"{self}: текст у форматі абзаців, файла немає")

    def __str__(self) -> str:
        return f"{self.d}/{POOL}#{self.stem}"

    __repr__ = __str__


def tekst_path(d: Path, ed: str):
    """Path (txt) або TekstAbzatsiv (абзаци) — для коду, що читає через exists()/read_bytes()."""
    return TekstAbzatsiv(d, ed) if format_akta(d) == "abzatsy" else d / "red" / f"{ed}.txt"


def zapysaty(d: Path, ed: str, data: bytes) -> None:
    """Записати (замінити) текст редакції в акт у форматі абзаців; абзаци лише дописуються."""
    if "\n" in ed or not ed:
        raise SkhovyshcheError(f"некоректний ключ редакції: {ed!r}")
    if (d / SKLAD).exists():
        lines, sklad = _load(d)
        lines, sklad = list(lines), dict(sklad)
    else:
        if (d / "red").is_dir() and any((d / "red").glob("*.txt")):
            raise SkhovyshcheError(f"{d.name}: акт у форматі txt — спершу konvertuvaty")
        lines, sklad = [], {}
    index = {ln: i for i, ln in enumerate(lines)}
    ids: list[int] = []
    for ln in data.decode("utf-8").split("\n"):
        i = index.get(ln)
        if i is None:
            i = len(lines)
            lines.append(ln)
            index[ln] = i
        ids.append(i)
    sklad[ed] = {"riadky": ranges(ids), "sha256": hashlib.sha256(data).hexdigest()}
    _save(d, lines, sklad)
    if _zibraty(lines, sklad[ed]) != data:  # запобіжник
        raise SkhovyshcheError(f"{d.name} {ed}: після запису текст не відтворюється")


def vymahaty_txt(d: Path, dija: str = "запис") -> None:
    """Синхронізатор пише лише у формат txt: для акта в абзацах — зрозуміла помилка замість пошкодження."""
    if format_akta(d) == "abzatsy":
        raise SkhovyshcheError(
            f"{d.name}: тексти акта в репозиторії зберігаються абзацами ({SKLAD}); {dija} синхронізатором — лише на NAS "
            f"чи ПК у форматі txt (розгорнути: skhovyshche.py eksport)")


# ---------------------------------------------------------------- перетворення
def konvertuvaty(d: Path) -> int:
    """txt → абзаци. red/ видаляється лише після побайтової звірки всіх редакцій."""
    red = d / "red"
    if format_akta(d) == "abzatsy":
        return 0
    files = sorted(red.glob("*.txt"), key=lambda p: p.stem) if red.is_dir() else []
    if not files:
        return 0
    lines: list[str] = []
    index: dict[str, int] = {}
    sklad: dict[str, dict] = {}
    originals: dict[str, bytes] = {}
    for f in files:
        raw = f.read_bytes()
        originals[f.stem] = raw
        ids = []
        for ln in raw.decode("utf-8").split("\n"):
            i = index.get(ln)
            if i is None:
                i = len(lines)
                lines.append(ln)
                index[ln] = i
            ids.append(i)
        sklad[f.stem] = {"riadky": ranges(ids), "sha256": hashlib.sha256(raw).hexdigest()}
    _save(d, lines, sklad)
    lines2, sklad2 = _load(d)
    for ed, raw in originals.items():
        if _zibraty(lines2, sklad2[ed]) != raw:
            (d / POOL).unlink()
            (d / SKLAD).unlink()
            raise SkhovyshcheError(f"{d.name} {ed}: перетворення не відтворює текст — скасовано")
    for f in files:
        f.unlink()
    try:
        red.rmdir()
    except OSError:
        pass
    return len(files)


def eksport(d: Path, out: Path) -> int:
    """абзаци → out/red/<ед>.txt (для NAS)."""
    (out / "red").mkdir(parents=True, exist_ok=True)
    n = 0
    for ed in sorted(redaktsii(d)):
        data = chytaty(d, ed)
        tmp = out / "red" / f"{ed}.txt.tmp"
        tmp.write_bytes(data)
        os.replace(tmp, out / "red" / f"{ed}.txt")
        n += 1
    return n


def import_txt(root: Path, src: Path) -> list[str]:
    """Тексти txt (src/akty/<номер>/red/*.txt — день NAS) → акти репозиторію.
    Акт у форматі абзаців — дописати; акт ще в txt — як раніше, файлом; акт без текстів у робочій копії — абзацами,
    але лише якщо картка не називає інших текстів: інакше теку акта не розгорнуто (частковий клон — спершу
    git sparse-checkout add '/akty/<номер>/'), і запис затер би сховище репозиторію."""
    po_aktakh: dict[str, list[Path]] = {}
    for f in sorted((src / "akty").glob("*/red/*.txt")):
        po_aktakh.setdefault(f.parent.parent.name, []).append(f)
    for name, files in po_aktakh.items():  # спершу перевірка всіх актів, потім запис
        d = root / "akty" / name
        if format_akta(d) == "abzatsy" or ((d / "red").is_dir() and any((d / "red").glob("*.txt"))):
            continue
        k = d / "kartka.json"
        if k.exists():
            card = json.loads(k.read_text(encoding="utf-8"))
            inshi = {e.get("ed") or "bez_redaktsii" for e in card.get("redaktsii", []) if e.get("tekst")}
            inshi -= {f.stem for f in files}
            if inshi:
                raise SkhovyshcheError(
                    f"{name}: текстів акта немає в робочій копії, а картка називає ще {len(inshi)} "
                    f"(напр. {sorted(inshi)[0]}) — розгорніть теку акта (git sparse-checkout add '/akty/{name}/')")
    done = []
    for name, files in po_aktakh.items():
        d = root / "akty" / name
        for f in files:
            if format_akta(d) == "txt" and (d / "red").is_dir() and any((d / "red").glob("*.txt")):
                (d / "red" / f.name).write_bytes(f.read_bytes())  # акт ще в форматі txt — як раніше
            else:
                zapysaty(d, f.stem, f.read_bytes())
            done.append(f"{name}/{f.stem}")
    return done


# ---------------------------------------------------------------- службові файли дня NAS
def _avto_prychyna(z: dict) -> bool:
    """Причину в manual_only.json записав синхронізатор, а не власник (= sync_api_v4_1._auto_manual_reason)."""
    r = str(z.get("reason") or "")
    return (not r or r == "endpoint недоступний" or r == z.get("api_reason") or r.startswith(("HTTP ", "Картка "))
            or any(str(h).endswith(r) for h in z.get("http") or []))


def _kartka(d: Path) -> dict:
    try:
        k = json.loads((d / "kartka.json").read_text(encoding="utf-8"))
        return k if isinstance(k, dict) else {}
    except (OSError, ValueError):
        return {}


def obiednaty_perevirku(repo: dict, nas: dict) -> dict:
    """dani/perevirka.json: для кожного акта — запис із пізнішим checked_at."""
    out = dict(repo)
    for n, z in nas.items():
        if n not in out or str(z.get("checked_at") or "") > str(out[n].get("checked_at") or ""):
            out[n] = z
    return dict(sorted(out.items()))


def obiednaty_manual_only(repo: dict, nas: dict, api_z: dict[str, str] | None = None) -> tuple[dict, list[str]]:
    """dani/manual_only.json: версія NAS не затирає репозиторій.

    NAS не бере цей файл із GitHub, тож акти й описи, які власник додав у репозиторії (з 21.12.2026 — два положення ВРП),
    у його версії відсутні. Відповідь API (http, checked_at, api_reason) — із пізнішого запису; назва, джерело і
    причина, яку записав власник, — із репозиторію. Акт, якого немає у версії NAS, лишається; знімається лише тоді, коли
    синхронізатор уже отримав його картку з API пізніше за запис (api_z: номер → api.checked_at картки)."""
    a, b = dict(repo.get("akty") or {}), dict(nas.get("akty") or {})
    out: dict[str, dict] = {}
    zniato: list[str] = []
    for n in sorted(set(a) | set(b)):
        x, y = a.get(n), b.get(n)
        if y is None:
            if (api_z or {}).get(n, "") > str(x.get("checked_at") or ""):
                zniato.append(n)
            else:
                out[n] = x
            continue
        if x is None:
            out[n] = y
            continue
        z = dict(x)
        if str(y.get("checked_at") or "") > str(x.get("checked_at") or ""):
            z = {**x, **y}
            for k in ("nazva", "dzherelo"):
                if x.get(k):
                    z[k] = x[k]
            if not _avto_prychyna(x):
                z["reason"] = x["reason"]
                if _avto_prychyna(y) and y.get("reason"):
                    z["api_reason"] = y["reason"]
        out[n] = z
    return {**nas, **repo, "akty": out}, zniato


def import_dani(root: Path, src: Path) -> list[str]:
    """dani/*.json дня NAS → репозиторій. Спершу читаються всі файли (пошкоджений JSON — помилка до запису)."""
    novi: dict[str, bytes] = {}
    zvit: list[str] = []

    def chyt(p: Path) -> dict:
        try:
            v = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SkhovyshcheError(f"{p}: не читається ({exc})")
        if not isinstance(v, dict):
            raise SkhovyshcheError(f"{p}: очікувався об'єкт JSON")
        return v

    for f in sorted((src / "dani").glob("*.json")):
        nas, stare = chyt(f), root / "dani" / f.name
        if f.name not in ("perevirka.json", "manual_only.json") or not stare.exists():
            novi[f.name] = f.read_bytes()
            zvit.append(f"{f.name}: скопійовано")
            continue
        repo = chyt(stare)
        if f.name == "perevirka.json":
            res = obiednaty_perevirku(repo, nas)
            zvit.append(f"{f.name}: об'єднано, актів {len(res)}")
        else:
            api_z = {}
            for n in set(repo.get("akty") or {}) - set(nas.get("akty") or {}):
                api = (_kartka(akt_dir(src, n)) or _kartka(akt_dir(root, n))).get("api") or {}
                if api.get("source") == "json-card":
                    api_z[n] = str(api.get("checked_at") or "")
            res, zniato = obiednaty_manual_only(repo, nas, api_z)
            zvit.append(f"{f.name}: об'єднано, актів {len(res['akty'])}"
                        + (f"; знято (тепер в API): {', '.join(zniato)}" if zniato else ""))
        novi[f.name] = (json.dumps(res, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    (root / "dani").mkdir(exist_ok=True)
    for name, data in novi.items():
        tmp = root / "dani" / (name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, root / "dani" / name)
    return zvit


# ---------------------------------------------------------------- CLI
def _akty(root: Path, only: list[str] | None) -> list[Path]:
    if only:
        return [akt_dir(root, n) for n in only]
    return sorted(p for p in (root / "akty").iterdir() if p.is_dir())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Сховище текстів редакцій: txt або абзаци")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("konvertuvaty"); p.add_argument("root"); p.add_argument("--akt", nargs="*")
    p = sub.add_parser("eksport"); p.add_argument("akt_dir"); p.add_argument("out")
    p = sub.add_parser("import"); p.add_argument("root"); p.add_argument("src")
    p = sub.add_parser("dani"); p.add_argument("root"); p.add_argument("src")
    p = sub.add_parser("tekst"); p.add_argument("root"); p.add_argument("nreg"); p.add_argument("ed")
    p = sub.add_parser("perevirka"); p.add_argument("root"); p.add_argument("--akt", nargs="*")
    p = sub.add_parser("rozmir"); p.add_argument("root")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "konvertuvaty":
            root = Path(a.root); n = k = 0
            for d in _akty(root, a.akt):
                c = konvertuvaty(d)
                if c:
                    n += c; k += 1
            print(f"Перетворено актів: {k}, редакцій: {n}")
        elif a.cmd == "eksport":
            print(f"Розгорнуто редакцій: {eksport(Path(a.akt_dir), Path(a.out))}")
        elif a.cmd == "import":
            done = import_txt(Path(a.root), Path(a.src))
            print(f"Імпортовано текстів: {len(done)}")
            for x in done:
                print("  " + x)
        elif a.cmd == "dani":
            for x in import_dani(Path(a.root), Path(a.src)):
                print(x)
        elif a.cmd == "tekst":
            data = chytaty(akt_dir(a.root, a.nreg), a.ed)
            if data is None:
                print(f"Тексту {a.nreg} {a.ed} немає", file=sys.stderr)
                return 1
            try:
                sys.stdout.buffer.write(data)
                sys.stdout.flush()
            except BrokenPipeError:  # вивід обрізано (head тощо)
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        elif a.cmd == "perevirka":
            root = Path(a.root); n = bad = 0
            for d in _akty(root, a.akt):
                if format_akta(d) != "abzatsy":
                    continue
                lines, sklad = _load(d)
                for ed, e in sklad.items():
                    n += 1
                    if hashlib.sha256(_zibraty(lines, e)).hexdigest() != e.get("sha256"):
                        bad += 1
                        print(f"НЕ ЗБІГАЄТЬСЯ: {d.name} {ed}")
            print(f"Редакцій перевірено: {n}, розбіжностей: {bad}")
            return 1 if bad else 0
        elif a.cmd == "rozmir":
            root = Path(a.root); r = {"abzatsy": [0, 0, 0], "txt": [0, 0, 0]}
            for d in _akty(root, None):
                f = format_akta(d)
                files = [d / POOL, d / SKLAD] if f == "abzatsy" else list((d / "red").glob("*.txt")) if (d / "red").is_dir() else []
                r[f][0] += 1; r[f][1] += len(redaktsii(d)); r[f][2] += sum(x.stat().st_size for x in files)
            for f, (k, n, s) in r.items():
                print(f"{f}: актів {k}, редакцій {n}, {s / 1024 / 1024:.1f} МБ")
    except SkhovyshcheError as exc:
        print(f"ПОМИЛКА: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
