#!/usr/bin/env python3
"""npa.py — тексти НПА та їхні редакції на дату з архіву npa-redaktsii.

Автор: В'ячеслав Плескач. Джерело даних: zakon.rada.gov.ua (© Верховна Рада України, CC BY 4.0).

Акт задається номером на сайті (2341-14), скороченням (КК, КПК, «Закон про ВРП») або словом із назви.
Дата — ДД.ММ.РРРР або РРРР-ММ-ДД; без дати — сьогодні.

  npa.py akty                                   перелік актів в архіві
  npa.py redaktsii КК                           усі редакції з датами й підставами
  npa.py stattia КК 375 --na 15.06.2020         текст статті в редакції, чинній на дату
  npa.py zminy ЦПК 189 [--z 01.01.2018]         у яких редакціях змінювалася стаття (з дати)
  npa.py chastota КАС --z 01.01.2018 --po 31.12.2026          які статті змінювалися найчастіше
  npa.py porivniaty КАС 193 --z 01.01.2019 --po 01.01.2024   різниця між редакціями статті
  npa.py poshuk КПК "розумні строки" --na 01.03.2023          пошук у тексті редакції (фраза; «*» — будь-яке закінчення)
  npa.py poshuk КПК "розумн* строк*" --slova                  усі слова в одному рядку, у будь-якому порядку
  npa.py tekst "Закон про ВРП" --na 01.01.2020  шлях до файлу повного тексту редакції

Скрипт сам попереджає, якщо дата раніша за прийняття / набрання чинності, акт втратив
чинність, є редакції з умовною датою набрання чинності або дата пізніша за останню перевірку архіву.
Код виходу 1 — відповіді немає (акта, редакції, тексту чи статті не знайдено); «не змінювалася» друкується лише тоді,
коли статтю знайдено в обох редакціях (4.5.8). Порожня, обрізана чи не того типу картка акта — зупинка з поясненням
(4.5.10). Дію акта зупинено, у статті є примітка про неконституційність чи зупинення, статтю знайдено лише в
прикінцевих положеннях — попередження ⚠ (4.5.11). poshuk позначає обрізаний рядок і показує номер статті з індексом, навіть
коли в тексті втрачено його дефіс («Стаття 191» — це 19-1); стара примітка «( Пункт … втратив чинність … )» — не текст норми
(4.5.12). Знаки «/*» і «*/» — розмітка TXT API: статтю за ними видно, на порівняння редакцій вони не впливають (4.5.13). Текст акта портал змінив заднім числом, а цю редакцію ще не завантажено
повторно — попередження ⚠ (4.5.14).
"""
import argparse, csv, datetime as dt, difflib, json, os, re, sys, tempfile

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _skhovyshche():
    # 18.12.2026: тексти — через skhovyshche.py (txt або абзаци); -I не додає теку скрипта до шляхів імпорту
    import importlib.util
    fp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'skhovyshche.py')
    if os.path.exists(fp):
        spec = importlib.util.spec_from_file_location('skhovyshche', fp)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    class _Txt:  # без skhovyshche.py — лише формат txt
        @staticmethod
        def format_akta(d):
            return 'abzatsy' if (d / 'sklad.json').exists() else 'txt'

        @staticmethod
        def tekst_path(d, ed):
            return d / 'red' / f'{ed}.txt'

        @staticmethod
        def chytaty(d, ed):
            if (d / 'sklad.json').exists():
                sys.exit('Тексти архіву зберігаються абзацами — поруч із npa.py потрібен skhovyshche.py (оновіть skrypty/).')
            p = d / 'red' / f'{ed}.txt'
            return p.read_bytes() if p.exists() else None
    return _Txt


SKH = _skhovyshche()
SAIT = 'https://zakon.rada.gov.ua'


def dataz(s, rik=None):
    """Дата з ДД.ММ.РРРР, РРРР-ММ-ДД, РРРРММДД; з rik='z' / 'po' (лише --z / --po команд zminy і chastota; 4.5.0)
    приймається й рік: «2018» → 01.01.2018 (z) або 31.12.2018 (po)."""
    if not s:
        return dt.date.today()
    s = s.strip()
    if rik and re.fullmatch(r'(19|20)\d\d', s):
        return dt.date(int(s), 1, 1) if rik == 'z' else dt.date(int(s), 12, 31)
    for f in ('%d.%m.%Y', '%Y-%m-%d', '%Y%m%d'):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    sys.exit(f'Не розпізнано дату: {s} (потрібно ДД.ММ.РРРР або РРРР-ММ-ДД)')


APOS = str.maketrans({"'": '’', 'ʼ': '’', '`': '’', '‘': '’'})  # patch v4.1 (sync_api_v4_1)


def norm_apos(radky):
    """Лише для порівняння: апострофи різних кодів вважаються однаковими."""
    return [l.translate(APOS) for l in radky] if radky is not None else None


def data_perevirky(k):
    """Пізніша з дат: картка (perevireno) і dani/perevirka.json (sync --changed)."""
    d = dt.date.fromisoformat(k['perevireno'][:10])
    p = os.path.join(KORIN, 'dani', 'perevirka.json')
    if os.path.exists(p):
        try:
            with open(p, encoding='utf-8') as f:
                z = json.load(f).get(k['nreg'], {})
            d = max(d, dt.date.fromisoformat(str(z.get('checked_at', ''))[:10]))
        except (ValueError, OSError, AttributeError, TypeError):   # зіпсований чи не того типу — лише дата картки (4.5.10)
            pass
    return d


def ed2d(ed):
    return None if ed.startswith('3000') or ed == 'bez_redaktsii' else dt.date(int(ed[:4]), int(ed[4:6]), int(ed[6:8]))


def ukr(d):
    return d.strftime('%d.%m.%Y') if d else ''


def perelik():
    with open(os.path.join(KORIN, 'perelik_aktiv.csv'), encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter=';'))


def kartka(nreg):
    p = os.path.join(KORIN, 'akty', nreg.replace('/', '_'), 'kartka.json')
    try:
        with open(p, encoding='utf-8') as f:
            k = json.load(f)
        if not (isinstance(k, dict) and isinstance(k.get('redaktsii'), list) and all(isinstance(r, dict) for r in k['redaktsii'])):
            raise ValueError('не той тип даних')
        return k
    except FileNotFoundError:
        return None
    except ValueError as e:                         # 4.5.10: порожня чи обрізана картка — зупинка з поясненням
        sys.exit(f'{nreg}: картка акта в архіві пошкоджена ({str(e)[:80]}) — відповідь неможлива. Відновіть архів (новий клон '
                 'npa-redaktsii або git checkout -- akty) і повторіть.')


def znaity(zapyt, na=None, stattia=None, vsi=False):
    """Повертає nreg акта. Кілька документів під одним скороченням (КУпАП) — обирає за датою.
    vsi=True — список nreg: усі частини акта, поділеного за статтями, чинні на дату (для пошуку без номера статті)."""
    q = zapyt.strip().lower()
    rows = perelik()
    tochni = [r for r in rows if r['nreg'].lower() == q]
    if not tochni:
        tochni = [r for r in rows if q == r['skorocheno'].lower() or q in [a.lower() for a in r['aliasy'].split('|') if a]]
    if not tochni:
        tochni = [r for r in rows if q in r['nazva'].lower() or q in r['skorocheno'].lower()]
    if not tochni:
        sys.exit(f'Акт «{zapyt}» не знайдено в архіві. Перелік: npa.py akty. '
                 'Якщо акт потрібен, його можна додати до архіву (perelik_aktiv.csv) або взяти текст із zakon.rada.gov.ua.')
    vidsutni = [r for r in tochni if not r['nreg'] or r['rezhym'] == 'nemaie']
    tochni = [r for r in tochni if r['nreg'] and r['rezhym'] != 'nemaie']
    if not tochni:
        r = vidsutni[0]
        sys.exit(f'«{r["nazva"]}»: {r["prymitka"] or "в архіві немає"}.')
    if len(tochni) == 1:
        return [tochni[0]['nreg']] if vsi else tochni[0]['nreg']
    # один акт, поділений на кілька документів, — дужки в скороченні лише про період і статті («(до 07.05.2017, ст. 1–212)»);
    # «Закон про зміни до КПК (воєнний стан)» і «… (ЄСІКС)» — різні акти: неоднозначно, а не вибір за датою
    nazvy = {re.sub(r'\s*\(до \d{2}\.\d{2}\.\d{4}[^)]*\)', '', r['skorocheno']) for r in tochni}
    if len(nazvy) == 1:
        if stattia:
            m = re.match(r'\d+', str(stattia))
            if m:
                n = int(m.group())
                def mistyt(r):
                    d = re.search(r'статті (\d+)\s*[-–]\s*(\d+)', r['nazva'])
                    return not d or int(d.group(1)) <= n <= int(d.group(2))
                tochni = [r for r in tochni if mistyt(r)] or tochni
        na = na or dt.date.today()
        # документи одного періоду (частини за статтями: «КУпАП (до 07.05.2017, ст. 1–212)» і «…ст. 213–330)») — одна група;
        # чинна на дату група — та, у якій найновіша редакція не пізніше дати. Редакції частин не збігаються в часі,
        # тому частини не можна відбирати за однаковою датою редакції (до 26.11.2026 частина 213–330 губилася на ⅓ дат).
        def grupa(r):
            return re.sub(r',?\s*ст\.\s*[\d–\-]+(?=\))', '', r['skorocheno'])
        naikr, best = None, []
        for g in dict.fromkeys(grupa(r) for r in tochni):
            chlenu, gmax = [], None
            for r in tochni:
                if grupa(r) != g:
                    continue
                k = kartka(r['nreg'])
                ds = [ed2d(x['ed']) for x in k['redaktsii'] if ed2d(x['ed']) and ed2d(x['ed']) <= na] if k else []
                if ds:
                    chlenu.append(r['nreg'])
                    gmax = max(gmax or max(ds), max(ds))
            if chlenu and (naikr is None or gmax > naikr):
                naikr, best = gmax, chlenu
        if best:
            return best if vsi else best[0]
        # 4.5.8: скорочення одне, але документа з такою статтею на дату немає (раніше — «Неоднозначно» з одним варіантом)
        sys.exit(f'«{zapyt}» на {ukr(na)}' + (f', стаття {stattia}' if stattia else '') + ': документа, що діяв би на цю дату'
                 + (' і містив таку статтю' if stattia else '') + ', в архіві немає; можливі: '
                 + '; '.join(f"{r['nreg']} — {r['skorocheno']}" for r in tochni))
    sys.exit('Неоднозначно, уточніть: ' + '; '.join(f"{r['nreg']} — {r['skorocheno']}" for r in tochni))


def zadnim_chyslom(r):
    """4.5.14: портал змінив текст акта під тими самими ідентифікаторами, а цю редакцію ще не завантажено повторно."""
    z = r.get('zadnim_chyslom')
    if not isinstance(z, dict):
        return []
    return [f"портал змінив текст акта заднім числом (виявлено {z.get('vyiavleno', '?')} у редакції {z.get('za_redaktsiieiu', '?')}); "
            'у цій редакції є той самий старий рядок, її ще не завантажено повторно — текст звірити із сайтом. '
            f"Місце: {z.get('mistse', '')}"]


def podiia(k, slovo):
    for p in k.get('podii', []):
        if slovo in p['opys']:
            try:
                return dt.datetime.strptime(p['data'], '%d.%m.%Y').date()
            except ValueError:
                return None
    return None


def zupynennia(k, na):
    """4.5.11: подія «Зупинення дії», що діє на дату na (після неї до na немає «Відновлення дії»), — подія або None."""
    ost = None
    for p in k.get('podii', []):
        vid = re.match(r'(Зупинення|Відновлення) дії', p['opys'])
        try:
            d = dt.datetime.strptime(p['data'], '%d.%m.%Y').date()
        except ValueError:
            continue
        if vid and d <= na and (ost is None or d >= ost[0]):   # того самого дня — пізніша за карткою
            ost = (d, vid.group(1), p)
    return ost[2] if ost and ost[1] == 'Зупинення' else None


def rezhym_z_daty(k):
    """4.4.0: режим «povna:РРРР-ММ-ДД» — тексти редакцій з дати (Податковий кодекс з 01.01.2021). Дата або None."""
    m = re.fullmatch(r'povna:(\d{4})-?(\d{2})-?(\d{2})', str(k.get('rezhym') or '').strip())
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def redaktsiia_na(k, na):
    """(редакція, попередження) — редакція, чинна на дату na."""
    pop = list(k.get('_pop', []))
    realni = [r for r in k['redaktsii'] if ed2d(r['ed'])]
    pered = [r for r in realni if ed2d(r['ed']) <= na]
    if not k['redaktsii'] and k.get('bez_redaktsii'):
        pop.append('документ на сайті не має переліку редакцій: в архіві один текст, без історії змін')
        return {'ed': 'bez_redaktsii', 'data': None, 'opys': '', 'pidstava': [], 'tekst': True}, pop
    api = k.get('api') or {}
    znimok = k.get('rezhym') == 'odyn' or bool(api.get('snapshot_only'))
    if not pered:
        if znimok and realni:
            pop.append(f'в архіві лише один знімок тексту від {ukr(ed2d(realni[0]["ed"]))} без історії редакцій; '
                       f'редакції на {ukr(na)} в архіві немає — взяти з сайту')
            return None, pop
        pop.append(f'на {ukr(na)} акта ще не було: перша редакція від {ukr(ed2d(realni[0]["ed"])) if realni else "?"} '
                   '(сайт у такому разі показує чинну редакцію — не використовувати її)')
        return None, pop
    r = pered[-1]
    # v4.1.7: кілька редакцій в один день (окрема редакція з ідентифікатором порталу 9–10 цифр);
    # порядок у межах дня — за карткою сайту (poriadok_u_dni), застосовується остання.
    odnodenni = [x for x in realni if ed2d(x['ed']) == ed2d(r['ed'])]
    if len(odnodenni) > 1 and ed2d(r['ed']) == na:
        pop.append(f'{ukr(na)} набрали чинності {len(odnodenni)} редакції: '
                   + '; '.join(f"{x['opys']} [ed{x['ed']}]" for x in odnodenni)
                   + f'; на цю дату застосовано останню за карткою сайту ({r["opys"]}); '
                   + f'текст іншої — npa.py tekst {k["nreg"]} --ed <ідентифікатор>')
    # v4.1.8: неточний текст API (втрата верхніх індексів тощо)
    if r.get('api_text_issue'):
        pop.append(f"текст редакції: {r['api_text_issue']}")
    pop += zadnim_chyslom(r)
    nch = podiia(k, 'Набрання чинності')
    if nch and na < nch:
        pop.append(f'на {ukr(na)} акт прийнято, але він ще не набрав чинності (набрання чинності — {ukr(nch)})')
    vtr = podiia(k, 'Втрата чинності')
    krim = f' — за карткою: «{k["stan"]}»' if 'крім' in (k.get('stan') or '') else ''   # 4.5.11: «… крім окремих положень»
    if vtr and na >= vtr:
        pop.append(f'акт втратив чинність {ukr(vtr)}{krim}')
    elif vtr:                                # 4.5.11: дата відома — раніше писало «дату … не зазначено»
        pop.append(f'пізніше, {ukr(vtr)}, акт втратив чинність{krim}')
    elif 'Втратив' in (k.get('stan') or ''):
        pop.append(f'стан акта на {ukr(data_perevirky(k))}: {k["stan"]} (дату втрати чинності в картці не зазначено — '
                   f'перевірити, чи діяв акт на {ukr(na)})')
    zup = zupynennia(k, na)
    if zup:                                  # 1282-12 у 2023 р.: норма є в тексті, але дію акта було зупинено
        pop.append(f'дію акта зупинено з {zup["data"]} ({zup["opys"]}); на {ukr(na)} відновлення в картці немає — перевірити, чи '
                   'зупинено акт повністю чи окремі положення і чи діяла норма')
    nova = [x for x in realni if 'Нова редакція' in (x.get('opys') or '') and ed2d(x['ed']) <= na and x is not realni[0]]
    if nova:                                 # 4.5.0: ГПК, ЦПК, КАС з 15.12.2017 — та сама стаття може бути іншою нормою
        nv = nova[-1]
        pop.append(f'акт викладено в новій редакції з {ukr(ed2d(nv["ed"]))} ({", ".join(nv["pidstava"]) or "—"}): нумерація '
                   f'статей до і після неї інша — норму в редакції до цієї дати шукати на дату, ранішу за '
                   f'{ukr(ed2d(nv["ed"]))}')
    umovni = [x for x in k['redaktsii'] if x['ed'].startswith('3000')]
    if umovni:
        pop.append('є редакції з умовною датою набрання чинності: '
                   + '; '.join(f"{x['data_na_saiti']} (підстава {', '.join(x['pidstava'])})" for x in umovni))
    pizni = [x for x in realni if ed2d(x['ed']) > na]
    if pizni and ed2d(pizni[0]['ed']) > dt.date.today():
        pop.append(f'є редакція, що набирає чинності {ukr(ed2d(pizni[0]["ed"]))} (підстава {", ".join(pizni[0]["pidstava"])})')
    if k.get('rezhym') == 'povna' and api and api.get('history_complete') is False:
        pop.append('повноту історії редакцій не підтверджено'
                   + (f": {api.get('history_reason')}" if api.get('history_reason') else '')
                   + ' — між редакціями архіву може бути пропущена')
    if znimok:
        pop.append(f'режим «{k.get("rezhym")}»: в архіві один знімок тексту (від {ukr(ed2d(r["ed"]))}); '
                   f'що саме він діяв на {ukr(na)}, архівом не підтверджено')
    elif k.get('rezhym') == 'chynna':
        pop.append('режим «chynna»: в архіві зберігається лише чинний текст, не вся історія редакцій')
    vid = rezhym_z_daty(k)
    if vid and na < vid and tekst(k['nreg'], r['ed'])[0] is None:   # 4.5.11: редакція, чинна на межі режиму, в архіві є
        pop.append(f'в архіві тексти редакцій з {ukr(vid)} (режим «{k.get("rezhym")}»); на {ukr(na)} — '
                   'лише дані переліку редакцій, текст узяти з сайту')
    if r.get('text_status') in ('corrupt', 'date_mismatch'):
        pop.append(f'текст цієї редакції не пройшов перевірку цілісності ({r["text_status"]}) — звірити із сайтом')
    perev = data_perevirky(k)
    if na > dt.date.today():
        pop.append(f'{ukr(na)} ще не настало: показано редакцію, що діятиме на цю дату за змінами, відомими на {ukr(perev)}; '
                   'пізніші закони можуть її змінити')
    elif na > perev:
        pop.append(f'архів перевірено станом на {ukr(perev)}; зміни після цієї дати можуть бути не враховані')
    return r, pop


def tekst(nreg, ed):
    """Рядки тексту редакції без шапки і назва джерела (файл txt або «akty/<номер>/abzatsy.txt#<ед>»)."""
    from pathlib import Path
    d = Path(KORIN) / 'akty' / nreg.replace('/', '_')
    p = str(SKH.tekst_path(d, ed))
    data = SKH.chytaty(d, ed)
    if data is None:
        return None, p
    radky = data.decode('utf-8').split('\n')
    return [x for x in radky if not x.startswith('# ')], p


def fail_tekstu(nreg, ed):
    """Шлях до файла з повним текстом редакції: у форматі txt — сам файл, в абзацах — відтворена копія в теці
    тимчасових файлів (побайтово, SHA-256 звірено зі складом)."""
    from pathlib import Path
    d = Path(KORIN) / 'akty' / nreg.replace('/', '_')
    if SKH.format_akta(d) == 'txt':
        p = d / 'red' / f'{ed}.txt'
        return str(p) if p.exists() else None
    data = SKH.chytaty(d, ed)
    if data is None:
        return None
    out = Path(tempfile.gettempdir()) / 'npa_tekst' / f"{nreg.replace('/', '_')}_{ed}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not (out.is_file() and out.read_bytes() == data):   # 4.5.10: заміна одним кроком — інший процес не прочитає частину тексту
        tmp = out.with_name(f'{out.name}.{os.getpid()}.tmp')
        tmp.write_bytes(data)
        os.replace(tmp, out)
    return str(out)


MEZHA = re.compile(r'^(Розділ\s|РОЗДІЛ\s|Глава\s|ГЛАВА\s|Параграф\s|§\s*\d|Книга\s|КНИГА\s|ПРОТОКОЛ\b|Протокол\s+№|Додатковий протокол)')
# 4.5.0: заголовок статті — «Стаття 5.», «Стаття 5» цілим рядком (Кодекс суддівської етики) або «СТАТТЯ 1» (ЄКПЛ з 2021 р.);
# не заголовок — речення «Стаття 24 цього Закону набирає чинності …» у прикінцевих положеннях
# 4.5.13: рядок TXT API може починатися з розмітки «/*» («/*Стаття 2. Максимальний розмір пенсії …» у 3668-17 з 01.01.2024): без цього
# stattia відповідала «статтю не знайдено», а текст статті 2 приєднувався до статті 1
ZNAKY_API = re.compile(r'/\*|\*/')
ZAHOLOVOK = re.compile(r'^(?:\s*/\*\s*)?(?:Стаття|СТАТТЯ)\s+(\d+(?:-\d+)*)(?:\.(?:\s|$)|\s*$|\s+(?=[А-ЯІЇЄҐ«"\'({]))')
# (без крапки, але з назвою з великої літери — «Стаття 51-2 Порушення …» у старих текстах КУпАП)
KINTSEVI = re.compile(r'^(?:(?:Розділ|РОЗДІЛ)\s+[IVXLC\d]+\.?\s*)?(?:ПРИКІНЦЕВІ|ПЕРЕХІДНІ|Прикінцеві\s+(?:і|та)\s+перехідні|'
                      r'Прикінцеві\s+положення|Перехідні\s+положення)', re.I)
KONTEKST = re.compile(r'^(Розділ\s|РОЗДІЛ\s|Глава\s|ГЛАВА\s|§\s*\d|Параграф\s|Книга\s|КНИГА\s|ПРОТОКОЛ\b|Протокол\s+№|'
                      r'Додатковий протокол|ПРИКІНЦЕВІ|ПЕРЕХІДНІ|Прикінцеві|Перехідні)')
# 4.5.11: заголовок прикінцевих положень цілим рядком, без «Розділ N», — теж межа: раніше остання стаття (ЦК 1308, КУзПБ 137)
# захоплювала прикінцеві положення, і їхні зміни показувалися як зміни статті
MEZHA_KIN = re.compile(r'^\s*(?:(?:Розділ|РОЗДІЛ)\s+[IVXLC\d]+\.?\s*)?(?:(?:ПРИКІНЦЕВІ|ПЕРЕХІДНІ)(?:\s*(?:І|ТА|,)\s*(?:ПЕРЕХІДНІ|ПРИКІНЦЕВІ))?)'
                       r'\s+ПОЛОЖЕННЯ\s*$', re.I)
NADRYAD = str.maketrans({'⁰': '0', '¹': '1', '²': '2', '³': '3', '⁴': '4', '⁵': '5', '⁶': '6', '⁷': '7', '⁸': '8', '⁹': '9'})


def norm_nomer(n):
    """4.5.0: «289–3», «289³», «ст. 289-3», «289-3.» → «289-3»."""
    n = str(n).strip()
    n = re.sub(r'^(?:ст(?:атт[яіюи])?\.?)\s*', '', n, flags=re.I).rstrip('. ')
    n = n.replace('–', '-').replace('—', '-').replace('‑', '-')
    # 4.5.8: «ч. 3 ст. 286», «286 ч. 3», «106 ч.1 п.3», «частина 3 статті 286» → номер статті
    m = (re.search(r'\bст(?:атт[яіюи]|\.)?\s*(\d+(?:-\d+)*[⁰¹²³⁴⁵⁶⁷⁸⁹]*)', n, re.I) if re.match(r'(?:ч|п|пп|абз|част|пункт|підпункт|абзац)', n, re.I)
         else re.match(r'(\d+(?:-\d+)*[⁰¹²³⁴⁵⁶⁷⁸⁹]*)[\s,]+(?:ч|п|пп|абз|част\w*|пункт\w*|підпункт\w*|абзац\w*)\b', n, re.I))
    if m:
        n = m.group(1)
    m = re.fullmatch(r'(\d+)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)', n)
    if m:
        n = f'{m.group(1)}-{m.group(2).translate(NADRYAD)}'
    return n


def je_mezha(l):
    return bool(ZAHOLOVOK.match(l) or MEZHA.match(l) or MEZHA_KIN.match(l))


def zaholovky(radky):
    """4.5.0: заголовки статей редакції — [[рядок, номер у тексті, номер з індексом, підозра на втрачений індекс]].
    Рядки змісту пропускаються лише для номерів, що трапляються в тексті більше одного разу (Конституція, бюджетні
    закони — однорядкові статті поспіль): «…» в кінці, наступний рядок — заголовок або закінчується «…».
    Втрачений дефіс верхнього індексу («Стаття 211» між 21 і 22, TXT API): є попередній заголовок a — початок номера,
    між ними лише номери, що починаються з a (191, 192 …), а наступний заголовок з іншим початком c: a < c < номер;
    береться найдовше таке a; номер з індексом — «21-1»."""
    vsi = []
    for i, l in enumerate(radky):
        m = ZAHOLOVOK.match(l)
        if m:
            vsi.append((i, m.group(1)))
    skilky = {}
    for _, n in vsi:
        skilky[n] = skilky.get(n, 0) + 1
    res = []
    for i, n in vsi:
        l = radky[i]
        if skilky[n] > 1:
            nxt = next((x for x in radky[i + 1:i + 3] if x.strip()), '')
            zmist = l.rstrip().endswith('…') or (
                (ZAHOLOVOK.match(nxt) or re.match(r'^(Розділ|РОЗДІЛ|Глава|ГЛАВА|Параграф|§|Книга|КНИГА)', nxt) or nxt.rstrip().endswith('…'))
                and not re.search(r'\{|виключено|втратил', l, re.I) and len(l) < 200)
            if zmist:
                continue
        res.append([i, n, n, False])
    for j, z in enumerate(res):
        b = z[1]
        if '-' in b or len(b) < 2:
            continue
        for L in range(len(b) - 1, 0, -1):
            a = b[:L]
            k = j - 1
            while k >= 0 and res[k][1] != a and res[k][1].startswith(a) and len(res[k][1]) > len(a):
                k -= 1
            if k < 0 or res[k][1] != a:
                continue
            c = next((x[1] for x in res[j + 1:] if not x[1].startswith(a) or x[1] == a), None)
            if c and '-' not in c and c != a and int(a) < int(c) < int(b):
                z[2], z[3] = f'{a}-{b[L:]}', True
                break
    return res


def _kintsevi(radky):
    """Початок прикінцевих / перехідних положень (останній такий заголовок) або None."""
    idx = [i for i, l in enumerate(radky) if KINTSEVI.match(l.strip()) and len(l) < 200]
    return idx[-1] if idx else None


def _kontekst(radky, i, pershyi=0):
    """Найближчий заголовок розділу (глави, протоколу) над рядком i; назви протоколів у змісті до першої статті
    (ЄКПЛ: «Протокол № 16» у змісті) — не розділ."""
    for j in range(i, -1, -1):
        if KONTEKST.match(radky[j]) and not (j < pershyi and re.match(r'^(ПРОТОКОЛ|Протокол|Додатковий)', radky[j])):
            return radky[j].strip()[:80]
    return ''


def kandydaty_statti(radky, n, z=None):
    """4.5.0: усі місця статті n — [{'pochatok', 'kinets', 'kontekst', 'kintsevi', 'indeks'}]: спершу ті, що в основному
    тексті (не в прикінцевих положеннях, де бувають зміни до інших актів), у порядку тексту."""
    n = norm_nomer(n)
    z = z if z is not None else zaholovky(radky)
    kin = _kintsevi(radky)
    out = []
    for i, tekst_n, nomer, pidozra in z:
        if nomer != n:
            continue
        j = i + 1
        while j < len(radky) and not je_mezha(radky[j]):
            j += 1
        out.append({'pochatok': i, 'kinets': j, 'kontekst': _kontekst(radky, i - 1, z[0][0] if z else 0) if i else '',
                    'kintsevi': kin is not None and i > kin, 'indeks': pidozra, 'u_teksti': tekst_n})
    osn = [c for c in out if not c['kintsevi']]
    return osn + [c for c in out if c['kintsevi']] if osn else out


def stattia_z(radky, n, z=None):
    """Рядки статті n: місце в основному тексті (4.5.0; до того — остання поява заголовка, що повертало статтю з
    прикінцевих положень — зміни до іншого акта — замість статті самого акта). Кілька місць в одному розділі (колізія
    нумерації, «виключено» + нова стаття) — разом, щоб порівняння редакцій бачило зміни в кожному."""
    k = kandydaty_statti(radky, n, z)
    if not k:
        return None
    odn = [c for c in k if not c['kintsevi'] and c['kontekst'] == k[0]['kontekst']] or k[:1]
    return [l for c in odn for l in radky[c['pochatok']:c['kinets']]]


def lyshe_v_kintsevykh(radky, n):
    """4.5.11: попередження, якщо стаття n є лише після заголовка прикінцевих положень (№ 1700-VII, «ст. 172-5» — це
    зміни до КУпАП, а не стаття Закону), або ''."""
    k = kandydaty_statti(radky, n)
    if not k or not k[0]['kintsevi']:
        return ''
    return (f'статтю {norm_nomer(n)} знайдено лише після заголовка «{radky[_kintsevi(radky)].strip()[:60]}»: імовірно, це текст змін до '
            'іншого акта, а не стаття цього — перевірити за змістом')


def nema_statti(radky, n):
    """4.5.8: чому статті n немає в тексті і що робити далі (одне речення для stattia, zminy, porivniaty)."""
    nomery = [x[2] for x in zaholovky(radky)]
    if not nomery:
        return ('цей документ не поділено на статті (пункти, розділи): шукати — npa.py poshuk, повний текст — npa.py tekst')
    return f'у тексті {len(set(nomery))} статей, від {nomery[0]} до {nomery[-1]}: перевірити номер статті'


PRYMITKA = re.compile(r'^\{.*\}\s*$')          # примітка редакції сайту: «{Частину … доповнено … згідно із Законом № …}»
ZAKON_U_PRYMITTSI = re.compile(r'(?:№|\bN)\s*(\d+(?:[-–]\d+)?[-–][IVX]+)\b')
_PRYM_U_RYADKU = re.compile(r'\{[^{}]*\}')
_POSYLANNIA_STARE = re.compile(r'\(\s+(?=[^)]*\d)(?=[^)]*[-_/])[0-9A-Za-zА-Яа-яІіЇїЄєҐґ_/\-]+\s+\)')  # «( 3206-17 )» — гіперпосилання старих текстів
# найстаріший запис приміток — у круглих дужках: «( Стаття 153 із змінами, внесеними згідно із Законом N 2276-IV ( 2276-15 ) … )»
_PRYM_STARA = re.compile(r'\(\s[^()]*?(?:згідно з|виключен|в редакції|доповнен|із змінами|втратил|втратив|визнано неконституц)[^()]*\)', re.I)   # «втратив» — 4.5.12


def _prymitky(l):
    """4.5.0: примітки сайту в рядку — {…} і старий запис у круглих дужках (без гіперпосилань «( 2276-15 )»)."""
    b = _POSYLANNIA_STARE.sub(' ', l)
    return _PRYM_U_RYADKU.findall(b) + _PRYM_STARA.findall(b)


def _bez_prymitok(rr):
    """4.5.0: зміст без приміток сайту — і окремими рядками, і в кінці рядка старого формату («… { Пункт … N 2453-VI
    ( 2453-17 ) … }») і гіперпосилань старих текстів «( 3206-17 )»; пробіли нормалізуються. Так перехід сайту на новий запис приміток (≈2013) не є зміною норми."""
    out = []
    for l in rr or []:
        t = re.sub(r'\s+', ' ', _PRYM_STARA.sub(' ', _POSYLANNIA_STARE.sub(' ', _PRYM_U_RYADKU.sub(' ', ZNAKY_API.sub('', l))))).strip()
        t = re.sub(r'\s+([,.;:])', r'\1', t)
        if t:
            out.append(t)
    return out


def _zakony(rr):
    zz = set()
    for l in rr or []:
        for p in _prymitky(l):
            zz |= {x.replace('–', '-') for x in ZAKON_U_PRYMITTSI.findall(p)}
    return zz


def statti_z(radky):
    """4.5.0: усі статті редакції — {номер (з індексом): рядки}; місце — як у stattia_z (основний текст; кілька місць
    в одному розділі — разом). Один прохід (для chastota: сотні редакцій)."""
    import bisect
    z = zaholovky(radky)
    if not z:
        return {}
    kin = _kintsevi(radky)
    mezhi = [i for i, l in enumerate(radky) if je_mezha(l)]
    pershyi = z[0][0]
    kont, ostannii = {}, ''
    poz = {x[0] for x in z}
    for i, l in enumerate(radky):
        if i in poz:
            kont[i] = ostannii
        if KONTEKST.match(l) and not (i < pershyi and re.match(r'^(ПРОТОКОЛ|Протокол|Додатковий)', l)):
            ostannii = l.strip()[:80]
    grupy = {}
    for i, _, n, _ in z:
        j = bisect.bisect_right(mezhi, i)
        kinets = mezhi[j] if j < len(mezhi) else len(radky)
        grupy.setdefault(n, []).append((i, kinets, kont.get(i, ''), kin is not None and i > kin))
    out = {}
    for n, kk in grupy.items():
        osn = [c for c in kk if not c[3]]
        if osn:
            odn = [c for c in osn if c[2] == osn[0][2]]
        else:
            odn = kk[:1]
        out[n] = [l for c in odn for l in radky[c[0]:c[1]]]
    return out


_NE_DIIE = re.compile(r'(?:є|визнан\w*)\s+неконституц|не\s+відповіда\w+\s+Конституц|зупинення(?: та відновлення)? дії|(?:дію|дія)\b.{0,200}зупин(?:ен|яєт)|зупинен\w*\s+(?:дію|на)\b', re.I)
_PRO_DIIU = re.compile(r'неконституц|втра(?:тил|чає|ти)\w*\s+чинн|зупинен', re.I)


def _norma(rr):
    """4.5.8: зміст статті без приміток сайту, регістру слова «СТАТТЯ» і написання апострофа — для порівняння норм."""
    return [re.sub(r'^СТАТТЯ(?=\s+\d)', 'Стаття', l) for l in _bez_prymitok(norm_apos(rr))]


def prymitky_pro_diiu(do, pislia):
    """4.5.8: нові примітки про неконституційність, втрату чинності чи зупинення дії: текст той самий, а норма могла
    перестати діяти, тож «лише примітки» тут не означає «норма та сама»."""
    def diia(rr):
        return [re.sub(r'\s+', ' ', p) for l in norm_apos(rr) or [] for p in _prymitky(l) if _PRO_DIIU.search(p)]
    stari, novi = diia(do), diia(pislia)
    # той самий запис у старому («( … N 1 )») і новому («{… № 1}») форматі сайту — не нова примітка: рахується кількість
    return [p for p in novi if p not in stari] if len(novi) > len(stari) else []


def vyd_zminy(do, pislia, pidstava):
    """4.5.0: (лише примітки?, закони зміни) для двох текстів статті (рядки з нормалізованими апострофами).
    Закони — номери, що з'явилися в примітках статті «{… згідно із Законом № …}»; якщо редакція має кілька підстав,
    вони показують, яка саме змінила статтю. Без нових номерів у примітках — підстава редакції."""
    lyshe_prym = do is not None and pislia is not None and _bez_prymitok(do) == _bez_prymitok(pislia)
    novi = _zakony(pislia) - _zakony(do)
    spilni = [z for z in pidstava if z in novi]
    zakony = spilni or sorted(novi) or list(pidstava)
    return lyshe_prym, zakony


def pidozra_indeksiv(radky):
    """4.5.0: заголовки з імовірно втраченим дефісом верхнього індексу — [(у тексті, номер з індексом)]."""
    return [(x[1], x[2]) for x in zaholovky(radky) if x[3]]


def shapka(k, r, na, pop):
    zakon = 'zakon.rada.gov.ua' in k['dzherelo']
    url = f"{k['dzherelo']}/ed{r['ed']}" if r['ed'] != 'bez_redaktsii' and zakon else k['dzherelo']
    s = [f"Акт: {k['nazva']} ({k['nreg']})"]
    if r['ed'] != 'bez_redaktsii':
        s.append(f"Редакція від {ukr(ed2d(r['ed'])) or r.get('data_na_saiti') or '—'}, {r['opys']}" + (f'  [чинна на {ukr(na)}]' if na else ''))
    s.append(f'Джерело: {url}')
    s.append(f"Архів перевірено: {ukr(data_perevirky(k))}")
    st = {'verified': 'перевірено (SHA-256 і DocumentDate з API)',
          'legacy_unverified': 'старий імпорт без контрольної суми — для цитування звірити із сайтом',
          'corrupt': 'ПОШКОДЖЕНО', 'date_mismatch': 'ДАТА НЕ ЗБІГАЄТЬСЯ'}.get(r.get('text_status'))
    if r.get('text_status') == 'verified' and r.get('document_date_osnova'):   # 4.5.9: редакції до 1970 року
        st = 'перевірено (SHA-256 з API; ' + r['document_date_osnova'] + ')'
    if st:
        s.append(f'Перевірка тексту: {st}')
    s += ['⚠ ' + p for p in pop]
    return '\n'.join(s)


def poperednyk(nreg, na):
    """4.5.0: акт-попередник з тим самим скороченням і роком у дужках («Закон про судоустрій (2010)» для 1402-19),
    якщо на дату na першого ще не було, а попередник тоді діяв. (nreg, скорочення) або None."""
    rows = perelik()
    r = next((x for x in rows if x['nreg'] == nreg), None)
    if not r or not r['skorocheno']:
        return None
    for x in rows:
        if x['nreg'] and x['nreg'] != nreg and re.fullmatch(re.escape(r['skorocheno']) + r'\s*\(\d{4}\)', x['skorocheno']):
            k = kartka(x['nreg'])
            if k and any(ed2d(e['ed']) and ed2d(e['ed']) <= na for e in k['redaktsii']):
                return x['nreg'], x['skorocheno']
    return None


def potribna_kartka(akt, na=None, stattia=None):
    if not str(akt).strip():
        sys.exit('Не вказано акт (номер на сайті, скорочення або слово з назви). Перелік: npa.py akty.')
    nreg = znaity(akt, na, stattia)
    k = kartka(nreg)
    if not k:
        sys.exit(f'{nreg}: акт є в переліку, але ще не завантажений в архів.')
    pershi = [ed2d(e['ed']) for e in k['redaktsii'] if ed2d(e['ed'])]
    if na and pershi and na < min(pershi) and str(akt).strip() != nreg:
        p = poperednyk(nreg, na)
        if p:
            k2 = kartka(p[0])
            k2['_pop'] = [f'на {ukr(na)} «{akt}» ({nreg}) ще не діяв: показано акт, що діяв тоді, — {p[0]} «{p[1]}»; '
                          'нумерація статей у ньому інша']
            return k2
    return k


def cmd_akty(a):
    for r in perelik():
        k = kartka(r['nreg']) if r['nreg'] else None
        # 16.12.2026: дата перевірки — пізніша з картки і dani/perevirka.json (як у redaktsii і stattia);
        # раніше тут була лише дата картки, і акти без змін виглядали неперевіреними тижнями.
        st = (f"{sum(1 for x in k['redaktsii'] if x['tekst'])}/{len(k['redaktsii'])} ред., перевірено {data_perevirky(k).isoformat()}"
              if k else ('немає на сайті' if r['rezhym'] == 'nemaie' else 'ще не завантажено'))
        print(f"{r['nreg'] or '—':14} {r['skorocheno'][:45]:45} {r['rezhym']:7} {st}")


def cmd_redaktsii(a):
    k = potribna_kartka(a.akt)
    print(f"{k['nazva']} ({k['nreg']}), стан: {k['stan'] or '—'}; перевірено {data_perevirky(k).isoformat()}")
    api = k.get('api') or {}
    if api.get('history_complete') is False and k.get('rezhym') == 'povna':
        print('⚠ повноту історії редакцій не підтверджено: ' + str(api.get('history_reason') or ''))
    elif rezhym_z_daty(k):
        print(f'⚠ режим «{k.get("rezhym")}»: тексти редакцій в архіві — з {ukr(rezhym_z_daty(k))} '
              '(і редакція, чинна на цю дату); раніші — лише в переліку')
    elif k.get('rezhym') != 'povna':
        print(f'⚠ режим «{k.get("rezhym")}»: в архіві не вся історія редакцій')
    sohodni = dt.date.today()
    chynna = [r for r in k['redaktsii'] if ed2d(r['ed']) and ed2d(r['ed']) <= sohodni]
    chynna = chynna[-1]['ed'] if chynna else None
    for r in k['redaktsii']:
        d = ukr(ed2d(r['ed'])) or r['data_na_saiti']
        if len(r['ed']) > 8 and not r['ed'].startswith('3000'):
            d = f"{d} [ed{r['ed']}]"  # v4.1.7: окрема редакція того самого дня
        poz = ' ← чинна' if r['ed'] == chynna else (' (умовна)' if not ed2d(r['ed']) else (' (майбутня)' if ed2d(r['ed']) > sohodni else ''))
        print(f"{d:12} {r['opys'][:90]}{'' if r['tekst'] else '  [тексту в архіві немає]'}{poz}")
    for p in k.get('podii', []):
        print(f"  подія {p['data']}: {p['opys'][:100]}")


def cmd_stattia(a):
    na = dataz(a.na)
    k = potribna_kartka(a.akt, na, a.stattia)
    r, pop = redaktsiia_na(k, na)
    if not r:
        sys.exit('\n'.join('⚠ ' + p for p in pop))
    radky, p = tekst(k['nreg'], r['ed'])
    if radky is None:
        sys.exit(shapka(k, r, na, pop) + f'\nТексту цієї редакції в архіві немає (режим «{k["rezhym"]}»). '
                 f'Отримати з сайту: {k["dzherelo"] + ("/ed" + r["ed"] if "zakon.rada.gov.ua" in k["dzherelo"] else "")}')
    n = norm_nomer(a.stattia)
    z = zaholovky(radky)
    pidoz = [x for x in z if x[3]]
    if pidoz:                                   # 4.5.0: втрачені дефіси верхніх індексів (TXT API), навіть без позначки
        pop.append(f'текст редакції: імовірно втрачено дефіси верхніх індексів у {len(pidoz)} заголовках статей '
                   f'(напр. «Стаття {pidoz[0][1]}» — це стаття {pidoz[0][2]}); номери з індексами в тексті '
                   f'(посилання, пункти) можуть бути спотворені — звірити із сайтом')
    kand = kandydaty_statti(radky, n, z)
    if (k['nreg'] == '995_004' or 'з протоколами' in k.get('nazva', '')) and not any(re.match(r'^(ПРОТОКОЛ|Протокол\s+№\s*\d*|Додатковий протокол)\s*$', l.strip())
                                                                 and i > 40 for i, l in enumerate(radky)):
        pop.append('протоколів у тексті немає (на сайті це окремі документи): стаття тут — стаття Конвенції; стаття '
                   'протоколу — окремим актом: npa.py stattia "Протокол № 1" 1 (994_535; також № 4, 6, 7, 12, 13)')
    print(shapka(k, r, na, pop))
    print('—' * 40)
    if not kand:
        ostannia = not any(ed2d(x['ed']) and ed2d(r['ed']) and ed2d(x['ed']) > ed2d(r['ed']) for x in k['redaktsii'])
        print(f'Статтю {n} в тексті цієї редакції не знайдено: {nema_statti(radky, n)}'
              + ('.' if ostannia or not z else f'; якщо статтю додано пізніше — npa.py zminy {a.akt} {n}.'))
        sys.exit(1)
    rozd = getattr(a, 'rozdil', None)
    if rozd:
        vybr = [c for c in kand if rozd.lower() in c['kontekst'].lower()]
        if not vybr:
            sys.exit(f'Статтю {n} під «{rozd}» не знайдено; місця: ' + '; '.join(c['kontekst'] or '—' for c in kand))
        kand = vybr
    osn = [c for c in kand if not c['kintsevi']] or kand
    # кілька місць в одному розділі — колізія номерів (КК, ст. 286-1 у 2021 р.) або «виключено» + нова стаття: усі;
    # у різних розділах (ЄКПЛ і протоколи до неї) — перше, решта переліком
    pershyi = osn[0]
    odnakovi = [c for c in osn if c['kontekst'] == pershyi['kontekst']]
    pokaz = odnakovi if len(odnakovi) > 1 else [pershyi]
    if len(pokaz) > 1:
        print(f'⚠ у тексті {len(pokaz)} статті з номером {n} в одному розділі ({pershyi["kontekst"] or "—"}): '
              'показано всі — перевірити, яка застосовна (колізія нумерації або виключена й нова стаття)')
    lat = [m.group() for c in pokaz for l in radky[c['pochatok']:c['kinets']] for m in _LAT_U_KYR.finditer(l)]
    if lat:
        print(f'⚠ у тексті статті {len(lat)} латинських літер усередині кириличних слів (так у TXT API; на сайті — '
              'кирилиця): для дослівного цитування замінити або звірити із сайтом')
    if any(ZNAKY_API.search(l) for c in pokaz for l in radky[c['pochatok']:c['kinets']]):    # 4.5.13
        print('⚠ у тексті статті є знаки «/*» чи «*/» — розмітка TXT API, на сайті її немає: до цитати не переносити')
    if lyshe_v_kintsevykh(radky, n):
        print('⚠ ' + lyshe_v_kintsevykh(radky, n))
    prym = [p for c in pokaz for l in radky[c['pochatok']:c['kinets']] for p in _prymitky(l) if _NE_DIIE.search(p)]
    if prym:                                    # 4.5.11: КК 375 після Рішення КСУ № 7-р/2020 — текст є, норма не діє
        print(f'⚠ приміток про неконституційність чи зупинення дії в статті: {len(prym)} — перевірити, чи діяла норма; перша: '
              + prym[0][:220] + ('…' if len(prym[0]) > 220 else ''))
    for c in pokaz:
        if len(pokaz) > 1:
            print(f'— місце {pokaz.index(c) + 1}, рядок {c["pochatok"] + 1}:')
        if c['indeks']:
            print(f'⚠ у тексті цієї редакції заголовок — «Стаття {c["u_teksti"]}» (втрачено дефіс індексу); показано як статтю {n}')
        print('\n'.join(radky[c['pochatok']:c['kinets']]))
    inshi = [c for c in kand if c not in pokaz]
    if inshi:
        print('—' * 40)
        print(f'Стаття {n} є також: ' + '; '.join(
            (c['kontekst'] or '—') + (' (прикінцеві положення — імовірно зміни до іншого акта)' if c['kintsevi'] else '')
            for c in inshi) + f' — показати: npa.py stattia {a.akt} {n} --rozdil "<частина назви розділу>"')


def cmd_tekst(a):
    na = dataz(a.na)
    nregs = znaity(a.akt, na, vsi=True)
    nemaie = False
    for nreg in nregs:                          # акт із кількох документів — шлях до кожної частини
        k = kartka(nreg)
        if not k:
            sys.exit(f'{nreg}: акт є в переліку, але ще не завантажений в архів.')
        if getattr(a, 'ed', None):              # конкретна редакція (напр. перша з двох того самого дня)
            r = next((x for x in k['redaktsii'] if x.get('ed') == a.ed), None)
            if not r:
                sys.exit(f"{nreg}: редакції {a.ed} в картці немає")
            pop = ([f"текст редакції: {r['api_text_issue']}"] if r.get('api_text_issue') else []) + zadnim_chyslom(r)
        else:
            r, pop = redaktsiia_na(k, na)
        if not r:
            sys.exit('\n'.join('⚠ ' + p for p in pop))
        f = fail_tekstu(k['nreg'], r['ed'])
        print(shapka(k, r, None if getattr(a, 'ed', None) else na, pop))   # 4.5.11: задана --ed не є «чинною на сьогодні»
        print('Файл: ' + (f or 'тексту цієї редакції в архіві немає — узяти з сайту'))
        nemaie = nemaie or not f
    if nemaie:
        sys.exit(1)


def period(a):
    """(з, по) для zminy і chastota. 4.5.11: --z пізніша за --po — поміняти (раніше zminy писала «У періоді стаття не
    змінювалася»); міняються самі аргументи, тож «--z 2024 --po 2018» — з 01.01.2018 по 31.12.2024."""
    z, po = getattr(a, 'z', None), getattr(a, 'po', None)
    if z and po and dataz(z, 'z') > dataz(po, 'po'):
        print(f'⚠ --z ({z}) пізніша за --po ({po}): дати поміняно місцями')
        z, po = po, z
    return dataz(z, 'z') if z else None, dataz(po, 'po') if po else None


def cmd_zminy(a):
    k = potribna_kartka(a.akt, None, a.stattia)
    z, po = period(a)                                           # 4.5.0: --z / --po — лише події періоду
    prev, bulo, bez, buv_tekst, prev_r = None, False, [], False, None
    bez_u_periodi, ostanni_radky = [], None                  # 4.5.8: редакції періоду без тексту — змін у них не видно
    podii, stan_na_z = [], None                              # (дата або None для умовної, рядок)
    for r in k['redaktsii']:
        dd = ed2d(r['ed'])
        d = ukr(dd) or r['data_na_saiti']
        if not dd and r['ed'] != 'bez_redaktsii':
            d = f'{d} (умовна)'
        radky = tekst(k['nreg'], r['ed'])[0] if r['tekst'] else None
        if radky is None:                       # тексту редакції немає: зміну в ній не видно
            bez.append(d)
            if dd and not ((z and dd < z) or (po and dd > po)):
                bez_u_periodi.append(d)
            continue
        ostanni_radky = radky
        st = stattia_z(radky, a.stattia)
        cur_r = norm_apos(st) if st else None
        cur = '\n'.join(cur_r) if st else None
        if z and dd and dd < z:
            stan_na_z = (d, cur is not None)
        if 'Нова редакція' in (r.get('opys') or '') and buv_tekst:
            podii.append((dd, f'{d:12} ⚠ нова редакція акта ({", ".join(r["pidstava"]) or "—"}): нумерація статей до і після '
                              f'неї може не збігатися — стаття {a.stattia} до цієї дати може бути іншою нормою; '
                              f'історія лише після неї — --z {d}'))
        if cur != prev:
            prym = (f' (перед нею {len(bez)} ред. без тексту: {"–".join(dict.fromkeys((bez[0], bez[-1])))} — зміну могла внести будь-яка з них)'
                    if bez and prev is not None else '')
            if cur is None:
                ryadok = f'{d:12} статті немає в тексті{prym}'
            elif prev is None:
                # 4.5.0: «перша редакція в архіві» — лише якщо раніших текстів немає; інакше статтю додано (знову з'явилася)
                yak = ('знову є в тексті' if bulo else 'додано') if buv_tekst else 'стаття є в тексті (перша редакція в архіві)'
                ryadok = f'{d:12} {yak}' + (f', підстава {", ".join(r["pidstava"])}' if r['pidstava'] else '') + prym
            else:
                lp, zak = vyd_zminy(prev_r, cur_r, r['pidstava'])
                pid = ', '.join(zak) or '—'
                if len(r['pidstava']) > 1 and zak != r['pidstava']:
                    pid += f' (підстави редакції: {", ".join(r["pidstava"])})'
                diia = prymitky_pro_diiu(prev_r, cur_r) if lp else []
                vyd = (' лише примітки — ⚠ серед них про неконституційність, втрату чинності чи зупинення дії: перевірити, чи норма діяла'
                       if diia else ' лише примітки чи оформлення (норма та сама)' if lp else '')
                ryadok = f'{d:12} змінено{vyd}, підстава {pid}{prym}'
            podii.append((dd, ryadok))
            bulo = bulo or cur is not None
        prev, prev_r, bez, buv_tekst = cur, cur_r, [], True
    if ostanni_radky is None:
        sys.exit(f'{k["nreg"]}: в архіві немає тексту жодної редакції — історії статті не видно.')
    if not bulo:
        sys.exit(f'Статтю {norm_nomer(a.stattia)} не знайдено в жодній редакції {k["nreg"]}: {nema_statti(ostanni_radky, a.stattia)}. '
                 'Це не означає, що норма не змінювалася.')
    if z or po:
        print(f'Період: {ukr(z) if z else "з першої редакції"} – {ukr(po) if po else "останньої редакції"}'
              + ('; умовні редакції не показано' if po else ''))
        if z and stan_na_z:
            print(f'{stan_na_z[0]:12} чинна на {ukr(z)}: стаття ' + ('є в тексті' if stan_na_z[1] else 'відсутня'))
    pokazano = 0
    for dd, ryadok in podii:
        if dd is None and po:
            continue
        if dd and ((z and dd < z) or (po and dd > po)):
            continue
        print(ryadok)
        pokazano += 1
    if (z or po) and not pokazano:
        print('У редакціях періоду, тексти яких є в архіві, змін статті немає.' if bez_u_periodi else 'У періоді стаття не змінювалася.')
    if bez_u_periodi:
        print(f'⚠ {len(bez_u_periodi)} ред. {"періоду " if z or po else ""}без тексту в архіві ({"–".join(dict.fromkeys((bez_u_periodi[0], bez_u_periodi[-1])))}): '
              'зміни в них показано не за датою, а разом із наступною редакцією, що має текст, або не показано')
    if lyshe_v_kintsevykh(ostanni_radky, a.stattia):
        print('⚠ ' + lyshe_v_kintsevykh(ostanni_radky, a.stattia))
    if rezhym_z_daty(k):
        print(f'⚠ історія змін — з {ukr(rezhym_z_daty(k))} (режим «{k["rezhym"]}»): раніші зміни статті не показано')
    elif k['rezhym'] != 'povna':
        print(f'⚠ в архіві не всі редакції (режим «{k["rezhym"]}»)')
    # акт із кількох документів (КУпАП до 07.05.2017 — окремі документи): історія вище — лише в межах цього документа
    skor = next((r['skorocheno'] for r in perelik() if r['nreg'] == k['nreg']), '')
    baza = re.sub(r'\s*\(до \d{2}\.\d{2}\.\d{4}[^)]*\)', '', skor)
    inshi = [r for r in perelik() if r['nreg'] and r['nreg'] != k['nreg'] and r['rezhym'] != 'nemaie'
             and re.sub(r'\s*\(до \d{2}\.\d{2}\.\d{4}[^)]*\)', '', r['skorocheno']) == baza]
    m = re.match(r'\d+', str(a.stattia))                      # лише документи, що містять цю статтю
    if m:
        def mistyt(r):
            d = re.search(r'статті (\d+)\s*[-–]\s*(\d+)', r['nazva'])
            return not d or int(d.group(1)) <= int(m.group()) <= int(d.group(2))
        inshi = [r for r in inshi if mistyt(r)]
    if skor and inshi:
        print(f'⚠ показано історію лише в документі {k["nreg"]} ({skor}); решта історії акта — в інших документах: '
              + '; '.join(f"npa.py zminy {r['nreg']} {a.stattia}  ({r['skorocheno']})" for r in inshi))


def cmd_chastota(a):
    """4.5.0: рейтинг статей акта за кількістю змін у редакціях, що набрали чинності з --z по --po."""
    k = potribna_kartka(a.akt)
    sohodni = dt.date.today()
    z, po = period(a)
    po = po or sohodni
    realni = [r for r in k['redaktsii'] if ed2d(r['ed'])]
    if not realni:
        sys.exit('В акта немає переліку редакцій: історії змін в архіві немає.')
    baza = [r for r in realni if z and ed2d(r['ed']) < z]
    v_period = [r for r in realni if (not z or ed2d(r['ed']) >= z) and ed2d(r['ed']) <= po]
    if not baza:                         # редакції до --z немає: перша редакція періоду — вихідний текст
        baza, v_period = v_period[:1], v_period[1:]
    pop = []
    if rezhym_z_daty(k) and (not z or z < rezhym_z_daty(k)):
        pop.append(f'тексти редакцій в архіві — з {ukr(rezhym_z_daty(k))}: раніші зміни не враховано')
    elif k.get('rezhym') != 'povna' and not rezhym_z_daty(k):
        pop.append(f'режим «{k.get("rezhym")}»: в архіві не вся історія редакцій — рейтинг неповний')
    api = k.get('api') or {}
    if api.get('history_complete') is False and k.get('rezhym') == 'povna':
        pop.append('повноту історії редакцій не підтверджено: ' + str(api.get('history_reason') or ''))
    nova = [r for r in v_period if 'Нова редакція' in (r.get('opys') or '')]
    if nova:
        pop.append('у періоді є нова редакція акта (' + ', '.join(ukr(ed2d(r['ed'])) for r in nova)
                   + '): нумерація статей до і після неї може не збігатися — обмежте період датою нової редакції')
    umovni = [r for r in k['redaktsii'] if not ed2d(r['ed']) and r['ed'] != 'bez_redaktsii']
    if umovni:
        pop.append(f'умовні редакції ({len(umovni)}) не враховано: дата набрання чинності не настала')
    mayb = [r for r in v_period if ed2d(r['ed']) > sohodni]
    if mayb:
        pop.append('враховано редакції, що ще не набрали чинності: ' + ', '.join(ukr(ed2d(r['ed'])) for r in mayb))
    pizni = [r for r in realni if ed2d(r['ed']) > po]
    if pizni:
        pop.append(f'редакції після {ukr(po)} не враховано ({len(pizni)}; перша — {ukr(ed2d(pizni[0]["ed"]))})')
    skor = next((r['skorocheno'] for r in perelik() if r['nreg'] == k['nreg']), '')
    baza_skor = re.sub(r'\s*\(до \d{2}\.\d{2}\.\d{4}[^)]*\)', '', skor)
    inshi = [r['nreg'] for r in perelik() if r['nreg'] and r['nreg'] != k['nreg'] and r['rezhym'] != 'nemaie'
             and re.sub(r'\s*\(до \d{2}\.\d{2}\.\d{4}[^)]*\)', '', r['skorocheno']) == baza_skor]
    if skor and inshi and (not z or z < ed2d(realni[0]['ed'])):
        pop.append(f'показано лише документ {k["nreg"]}; решта історії акта — в документах ' + ', '.join(inshi))
    if po > data_perevirky(k):
        pop.append(f'архів перевірено станом на {ukr(data_perevirky(k))}; пізніші зміни можуть бути не враховані')

    def statti_red(r):
        radky = tekst(k['nreg'], r['ed'])[0] if r['tekst'] else None
        return None if radky is None else {n: norm_apos(v) for n, v in statti_z(radky).items()}

    if not v_period:
        for p in pop:
            print('⚠ ' + p)
        sys.exit(f'У періоді немає редакцій {k["nreg"]}: рахувати нічого (в архіві {len(realni)} ред., '
                 f'остання — {ukr(ed2d(realni[-1]["ed"]))}).')
    prev = statti_red(baza[-1]) if baza else None
    if prev is None:
        sys.exit(f'Тексту вихідної редакції ({ukr(ed2d(baza[-1]["ed"])) if baza else "—"}, режим «{k.get("rezhym")}») '
                 'в архіві немає — без неї зміни першої редакції періоду не видно. Змініть --z на дату редакції з текстом '
                 f'(npa.py redaktsii {k["nreg"]}) або візьміть текст із сайту.')
    if not prev:
        sys.exit(f'У тексті {k["nreg"]} статей не знайдено (акт поділено на пункти чи розділи) — chastota не застосовується; '
                 'використовуйте poshuk або tekst.')
    zminy, bez, vykhidni = {}, [], set(prev)
    for r in v_period:
        cur = statti_red(r)
        d = ukr(ed2d(r['ed']))
        if cur is None:
            bez.append(d)
            continue
        for n in set(prev) | set(cur):
            do, pislia = prev.get(n), cur.get(n)
            if do == pislia:
                continue
            lp, zak = vyd_zminy(do, pislia, r['pidstava'])
            vyd = 'додано' if do is None else ('немає в тексті' if pislia is None else ('примітки' if lp else 'змінено'))
            zminy.setdefault(n, []).append({'data': d, 'zakony': zak, 'vyd': vyd, 'bez_tekstu_pered': list(bez)})
        prev, bez = cur, []
    if bez:
        pop.append('без тексту в архіві (зміни в них не видно): ' + ', '.join(bez))
    pered_bez = sorted({x for v in zminy.values() for zm in v for x in zm['bez_tekstu_pered']})
    if pered_bez:
        pop.append('між деякими редакціями є редакції без тексту (' + ', '.join(pered_bez)
                   + '): зміну, показану наступною датою, могла внести будь-яка з них')

    def kilk(v):
        return sum(1 for zm in v if a.z_prymitkamy or zm['vyd'] != 'примітки')
    rei = sorted(((n, v) for n, v in zminy.items() if kilk(v)), key=lambda x: (-kilk(x[1]), [int(c) for c in x[0].split('-')]))
    if a.statti:
        tsili = [norm_nomer(x) for x in a.statti.split(',') if x.strip()]
        rei = [(n, zminy.get(n, [])) for n in tsili]
    pershyi = ukr(ed2d(v_period[0]['ed'])) if v_period else '—'
    print(f"{k['nazva']} ({k['nreg']})")
    print(f"Період: {ukr(z) if z else 'з першої редакції'} – {ukr(po)}; вихідна редакція — "
          f"{ukr(ed2d(baza[-1]['ed']))}; редакцій у періоді: {len(v_period)} (перша — {pershyi})")
    print('Зміною вважається кожна редакція, у якій текст статті відрізняється від попередньої'
          + ('' if a.z_prymitkamy else '; зміни лише приміток ({…}) чи оформлення старих текстів не рахуються (--z-prymitkamy — рахувати)') + '.')
    for p in pop:
        print('⚠ ' + p)
    print('—' * 40)
    nazvy = {}
    ost = statti_red(v_period[-1]) if v_period else None
    for n, v in (ost or {}).items():
        t = re.sub(r'^Стаття\s+\S+\.?\s*', '', v[0])
        nazvy[n] = t if len(t) <= 90 else t[:89].rsplit(' ', 1)[0] + '…'
    for i, (n, v) in enumerate(rei[:a.top] if not a.statti else rei, 1):
        if not v and n not in nazvy and n not in vykhidni:   # 4.5.11: «змін: 0» — лише для статті, яка є
            print(f'{i:>3}. Статтю {n} не знайдено в редакціях періоду: перевірити номер (це не означає, що норма не змінювалася)')
            continue
        print(f"{i:>3}. Стаття {n}{(' «' + nazvy[n] + '»') if nazvy.get(n) else ''} — змін: {kilk(v)}")
        if not a.korotko:
            for zm in v:
                if zm['vyd'] == 'примітки' and not a.z_prymitkamy:
                    continue
                vyd = {'додано': ' (додано)', 'немає в тексті': ' (статті немає в тексті)',
                       'примітки': ' (лише примітки чи оформлення)'}.get(zm['vyd'], '')
                print(f"       {zm['data']}{vyd} — {', '.join(zm['zakony']) or '—'}")
    if a.csv:
        with open(a.csv, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f, delimiter=';')
            w.writerow(['Стаття', 'Назва', 'Кількість змін', 'Дата набрання чинності редакції', 'Закон', 'Вид'])
            for n, v in rei:
                for zm in v:
                    w.writerow([n, nazvy.get(n, ''), kilk(v), zm['data'], ', '.join(zm['zakony']), zm['vyd']])
        print(f'Файл: {a.csv}')


def cmd_porivniaty(a):
    if a.z and a.po and dataz(a.z) > dataz(a.po):
        print(f'⚠ --z ({a.z}) пізніша за --po ({a.po}): дати поміняно місцями')
        a.z, a.po = a.po, a.z
    d1, d2 = dataz(a.z), dataz(a.po)
    n = norm_nomer(a.stattia)
    # акт із кількох документів (КУпАП до 07.05.2017): документ для кожної дати свій, а не лише за пізнішою датою
    k1, k2 = potribna_kartka(a.akt, d1, a.stattia), potribna_kartka(a.akt, d2, a.stattia)
    r1, p1 = redaktsiia_na(k1, d1)
    r2, p2 = redaktsiia_na(k2, d2)
    if not r1 or not r2:
        sys.exit('\n'.join('⚠ ' + p for p in p1 + p2))
    inshyi = k1['nreg'] != k2['nreg']
    e1, e2 = ukr(ed2d(r1['ed'])) or 'без редакцій', ukr(ed2d(r2['ed'])) or 'без редакцій'
    print(f"{k2['nazva']}, стаття {n}: редакція від {e1} → від {e2}")
    if inshyi:
        print(f"⚠ акт поділено на документи: на {ukr(d1)} — {k1['nreg']} ({k1['nazva']}), "
              f"на {ukr(d2)} — {k2['nreg']} ({k2['nazva']}); порівнюються тексти статті з різних документів")
    # 4.5.8: попередження обох редакцій (раніше губилися); про нову редакцію акта — лише якщо вона між датами
    zah = 'акт викладено в новій редакції'
    p1, p2 = [[p for p in pp if not p.startswith(zah)] for pp in (p1, p2)]
    for p in p1 + [p for p in p2 if p not in p1]:
        de = '' if p in p1 and p in p2 else f'[на {ukr(d1 if p in p1 else d2)}] '
        print(f'⚠ {de}{p}')
    nova = [x for x in k2['redaktsii'][1:] if not inshyi and ed2d(x['ed']) and 'Нова редакція' in (x.get('opys') or '')
            and ed2d(r1['ed']) and ed2d(r1['ed']) < ed2d(x['ed']) <= d2]
    if nova:
        print(f'⚠ між датами акт викладено в новій редакції ({", ".join(ukr(ed2d(x["ed"])) for x in nova)}): стаття {n} до і після '
              'неї може бути різною нормою — відповідну норму шукати за змістом (npa.py poshuk), а не за номером')
    t1, _ = tekst(k1['nreg'], r1['ed']); t2, _ = tekst(k2['nreg'], r2['ed'])
    if not inshyi and r1['ed'] == r2['ed']:
        print('Між цими датами редакція не змінювалася.')
        if t1 is not None and stattia_z(t1, n) is None:
            print(f'⚠ статті {n} в цій редакції немає: {nema_statti(t1, n)}')
        return
    if t1 is None or t2 is None:
        nemaie = [e for e, t in ((e1, t1), (e2, t2)) if t is None]
        sys.exit(f'Тексту редакції від {" і від ".join(nemaie)} в архіві немає: порівняння неможливе (це не означає, що стаття не змінилася).')
    s1, s2 = stattia_z(t1, n), stattia_z(t2, n)
    if s1 is None and s2 is None:                # 4.5.8: раніше — хибне «Текст статті не змінився»
        sys.exit(f'Статтю {n} не знайдено в жодній із двох редакцій: порівняння неможливе (це не означає, що норма не змінилася); '
                 + nema_statti(t2, n) + '.')
    zast = next((x for x in (lyshe_v_kintsevykh(t2, n), lyshe_v_kintsevykh(t1, n)) if x), '')
    if zast:
        print('⚠ ' + zast)
    if s1 is None or s2 is None:
        print(f'Статті {n} немає в редакції від {e1 if s1 is None else e2}: '
              + ('додано пізніше або змінено нумерацію.' if s1 is None else 'вилучено або змінено нумерацію.'))
        s1, s2 = s1 or [], s2 or []
    elif s1 == s2:
        print('Текст статті не змінився.'); return
    s1, s2 = norm_apos(s1), norm_apos(s2)
    if s1 == s2:
        print('Текст статті не змінився (різниця лише в написанні апострофа).'); return
    if s1 and s2 and _norma(s1) == _norma(s2):
        diia = prymitky_pro_diiu(s1, s2)
        if diia:
            print('⚠ Текст статті той самий, але додано примітку про неконституційність, втрату чинності чи зупинення дії — '
                  'перевірити, чи норма діяла на кожну з дат:')
        else:
            print('Текст статті не змінився (різниця лише в примітках чи оформленні):')
    for l in difflib.unified_diff(s1, s2, f'від {e1}', f'від {e2}', lineterm='', n=0):
        print(l)


_LAT2CYR = str.maketrans('aceiopxyABCEHIKMOPTX', 'асеіорхуАВСЕНІКМОРТХ')
_LAT_U_KYR = re.compile(r'(?<=[а-яіїєґА-ЯІЇЄҐ’\'])[aceiopxyABCEHIKMOPTX]+|[aceiopxyABCEHIKMOPTX]+(?=[а-яіїєґА-ЯІЇЄҐ’\'])')


def _dlia_poshuku(s):
    """Для порівняння: апостроф будь-якого коду, нерозривний пробіл = звичайний, кілька пробілів = один;
    4.5.0: латинські літери-двійники всередині кириличного слова («резервiстами» з латинською i — так у TXT API,
    на сайті кирилиця) — кириличні."""
    s = _LAT_U_KYR.sub(lambda m: m.group().translate(_LAT2CYR), s.translate(APOS))
    return re.sub(r'[ \t\xa0]+', ' ', s)


def _slovo_rx(w):
    """4.5.8: слово фрази; «*» — будь-яке закінчення (чи початок), межі слова — лише для слів із «*»."""
    t = r'\w*'.join(re.escape(x) for x in w.split('*'))
    return rf'(?<!\w){t}(?!\w)' if '*' in w else t


def vyraz_poshuku(fraza, slova=False):
    """4.5.8: перевірка рядка — фраза дослівно (як раніше) або з «*»; slova=True — усі слова в рядку, будь-який порядок."""
    ss = _dlia_poshuku(fraza.strip()).split()
    if slova:
        rr = [re.compile(_slovo_rx(w), re.I) for w in ss]
        return lambda l: all(r.search(l) for r in rr)
    r = re.compile(' '.join(_slovo_rx(w) for w in ss), re.I)
    return lambda l: bool(r.search(l))


def osnovy_slov(fraza):
    """4.5.8: підказка для порожнього результату — «істотний проступок» → «істотн* проступ*»."""
    return ' '.join(w if '*' in w or len(w) < 5 or not w.isalpha() else w[:max(4, len(w) - 2)] + '*'
                    for w in re.findall(r"[\w’'*-]+", _dlia_poshuku(fraza)))


def cmd_poshuk(a):
    if not str(a.fraza).replace('*', '').strip():
        sys.exit('Порожня фраза пошуку.')
    na = dataz(a.na)
    nregs = znaity(a.akt, na, vsi=True)
    if len(nregs) > 1:
        print(f'Акт складається з {len(nregs)} документів, чинних на {ukr(na)}: пошук у кожному.')
    slova = getattr(a, 'slova', False)
    je = vyraz_poshuku(a.fraza, slova)
    for nreg in nregs:
        k = kartka(nreg)
        if not k:
            sys.exit(f'{nreg}: акт є в переліку, але ще не завантажений в архів.')
        r, pop = redaktsiia_na(k, na)
        if not r:
            sys.exit('\n'.join('⚠ ' + p for p in pop))
        radky, _ = tekst(k['nreg'], r['ed'])
        if radky is None:
            sys.exit('Тексту цієї редакції в архіві немає.')
        print(shapka(k, r, na, pop)); print('—' * 40)
        st, n = '', 0
        nomery = {x[0]: x[2] for x in zaholovky(radky)}          # 4.5.12: «Стаття 191» із втраченим дефісом — це 19-1, як у stattia
        for i, l in enumerate(radky):
            m = ZAHOLOVOK.match(l)
            if m and not l.rstrip().endswith('…'):
                st = f'Стаття {nomery.get(i, m.group(1))}'
            elif MEZHA_KIN.match(l):
                st = l.strip()[:60]
            if je(_dlia_poshuku(l)):
                n += 1
                if n <= a.max:
                    # 4.5.12: обрізаний рядок позначено (раніше обривався без знака — неповна цитата виглядала як повна)
                    print(f'[{st or "—"}] {l[:400]}' + ('… [рядок обрізано: повністю — npa.py stattia або tekst]' if len(l) > 400 else ''))
        print(f'Знайдено рядків: {n}' + (f' (показано {a.max})' if n > a.max else ''))
        osn = osnovy_slov(a.fraza)
        if not n and osn and not (slova and osn == a.fraza.strip()):
            je2 = vyraz_poshuku(osn, True)
            m = sum(1 for l in radky if je2(_dlia_poshuku(l)))
            print(f'Дослівно немає. За основами слів (усі в одному рядку) — рядків: {m}'
                  + (f'; показати: npa.py poshuk "{a.akt}" "{osn}" --slova' + (f' --na {a.na}' if a.na else '') if m else ''))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('akty').set_defaults(f=cmd_akty)
    p = sp.add_parser('redaktsii'); p.add_argument('akt'); p.set_defaults(f=cmd_redaktsii)
    p = sp.add_parser('stattia'); p.add_argument('akt'); p.add_argument('stattia'); p.add_argument('--na')
    p.add_argument('--rozdil', help='лише стаття під заголовком, що містить цей текст (напр. «Протокол № 1»; 4.5.0)'); p.set_defaults(f=cmd_stattia)
    p = sp.add_parser('tekst'); p.add_argument('akt'); p.add_argument('--na'); p.add_argument('--ed', help='ідентифікатор редакції (напр. 201503286)'); p.set_defaults(f=cmd_tekst)
    p = sp.add_parser('zminy'); p.add_argument('akt'); p.add_argument('stattia')
    p.add_argument('--z', help='з дати (включно; можна рік; 4.5.0)'); p.add_argument('--po', help='по дату (включно; можна рік)'); p.set_defaults(f=cmd_zminy)
    p = sp.add_parser('chastota', help='які статті змінювалися найчастіше (4.5.0)'); p.add_argument('akt')
    p.add_argument('--z', help='з дати набрання чинності редакції (включно; можна рік: 2018)'); p.add_argument('--po', help='по дату (включно; без неї — сьогодні; можна рік: 2026)')
    p.add_argument('--top', type=int, default=10); p.add_argument('--statti', help='лише ці статті, через кому: 22,151')
    p.add_argument('--z-prymitkamy', action='store_true', help='рахувати й зміни лише приміток редакції {…}')
    p.add_argument('--korotko', action='store_true', help='без дат змін'); p.add_argument('--csv', help='зберегти всі зміни в CSV')
    p.set_defaults(f=cmd_chastota)
    p = sp.add_parser('porivniaty'); p.add_argument('akt'); p.add_argument('stattia'); p.add_argument('--z', required=True); p.add_argument('--po', required=True); p.set_defaults(f=cmd_porivniaty)
    p = sp.add_parser('poshuk'); p.add_argument('akt'); p.add_argument('fraza'); p.add_argument('--na'); p.add_argument('--max', type=int, default=30)
    p.add_argument('--slova', action='store_true', help='усі слова в одному рядку, у будь-якому порядку (4.5.8)'); p.set_defaults(f=cmd_poshuk)
    a = ap.parse_args()
    try:
        a.f(a)
    except getattr(SKH, 'SkhovyshcheError', ()) as exc:   # пошкоджене сховище — причина замість трасування
        sys.exit(f'Текст в архіві пошкоджено, йому не довіряти: {exc}. Норму взяти із сайту; архів — '
                 'skhovyshche.py perevirka <корінь>')


if __name__ == '__main__':
    main()
