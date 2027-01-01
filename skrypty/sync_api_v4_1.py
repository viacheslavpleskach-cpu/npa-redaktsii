#!/usr/bin/env python3
"""Безпечна безбраузерна синхронізація архіву npa-redaktsii (v4.2.0).

Автор: В'ячеслав Плескач.

Джерело: офіційний API data.rada.gov.ua (User-Agent: OpenData).
Формат архіву сумісний із skrypty/npa.py:
  akty/<nreg>/kartka.json
  akty/<nreg>/red/<YYYYMMDD>.txt

Ключові гарантії:
* кожен датований TXT перевіряється за HTTP-заголовком DocumentDate;
* поточний TXT перевіряється за datred з JSON-картки;
* відсутня/неправильна дата означає відмову від запису, а не підстановку іншої редакції;
* список редакцій доповнюється bulk-набором doc-update та верхньорівневим datred;
* умовні редакції 3000xxxx можна зберігати лише з явним --include-conditional
  та перевіркою спеціального DocumentDate (штучна дата 1100-MM-DD);
* старі метадані та події не втрачаються під час оновлення картки;
* інкрементальна синхронізація використовує повний набір doc-update, а не
  однодобовий список /laws/main/r.txt;
* локальний бюджет трафіку за замовчуванням обмежено 150 MiB/добу, залишаючи
  резерв від офіційного ліміту 200 MB/добу;
* лише офіційний API data.rada.gov.ua: robots.txt zakon.rada.gov.ua (User-Agent: *,
  Disallow: /) забороняє автоматичний доступ, тому HTML-сторінок скрипт не завантажує;
  акти поза API позначаються «оновлювати вручну»;
* старі офіційні номери підстав зберігаються; нові номери беруться з картки акта-підстави,
  а не виводяться евристично із суфікса nreg.

v4.6.0 (01.01.2027): чинна редакція — повторно, коли акт змінився на порталі після завантаження її тексту (otrymano у
картці). Портал виправляє тексти й заднім числом: у 2704-19 ed20261013 зник пп. 10 п. 7 розд. IX (Закон № 463-IX 2020 року),
а перевірений текст архіву лишався старим. Якщо зміст чинної редакції змінився, попередні редакції, де є ті самі старі
рядки, дістають позначку zadnim_chyslom і завантажуються повторно. --vidkhyleni ТЕКА — зберегти текст TXT API, який
синхронізатор не прийняв (старий текст лишився), для звірки із сайтом.

v4.5.9 (22.12.2026): редакції до 01.01.1970. Для них портал віддає правильний текст, але в DocumentDate ставить час зміни
файла (= Last-Modified), тож текст щодня відхилявся (994_535 ed19520320, 994_059 ed19630916 — звірено із сайтом у Chrome).
Такий текст приймається, лише якщо DocumentDate і Last-Modified — той самий момент, в архіві є чинна редакція акта і
текст відрізняється від усіх збережених редакцій; у шапці й картці (document_date_osnova) це зазначено.

v4.5.7 (20.12.2026): verify --json — other_prychyny (кількість інших цілей за причиною) і nechytani; текст, який
структурна перевірка не прочитала, позначається в dani/struktura.json («nechytanyi:<sha256>») і більше не тримає акт у
черзі щодня.

v4.5.6 (20.12.2026; після трьох незалежних рецензій): прогрес майбутніх редакцій за ed, окремий облік kept і deferred;
verify --json — future_targets, future_kept, other_targets; сигнали NPA_STOP. Офлайн-план перенесення стану з 4.5.2–4.5.3
без --spysok — plan_452.py. Транспорт 4.5.3 (ZIP doc-update не вводиться).

v4.5.3 (19.12.2026): verify --repair --nreg <акт> --spysok <файл> — відновлюються лише редакції з переліку; інші
відсутні тексти акта цим запуском не чіпаються (пакети додаткових комп'ютерів: кожне місце — свої редакції).

v4.5.2 (19.12.2026): тексти редакцій, що ще не набрали чинності (майбутні й умовні), verify --repair --include-legacy
завантажує повторно, коли акт змінився на порталі (dani/maibutni.json — api.doc_update_modified, за яким їх перевірено):
пізніший закон змінює таку редакцію під тим самим ідентифікатором (1404-19 ed20290101).

v4.5.1 (19.12.2026): verify --repair --include-legacy (денна порція NAS) один раз перевіряє struktura_loss і вже
збережені тексти verified (за SHA-256; перевірені без втрат — у dani/struktura.json): текст із втратою відновлюється за
HTML API, як позначена редакція, — без ручних позначок власника.

v4.5.0 (19.12.2026): struktura_loss — втрата дефісів верхніх індексів у заголовках статей за послідовністю заголовків
(«Стаття 191» між 19 і 20), без порівняння з іншою редакцією: для актів з одним текстом і першої завантаженої редакції;
у sync, verify --repair (позначені редакції) і після відновлення за HTML API.

v4.4.1 (18.12.2026): verify --include-conditional робить умовні редакції 3000xxxx актів у режимі povna очікуваними —
verify --repair --include-conditional дозавантажує відсутні умовні тексти (58 на 18.12.2026; NAS — денна порція).

v4.4.0 (18.12.2026): режим «povna:РРРР-ММ-ДД» у perelik_aktiv.csv — тексти редакцій з дати і редакції, чинної на цю
дату (Податковий кодекс — povna:2021-01-01); раніші — лише в переліку картки (history_complete = false з поясненням).
Відсутні очікувані тексти дозавантажує verify --repair (щоденна порція NAS); тижневий sync --changed не вважає
відсутніми тексти раніших дат. previous_text: якщо попередньої редакції в архіві немає — найближча наступна, щоб і
перша дозавантажена редакція звірялася на втрату верхніх індексів (з пізнішою, де індекси вже відновлено).

v4.3.1 (18.12.2026): звірка TXT/HTML під час відновлення індексів не зупиняється на «[ image ]» усередині рядка HTML
(формула-зображення; «[ image ],» у 1210-2011-п ed20250911) і на регістрі літер («РОЗДІЛ VIII» у TXT, «Розділ VIII» у
HTML і на сайті — 4061-17 ed20121202; береться написання HTML); позначки «зміст HTML відрізняється від TXT», поставлені
до 4.3.1, перевіряються ще раз (IMAGE_CASE_RECHECK_FROM; в архіві таких дві — обидві звірено в Chrome 18.12.2026).

v4.3.0 (18.12.2026): тексти читаються через skrypty/skhovyshche.py — у репозиторії вони зберігаються абзацами
(akty/<номер>/abzatsy.txt + sklad.json; 3,7 ГБ → 0,19 ГБ). Читання (verify, попередня редакція, аудит, pravka) працює
з обома форматами; запис нових текстів (sync, verify --repair, anomaly --record-separate) — лише в акт у форматі txt
(NAS, ПК): для акта в абзацах — SyncError з порадою (skhovyshche.py eksport). pravka в акті з абзацами оновлює шапку
через skhovyshche.zapysaty. Без файла skhovyshche.py поруч скрипт працює лише з txt.

v4.2.11 (16.12.2026): запис реєстру dani/manual_only.json під час sync не замінюється цілком — причину власника
(чи ruchna_perevirka картки акта з ручним джерелом поза zakon/data.rada.gov.ua) не перезаписує відповідь API, вона йде
в api_reason (Регламент ВРП vrp_52-0-15-17: sync --changed 16.12.2026 замінив причину на «HTTP 302 → …/go/a»).

v4.2.10 (15.12.2026): позначки «втрачено верхні індекси» з описом «HTML не перевірявся» (офлайн-відновлення карток
перерваного запуску, 4.2.6) перевіряються за HTML API один раз (UNCHECKED_RECHECK_FROM): раніше вони лишалися назавжди
(2456-17 ed20150101 в архіві; 2464-17 ed20121119 у пакеті A).

v4.2.9 (15.12.2026) додає (звірка в Chrome 15.12.2026 Податкового кодексу 2755-17 ed20261128):
* відновлення за HTML API розпізнає виноски верхнім індексом після слова («води підземні - 1 )» у HTML, «підземні1)» у TXT)
  і на початку рядка («- 1) З 1 січня …» / «1) З 1 січня …»): « - N» після не-цифри — необов'язкова позначка: якщо в TXT
  на цьому місці дефіс, це звичайне тире; якщо ні — виноска, вставляється дефіс, як і для інших індексів («підземні-1)»);
* символи формул: відновлення приймається й тоді, коли TXT втратив лише символи поза cp1251 («∑» → «е», «Σ» → «S»,
  «×» → «ґ», «≥» → «і»), без верхніх індексів; нова ознака symbol_loss — такий символ попередньої редакції (чи старого
  тексту) замінено одним символом cp1251 — запускає перевірку за HTML API так само, як втрата верхніх індексів
  (text_loss = superscript_loss + symbol_loss); у позначці — «верхні індекси чи символи формул (∑→е)»;
* позначки «втрачено верхні індекси» з описом «зміст HTML відрізняється від TXT», поставлені версіями до 4.2.9,
  перевіряються ще раз (FOOTNOTE_RECHECK_FROM); у звіті api_text_fix — і «vynosky».

v4.2.8 (13.12.2026) додає:
* текст ручного джерела поза zakon.rada.gov.ua / data.rada.gov.ua (Регламент ВРП — PDF сайту ВРП) verify більше не вважає
  date_mismatch через «джерело без /ed…»: він перевіряється за SHA-256 тексту, записаним у картці (verified або corrupt;
  без запису в картці — legacy_unverified).

v4.2.7 (13.12.2026) додає (звірка в Chrome 13.12.2026 нових актів 3460-20 ed20240921 і 4495-17 ed20261023):
* відновлення верхніх індексів за HTML API приймає дві відомі вади, які раніше зупиняли звірку TXT з HTML:
  - TXT API віддає символи шрифту Symbol як cp1251: «≥» → «і» (0xB3), «≤» → «Ј» (0xA3), «⋅» → «Ч» (0xD7) тощо;
    якщо на місці символу HTML стоїть символ, якого немає в cp1251, а в TXT — один інший символ, береться символ HTML;
  - HTML API подекуди замість тексту посилання подає його адресу зі значком («<a href="/go/2456-17">/go/2456-17
    <i class="fa fa-external-link"…></a>» замість «1»): такий фрагмент береться з TXT (до 12 символів без пробілів,
    найкоротший, після якого текст далі збігається);
  інші розбіжності TXT і HTML, як і раніше, лишають позначку;
* позначки «втрачено верхні індекси» з описом «зміст HTML відрізняється від TXT», поставлені версіями до 4.2.7,
  щоденна порція (verify --repair --include-legacy) і --api-text-issue перевіряють ще раз (SYMBOL_RECHECK_FROM).

v4.2.6 (13.12.2026) додає (за першими запусками на додаткових комп'ютерах 12–13.12.2026):
* локальний денний бюджет переходить на новий день і посеред запуску: запуск, що триває після 00:00, рахує
  трафік уже нової доби з нуля (раніше весь трафік записувався на нову добу, і наступного дня бюджет був
  вичерпаний ще до першого запиту);
* журнал запитів (--request-log) дописується після кожного запиту: якщо вікно закрито посеред запуску,
  журнал не втрачається;
* метадані тексту (SHA-256, DocumentDate, джерело, позначки про верхні індекси) зберігаються в
  .npa_cache/tekst_meta одразу після запису файла; якщо запуск перервано до запису картки (бюджет, закрите
  вікно), наступний запуск бере їх звідти. Для текстів, збережених перерваним запуском попередніх версій,
  SHA-256 і DocumentDate беруться з шапки файла, а втрату верхніх індексів перевіряє офлайн порівняння з
  попередньою редакцією (позначка api_text_issue з приміткою «HTML не перевірявся»);
* у підсумку — акт, на якому запуск зупинився за бюджетом, і скільки його текстів уже збережено;
* sync --doc-update-max-age-days N: повторно використовувати кеш doc-update.txt (≈17 MiB), якщо його
  отримано не раніше ніж N днів тому (для первинного завантаження нових актів; не для --changed).

v4.2.5 (13.12.2026) додає:
* порівняння старого тексту з API (legacy_matches_api) не зважає і на номер акта в посиланні без пробілів у
  дужках — «(448/96-ВР)», «(4038-12)» (лише форма номера на сайті; звичайні дужки «(2)», «(1-3)» порівнюються);
* позначки «зміст відрізняється» версії 4.2.4, у описі розбіжності яких є такий номер, щоденна порція один раз
  перевіряє повторно (NREG_REF_RECHECK_FROM); решту позначок 4.2.4 вдруге не перевіряє.

v4.2.4 (11.12.2026) додає:
* якщо TXT API відрізняється від старого тексту (зміст або втрачені верхні індекси), а текст HTML API тієї самої
  редакції (той самий DocumentDate) збігається зі старим текстом без втрати індексів, зберігається текст HTML API
  (text_source «html-api», api_text_fix.osnova «html-zbih-zi-starym»). Діагностика 11.12.2026: у КАС 2747-15,
  КУпАП 80731-10, КПК 4651-17, КК 2341-14 (2012–2014) TXT API містить текст іншої редакції окремих статей або зайві
  лапки, а HTML API постатейно збігається з текстом сайту;
* verify --repair --include-legacy --nreg … --ed … --pryiniaty-api --prychyna «…»: прийняти текст API для однієї
  редакції за рішенням власника (після звірки із сайтом), без порівняння зі старим текстом; рішення записується
  в картку (pryiniato_vlasnykom);
* позначки api_text_issue, поставлені версіями до 4.2.4, щоденна порція перевіряє повторно один раз;
* HTML-відповідь редакції в межах одного запуску завантажується один раз.

v4.2.3 (10.12.2026) додає:
* порівняння старого тексту з TXT API (legacy_matches_api) не зважає на розмітку TXT API, якої немає на
  сторінці сайту: межі «/-…-/», рамки таблиць «|», номери актів у посиланнях «( 254к/96-ВР )», HTML-сутності;
* HTML-сутності в тексті TXT API («Зп&sdot;Кс») записуються символами (clean_plain_text);
* щоденна порція один раз повторно перевіряє позначки api_text_issue (і втрата індексів, і розбіжність змісту),
  поставлені версіями до 4.2.3 (API_ISSUE_RECHECK_FROM); позначку, записану власником вручну, не перезаписує.

v4.2.2 (10.12.2026) додає:
* відновлення верхніх індексів за HTML API: діапазони («статтями 43-1-43-10») і римські номери
  («Розділ XII-1»); якщо TXT і HTML різняться лише в примітках у фігурних дужках (TXT API губить
  посилання на ВВР у переліку змін), береться текст HTML з відновленими дефісами (api_text_fix.osnova «html»);
* позначки про втрату індексів, поставлені попередніми версіями, verify --repair --include-legacy
  (щоденна порція) і --api-text-issue перевіряють один раз; api_check.versiia — версія перевірки.

v4.2.0 (29.11.2026) додає:
* дата з HTTP-заголовка DocumentDate — за київським часом, а не за GMT: портал повертає дату редакції
  разом із поточним часом доби, і з 00:00 до ~03:00 за Києвом дата за GMT — попередній день (раніше
  така відповідь відхилялася як «Сервер повернув редакцію від …»). База часових поясів — zoneinfo
  (Europe/Kyiv); без неї (Windows без пакета tzdata) — правило ЄС для EET/EEST.

v4.1.9 (27.11.2026) додає:
* відновлення верхніх індексів за HTML API: коли текст TXT API втратив «N-M» (заміна старого тексту
  чи нова редакція), завантажується .htm тієї самої редакції (у HTML — «15 - 1»); дефіси вставляються
  в текст TXT, інше не змінюється. Приймається лише тоді, коли DocumentDate HTML — та сама редакція,
  HTML без цих дефісів збігається з TXT символ у символ, індексів відносно старого тексту / попередньої
  редакції більше не втрачено, а старий текст (для заміни) збігається за legacy_matches_api;
  у картці — text_source «txt-api+html-api» і api_text_fix;
* verify --repair --api-text-issue — повторна перевірка всіх редакцій з позначкою api_text_issue.

v4.1.8 (24.11.2026) додає:
* захист від неточних TXT API: у частині редакцій TXT API втрачає верхні індекси
  («Стаття 151» замість «Стаття 15-1», «пунктом 2581» замість «258-1»), а КПК ed20140302 містить
  главу, якої в редакції на сайті немає (звірено 24.11.2026);
* verify --repair --include-legacy замінює старий текст лише тоді, коли зміст збігається
  (після нормалізації: зміст сторінки, поле пошуку, апостроф, примітки у фігурних дужках) і
  немає втрати верхніх індексів; інакше старий текст лишається, у картці — api_text_issue і
  api_check, і повторно така редакція не завантажується (лише з --force);
* sync: новий текст порівнюється з попередньою редакцією; втрата верхніх індексів → api_text_issue
  (текст зберігається — іншого немає) і попередження; npa.py показує попередження.

v4.1.7 (24.11.2026) додає:
* окремі редакції того самого дня (9–10-значний ідентифікатор порталу, напр. 2343-12:
  201301186): записуються лише командою anomaly --record-separate після перевірки TXT API
  (DocumentDate = перші 8 цифр, текст відмінний від ed<дата>); порядок у межах дня задає
  власник за карткою сайту (--order before/after), поле poriadok_u_dni; сортування —
  за датою, порядком у дні, ідентифікатором;
* ручне виправлення опису й підстави редакції (команда pravka, без мережі): поле
  ruchna_pravka має перевагу над API і старою карткою під час наступних sync.

v4.1 (23.11.2026) додає:
* консервативну повноту історії: некоректні ідентифікатори редакцій (напр. 2343-12:
  201301186) зберігаються з походженням, не підсумовуються з коректними і лишають
  повноту непідтвердженою, доки аномалію не вирішено документовано (команда anomaly);
* окремі поля edition_catalog_complete / unresolved_edition_ids / all_texts_verified;
* per-document modified із doc-update для sync --changed (зміни картки без нової редакції);
* явний status=0 очищає старий стан; невідомий статус не підміняється відомим;
* перевірку цілісності наявних текстів (verify): verified / legacy_unverified / corrupt /
  date_mismatch / missing; без змін файлів, відновлення — лише з --repair;
* оновлення довідника podia.txt за If-Modified-Since (не частіше разу на добу);
* реєстр актів поза API (dani/manual_only.json) зі статусом, причиною й датою перевірки;
* журнал HTTP-запитів (--request-log) і розширений облік трафіку.

Приклади (команди виконувати з кореня npa-redaktsii):
  python skrypty/sync_api_v4_1.py probe --nreg 2747-15 --ed 20230323
  python skrypty/sync_api_v4_1.py probe --nreg 2747-15 --ed 30000101
  python skrypty/sync_api_v4_1.py sync --nreg 2747-15
  python skrypty/sync_api_v4_1.py sync --all
  python skrypty/sync_api_v4_1.py sync --changed
  python skrypty/sync_api_v4_1.py sync --nreg 2747-15 --ed 30000101 --include-conditional
  python skrypty/sync_api_v4_1.py verify                    # аудит текстів, нічого не змінює
  python skrypty/sync_api_v4_1.py verify --repair --nreg 2747-15
  python skrypty/sync_api_v4_1.py anomaly --nreg 2343-12 --raw 201301186
  python skrypty/sync_api_v4_1.py anomaly --nreg 2343-12 --raw 201301186 --record-separate \
         --order before --opys "Нова редакція" --pidstava "4212-VI"
  python skrypty/sync_api_v4_1.py pravka --nreg 2343-12 --ed 20130118 --opys "Редакція" \
         --pidstava "5405-VI, 5410-VI, 5518-VI" --prychyna "звірено з карткою сайту 24.11.2026"
  python skrypty/sync_api_v4_1.py status --out reports/stan.md

Цей скрипт не є офіційним джерелом. Перед юридичним цитуванням звіряйте текст
із посиланням на відповідну редакцію на порталі Верховної Ради.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import email.utils
import hashlib
import html
import io
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote, urlparse


def _load_skhovyshche():
    """v4.3.0: тексти — через skrypty/skhovyshche.py (txt або абзаци). `python3 -I` не додає теку скрипта до шляхів
    імпорту, тому модуль підвантажується за шляхом. Без нього (стара копія скриптів) — запасний варіант лише для txt."""
    import importlib.util
    p = Path(__file__).resolve().parent / "skhovyshche.py"
    if p.exists():
        spec = importlib.util.spec_from_file_location("skhovyshche", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    class _Txt:  # лише формат txt
        SkhovyshcheError = RuntimeError

        @staticmethod
        def format_akta(d):
            return "txt"

        @staticmethod
        def redaktsii(d):
            return {x.stem for x in (d / "red").glob("*.txt")} if (d / "red").is_dir() else set()

        @staticmethod
        def tekst_path(d, ed):
            return d / "red" / f"{ed}.txt"

        @staticmethod
        def vymahaty_txt(d, dija="запис"):
            return None
    return _Txt


skh = _load_skhovyshche()

try:  # v4.2.0: київський час для DocumentDate (на Windows без пакета tzdata — запасне правило нижче)
    from zoneinfo import ZoneInfo
    try:
        KYIV_TZ = ZoneInfo("Europe/Kyiv")
    except Exception:  # noqa: BLE001 — стара база часових поясів знає лише «Europe/Kiev»
        KYIV_TZ = ZoneInfo("Europe/Kiev")
except Exception:  # noqa: BLE001 — немає zoneinfo або бази часових поясів
    KYIV_TZ = None

try:
    import requests
except ImportError as exc:  # pragma: no cover - runtime diagnostic
    raise SystemExit("Потрібен пакет requests: python -m pip install requests") from exc

DATA_HOST = "https://data.rada.gov.ua"
PUBLIC_HOST = "https://zakon.rada.gov.ua"
VERSION = "4.6.0"
USER_AGENT = "OpenData"
DOC_UPDATE_URL = f"{DATA_HOST}/ogd/zak/laws/data/csv/doc-update.txt"
PODIA_URL = f"{DATA_HOST}/ogd/zak/laws/data/csv/podia.txt"
DEFAULT_DAILY_BUDGET = 150 * 1024 * 1024  # резерв 50 MB від задекларованих 200 MB/добу
DATE_RE = re.compile(r"^\d{8}$")
CONDITIONAL_RE = re.compile(r"^3000\d{4}$")
SAME_DAY_RE = re.compile(r"^\d{9,10}$")   # окрема редакція того самого дня (ідентифікатор порталу)
MANUAL_ONLY_PATH = Path("dani") / "manual_only.json"
MANUAL_RECHECK_DAYS = 30
TEXT_STATES = ("verified", "legacy_unverified", "corrupt", "date_mismatch", "missing")
STATUS_BY_ID = {
    "0": "",  # «не визначено»: явний 0 очищає стан (див. resolve_status)
    "1": "Втратив чинність",
    "2": "Набирає чинності",
    "3": "Дію зупинено",
    "4": "Дію відновлено",
    "5": "Чинний",
    "6": "Не набрав чинності",
    "7": "Не застосовується",
    "8": "Частково набрав чинності",
    "9": "Втратив чинність крім окремих положень",
}
# Суфікси системного nreg, що позначають номер скликання ВРУ.
# Зберігаємо також сирий nreg, щоб не втрачати машинний ідентифікатор.
# Не виводимо офіційний номер із суфікса nreg: для старих документів це
# неоднозначно (напр., -14 може відповідати різним офіційним номерам).


def display_basis(value: str) -> str:
    """Безпечне відображення: без картки підстави повертаємо її nreg без вигадок."""
    return str(value).strip()



class SyncError(RuntimeError):
    """Загальна помилка синхронізації."""


class ManualOnlyError(SyncError):
    """Документ не підтримується потрібним JSON/TXT endpoint API."""


class BudgetExceeded(SyncError):
    """Досягнуто локальний обмежувач добового трафіку."""


class EditionDateMismatch(SyncError):
    """Сервер повернув текст редакції з іншою фактичною датою."""


def slug(nreg: str) -> str:
    return nreg.replace("/", "_").replace("\\", "_")


def encode_nreg(nreg: str) -> str:
    """Кодує кожен сегмент nreg окремо, залишаючи розділовий slash."""
    return "/".join(quote(part, safe="-_.~") for part in nreg.split("/"))


def parse_yyyymmdd(value: Any) -> str | None:
    if value is None or value == "":
        return None
    s = str(value).strip()
    if DATE_RE.fullmatch(s):
        try:
            dt.datetime.strptime(s, "%Y%m%d")
        except ValueError:
            return None
        return s
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y%m%d")
        except ValueError:
            pass
    return None


def valid_edition_id(value: Any) -> str | None:
    """Повертає звичайний YYYYMMDD або умовний 3000xxxx; інше відкидає."""
    s = str(value or "").strip()
    if CONDITIONAL_RE.fullmatch(s):
        return s
    return parse_yyyymmdd(s)


def edition_date(ed: Any) -> str | None:
    """Календарна дата редакції YYYYMMDD: для звичайної — сам ідентифікатор, для окремої
    редакції того самого дня (9–10 цифр) — перші 8 цифр; для умовної 3000xxxx — None."""
    s = str(ed or "").strip()
    if CONDITIONAL_RE.fullmatch(s):
        return None
    if DATE_RE.fullmatch(s):
        return parse_yyyymmdd(s)
    if SAME_DAY_RE.fullmatch(s):
        return parse_yyyymmdd(s[:8])
    return None


def edition_sort_key(item: dict[str, Any]) -> tuple[str, int, str]:
    """Порядок редакцій у картці: дата, порядок у межах дня (poriadok_u_dni), ідентифікатор.

    Умовні 3000xxxx ідуть після всіх календарних. npa.py бере останню редакцію з датою ≤ дати,
    тому для дня з кількома редакціями чинною на цей день вважається остання за порядком."""
    ed = str(item.get("ed", ""))
    try:
        order = int(item.get("poriadok_u_dni") or 0)
    except (TypeError, ValueError):
        order = 0
    return (ed[:8], order, ed)


def invalid_edition_reason(value: Any) -> str:
    """Пояснює, чому ідентифікатор редакції відхилено (для журналу аномалій)."""
    s = str(value or "").strip()
    if not s:
        return "порожнє значення"
    if not s.isdigit():
        return "містить нецифрові символи"
    if len(s) != 8:
        return f"{len(s)} цифр замість 8"
    return "неіснуюча календарна дата"


_MODIFIED_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M",
                     "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y%m%d%H%M%S", "%Y%m%d%H%M",
                     "%Y-%m-%d", "%d.%m.%Y", "%Y%m%d")


def parse_modified(value: Any) -> str | None:
    """Нормалізує поле modified із doc-update до 'YYYY-MM-DDTHH:MM:SS'.

    Невідомий формат повертає None: значення не вигадується (див. ТЗ v4.1, розд. 3.6).
    Unix-час (10 цифр) приймається лише в правдоподібному діапазоні 2000–2100 рр.
    """
    s = str(value or "").strip().strip('"')
    if not s:
        return None
    if re.fullmatch(r"\d{10}", s):
        stamp = int(s)
        if 946684800 <= stamp <= 4102444800:
            return dt.datetime.fromtimestamp(stamp, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        return None
    s2 = re.sub(r"(\.\d+)?([+-]\d{2}:?\d{2}|Z)?$", "", s)
    for fmt in _MODIFIED_FORMATS:
        try:
            return dt.datetime.strptime(s2, fmt).strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    return None


def date_display(ed: str | None) -> str:
    if not ed or ed.startswith("3000"):
        return ""
    return f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}"




def split_pidstava(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        raw = [str(x).strip() for x in value]
    else:
        raw = re.split(r"\s*[|;,]\s*", str(value))
    return [x for x in raw if x]


def _records(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, dict):
        record_keys = {"datred", "poddat", "ed", "date", "podid", "comment"}
        if record_keys.intersection(value):
            return [value]
        return list(value.values())
    return [value]


def _kyiv_offset_fallback(utc: dt.datetime) -> dt.timedelta:
    """Зсув київського часу без бази часових поясів: EET (+2) / EEST (+3) за правилом ЄС
    (з останньої неділі березня до останньої неділі жовтня, перехід о 01:00 UTC)."""
    def last_sunday(month: int) -> dt.datetime:
        d = dt.datetime(utc.year, month, 31, 1, 0, tzinfo=dt.timezone.utc)
        return d - dt.timedelta(days=(d.weekday() + 1) % 7)
    return dt.timedelta(hours=3 if last_sunday(3) <= utc < last_sunday(10) else 2)


def kyiv_date(value: dt.datetime) -> dt.date:
    """Календарна дата моменту за київським часом (v4.2.0).

    Портал повертає DocumentDate як «дата редакції + поточний час доби за Києвом», переведене в GMT
    (заміри 28–29.11.2026: «Fri, 15 Nov 2024 08:00:00 GMT» о 10:07 за Києвом і
    «Thu, 14 Nov 2024 23:00:00 GMT» о 01:06 для тієї самої ed20241115). Дата за GMT з 00:00 до ~03:00
    за Києвом — попередній день, тому дату беремо за київським часом. Без часового поясу — як є.
    """
    if value.tzinfo is None or value.utcoffset() is None:
        return value.date()
    if KYIV_TZ is not None:
        return value.astimezone(KYIV_TZ).date()
    utc = value.astimezone(dt.timezone.utc)
    return (utc + _kyiv_offset_fallback(utc)).date()


def _date_from_http_header(value: str | None) -> str | None:
    """Парсить DocumentDate; Last-Modified для цього не підходить."""
    if not value:
        return None
    value = value.strip()
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed:
            return kyiv_date(parsed).strftime("%Y%m%d")
    except (TypeError, ValueError, OverflowError):
        pass
    for fmt in ("%a, %d %b %Y", "%d.%m.%Y", "%Y-%m-%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(value, fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    return None


def header_value(headers: Any, name: str) -> str | None:
    wanted = name.lower()
    for key, value in (headers or {}).items():
        if str(key).lower() == wanted:
            return str(value)
    return None


def _conditional_header_matches(raw: str | None, requested_ed: str) -> bool:
    """Перевіряє штучний DocumentDate для умовних 3000xxxx.

    Портал повертає від'ємний Unix timestamp, який для 30000101 відповідає
    даті 1100-01-01 UTC. Валідація приймає лише точний штучний день 1100-MM-DD,
    що відповідає MMDD із запитаного ідентифікатора. Будь-яке інше значення
    відхиляється. Це окрема перевірка, не звичайна календарна дата.
    """
    if not raw or not re.fullmatch(r"-?\d+", raw.strip()):
        return False
    try:
        stamp = int(raw.strip())
        epoch = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
        actual = (epoch + dt.timedelta(seconds=stamp)).date()
        expected = dt.date(1100, int(requested_ed[4:6]), int(requested_ed[6:8]))
        return actual == expected
    except (ValueError, OverflowError, OSError):
        return False


POCHATOK_UNIX = "19700101"


def do_1970(ed: str | None) -> bool:
    """Датована редакція до 01.01.1970 (умовні 3000xxxx — ні)."""
    day = edition_date(ed)
    return bool(day) and day < POCHATOK_UNIX


def zaminena_data_do_1970(headers: Any, requested_ed: str | None) -> str | None:
    """v4.5.9: день, який портал поставив у DocumentDate замість дати редакції до 1970 року, або None.

    Дату до 01.01.1970 портал не передає: DocumentDate дорівнює Last-Modified (22.12.2026: 994_535 ed19520320 —
    обидва «Fri, 28 Sep 2018 09:05:05 GMT»), хоча тіло — саме запитана редакція. Для решти редакцій DocumentDate —
    дата редакції з поточним часом доби, тож збіг із Last-Modified до секунди означає, що дати немає, а не що
    повернуто іншу редакцію."""
    if not do_1970(requested_ed):
        return None
    moments = []
    for name in ("DocumentDate", "Last-Modified"):
        try:
            moments.append(email.utils.parsedate_to_datetime(str(header_value(headers, name) or "").strip()))
        except (TypeError, ValueError, OverflowError):
            return None
    if None in moments or moments[0] != moments[1]:
        return None
    return kyiv_date(moments[0]).strftime("%Y%m%d")


def validate_document_date(headers: Any, *, requested_ed: str | None = None,
                           expected_current_ed: str | None = None,
                           allow_unversioned_current: bool = False,
                           allow_conditional: bool = False) -> str:
    """Перевіряє фактичну дату відповіді API до будь-якого запису файлу."""
    raw = header_value(headers, "DocumentDate")
    if requested_ed and requested_ed.startswith("3000"):
        if allow_conditional and _conditional_header_matches(raw, requested_ed):
            return requested_ed
        raise EditionDateMismatch(
            f"DocumentDate для умовної редакції {requested_ed} не підтверджує її штучний день 1100-MM-DD; "
            "текст не збережено."
        )
    actual = _date_from_http_header(raw)
    if not actual:
        raise EditionDateMismatch(
            "Сервер не надав коректного заголовка DocumentDate; текст не збережено."
        )
    if requested_ed:
        expected = edition_date(requested_ed) or requested_ed
    else:
        expected = expected_current_ed
        if not expected and allow_unversioned_current:
            return actual
        if not expected:
            raise EditionDateMismatch(
                "Немає datred у картці для перевірки поточного тексту; текст не збережено."
            )
    if actual != expected and zaminena_data_do_1970(headers, requested_ed):
        return expected   # v4.5.9; зміст додатково перевіряє osnova_do_1970
    if actual != expected:
        raise EditionDateMismatch(
            f"Сервер повернув редакцію від {date_display(actual)}, "
            f"але було запитано/очікувалося {date_display(expected)}. Текст не збережено."
        )
    return actual


def decode_text(raw: bytes, *, preferred: str = "utf-8") -> str:
    # Спершу строгий UTF-8: байти cp1251 з кирилицею майже ніколи не є коректним UTF-8,
    # а навпаки декодування cp1251 «успішне» завжди (дає mojibake).
    for encoding in ("utf-8-sig", preferred, "cp1251"):
        try:
            return raw.decode(encoding).replace("\ufeff", "")
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace").replace("\ufeff", "")


_ENTITY_RE = re.compile(r"&(?:[a-zA-Z]{2,8}|#\d{2,5});")


def clean_plain_text(text: str) -> str:
    # Не нормалізуємо апострофи, пробіли чи юридичний текст; лише EOL/BOM.
    # v4.2.3: HTML-сутності, які TXT API лишає в тексті («Зп&sdot;Кс»), — символами («Зп⋅Кс»).
    text = _ENTITY_RE.sub(lambda m: html.unescape(m.group(0)), text)
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


# v4.1.8: перевірка тексту API відносно наявного тексту (старого імпорту або попередньої редакції).
_SUP_TOKEN_RE = re.compile(r"(?<![\d.\-/])(\d{1,4})-(\d{1,2})(?![\d\-])")
_VVR_RE = re.compile(r"\(Відомості[^()]*(?:\([^()]*\)[^()]*)*\)")
_PAGE_JUNK = {"×", "Знайти:", "Пошук", "закрити", "Мінімальна довжина слова — 3 символи, не більше 4 слів..."}


def superscript_loss(reference: str, new: str, limit: int = 20) -> list[str]:
    """Позначення з верхнім індексом (через дефіс, «15-1», «258-1»), які в новому тексті втратили дефіс.

    Позначення вважається втраченим, якщо в новому тексті немає «N-M», але є «NM» у тому самому
    контексті (10 символів перед ним, без пробілів, апостроф уніфіковано) хоча б для одного
    входження — так відсіюються збіги з іншими числами (напр. номер ВВР)."""
    def norm(x: str) -> str:
        return re.sub(r"\s+", "", re.sub(r"[’ʼ`´]", "'", x))
    lost: list[str] = []
    checked: set[str] = set()
    new_flat = norm(new)
    occurrences: dict[str, list[int]] = {}
    for m in _SUP_TOKEN_RE.finditer(reference):
        lst = occurrences.setdefault(m.group(0), [])
        if len(lst) < 50:
            lst.append(m.start())
    for tok, starts in occurrences.items():
        if tok in checked:
            continue
        checked.add(tok)
        if re.search(r"(?<![\d.\-/])" + re.escape(tok) + r"(?![\d\-])", new):
            continue
        joined = tok.replace("-", "")
        for st in starts:
            ctx = norm(reference[max(0, st - 30):st])[-10:]
            if ctx and (ctx + joined) in new_flat:
                lost.append(tok)
                break
        if len(lost) >= limit:
            break
    return lost


def symbol_loss(reference: str, new: str, limit: int = 10) -> list[str]:
    """v4.2.9: символи поза cp1251 (≥ ≤ ∑ Σ × …), які в новому тексті замінено одним символом cp1251.

    TXT API віддає символи шрифту Symbol кодом cp1251 («≥» → «і», «∑» → «е», «Σ» → «S»). Символ вважається
    втраченим, якщо в новому тексті на місці хоча б одного його входження (8 символів перед і 4 після, без
    пробілів) стоїть інший символ cp1251, а сам символ там відсутній. Повертає позначки «∑→е»."""
    def norm(x: str) -> str:
        return re.sub(r"\s+", "", re.sub(r"[’ʼ`´]", "'", x))
    ref, cur = norm(reference), norm(new)
    lost: list[str] = []
    for ch in sorted({c for c in ref if _not_cp1251(c)}):
        seen = 0
        for m in re.finditer(re.escape(ch), ref):
            if seen >= 50:
                break
            seen += 1
            before, after = ref[max(0, m.start() - 8):m.start()], ref[m.end():m.end() + 4]
            if len(before) < 4 or any(_not_cp1251(c) for c in before + after):
                continue
            if before + ch + after in cur:
                continue
            k = cur.find(before)
            hit = ""
            while k >= 0 and not hit:
                x = cur[k + len(before):k + len(before) + 1]
                if x and x != ch and not _not_cp1251(x) and cur.startswith(after, k + len(before) + 1):
                    hit = x
                k = cur.find(before, k + 1)
            if hit:
                lost.append(f"{ch}→{hit}")
                break
        if len(lost) >= limit:
            break
    return lost


_ZAHOLOVOK_RE = re.compile(r"^(?:Стаття|СТАТТЯ)\s+(\d+(?:-\d+)*)(?:\.(?:\s|$)|\s*$|\s+(?=[А-ЯІЇЄҐ«\"'({]))", re.M)


def struktura_loss(body: str) -> list[str]:
    """v4.5.0: втрачені дефіси верхніх індексів у заголовках статей — без порівняння з іншою редакцією.

    Для актів з одним текстом (режим chynna, перша завантажена редакція) previous_text немає, і superscript_loss
    нічого не бачить (ПК ed20261213, 265/95-вр ed20260626, 4452-17 ed20261004 — «Стаття 211» між 21 і 22).
    Заголовок b вважається втраченим «a-…», якщо перед ним є заголовок a (між ними — лише номери, що починаються
    з a і довші), а наступний заголовок з іншим початком c: a < c < b. Той самий алгоритм — npa.py zaholovky.
    Повертає позначки «21-1» (як superscript_loss)."""
    radky = body.split("\n")
    vsi = [(i, m.group(1)) for i, l in enumerate(radky) if (m := _ZAHOLOVOK_RE.match(l))]
    count: dict[str, int] = {}
    for _, n in vsi:
        count[n] = count.get(n, 0) + 1
    seq: list[str] = []
    for i, n in vsi:   # рядки змісту — лише для номерів, що повторюються (як npa.zaholovky)
        l = radky[i]
        if count[n] > 1:
            nxt = next((x for x in radky[i + 1:i + 3] if x.strip()), "")
            zmist = l.rstrip().endswith("…") or (
                (_ZAHOLOVOK_RE.match(nxt) or re.match(r"^(Розділ|РОЗДІЛ|Глава|ГЛАВА|Параграф|§|Книга|КНИГА)", nxt)
                 or nxt.rstrip().endswith("…"))
                and not re.search(r"\{|виключено|втратил", l, re.I) and len(l) < 200)
            if zmist:
                continue
        seq.append(n)
    lost: list[str] = []
    for j, b in enumerate(seq):
        if "-" in b or len(b) < 2:
            continue
        for L in range(len(b) - 1, 0, -1):
            a = b[:L]
            k = j - 1
            while k >= 0 and seq[k] != a and seq[k].startswith(a) and len(seq[k]) > len(a):
                k -= 1
            if k < 0 or seq[k] != a:
                continue
            c = next((x for x in seq[j + 1:] if not x.startswith(a) or x == a), None)
            if c and "-" not in c and c != a and int(a) < int(c) < int(b):
                tok = f"{a}-{b[L:]}"
                if tok not in lost:
                    lost.append(tok)
                break
    return lost


STRUKTURA_FILE = "struktura.json"
# v4.5.7: текст, який структурна перевірка не змогла прочитати, позначається в dani/struktura.json значенням
# «nechytanyi:<sha256>» — щоб він не повертався в чергу щодня; коли текст замінено (інший SHA-256), — перевірка знову.
NECHYTANYI = "nechytanyi:"


def struktura_targets(root: Path, report: list[dict[str, Any]], seen: set[tuple[str, str]],
                      dry_run: bool = False) -> list[tuple[str, dict[str, str]]]:
    """v4.5.1: одноразова структурна перевірка вже збережених перевірених текстів (verified).

    Тексти, збережені до 4.5.0 без порівняння з іншою редакцією (режим chynna, перша завантажена редакція), могли
    втратити дефіси верхніх індексів непоміченими (стрес-тест 19.12.2026: ПК ed20261213, 265/95-вр ed20260626,
    4452-17 ed20261004). Кожен текст перевіряється struktura_loss один раз — за SHA-256 з картки: перевірені без
    втрат записуються в dani/struktura.json ({"<nreg>": {"<ed>": "<sha256>"}}), тож наступні порції читають лише
    нові чи змінені тексти. Текст із втратою стає ціллю verify --repair (відновлення за HTML API, як для позначених
    редакцій) і в файл не записується, доки його не відновлено; редакції з позначкою «верхні індекси» пропускаються —
    їх веде needs_issue_recheck."""
    path = root / "dani" / STRUKTURA_FILE
    try:
        done = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(done, dict):
            raise ValueError("не об'єкт")
    except (ValueError, OSError) as exc:
        print(f"⚠ dani/{STRUKTURA_FILE} не прочитано ({exc}); структурна перевірка — заново")
        done = {}
    out: list[tuple[str, dict[str, str]]] = []
    changed = False
    checked = found = 0
    for r in report:
        nreg = r["nreg"]
        c = _load_old_card(root, nreg) or {}
        entries = {x.get("ed"): x for x in c.get("redaktsii", [])}
        d = root / "akty" / slug(nreg)
        for it in r["items"]:
            ed = it.get("ed")
            if it.get("state") != "verified" or not ed or ed == "bez_redaktsii" or (nreg, ed) in seen:
                continue
            e = entries.get(ed) or {}
            sha = e.get("sha256") or ""
            if not sha or (isinstance(done.get(nreg), dict) and done[nreg].get(ed) in (sha, NECHYTANYI + sha)) \
                    or "верхні індекси" in (e.get("api_text_issue") or ""):
                continue
            try:
                raw = skh.chytaty(d, ed, perevirka=False)
                if raw is None:
                    raise ValueError("тексту немає")
                body = split_text_file(raw.decode("utf-8"))[1] if raw.startswith(b"# ") else raw.decode("utf-8")
            except Exception as exc:  # noqa: BLE001
                # v4.5.7: раніше такий текст мовчки пропускався й лишався в other_targets назавжди.
                print(f"{nreg} {ed}: текст не прочитано для структурної перевірки ({exc}) — позначено "
                      f"«{NECHYTANYI}…» у dani/{STRUKTURA_FILE}; потрібна звірка власника")
                if not isinstance(done.get(nreg), dict):
                    done[nreg] = {}
                done[nreg][ed] = NECHYTANYI + sha
                changed = True
                continue
            checked += 1
            lost = struktura_loss(body)
            if lost:
                found += 1
                print(f"{nreg} {ed}: структурна перевірка — імовірно втрачено верхні індекси ({', '.join(lost[:5])}); "
                      "відновлення за HTML API")
                out.append((nreg, it))
            else:
                if not isinstance(done.get(nreg), dict):
                    done[nreg] = {}
                done[nreg][ed] = sha
                changed = True
    if checked:
        print(f"Структурна перевірка збережених текстів: перевірено {checked}, з імовірною втратою індексів {found}")
    if changed and not dry_run:
        atomic_write(path, (json.dumps(done, ensure_ascii=False, indent=0, sort_keys=True) + "\n").encode("utf-8"))
    return out


MAIBUTNI_FILE = "maibutni.json"


def _maibutnia(ed: str | None, today: str) -> bool:
    """Редакція, що ще не набрала чинності: умовна (3000xxxx) або з датою пізніше за сьогодні."""
    return bool(ed) and (ed.startswith("3000") or (len(ed) == 8 and ed.isdigit() and ed > today))


def maibutni_targets(root: Path, report: list[dict[str, Any]], seen: set[tuple[str, str]],
                     today: str | None = None, include_conditional: bool = False
                     ) -> tuple[list[tuple[str, dict[str, str]]], dict[str, dict[str, Any]]]:
    """v4.5.5: повертає майбутні/умовні редакції, які ще потребують повторної перевірки.

    Стан зберігається окремо за кожною редакцією, а не одним маркером на весь акт. Це необхідно для
    `verify --repair --nreg ... --spysok ...`: кілька пакетів можуть обробляти різні редакції одного акта
    в окремих запусках. Маркер `modified` записується як завершений лише після перевірки кожного ed.

    Новий формат dani/maibutni.json:
      {"<nreg>": {"modified": "...", "expected": ["YYYYMMDD", ...],
                  "checked": ["YYYYMMDD", ...], "kept": [], "deferred": [], "complete": true}}

    Старий формат {"<nreg>": "<modified>"} не містить доказу перевірки за кожним ed. Тому під час
    одноразової міграції його не вважаємо достатнім: усі актуальні майбутні редакції перевіряються ще раз.
    """
    today = today or dt.date.today().strftime("%Y%m%d")
    path = root / "dani" / MAIBUTNI_FILE
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(state, dict):
            raise ValueError("не об'єкт")
    except (ValueError, OSError) as exc:
        print(f"⚠ dani/{MAIBUTNI_FILE} не прочитано ({exc}); майбутні редакції — перевірка заново")
        state = {}

    out: list[tuple[str, dict[str, str]]] = []
    pending: dict[str, dict[str, Any]] = {}
    for r in report:
        nreg = r["nreg"]
        c = _load_old_card(root, nreg) or {}
        mod = str((c.get("api") or {}).get("doc_update_modified") or "")
        if not mod:
            continue

        # Усі майбутні/умовні редакції з картки-звіту входять до контрольного переліку незалежно від
        # їх поточного стану. Відсутні/пошкоджені/legacy-цілі вже додаються іншими гілками repair;
        # тут додаємо лише verified, які інакше не потрапили б до targets.
        candidates = [it for it in r["items"] if _maibutnia(it.get("ed"), today)]
        if not include_conditional and rezhym_osnova(r.get("mode", ""))[0] == "povna":
            present = {it["ed"] for it in candidates}
            candidates.extend({"ed": e["ed"], "state": "missing"} for e in c.get("redaktsii", [])
                              if (e.get("ed") or "").startswith("3000") and e["ed"] not in present)
        expected = sorted({str(it["ed"]) for it in candidates})
        old = state.get(nreg)
        if not expected and not isinstance(old, dict):
            continue
        valid = {it["ed"] for it in candidates if it["state"] == "verified"}
        checked = set()
        if isinstance(old, dict) and old.get("modified") == mod:
            saved = old.get("checked")
            if isinstance(saved, list) and all(isinstance(x, str) for x in saved):
                checked = valid.intersection(saved)
        issues = {e.get("ed") for e in c.get("redaktsii", []) if e.get("api_text_issue")}
        kept = {it["ed"] for it in candidates
                if it["state"] == "legacy_unverified" and it["ed"] in issues}
        deferred = [ed for ed in expected if ed.startswith("3000") and not include_conditional
                    and ed not in checked and ed not in kept]
        pending[nreg] = {"modified": mod, "expected": expected, "checked": sorted(checked),
                         "kept": sorted(kept), "deferred": deferred}
        for it in candidates:
            ed = str(it["ed"])
            # Умовні редакції залишаються в expected/checked, але не стають мережевою ціллю без
            # явного --include-conditional. Інакше кожен запуск без цього прапорця повторно
            # знаходив би їх, після чого run_verify пропускав би їх у циклі repair.
            if ed.startswith("3000") and not include_conditional:
                continue
            if ed in checked or it.get("state") != "verified" or (nreg, ed) in seen:
                continue
            out.append((nreg, dict(it, onovlennia="1")))

    if out:
        print(f"Майбутні й умовні редакції: повторна перевірка тексту — {len(out)} у {len({n for n, _ in out})} актах")
    return out, pending


def zapysaty_maibutni(root: Path, pending: dict[str, dict[str, Any]],
                      done: set[tuple[str, str]], retained=()) -> None:
    """Зараховуємо тільки успішно збережені редакції. Розбіжності потребують рішення."""
    if not pending:
        return
    path = root / "dani" / MAIBUTNI_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not isinstance(data, dict):
            data = {}
    except (ValueError, OSError):
        data = {}

    changed = False
    for nreg, item in pending.items():
        mod = str(item.get("modified") or "")
        expected = sorted({str(x) for x in item.get("expected", [])})
        checked = {str(x) for x in item.get("checked", [])}
        checked.update(ed for n, ed in done if n == nreg)
        checked.intersection_update(expected)
        kept = set(item["kept"]) | {ed for n, ed in retained if n == nreg}
        kept = (kept & set(expected)) - checked
        record = {**item, "checked": sorted(checked), "kept": sorted(kept),
                  "deferred": sorted(set(item["deferred"]) - checked - kept),
                  "complete": set(expected).issubset(checked)}
        if kept and data.get(nreg) != record:
            print(f"{nreg}: потребують звірки з сайтом — {', '.join(sorted(kept))}")
        if data.get(nreg) != record:
            data[nreg] = record
            changed = True
    if not changed:
        return
    atomic_write(path, (json.dumps(data, ensure_ascii=False, indent=0, sort_keys=True) + "\n").encode("utf-8"))


# ------------------------------------------------ v4.6.0: чинна редакція і зміни заднім числом
# Тексти API збирають з 24.11.2026; якщо часу завантаження в картці немає (тексти до 4.6.0), перевіряється лише акт,
# змінений на порталі з цієї дати: інакше текст завантажено вже після зміни.
PERSHI_TEKSTY_API = "2026-11-24"
# Запас: пояс часу поля modified у doc-update порталом не описаний.
ZAPAS_MODIFIED_H = 3
ZADNIM_MIB_ZA_ZAPUSK = 40
ONOVLENNIA_ZBEREZHENYKH = ("chynna", "zadnim_chyslom")


def zaraz_kyiv() -> str:
    """Час завантаження тексту для картки (otrymano): Київ, без поясу, як modified у doc-update."""
    utc = dt.datetime.now(dt.timezone.utc)
    return (utc + _kyiv_offset_fallback(utc)).strftime("%Y-%m-%dT%H:%M:%S")


def zastarilyi_za_modified(entry: dict[str, Any], mod: str) -> bool:
    """Чи завантажено текст редакції до останньої зміни акта на порталі."""
    try:
        zmina = dt.datetime.fromisoformat(mod)
    except ValueError:
        return False
    try:
        otrymano = dt.datetime.fromisoformat(str(entry.get("otrymano") or ""))
    except ValueError:
        return mod[:10] >= PERSHI_TEKSTY_API
    return otrymano < zmina + dt.timedelta(hours=ZAPAS_MODIFIED_H)


def chynna_redaktsiia(editions: list[dict[str, Any]], today: str) -> dict[str, Any] | None:
    """Остання редакція картки, що вже набрала чинності."""
    cands = [e for e in editions if not str(e.get("ed") or "").startswith("3000")
             and (edition_date(e.get("ed")) or "9") <= today]
    return max(cands, key=edition_sort_key) if cands else None


def chynni_targets(root: Path, report: list[dict[str, Any]], seen: set[tuple[str, str]], today: str | None = None,
                   mezha_mib: float | None = None) -> list[tuple[str, dict[str, str]]]:
    """v4.6.0: перевірені тексти, які треба завантажити повторно: чинна редакція, якщо акт змінено на порталі після її
    завантаження, і редакції з позначкою zadnim_chyslom (новіші — першими). mezha_mib обмежує позначені редакції одного
    акта за запуск: решта чекає наступної порції. Стан — у картці, окремого файла немає."""
    today = today or dt.date.today().strftime("%Y%m%d")
    out: list[tuple[str, dict[str, str]]] = []
    for r in report:
        nreg = r["nreg"]
        c = _load_old_card(root, nreg) or {}
        mod = str((c.get("api") or {}).get("doc_update_modified") or "")
        if not mod:
            continue   # акт поза API (локальні акти ВРП, ручне оновлення)
        verified = {it["ed"]: it for it in r["items"] if it.get("state") == "verified"}
        chynna = chynna_redaktsiia(c.get("redaktsii", []), today)
        ed = (chynna or {}).get("ed")
        if ed in verified and (nreg, ed) not in seen and zastarilyi_za_modified(chynna, mod):
            out.append((nreg, dict(verified[ed], onovlennia="chynna")))
        obsiah = 0
        for e in sorted(c.get("redaktsii", []), key=edition_sort_key, reverse=True):
            x = e.get("ed")
            if not e.get("zadnim_chyslom") or x not in verified or (nreg, x) in seen \
                    or any(n == nreg and i["ed"] == x for n, i in out):
                continue
            path = skh.tekst_path(root / "akty" / slug(nreg), x)
            rozmir = path.stat().st_size if path.exists() else 0
            if mezha_mib is not None and obsiah and obsiah + rozmir > mezha_mib * 1024 * 1024:
                break
            obsiah += rozmir
            out.append((nreg, dict(verified[x], onovlennia="zadnim_chyslom")))
    return out


def _riadky_zmistu(body: str) -> list[str]:
    """Рядки змісту для порівняння: без приміток, посилань на ВВР, пробілів і форми апострофів."""
    while (bez := re.sub(r"\{[^{}]*\}", "", body)) != body:   # примітки й перелік змін у шапці займають кілька рядків
        body = bez
    return [x for x in (_VVR_RE.sub("", _flat_content(ln)) for ln in body.split("\n")) if x]


KOROTKYI_RIADOK = 25


def stari_mistsia(old_body: str, new_body: str) -> list[tuple[str, ...]]:
    """Місця старого тексту, яких у новому вже немає: рядок, а для короткого рядка чи вставки — пара сусідніх рядків."""
    a, b = _riadky_zmistu(old_body), _riadky_zmistu(new_body)
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    res: list[tuple[str, ...]] = []
    for op, x, y, _m, _n in difflib.SequenceMatcher(None, a[i:len(a) - j], b[i:len(b) - j], autojunk=False).get_opcodes():
        x, y = x + i, y + i
        if op == "equal":
            continue
        if op == "insert":
            res.append(tuple(a[max(0, x - 1):x + 1]))
            continue
        for k in range(x, y):
            res.append((a[k],) if len(a[k]) >= KOROTKYI_RIADOK else tuple(a[max(0, k - 1):k + 1]))
    return [m for m in dict.fromkeys(res) if m]


def maie_mistse(body: str, mistsia: list[tuple[str, ...]]) -> bool:
    L = _riadky_zmistu(body)
    odyn, pary = set(L), set(zip(L, L[1:]))
    return any((m[0] in odyn) if len(m) == 1 else (m in pary) for m in mistsia)


def poznachyty_zadnim_chyslom(root: Path, nreg: str, card: dict[str, Any], ed: str, old_body: str, new_body: str,
                              opys: str) -> list[str]:
    """Чинну редакцію ed портал змінив під тим самим ідентифікатором: позначити попередні перевірені редакції, у яких є
    ті самі старі рядки. Зміна, внесена самою редакцією ed, попередніх не зачіпає — таких рядків у них немає або вони
    правильні, і повторне завантаження лише зніме позначку."""
    mistsia = stari_mistsia(old_body, new_body)
    if not mistsia:
        return []
    res = []
    editions = sorted(card.get("redaktsii", []), key=edition_sort_key)
    for e in editions:
        x = e.get("ed")
        if x == ed:
            break
        if not x or e.get("text_status") != "verified":
            continue
        try:
            body = split_text_file(skh.tekst_path(root / "akty" / slug(nreg), x).read_bytes().decode("utf-8"))[1]
        except (OSError, UnicodeDecodeError):
            continue
        if maie_mistse(body, mistsia):
            e["zadnim_chyslom"] = {"vyiavleno": dt.date.today().isoformat(), "za_redaktsiieiu": ed, "mistse": opys[:300]}
            res.append(x)
    return res


def sha_txt_api(info: dict[str, Any]) -> str:
    """SHA-256 відповіді TXT API, з якої отримано збережений текст (до відновлення індексів чи заміни текстом HTML)."""
    fix = info.get("api_text_fix") or {}
    return str(fix.get("txt_sha256") or (fix.get("txt_api") or {}).get("sha256") or info.get("sha256") or "")


def zberehty_vidkhylenyi(teka: Path | None, nreg: str, ed: str, body: str, digest: str) -> str:
    """Текст TXT API, який не прийнято, — файлом для звірки із сайтом; SHA-256 файла = api_check.api_sha256."""
    if teka is None:
        return ""
    name = f"vidkhylenyi_{slug(nreg)}_{ed}_{digest[:12]}.txt"
    try:
        teka.mkdir(parents=True, exist_ok=True)
        atomic_write(teka / name, body.encode("utf-8"))
    except OSError as exc:
        print(f"{nreg} {ed}: відхилений текст API не збережено ({exc})")
        return ""
    print(f"{nreg} {ed}: відхилений текст API збережено — {name}")
    return name


def text_loss(reference: str, new: str) -> list[str]:
    """v4.2.9: втрачені верхні індекси («15-1») і символи формул («∑→е») відносно reference."""
    return superscript_loss(reference, new) + symbol_loss(reference, new)


def drop_confirmed_symbols(lost: list[str], fix: dict[str, Any]) -> list[str]:
    """v4.2.9: якщо HTML API тієї самої редакції повністю збігся з TXT (fix["html_zbihaietsia_z_txt"]), різниця в
    символах — не вада TXT, а зміна тексту (напр. 1058-15: «Зп х Кс» до 2015 року, «Зп ⋅ Кс» після — так і на сайті);
    позначку ставлять лише верхні індекси, як і раніше."""
    return [x for x in lost if "→" not in x] if fix.get("html_zbihaietsia_z_txt") else lost


def loss_label(lost: list[str]) -> str:
    """Як назвати втрату в позначці: «верхні індекси» (так шукає needs_issue_recheck) і, якщо є, символи."""
    return "верхні індекси чи символи формул" if any("→" in x for x in lost) else "верхні індекси"


_NREG_REF_RE = re.compile(r"\( [^()\s]*\d[^()\s]* \)")
# v4.2.5: той самий номер акта в посиланні без пробілів у дужках — «(448/96-ВР)» у TXT/HTML API, «(4038-12)» у
# старому тексті браузерного імпорту. Лише форма номера на сайті (≥2 цифри, «/РР-ВР» або «-РР»), щоб не
# зачепити звичайні дужки на кшталт «(2)» чи «(1-3)».
_NREG_REF_TIGHT_RE = re.compile(r"\(\s?\d{2,5}[а-яіїєґ]?(?:/\d{2}-(?:ВР|вр)|-\d{2})\s?\)")


def _flat_content(text: str, drop_notes: bool = True) -> str:
    t = re.sub(r"[’ʼ`´]", "'", text.replace("\r\n", "\n")).replace("\u00a0", " ")
    t = t.replace("/*", " ").replace("*/", " ")
    # v4.2.3: розмітка TXT API, якої немає на сторінці сайту: межі «/-…-/» (текст чи примітка, зміни до яких
    # внести неможливо), рамки таблиць «|», номери актів у посиланнях «( 254к/96-ВР )», HTML-сутності.
    t = _ENTITY_RE.sub(lambda m: html.unescape(m.group(0)), t)
    t = _NREG_REF_RE.sub(" ", t)
    t = _NREG_REF_TIGHT_RE.sub(" ", t)
    t = re.sub(r"(?<!\d)/-|-/(?!\d)", " ", t).replace("|", " ")
    lines = []
    for line in t.split("\n"):
        ln = " ".join(line.split())
        if not ln or ln in _PAGE_JUNK or ln.endswith("…"):
            continue
        lines.append(ln)
    flat = "".join(lines)
    if drop_notes:
        flat = re.sub(r"\{[^{}]*\}", "", flat)
    return flat.replace(" ", "")


_FIRST_ARTICLE_RE = re.compile(r"Стаття\d+(?:-\d+)*\.")


def legacy_matches_api(old_body: str, new_body: str) -> tuple[bool, str]:
    """Чи збігається зміст старого тексту (браузерний імпорт) з текстом API.

    Ігноруються: зміст сторінки на початку старого тексту, поле пошуку, скорочені заголовки «…»,
    вид апострофа, позначки /* */ і примітки у фігурних дужках. Повертає (збіг, опис першої розбіжності)."""
    a, b = _VVR_RE.sub("", _flat_content(old_body)), _VVR_RE.sub("", _flat_content(new_body))
    if a == b:
        return True, ""
    # Вирівнювання за початком першої статті: у старому тексті перед ним — зміст сторінки.
    k = b.find("Стаття1.")
    if k < 0:
        # v4.2.1: документ починається не зі статті 1 (напр. 80732-10 — статті 213–330): вирівнювання
        # за першою статтею тексту API, інакше зміст старого тексту порівнюється з назвою акта.
        m = _FIRST_ARTICLE_RE.search(b)
        k = m.start() if m else -1
    if k >= 0:
        ia = a.rfind(b[k:k + 20], 0, 40000 + k)
        if ia >= 0:
            if a[ia:] == b[k:] and a[:ia].endswith(b[:k]):
                return True, ""
            a, b = a[ia:], b[k:]
    else:
        head = b[:30]
        i = a.find(head, 1) if head and a.startswith(head) else -1
        if 0 < i < 40000:
            if a[i:] == b:
                return True, ""
            a = a[i:]
    k = next((j for j in range(min(len(a), len(b))) if a[j] != b[j]), min(len(a), len(b)))
    return False, f"старий: …{a[max(0, k - 40):k + 60]}… / API: …{b[max(0, k - 40):k + 60]}…"


# v4.1.9: відновлення верхніх індексів за HTML API (.htm) тієї самої редакції.
# «15 - 1», «43 - 1-43 - 10» (діапазон), «V - 1», «XII - 1» (розділ з римським номером). Хибна позначка
# безпечна: дефіс вставляється, лише якщо в TXT на цьому місці цифри злиті, а решта збігається символ у символ.
_HTML_SUP_RE = re.compile(r"(?<=[0-9IVXLCІХ\x01]) - (?=\d)")  # v4.2.7: і після посилання-адреси (\x01)
# v4.2.9: « - N» після слова чи розділового знака і «- N» на початку рядка — або звичайне тире в тексті («пункту - 1
# (один)»), або виноска верхнім індексом («води підземні - 1 )» = «підземні¹⁾»; у TXT — «підземні1)»). Позначка \x02
# необов'язкова: якщо в TXT на цьому місці дефіс — це тире; якщо ні — виноска, дефіс вставляється, як і для інших
# верхніх індексів («підземні-1)»).
_HTML_DASH_OR_NOTE_RE = re.compile(r"(?<=[^\s0-9IVXLCІХ\x01]) - (?=\d)|(?m:^)- (?=\d)")  # і на початку рядка «- 1) …»
_HTML_TEXT_FROM_RE = re.compile(r"^Текст документа від (\d{2}\.\d{2}\.\d{4})")


_HTML_LINK_AS_URL_RE = re.compile(
    r'<a\s+href="([^"<>]+)"\s*>\s*\1\s*<i\s+class="fa fa-external-link[^"]*"[^>]*>\s*</i>\s*</a>', re.I)
_LINK_WILDCARD_MAX = 12


def _not_cp1251(ch: str) -> bool:
    try:
        ch.encode("cp1251")
        return False
    except UnicodeEncodeError:
        return True


def html_text_lines(doc: str) -> tuple[list[str], dict[str, str]]:
    """Рядки тексту редакції з HTML API і метадані сторінки (Nreg, «Текст документа від»).

    Відкидаються шапка сторінки (назва, «Стан», «Ідентифікатор», «Текст документа від …:»), рядки
    «[ image ]» і підвал «© Офіційний вебпортал парламенту України»."""
    meta: dict[str, str] = {}
    m = re.search(r'<meta\s+name="Nreg"\s+content="([^"]*)"', doc, re.I)
    if m:
        meta["nreg"] = html.unescape(m.group(1)).strip()
    i = doc.lower().find("<body")
    body = doc[i:] if i >= 0 else doc
    body = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>", "", body)
    # v4.2.7: посилання, текст якого HTML API замінив адресою зі значком — текст береться з TXT (позначка \x01).
    body = _HTML_LINK_AS_URL_RE.sub("\x01", body)
    body = re.sub(r"(?i)<br\s*/?>", "\n", body)
    body = re.sub(r"(?i)</(p|h\d|tr|div|li|table)\s*>", "\n", body)
    text = html.unescape(re.sub(r"<[^>]+>", "", body)).replace("\u00a0", " ")
    lines = [" ".join(ln.split()) for ln in text.split("\n") if ln.strip()]
    start = next((k for k, ln in enumerate(lines) if _HTML_TEXT_FROM_RE.match(ln)), None)
    if start is None:
        return [], meta
    meta["tekst_vid"] = _HTML_TEXT_FROM_RE.match(lines[start]).group(1)
    end = max((k for k, ln in enumerate(lines) if ln.startswith("© Офіційний вебпортал")), default=len(lines))
    # v4.3.1: «[ image ]» (формула-зображення) прибирається й усередині рядка («[ image ],» у 1210-2011-п ed20250911 —
    # у TXT на цьому місці лише кома), а не лише як окремий рядок.
    out = [" ".join(ln.replace("[ image ]", " ").split()) for ln in lines[start + 1:end]]
    return [ln for ln in out if ln], meta


# v4.2.7: подробиці останнього прийнятого відновлення (заміни символів, фрагменти з TXT) — для звіту в картці.
_LAST_HTML_FIX: dict[str, Any] = {}


def restore_superscripts_from_html(txt_body: str, html_doc: str, *, nreg: str | None = None,
                                   ed: str | None = None) -> tuple[str | None, int, str, str]:
    """Відновлює дефіси верхніх індексів («151» → «15-1») за HTML API тієї самої редакції.

    У HTML позначення з верхнім індексом записане як «15 - 1» («43 - 1-43 - 10», «XII - 1»).
    Основний спосіб (osnova «txt»): дефіси вставляються в текст TXT, інше в ньому не змінюється; приймається,
    лише коли без цих дефісів і пробілів HTML збігається з TXT символ у символ.
    v4.2.2 (osnova «html»): якщо HTML і TXT розходяться лише в примітках у фігурних дужках (TXT API губить
    частину посилань на ВВР у переліку змін), береться текст HTML з відновленими дефісами.
    Повертає (текст | None, кількість позначень, причина відмови, osnova)."""
    lines, meta = html_text_lines(html_doc)
    if not lines:
        return None, 0, "у HTML немає рядка «Текст документа від …»", ""
    if nreg and meta.get("nreg") and meta["nreg"] != nreg:
        return None, 0, f"HTML належить іншому акту ({meta['nreg']})", ""
    if ed and not ed.startswith("3000"):
        want = date_display(edition_date(ed) or ed)
        if meta.get("tekst_vid") != want:
            return None, 0, f"HTML містить текст від {meta.get('tekst_vid')}, а не {want}", ""
    marked = _HTML_DASH_OR_NOTE_RE.sub("\x02", _HTML_SUP_RE.sub("\x00", "\n".join(lines)))

    def nc(c: str) -> str:
        return "'" if c in "’ʼ`´" else c
    fm = [nc(c) for c in marked if not c.isspace()]
    out: list[str] = []
    j = inserted = 0
    why = ""
    symvoly: dict[str, int] = {}   # v4.2.7: «і→≥» — символ TXT замінено символом HTML поза cp1251
    wild = 0                       # v4.2.7: фрагментів, узятих з TXT замість посилання-адреси в HTML
    take = 0                       # скільки ще символів TXT узяти на місці позначки \x01
    vynosky = 0                    # v4.2.9: виносок верхнім індексом після слова (у TXT — без дефіса)
    reiestr = 0                    # v4.3.1: літер, що відрізняються лише регістром («РОЗДІЛ» у TXT, «Розділ» у HTML)
    for pos, c in enumerate(txt_body):
        if c.isspace():
            out.append(c)
            continue
        if take:
            out.append(c)
            take -= 1
            continue
        if j < len(fm) and fm[j] == "\x01":
            # найкоротший фрагмент TXT (1–12 символів без пробілів), після якого TXT далі збігається з HTML
            rest = [(k, x) for k, x in enumerate(txt_body[pos:pos + 4 * _LINK_WILDCARD_MAX], pos) if not x.isspace()]
            nxt = next((x for x in fm[j + 1:j + 3] if x not in ("\x00", "\x02")), None)
            n_take = next((n for n in range(1, min(_LINK_WILDCARD_MAX, len(rest) - 1) + 1)
                           if nxt is not None and nc(rest[n][1]) in (nxt, "-")), 0)
            if not n_take:
                ctx = " ".join(txt_body[max(0, pos - 40):pos + 40].split())
                why = f"зміст HTML відрізняється від TXT біля «{ctx}» (посилання-адреса в HTML)"
                break
            j += 1
            wild += 1
            out.append(c)
            take = n_take - 1
            continue
        if j < len(fm) and fm[j] == "\x02":
            j += 1
            if c == "-":
                out.append(c)
                continue
            out.append("-")
            vynosky += 1
        if j < len(fm) and fm[j] == "\x00":
            j += 1
            if c == "-":
                out.append(c)
                continue
            out.append("-")
            inserted += 1
        if j < len(fm) and fm[j] != nc(c) and fm[j] not in ("\x00", "\x01", "\x02") and _not_cp1251(fm[j]) \
                and not _not_cp1251(c):
            key = f"{c}→{fm[j]}"
            symvoly[key] = symvoly.get(key, 0) + 1
            out.append(fm[j])
            j += 1
            continue
        if j < len(fm) and fm[j] != nc(c) and c.isalpha() and fm[j].lower() == c.lower():
            # v4.3.1: регістр літери (заголовок розділу великими літерами в TXT) — береться написання HTML (= сайт)
            reiestr += 1
            out.append(fm[j])
            j += 1
            continue
        if j >= len(fm) or fm[j] != nc(c):
            ctx = " ".join(txt_body[max(0, pos - 40):pos + 40].split())
            why = f"зміст HTML відрізняється від TXT біля «{ctx}»"
            break
        out.append(c)
        j += 1
    else:
        if j != len(fm):
            why = "HTML довший за TXT (зміст відрізняється в кінці)"
    if not why:
        if not inserted and not symvoly and not vynosky:
            return None, 0, "у HTML немає верхніх індексів чи символів, яких бракує в TXT", ""
        _LAST_HTML_FIX.clear()
        _LAST_HTML_FIX.update({"symvoly": symvoly, "z_txt_zamist_posylan": wild, "vynosky": vynosky})
        if reiestr:
            _LAST_HTML_FIX["reiestr"] = reiestr
        return "".join(out), inserted, "", "txt"
    if "\x01" in marked:
        return None, 0, why + " (і поза примітками)", ""

    def core(x: str) -> str:
        return _flat_content(x, drop_notes=True).replace("-", "")
    # Межі посилань <a> лишають пробіл перед розділовими знаками («08.04.99 }»): прибрати.
    html_body = re.sub(r" +([,.;:)}\]])", r"\1", marked.replace("\x00", "-").replace("\x02", " - "))
    html_body = re.sub(r"([({\[]) +", r"\1", html_body)
    if core(html_body) != core(txt_body):
        return None, 0, why + " (і поза примітками)", ""
    n = marked.count("\x00")
    if not n:
        return None, 0, "у HTML немає верхніх індексів", ""
    return html_body, n, "", "html"


def html_superscript_fix(client: "RadaHTTP", nreg: str, ed: str | None, prefix: str, txt_body: str,
                         reference: str, *, expected_current_ed: str | None = None,
                         allow_unversioned_current: bool = False,
                         allow_conditional: bool = False) -> tuple[str | None, dict[str, Any]]:
    """Спроба відновити верхні індекси за HTML API. Повертає (текст | None, звіт для картки).

    Текст приймається, лише якщо: DocumentDate HTML-відповіді — та сама редакція; зміст HTML без
    дефісів верхніх індексів збігається з TXT; відносно reference (старий текст або попередня
    редакція) верхніх індексів більше не втрачено."""
    report: dict[str, Any] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                              "txt_sha256": hashlib.sha256(txt_body.encode("utf-8")).hexdigest()}
    try:
        doc, hprefix, headers = client.fetch_edition_html(nreg, ed, prefix)
        validate_document_date(headers, requested_ed=ed, expected_current_ed=expected_current_ed,
                               allow_unversioned_current=allow_unversioned_current,
                               allow_conditional=allow_conditional)
    except BudgetExceeded as exc:
        report["problem"] = f"бюджет трафіку: {exc}"
        report["budget"] = True
        return None, report
    except SyncError as exc:
        report["problem"] = f"{exc}"
        if client.blocked:
            report["blocked"] = client.blocked
        return None, report
    report["dzherelo"] = f"{DATA_HOST}/{hprefix}/show/{encode_nreg(nreg)}{'/ed' + ed if ed else ''}.htm"
    fixed, n, why, osnova = restore_superscripts_from_html(txt_body, doc, nreg=nreg, ed=ed)
    if fixed is None:
        report["problem"] = why
        if why.startswith("у HTML немає верхніх індексів чи символів"):
            report["html_zbihaietsia_z_txt"] = True
        return None, report
    report["osnova"] = osnova  # txt — текст TXT з дефісами; html — текст HTML (TXT відрізнявся лише в примітках)
    still = text_loss(reference, fixed) if reference else []
    still += [x for x in struktura_loss(fixed) if x not in still]   # v4.5.0
    if still:
        report["problem"] = "і в HTML бракує верхніх індексів чи символів (" + ", ".join(still[:5]) + ")"
        return None, report
    report["vidnovleno_indeksiv"] = n
    if osnova == "txt":
        if _LAST_HTML_FIX.get("symvoly"):
            report["zamineno_symvoliv"] = dict(_LAST_HTML_FIX["symvoly"])
        if _LAST_HTML_FIX.get("z_txt_zamist_posylan"):
            report["z_txt_zamist_posylan"] = _LAST_HTML_FIX["z_txt_zamist_posylan"]
        if _LAST_HTML_FIX.get("vynosky"):
            report["vynosky"] = _LAST_HTML_FIX["vynosky"]
    return fixed, report


def html_edition_body(html_doc: str, *, nreg: str | None = None,
                      ed: str | None = None) -> tuple[str | None, int, str]:
    """v4.2.4: текст редакції з HTML API (з дефісами верхніх індексів). Повертає (текст | None, індексів, причина)."""
    lines, meta = html_text_lines(html_doc)
    if not lines:
        return None, 0, "у HTML немає рядка «Текст документа від …»"
    if nreg and meta.get("nreg") and meta["nreg"] != nreg:
        return None, 0, f"HTML належить іншому акту ({meta['nreg']})"
    if ed and not ed.startswith("3000"):
        want = date_display(edition_date(ed) or ed)
        if meta.get("tekst_vid") != want:
            return None, 0, f"HTML містить текст від {meta.get('tekst_vid')}, а не {want}"
    marked = _HTML_SUP_RE.sub("\x00", "\n".join(lines))
    body = re.sub(r" +([,.;:)}\]])", r"\1", marked.replace("\x00", "-"))
    body = re.sub(r"([({\[]) +", r"\1", body)
    return body, marked.count("\x00"), ""


def load_pryiniaty_api(root: Path) -> dict[tuple[str, str], str]:
    """v4.2.4: dani/pryiniaty_api.json — редакції, для яких власник після звірки із сайтом прийняв текст API.

    Формат: {"<nreg>": {"<ed>": "що звірено і коли"}}. Діє лише для редакцій зі старим текстом
    (legacy_unverified); пошкоджений файл ігнорується з попередженням (нічого не приймається)."""
    path = root / "dani" / "pryiniaty_api.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        out = {(str(n), str(ed)): str(why).strip() for n, eds in data.items() for ed, why in eds.items()
               if isinstance(why, str) and why.strip()}
    except (ValueError, AttributeError, OSError) as exc:
        print(f"⚠ dani/pryiniaty_api.json не прочитано ({exc}); рішення власника не застосовано")
        return {}
    return {k: v for k, v in out.items() if v}


def html_text_for_legacy(client: "RadaHTTP", nreg: str, ed: str | None, prefix: str, old_body: str, *,
                         expected_current_ed: str | None = None, allow_unversioned_current: bool = False,
                         allow_conditional: bool = False) -> tuple[str | None, dict[str, Any]]:
    """v4.2.4: текст HTML API тієї самої редакції замість неточного TXT API.

    Приймається, лише якщо DocumentDate HTML-відповіді — та сама редакція, текст HTML збігається зі старим
    текстом (legacy_matches_api) і відносно нього не втрачено верхніх індексів. Тобто два незалежні джерела
    (старий текст сайту й HTML API) дають той самий зміст."""
    report: dict[str, Any] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                              "osnova": "html-zbih-zi-starym"}
    try:
        doc, hprefix, headers = client.fetch_edition_html(nreg, ed, prefix)
        validate_document_date(headers, requested_ed=ed, expected_current_ed=expected_current_ed,
                               allow_unversioned_current=allow_unversioned_current,
                               allow_conditional=allow_conditional)
    except BudgetExceeded as exc:
        report["problem"] = f"бюджет трафіку: {exc}"
        report["budget"] = True
        return None, report
    except SyncError as exc:
        report["problem"] = f"{exc}"
        if client.blocked:
            report["blocked"] = client.blocked
        return None, report
    report["dzherelo"] = f"{DATA_HOST}/{hprefix}/show/{encode_nreg(nreg)}{'/ed' + ed if ed else ''}.htm"
    body, n, why = html_edition_body(doc, nreg=nreg, ed=ed)
    if body is None:
        report["problem"] = why
        return None, report
    same, why = legacy_matches_api(old_body, body)
    if not same:
        report["problem"] = "зміст HTML теж відрізняється від старого тексту; " + why[:240]
        return None, report
    lost = text_loss(old_body, body)
    if lost:
        report["problem"] = "у HTML бракує верхніх індексів чи символів (" + ", ".join(lost[:5]) + ")"
        return None, report
    report["vidnovleno_indeksiv"] = n
    return body, report


# v4.2.3: позначки api_text_issue, поставлені версіями до цієї, щоденна порція перевіряє повторно один раз.
# v4.2.4: поріг піднято — новий спосіб (текст HTML API за збігу зі старим) перевіряє всі позначки ще раз.
API_ISSUE_RECHECK_FROM = (4, 2, 4)
# v4.2.5: вибірково — лише позначки «зміст відрізняється», у збереженому описі розбіжності яких є посилання на
# номер акта в дужках без пробілів (його 4.2.4 не пропускала); решту позначок 4.2.4 не перевіряти вдруге.
NREG_REF_RECHECK_FROM = (4, 2, 5)
# v4.2.7: позначки про втрату індексів, де HTML розійшовся з TXT (символи Symbol, посилання-адреси в HTML), — один раз.
SYMBOL_RECHECK_FROM = (4, 2, 7)
# v4.2.9: ті самі позначки ще раз — виноски верхнім індексом після слова чи на початку рядка (« - 1 )» у HTML).
FOOTNOTE_RECHECK_FROM = (4, 2, 9)
# v4.2.10: позначки, поставлені під час офлайн-відновлення карток після перерваного запуску (4.2.6), — HTML API тоді
# не перевірявся («HTML не перевірявся: текст збережено перерваним запуском…»); перевірити за HTML один раз.
UNCHECKED_RECHECK_FROM = (4, 2, 10)
# v4.3.1: «[ image ]» усередині рядка HTML і регістр літер більше не зупиняють звірку TXT/HTML — позначки
# «зміст HTML відрізняється від TXT», поставлені до 4.3.1, перевіряються ще раз (один раз).
IMAGE_CASE_RECHECK_FROM = (4, 3, 1)


def _version_tuple(v: str | None) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in (v or "0").split("."))
    except ValueError:
        return (0,)


def needs_issue_recheck(entry: dict[str, Any]) -> bool:
    """Чи перевірити редакцію з позначкою api_text_issue повторно: втрата верхніх індексів або розбіжність змісту,
    позначка поставлена версією, старшою за API_ISSUE_RECHECK_FROM."""
    issue = entry.get("api_text_issue") or ""
    if "верхні індекси" not in issue and "зміст TXT API відрізняється" not in issue:
        return False
    ac = entry.get("api_check") or {}
    ver = _version_tuple(ac.get("versiia"))
    if ver < API_ISSUE_RECHECK_FROM:
        return True
    if "зміст TXT API відрізняється" in issue and ver < NREG_REF_RECHECK_FROM:
        if _NREG_REF_TIGHT_RE.search(f"{ac.get('rozbizhnist') or ''} {ac.get('html') or ''}"):
            return True
    if "верхні індекси" in issue and ver < UNCHECKED_RECHECK_FROM and "HTML не перевірявся" in (ac.get("html") or ""):
        return True
    if "верхні індекси" in issue and ver < max(SYMBOL_RECHECK_FROM, FOOTNOTE_RECHECK_FROM, IMAGE_CASE_RECHECK_FROM):
        return "зміст HTML відрізняється від TXT" in (ac.get("html") or "")
    return False


def keep_issue_text(info: dict[str, Any], auto_text: str) -> str:
    """Текст позначки: позначку, яку власник записав вручну (без api_check), не перезаписувати."""
    prev = info.get("api_text_issue")
    return prev if prev and not info.get("api_check") else auto_text


def previous_text(root: Path, nreg: str, editions: list[dict[str, Any]], ed: str) -> str | None:
    """Тіло тексту найближчої попередньої редакції, що є в архіві (для перевірки нового тексту).

    v4.4.0: якщо попередньої в архіві немає — найближчої наступної (дозавантаження історії «назад», як ПК з
    01.01.2021: перша завантажена редакція звіряється з пізнішою, у якій індекси вже відновлено за HTML API)."""
    ids = [e.get("ed") for e in sorted(editions, key=edition_sort_key) if e.get("ed")]
    if ed not in ids:
        return None
    i = ids.index(ed)
    for prev in list(reversed(ids[:i])) + [x for x in ids[i + 1:] if not x.startswith("3000")]:
        p = skh.tekst_path(root / "akty" / slug(nreg), prev)
        if p.exists():
            try:
                return split_text_file(p.read_bytes().decode("utf-8"))[1]
            except (OSError, UnicodeDecodeError):
                return None
    return None


# v4.2.6: метадані щойно записаного тексту — поза карткою, щоб перерваний запуск (бюджет, закрите вікно) їх не губив.
TEKST_META_KEYS = ("sha256", "document_date", "document_date_osnova", "text_source", "otrymano", "api_text_issue", "api_check", "api_text_fix")


def osnova_do_1970(root: Path, nreg: str, ed: str | None, headers: Any, body: str,
                   editions: list[dict[str, Any]], today: dt.date | None = None) -> str:
    """v4.5.9: підстава прийняти текст редакції до 1970 року, коли DocumentDate її дати не підтверджує ('' — дату
    підтверджено, як звичайно). Текст має відрізнятися від усіх збережених редакцій акта, зокрема від чинної: якби
    портал мовчки віддав іншу редакцію, зміст збігся б. Немає з чим порівняти чи збіг — EditionDateMismatch."""
    day = zaminena_data_do_1970(headers, ed)
    if not day or _date_from_http_header(header_value(headers, "DocumentDate")) == edition_date(ed):
        return ""
    inshi = [x["ed"] for x in sorted(editions, key=edition_sort_key)
             if x.get("ed") and x["ed"] != ed and not x["ed"].startswith("3000")]
    norm = " ".join(body.split())
    porivniano: list[str] = []
    for x in inshi:
        path = skh.tekst_path(root / "akty" / slug(nreg), x)
        if not path.exists():
            continue
        if " ".join(split_text_file(path.read_bytes().decode("utf-8"))[1].split()) == norm:
            raise EditionDateMismatch(
                f"DocumentDate не підтверджує редакцію до 1970 року {ed}, а текст збігається з редакцією {x}. "
                "Текст не збережено.")
        porivniano.append(x)
    now = (today or dt.date.today()).strftime("%Y%m%d")
    chynna = next((x for x in reversed(inshi) if (edition_date(x) or x[:8]) <= now), None)
    if inshi and (chynna or inshi[-1]) not in porivniano:
        raise EditionDateMismatch(
            f"DocumentDate не підтверджує редакцію до 1970 року {ed}, а чинної редакції для порівняння в архіві немає. "
            "Текст не збережено; повторити, коли її буде завантажено.")
    return (f"дату до 1970 року портал не передає: DocumentDate = Last-Modified ({date_display(day)}); "
            + ("текст відрізняється від редакцій " + ", ".join(porivniano) if porivniano else "інших редакцій акт не має"))


def _do_1970_label(ed: str) -> str:
    return f"редакція {date_display(edition_date(ed))} до 1970 року, дату портал не передає"


def _tekst_meta_path(root: Path, nreg: str, key: str) -> Path:
    return root / ".npa_cache" / "tekst_meta" / slug(nreg) / f"{key}.json"


def save_tekst_meta(root: Path, nreg: str, key: str, info: dict[str, Any]) -> None:
    data = {k: info[k] for k in TEKST_META_KEYS if info.get(k)}
    try:
        atomic_write(_tekst_meta_path(root, nreg, key),
                     (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    except OSError:
        pass


def restore_tekst_meta(root: Path, nreg: str, editions: list[dict[str, Any]], ed: str | None, key: str,
                       target: Path, info: dict[str, Any]) -> str:
    """Метадані наявного перевіреного тексту, якого немає в картці (картку не записано: запуск перервано).

    Спершу — .npa_cache/tekst_meta (v4.2.6+), якщо SHA-256 збігається з шапкою файла. Інакше (текст збережено
    попередньою версією): SHA-256 і DocumentDate — з шапки, втрата верхніх індексів — офлайн порівнянням з
    попередньою редакцією. Повертає інформаційне повідомлення або порожній рядок."""
    try:
        header_lines, body = split_text_file(target.read_bytes().decode("utf-8").replace("\r\n", "\n"))
    except (OSError, UnicodeDecodeError):
        return ""
    header = "\n".join(header_lines)
    sha = _SHA_RE.search(header)
    if not sha:
        return ""
    meta_path = _tekst_meta_path(root, nreg, key)
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        if meta.get("sha256") == sha.group(1):
            info.update({k: meta[k] for k in TEKST_META_KEYS if meta.get(k)})
            return ""
    info["sha256"] = sha.group(1)
    dd = _DOCDATE_RE.search(header)
    if ed and ed.startswith("3000"):
        info["document_date"] = ed
    elif dd and parse_yyyymmdd(dd.group(1).strip()):
        info["document_date"] = parse_yyyymmdd(dd.group(1).strip())
    elif dd and do_1970(ed) and dd.group(1).strip() == _do_1970_label(ed):
        info["document_date"] = edition_date(ed)
        info["document_date_osnova"] = "дату до 1970 року портал не передає (за шапкою файла)"
    if not ed or ed.startswith("3000"):
        return ""
    prev = previous_text(root, nreg, editions, ed)
    lost = text_loss(prev, body) if prev else []
    if not lost:
        return ""
    info["api_text_issue"] = (f"TXT API втрачає {loss_label(lost)} (" + ", ".join(lost[:5])
                              + " — порівняно з попередньою редакцією); номери з верхніми "
                              "індексами і формули звіряти із сайтом")
    info["api_check"] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                         "api_sha256": sha.group(1), "vtracheni_indeksy": lost[:10], "versiia": VERSION,
                         "html": "HTML не перевірявся: текст збережено перерваним запуском до v4.2.6"}
    return (f"{key}: [УВАГА] у наявному тексті втрачено верхні індекси ({', '.join(lost[:5])}) — текст збережено "
            "перерваним запуском, позначку api_text_issue відновлено офлайн; звірити із сайтом")


_HTML_TAG_RE = re.compile(
    r"<\s*/?\s*(?:html|head|body|title|meta|link|script|style|div|span|table|tbody|tr|td|th|p|br|a|"
    r"form|input|iframe|noscript|header|footer|nav|ul|ol|li|h[1-6]|img|section|article|main|aside|"
    r"figure|pre|code|strong|em|center|font|label|button|select|option|textarea|svg)\b[^<>]{0,500}>",
    re.I)
# Пара «відкривальний + закривальний тег з тим самим ім'ям» — будь-який елемент, напр. <main>…</main>.
_HTML_PAIR_RE = re.compile(r"<\s*([a-zA-Z][a-zA-Z0-9-]{0,30})\b[^<>]{0,500}>.{0,20000}?<\s*/\s*\1\s*>", re.S)


def looks_like_html(text: str) -> bool:
    """Чи є відповідь HTML-сторінкою, а не текстом редакції (v4.1.3 — посилена евристика).

    * ігнорує BOM, пробіли, XML-декларацію і HTML-коментарі перед першим тегом;
    * маркери <!doctype html, <html, <head, <body — у перших 4000 символах після них;
    * </html> або </body> у кінці відповіді;
    * щільність HTML-тегів: ≥ 5 структурних тегів у перших 50 000 символах;
    * v4.1.4: відповідь починається з тегу (`<` + ASCII-літера (v4.1.5), `!`, `/`, `?`) — короткі фрагменти на кшталт
      `<div><p>Помилка</p></div>`; пара відкривального й закривального тегу з тим самим ім'ям (`<main>…</main>`).
    Перевірено на всіх текстах архіву: жодного хибного спрацювання (tests/live/scan_html_fp.py).
    """
    if not text:
        return False
    s = text.lstrip("\ufeff \t\r\n")
    for _ in range(50):
        if s.startswith("<!--"):
            end = s.find("-->")
            s = s[end + 3:].lstrip("\ufeff \t\r\n") if end >= 0 else ""
        elif s[:5].lower() == "<?xml":
            end = s.find("?>")
            s = s[end + 2:].lstrip("\ufeff \t\r\n") if end >= 0 else ""
        else:
            break
    # Текст редакції ніколи не починається з тегу (у 3 304 текстах архіву немає жодного символу «<»).
    # v4.1.5: лише ASCII-літера — кириличні позначення на кшталт «<підпис>» на початку тексту не є тегом.
    if len(s) > 1 and s[0] == "<" and ((s[1].isascii() and s[1].isalpha()) or s[1] in "!/?"):
        return True
    head = s[:4000].lower()
    if head.startswith(("<!doctype html", "<html", "<head", "<body")):
        return True
    if any(m in head for m in ("<!doctype html", "<html", "<head>", "<head ", "<body")):
        return True
    tail = text.rstrip()[-2000:].lower()
    if "</html>" in tail or "</body>" in tail:
        return True
    if _HTML_PAIR_RE.search(text[:50000]):
        return True
    return len(_HTML_TAG_RE.findall(text[:50000])) >= 5


def parse_podia(raw: bytes) -> dict[str, str]:
    """Розбирає офіційний довідник подій podia.txt (TSV, Windows-1251)."""
    text = decode_text(raw, preferred="cp1251")
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        cols = line.strip().split("\t")
        if len(cols) >= 2 and cols[0].strip().isdigit() and cols[1].strip():
            mapping[cols[0].strip()] = cols[1].strip()
    return mapping


def _event_from_hist(item: Any, podia: dict[str, str]) -> dict[str, Any] | None:
    if isinstance(item, dict):
        event_date = parse_yyyymmdd(item.get("poddat") or item.get("date"))
        podid = item.get("podid")
        raw_basis = split_pidstava(item.get("pidstava"))
    elif isinstance(item, (list, tuple)) and item:
        event_date = parse_yyyymmdd(item[0])
        podid = item[1] if len(item) > 1 else None
        raw_basis = split_pidstava(item[2] if len(item) > 2 else [])
    else:
        return None
    if not event_date or event_date.startswith("3000"):
        # 3000xxxx — технічний ідентифікатор умовної редакції, а не дата
        # юридичної події в календарному сенсі. У podii її не записуємо.
        return None
    podid_s = str(podid) if podid is not None else "?"
    label = podia.get(podid_s) or f"Подія бази ВРУ (podid={podid_s})"
    basis = [display_basis(x) for x in raw_basis]
    desc = label
    if basis:
        desc += ", підстава - " + ", ".join(basis)
    return {
        "data": date_display(event_date),
        "opys": desc,
        "podid": podid_s,
        "pidstava": basis,
        "pidstava_nreg": raw_basis,
    }


def _podid_label(podid: Any, podia: dict[str, str]) -> str:
    if podid is None or str(podid).strip() == "":
        return ""
    return podia.get(str(podid).strip(), "")


def _basis_from_description(description: str) -> list[str]:
    match = re.search(r"підстава\s*[-–—:]\s*(.+?)(?:\s+(?:поточна|наступна|попередня|остання|перша)\s+редакція.*)?$",
                      description or "", flags=re.I)
    if not match:
        return []
    return split_pidstava(match.group(1))


def parse_json_card(data: dict[str, Any], fallback_title: str = "",
                    podia: dict[str, str] | None = None,
                    bulk_editions: Iterable[str] = (),
                    bulk_invalid: Iterable[str] = (),
                    resolved_ids: Iterable[str] = ()) -> dict[str, Any]:
    """Парсить JSON-картку, зберігаючи типи подій через podia.txt та сирі nreg.

    resolved_ids — сирі некоректні ідентифікатори, які документовано вирішено
    (команда anomaly --record): лише вони не блокують підтвердження повноти.
    """
    bulk_invalid = list(dict.fromkeys(str(x).strip() for x in bulk_invalid if str(x).strip()))
    resolved = {str(x).strip() for x in resolved_ids if str(x).strip()}
    card_nreg = str(data.get("nreg") or "").strip()
    invalid_records: list[dict[str, str]] = []
    podia = podia or {}
    title = str(data.get("nazva") or fallback_title)
    status = "" if data.get("status") is None else str(data.get("status"))
    status_present = "status" in data
    raw_eds = _records(data.get("eds"))
    orgdat = parse_yyyymmdd(data.get("orgdat"))
    orgnum = str(data.get("orgnum") or data.get("n_vlas") or "").strip()
    editions_by_id: dict[str, dict[str, Any]] = {}

    invalid_eds = 0
    for item in raw_eds:
        if isinstance(item, dict):
            raw_date = (item.get("datred") or item.get("ed") or item.get("date")
                        or item.get("poddat"))
            comment = str(item.get("comment") or item.get("koment") or "").strip()
            raw_basis = split_pidstava(item.get("pidstava"))
            explicit_desc = str(item.get("opys") or item.get("description") or "").strip()
            display_raw = str(item.get("data_na_saiti") or "").strip()
            podid = item.get("podid")
        elif isinstance(item, (list, tuple)) and item:
            raw_date = item[0]
            raw_basis = split_pidstava(item[1] if len(item) > 1 else [])
            comment = explicit_desc = display_raw = ""
            podid = item[2] if len(item) > 2 else None
        else:
            raw_date, raw_basis, comment, explicit_desc, display_raw, podid = item, [], "", "", "", None
        ed = valid_edition_id(raw_date)
        if not ed:
            invalid_eds += 1  # напр. 9-значний ed у джерелі (2343-12: 201301186)
            invalid_records.append({"raw": str(raw_date or "").strip(), "source": "eds",
                                    "nreg": card_nreg, "reason": invalid_edition_reason(raw_date)})
            continue
        label = _podid_label(podid, podia)
        basis = [display_basis(x) for x in raw_basis]
        basis_text = ", ".join(basis)
        if ed.startswith("3000"):
            data_on_site = comment or display_raw or "дата залежить від події"
            # Умова набрання чинності зберігається в data_na_saiti/comment;
            # в описі її не дублюємо (сумісно з наявним архівом).
            desc = explicit_desc or label or "Редакція"
        else:
            data_on_site = display_raw or date_display(ed)
            if explicit_desc:
                desc = explicit_desc
            elif label:
                desc = label
            elif podid is not None:
                desc = f"Подія бази ВРУ (podid={podid})"
            else:
                desc = "Редакція"
        if basis_text and "підстава" not in desc.lower():
            desc += ", підстава - " + basis_text
        editions_by_id[ed] = {
            "ed": ed,
            "data_na_saiti": data_on_site,
            "opys": desc,
            "podid": str(podid) if podid is not None else "",
            "pidstava": basis,
            "pidstava_nreg": raw_basis,
            "comment": comment,
            "bez_posylannia": False,
        }

    top_datred = parse_yyyymmdd(data.get("datred"))
    if top_datred and top_datred not in editions_by_id:
        raw_basis = split_pidstava(data.get("pidstava"))
        basis = [display_basis(x) for x in raw_basis]
        desc = "Поточна редакція (datred із JSON-картки)"
        if basis:
            desc += ", підстава - " + ", ".join(basis)
        editions_by_id[top_datred] = {
            "ed": top_datred,
            "data_na_saiti": date_display(top_datred),
            "opys": desc,
            "podid": "",
            "pidstava": basis,
            "pidstava_nreg": raw_basis,
            "comment": "",
            "bez_posylannia": True,
        }

    # Bulk дати використовуються як пропуски лише тоді, коли API підтверджує
    # існування історії (eds/edcnt/datred). Для документів без історії вони
    # позначаються окремо як дата єдиного snapshot, а не як повна редакція.
    has_edition_history = bool(raw_eds or top_datred or (data.get("edcnt") not in (None, 0, "0", "")))
    bulk_only_dates: set[str] = set()
    if has_edition_history:
        for raw_ed in bulk_editions:
            ed = valid_edition_id(raw_ed)
            if not ed or ed.startswith("3000") or ed in editions_by_id:
                continue
            editions_by_id[ed] = {
                "ed": ed,
                "data_na_saiti": date_display(ed),
                "opys": "Редакція (за набором відкритих даних «Редакції нормативних документів»)",
                "podid": "",
                "pidstava": [],
                "pidstava_nreg": [],
                "comment": "",
                "bez_posylannia": True,
                "source": "doc-update",
            }
    else:
        today_str = dt.date.today().strftime("%Y%m%d")
        bulk_only_dates = {ed for raw_ed in bulk_editions
                           if (ed := valid_edition_id(raw_ed)) and not ed.startswith("3000") and ed <= today_str}

    editions = [editions_by_id[k] for k in sorted(editions_by_id)]
    json_valid = len({x["ed"] for x in editions if x.get("source") != "doc-update" and not x.get("bez_posylannia")})
    doc_update_added = sorted(x["ed"] for x in editions if x.get("source") == "doc-update")
    for raw in bulk_invalid:
        invalid_records.append({"raw": raw, "source": "doc-update", "nreg": card_nreg,
                                "reason": invalid_edition_reason(raw)})
    # Дедуплікація: та сама аномалія з двох джерел — один невирішений запис.
    seen_inv: set[tuple[str, str]] = set()
    uniq_records = []
    for rec in invalid_records:
        key = (rec["raw"], rec["source"])
        if key in seen_inv:
            continue
        seen_inv.add(key)
        uniq_records.append(rec)
    invalid_records = uniq_records
    anomaly_ids = list(dict.fromkeys(rec["raw"] for rec in invalid_records))
    unresolved_ids = [x for x in anomaly_ids if x not in resolved]
    edcnt_raw = data.get("edcnt")
    edcnt = int(edcnt_raw) if str(edcnt_raw or "").isdigit() else None
    # Повнота каталогу: лише коректні редакції (з eds, datred і doc-update) плюс
    # документовано вирішені аномалії. Невирішена аномалія завжди блокує підтвердження.
    counted = len(editions_by_id) + len([x for x in anomaly_ids if x in resolved])
    if not has_edition_history:
        catalog_complete, catalog_reason = False, "API не надає історії редакцій (eds/edcnt/datred)"
    elif edcnt is None or edcnt <= 0:
        catalog_complete, catalog_reason = False, "API не надав edcnt; повноту неможливо звірити"
    elif unresolved_ids:
        catalog_complete = False
        catalog_reason = ("невирішені некоректні ідентифікатори редакцій: " + ", ".join(unresolved_ids)
                          + f" (коректних {len(editions_by_id)} з edcnt={edcnt})")
    elif counted < edcnt:
        catalog_complete = False
        catalog_reason = f"знайдено {counted} редакцій із {edcnt} (edcnt)"
    elif counted > edcnt:
        # Більше редакцій, ніж заявив API, — розбіжність, а не підтвердження (v4.1.1).
        catalog_complete = False
        catalog_reason = (f"знайдено {counted} редакцій — більше, ніж edcnt={edcnt}; розбіжність джерел "
                          f"(з doc-update додано: {len(doc_update_added)})")
    else:
        catalog_complete = True
        catalog_reason = f"знайдено {counted} з edcnt={edcnt}" + (
            f"; вирішені аномалії: {', '.join(x for x in anomaly_ids if x in resolved)}"
            if any(x in resolved for x in anomaly_ids) else "")

    # podid 0 і 6 — записи про редакції/нові редакції; вони вже відображені
    # у redaktsii і не повинні вдруге потрапляти до юридичних podii.
    events: list[dict[str, Any]] = []
    for item in _records(data.get("hist")):
        if isinstance(item, dict):
            pid = item.get("podid")
        elif isinstance(item, (list, tuple)) and len(item) > 1:
            pid = item[1]
        else:
            pid = None
        if str(pid) in {"0", "6"}:
            continue
        event = _event_from_hist(item, podia)
        if event:
            events.append(event)
    events.sort(key=lambda x: (parse_yyyymmdd(x.get("data")) or "99999999", str(x.get("podid", ""))))

    return {
        "nazva": title,
        "stan": status,
        "redaktsii": editions,
        "podii": events,
        "datred": top_datred,
        "edcnt": data.get("edcnt"),
        "poddat": parse_yyyymmdd(data.get("poddat")),
        "pidstava_nreg": split_pidstava(data.get("pidstava")),
        "status_id": "" if data.get("status") is None else str(data.get("status")),
        "status_present": status_present,
        "prefiks": "laws",
        "bulk_only_dates": sorted(bulk_only_dates),
        "orgdat": orgdat,
        "orgnum": orgnum,
        # Сумісне поле: True лише за підтвердженої повноти каталогу (v4.1 — консервативно).
        "history_complete": catalog_complete,
        "edition_catalog_complete": catalog_complete,
        "catalog_reason": catalog_reason,
        "unresolved_edition_ids": unresolved_ids,
        "invalid_source_records": invalid_records,
        "invalid_source_ids": bulk_invalid,
        "invalid_eds": invalid_eds,
        "counts": {"edcnt": edcnt, "json_valid_dates": json_valid,
                   "doc_update_added": doc_update_added, "datred": top_datred,
                   "editions_total": len(editions_by_id), "invalid_unique": len(anomaly_ids)},
    }


def parse_doc_update(raw: bytes) -> tuple[dict[str, set[str]], dict[str, Any]]:
    """Парсить повний TSV doc-update (modified<TAB>nreg<TAB>ed).

    * некоректні ed (напр. 9 цифр) зберігаються без повторів для кожного nreg;
    * modified кожного рядка розбирається окремо від HTTP Last-Modified усього файла;
      для nreg береться максимум коректно розібраних значень;
    * nreg, у рядках якого modified не розібрано, позначається в modified_unparsed —
      для такого акта --changed перевіряє JSON-картку (безпечний fallback).
    """
    text = decode_text(raw, preferred="cp1251")
    rows = list(csv.reader(io.StringIO(text), delimiter="\t"))
    rows = [row for row in rows if row and any(x.strip() for x in row)]
    if not rows:
        raise SyncError("doc-update.txt порожній.")

    header_idx = None
    indexes: dict[str, int] = {}
    for i, row in enumerate(rows[:5]):
        normalized = [cell.strip().lstrip("\ufeff").lower() for cell in row]
        if "nreg" in normalized and "ed" in normalized:
            header_idx = i
            indexes = {name: normalized.index(name) for name in ("nreg", "ed")}
            if "modified" in normalized:
                indexes["modified"] = normalized.index("modified")
            break
    data_rows = rows[header_idx + 1:] if header_idx is not None else rows
    if header_idx is None:
        # Формат без заголовка, підтверджений на порталі: modified<TAB>nreg<TAB>ed.
        indexes = {"modified": 0, "nreg": 1, "ed": 2}

    by_nreg: dict[str, set[str]] = {}
    invalid_by_nreg: dict[str, list[str]] = {}
    modified_by_nreg: dict[str, str] = {}
    modified_unparsed: dict[str, list[str]] = {}
    modified_samples: list[str] = []
    invalid = 0
    invalid_modified = 0
    total = 0
    for row in data_rows:
        total += 1
        try:
            nreg = row[indexes["nreg"]].strip()
            raw_ed = row[indexes["ed"]].strip()
        except IndexError:
            invalid += 1
            continue
        if "modified" in indexes and nreg:
            raw_mod = row[indexes["modified"]].strip() if len(row) > indexes["modified"] else ""
            if len(modified_samples) < 5 and raw_mod:
                modified_samples.append(raw_mod)
            mod = parse_modified(raw_mod)
            if mod:
                if mod > modified_by_nreg.get(nreg, ""):
                    modified_by_nreg[nreg] = mod
            else:
                invalid_modified += 1
                lst = modified_unparsed.setdefault(nreg, [])
                if raw_mod not in lst and len(lst) < 5:
                    lst.append(raw_mod)
        ed = valid_edition_id(raw_ed)
        if not nreg or not ed:
            invalid += 1
            if nreg and raw_ed:
                lst = invalid_by_nreg.setdefault(nreg, [])
                if raw_ed not in lst:
                    lst.append(raw_ed)
            continue
        # Умовні 3000xxxx в bulk-список не додаємо: без коментаря з API
        # їхню умову неможливо достовірно відтворити.
        if ed.startswith("3000"):
            by_nreg.setdefault(nreg, set())
            continue
        by_nreg.setdefault(nreg, set()).add(ed)
    if not by_nreg:
        raise SyncError("doc-update.txt отримано, але не розпізнано рядків nreg/ed.")
    return by_nreg, {"rows": total, "documents": len(by_nreg), "invalid_rows": invalid,
                     "invalid_by_nreg": invalid_by_nreg, "modified_by_nreg": modified_by_nreg,
                     "modified_unparsed": modified_unparsed, "invalid_modified": invalid_modified,
                     "modified_samples": modified_samples}


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


class RadaHTTP:
    def __init__(self, root: Path, pause_min: float = 5.0, pause_max: float = 7.0,
                 timeout: float = 60.0, daily_budget: int = DEFAULT_DAILY_BUDGET,
                 session: requests.Session | None = None, sleep=time.sleep):
        self.root = root
        self.cache_dir = root / ".npa_cache"
        self.state_path = self.cache_dir / "state.json"
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "*/*"})
        self.pause_min = pause_min
        self.pause_max = pause_max
        self.timeout = timeout
        self.daily_budget = daily_budget
        self.sleep = sleep
        self.request_count = 0
        self.basis_lookups = 0
        self.basis_lookup_limit = 30
        self.bytes_today = 0
        self.blocked: str | None = None  # після 403/429 мережеві запити більше не робляться
        self.stats = {"requests": 0, "bytes_downloaded": 0, "responses_304": 0,
                      "cache_hits": 0, "interrupted": 0, "failed": 0}
        self.request_log: list[dict[str, Any]] = []
        # v4.2.6: якщо задано, кожен запис журналу дописується у файл одразу (save_request_log тоді нічого не робить).
        self.request_log_path: Path | None = None
        self._podia: dict[str, str] | None = None
        self.manual_evidence: dict[str, dict[str, Any]] = {}
        self._load_usage()

    def _log(self, url: str, status: int | str, started: float, nbytes: int = 0,
             headers: Any = None, note: str = "") -> None:
        self.request_log.append({
            "time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "url": url, "status": status, "bytes": nbytes,
            "ms": int((time.monotonic() - started) * 1000),
            "document_date": header_value(headers, "DocumentDate") or "",
            "last_modified": header_value(headers, "Last-Modified") or "",
            "content_length": header_value(headers, "Content-Length") or "",
            "location": header_value(headers, "Location") or "",
            "note": note,
        })
        if self.request_log_path is not None:
            try:
                self.request_log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.request_log_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(self.request_log[-1], ensure_ascii=False) + "\n")
            except OSError:
                pass

    def _load_usage(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        state = {}
        if self.state_path.exists():
            try:
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
        today = dt.date.today().isoformat()
        if state.get("usage_date") != today:
            state["usage_date"] = today
            state["bytes_today"] = 0
        self.state = state
        self.bytes_today = int(state.get("bytes_today") or 0)

    def _roll_day(self) -> None:
        """v4.2.6: якщо посеред запуску настала нова доба — облік бюджету нової доби починається з нуля."""
        today = dt.date.today().isoformat()
        if self.state.get("usage_date") != today:
            self.state["usage_date"] = today
            self.state["bytes_today"] = 0
            self.bytes_today = 0

    def _save_state(self) -> None:
        atomic_write(self.state_path, (json.dumps(self.state, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    def _account_bytes(self, amount: int, url: str) -> None:
        if amount <= 0:
            return
        self._roll_day()
        updated = self.bytes_today + amount
        if updated > self.daily_budget:
            raise BudgetExceeded(
                f"Локальний бюджет {self.daily_budget / 1024 / 1024:.0f} MiB/добу буде перевищено "
                f"запитом {url}; отримано ще {amount / 1024 / 1024:.2f} MiB. "
                "Зупиняюся, щоб залишити резерв до офіційного ліміту."
            )
        self.bytes_today = updated
        self.state["usage_date"] = dt.date.today().isoformat()
        self.state["bytes_today"] = updated
        self._save_state()

    def get(self, url: str, *, headers: dict[str, str] | None = None,
            allow_404: bool = False, allow_304: bool = False,
            allow_redirects: bool = False) -> requests.Response | None:
        if self.blocked:
            raise SyncError(f"Мережеві запити зупинено після {self.blocked}; {url} не запитано.")
        self._roll_day()
        host = urlparse(url).hostname or ""
        if host != "data.rada.gov.ua":
            raise SyncError(f"Дозволено лише офіційний API data.rada.gov.ua; запит до {host} не виконано.")
        if self.request_count:
            self.sleep(random.uniform(self.pause_min, self.pause_max))
        self.request_count += 1
        self.stats["requests"] += 1
        started = time.monotonic()
        try:
            response = self.session.get(
                url, headers=headers or {}, timeout=self.timeout,
                allow_redirects=allow_redirects, stream=True,
            )
        except requests.RequestException as exc:
            self.stats["failed"] += 1
            self._log(url, "error", started, note=str(exc)[:200])
            raise SyncError(f"Мережева помилка для {url}: {exc}") from exc
        if response.status_code != 200:
            self._log(url, response.status_code, started, headers=response.headers)

        if allow_redirects:
            final_host = urlparse(response.url).hostname or ""
            if final_host not in {"zakon.rada.gov.ua", "data.rada.gov.ua"}:
                response.close()
                raise SyncError(f"Неприпустиме перенаправлення на сторонній домен: {response.url}")
        if response.status_code == 304 and allow_304:
            self.stats["responses_304"] += 1
            response.close()
            return response
        if response.status_code == 404 and allow_404:
            response.close()
            return None
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("Location", "")
            response.close()
            raise ManualOnlyError(f"HTTP {response.status_code} → {location}")
        if response.status_code in (401, 403):
            response.close()
            self.blocked = f"HTTP {response.status_code}"
            raise SyncError(
                f"HTTP {response.status_code} для {url}. Перевірте доступ із цієї мережі; "
                "синхронізацію зупинено без спроб обходу обмеження."
            )
        if response.status_code == 429:
            response.close()
            self.blocked = "HTTP 429"
            raise SyncError("HTTP 429: портал обмежив частоту запитів. Синхронізацію зупинено.")
        if response.status_code >= 400:
            code = response.status_code
            response.close()
            self.stats["failed"] += 1
            raise SyncError(f"HTTP {code} для {url}")

        # Потокове читання: якщо Content-Length відомий і не поміщається
        # у бюджет, не завантажуємо тіло. Для gzip-тіл облік консервативний
        # (після декомпресії), що краще за недооблік добового ліміту.
        remaining = max(0, self.daily_budget - self.bytes_today)
        raw_length = response.headers.get("Content-Length")
        if raw_length and raw_length.isdigit() and int(raw_length) > remaining:
            response.close()
            self.stats["interrupted"] += 1
            self._log(url, 200, started, headers=response.headers, note="тіло не читалося: бюджет")
            raise BudgetExceeded(
                f"Тіло {int(raw_length) / 1024 / 1024:.2f} MiB для {url} більше за залишок "
                f"локального бюджету {remaining / 1024 / 1024:.2f} MiB; запит перервано до читання тіла."
            )
        chunks: list[bytes] = []
        received = 0
        try:
            for chunk in response.iter_content(chunk_size=8192):
                if not chunk:
                    continue
                if received + len(chunk) > remaining:
                    received += len(chunk)
                    self.bytes_today += received
                    self.state["usage_date"] = dt.date.today().isoformat()
                    self.state["bytes_today"] = self.bytes_today
                    self._save_state()
                    response.close()
                    self.stats["interrupted"] += 1
                    self.stats["bytes_downloaded"] += received
                    self._log(url, 200, started, received, response.headers, "потік перервано: бюджет")
                    raise BudgetExceeded(
                        f"Потік {url} перевищив локальний бюджет; отримано {received / 1024 / 1024:.2f} MiB."
                    )
                chunks.append(chunk)
                received += len(chunk)
        except BudgetExceeded:
            raise
        except requests.RequestException as exc:
            response.close()
            self.stats["interrupted"] += 1
            self.stats["bytes_downloaded"] += received
            self._log(url, 200, started, received, response.headers, f"обрив читання: {str(exc)[:120]}")
            if received:
                self._account_bytes(received, url)
            raise SyncError(f"Помилка читання відповіді {url}: {exc}") from exc
        self.stats["bytes_downloaded"] += received
        self._log(url, 200, started, received, response.headers)
        if received:
            self._account_bytes(received, url)
        response._content = b"".join(chunks)
        response._content_consumed = True
        response.close()
        return response

    def get_text(self, url: str, *, allow_404: bool = False) -> tuple[str, dict[str, str]] | None:
        response = self.get(url, allow_404=allow_404)
        if response is None:
            return None
        body = clean_plain_text(decode_text(response.content, preferred="utf-8"))
        if not body or looks_like_html(body):
            raise ManualOnlyError(f"Замість тексту API повернув порожню відповідь або HTML: {url}")
        return body, dict(response.headers)

    def get_json(self, url: str, *, allow_404: bool = False) -> tuple[dict[str, Any], dict[str, str]] | None:
        response = self.get(url, allow_404=allow_404)
        if response is None:
            return None
        ctype = str(response.headers.get("Content-Type", "")).lower()
        try:
            data = response.json()
        except ValueError as exc:
            if "html" in ctype or looks_like_html(response.text):
                raise ManualOnlyError(f"Замість JSON-картки сервер повернув HTML: {url}") from exc
            raise SyncError(f"Відповідь не є коректним JSON: {url}") from exc
        if not isinstance(data, dict):
            raise SyncError(f"Неочікувана структура JSON-картки: {url}")
        if data.get("result") not in (None, "ok"):
            raise ManualOnlyError(f"API не підтвердив картку {url}: result={data.get('result')!r}")
        return data, dict(response.headers)

    def fetch_card(self, nreg: str) -> tuple[dict[str, Any], dict[str, Any]]:
        encoded = encode_nreg(nreg)
        last_problem = None
        attempts: list[str] = []
        for prefix in ("laws", "rada"):
            url = f"{DATA_HOST}/{prefix}/card/{encoded}.json"
            try:
                result = self.get_json(url, allow_404=True)
            except ManualOnlyError as exc:
                last_problem = str(exc)
                attempts.append(f"{url}: {exc}")
                continue
            if result is None:
                last_problem = f"HTTP 404: {url}"
                attempts.append(f"{url}: HTTP 404")
                continue
            data, headers = result
            returned_nreg = str(data.get("nreg") or "").strip()
            if returned_nreg and returned_nreg != nreg:
                raise SyncError(f"JSON-картка для {nreg} містить інший nreg={returned_nreg}; дані не використано.")
            parsed = parse_json_card(data)
            if not parsed["nazva"] and not parsed["redaktsii"]:
                last_problem = f"Картка {url} не містить назви та редакцій."
                attempts.append(f"{url}: HTTP 200, порожня картка")
                continue
            meta = {
                "source": "json-card", "url": url,
                "last_modified": header_value(headers, "Last-Modified") or "",
                "document_date": header_value(headers, "DocumentDate") or "",
                "raw": data, "prefix": prefix,
            }
            parsed["prefiks"] = prefix
            return parsed, meta

        self.manual_evidence[nreg] = {"reason": last_problem or "endpoint недоступний", "http": attempts}
        raise ManualOnlyError(
            f"{nreg}: акт не обслуговується JSON API ({last_problem or 'endpoint недоступний'}). "
            "Оновлювати вручну: HTML-сторінки zakon.rada.gov.ua закриті для програм (robots.txt)."
        )

    def resolve_basis_display(self, basis_nreg: str) -> tuple[str, bool]:
        """Отримує офіційний номер документа-підстави з його JSON-картки.

        Невідомий номер повертається без змін і позначається unresolved; евристичної
        конвертації суфікса скликання немає. Результат кешується локально.
        """
        basis_nreg = str(basis_nreg).strip()
        cache_path = self.cache_dir / "basis_numbers.json"
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
        except (OSError, ValueError):
            cache = {}
        if basis_nreg in cache:
            item = cache[basis_nreg]
            resolved_before = bool(item.get("resolved"))
            if resolved_before:
                return str(item.get("display") or basis_nreg), True
            checked = str(item.get("checked_at") or "")
            try:
                checked_date = dt.datetime.fromisoformat(checked.replace("Z", "+00:00")).date()
                retry_after = dt.date.today() - checked_date
            except ValueError:
                retry_after = dt.timedelta(days=31)
            if retry_after < dt.timedelta(days=30):
                return basis_nreg, False
        if self.basis_lookups >= self.basis_lookup_limit:
            return basis_nreg, False
        self.basis_lookups += 1
        encoded = encode_nreg(basis_nreg)
        resolved = ""
        for prefix in ("laws", "rada"):
            url = f"{DATA_HOST}/{prefix}/card/{encoded}.json"
            try:
                result = self.get_json(url, allow_404=True)
            except ManualOnlyError:
                continue
            if result is None:
                continue
            data, _headers = result
            if str(data.get("nreg") or basis_nreg) != basis_nreg:
                continue
            resolved = str(data.get("orgnum") or data.get("n_vlas") or "").strip()
            if resolved:
                break
        entry = {"display": resolved or basis_nreg, "resolved": bool(resolved),
                 "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        cache[basis_nreg] = entry
        atomic_write(cache_path, (json.dumps(cache, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return entry["display"], entry["resolved"]

    def enrich_basis(self, parsed: dict[str, Any], old_card: dict[str, Any] | None = None) -> None:
        old_map = {x.get("ed"): x for x in (old_card or {}).get("redaktsii", []) if x.get("ed")}
        for item in parsed.get("redaktsii", []):
            old = old_map.get(item.get("ed")) or {}
            # Існуючий опис підстави з архіву — пріоритетне джерело для старих редакцій.
            if old.get("pidstava"):
                item["pidstava"] = list(old.get("pidstava") or [])
                if old.get("pidstava_nreg"):
                    item["pidstava_nreg"] = list(old.get("pidstava_nreg") or [])
                item["basis_unresolved"] = []
                continue
            raw_ids = list(item.get("pidstava_nreg") or item.get("pidstava") or [])
            display, unresolved = [], []
            for raw in raw_ids:
                val, ok = self.resolve_basis_display(raw)
                display.append(val)
                if not ok:
                    unresolved.append(raw)
            if display:
                item["pidstava"] = display
                item["pidstava_nreg"] = raw_ids
                item["basis_unresolved"] = unresolved
        old_events = list((old_card or {}).get("podii", []))
        for event in parsed.get("podii", []):
            raw_ids = list(event.get("pidstava_nreg") or event.get("pidstava") or [])
            # Події минулих років уже мають перевірені людиною описи в архіві.
            # Зіставляємо їх за датою та типом; не запускаємо сотні запитів за старими підставами.
            identity = (parse_yyyymmdd(event.get("data")), _event_label_core(event))
            old_match = next((old for old in old_events
                              if isinstance(old, dict)
                              and (parse_yyyymmdd(old.get("data")), _event_label_core(old)) == identity), None)
            if old_match:
                if old_match.get("pidstava"):
                    event["pidstava"] = list(old_match.get("pidstava") or [])
                old_basis = _basis_from_description(str(old_match.get("opys", "")))
                if old_basis and not event.get("pidstava"):
                    event["pidstava"] = old_basis
                if old_match.get("opys"):
                    event["opys"] = old_match["opys"]
                event["pidstava_nreg"] = list(old_match.get("pidstava_nreg") or raw_ids)
                event["basis_unresolved"] = []
                continue
            # Для нової події не вигадуємо римський номер. Зберігаємо raw nreg;
            # офіційний номер можна буде підтвердити окремим запитом за потреби.
            event["pidstava_nreg"] = raw_ids
            event["pidstava"] = raw_ids
            event["basis_unresolved"] = raw_ids[:] if raw_ids else []

    def fetch_edition_text(self, nreg: str, ed: str | None,
                           preferred_prefix: str = "laws") -> tuple[str, str, dict[str, str], int]:
        encoded = encode_nreg(nreg)
        suffix = f"/ed{ed}" if ed else ""
        prefixes = [preferred_prefix] + [p for p in ("laws", "rada") if p != preferred_prefix]
        last_error = None
        for prefix in prefixes:
            url = f"{DATA_HOST}/{prefix}/show/{encoded}{suffix}.txt"
            try:
                result = self.get_text(url, allow_404=True)
            except ManualOnlyError as exc:
                last_error = str(exc)
                continue
            if result is None:
                continue
            body, headers = result
            response_bytes = len(body.encode("utf-8"))
            return body, prefix, headers, response_bytes
        raise ManualOnlyError(
            f"TXT endpoint для {nreg} ({ed or 'поточна редакція'}) недоступний. {last_error or ''}"
        )

    def fetch_edition_html(self, nreg: str, ed: str | None,
                           preferred_prefix: str = "laws") -> tuple[str, str, dict[str, str]]:
        """v4.1.9: HTML API (.htm) редакції — для відновлення верхніх індексів у тексті TXT і (v4.2.4) як
        текст редакції, коли TXT API неточний. v4.2.4: у межах запуску відповідь завантажується один раз."""
        cache = self.__dict__.setdefault("_html_cache", {})
        key = (nreg, ed, preferred_prefix)
        if key not in cache:
            cache[key] = self._fetch_edition_html(nreg, ed, preferred_prefix)
        return cache[key]

    def _fetch_edition_html(self, nreg: str, ed: str | None,
                            preferred_prefix: str = "laws") -> tuple[str, str, dict[str, str]]:
        encoded = encode_nreg(nreg)
        suffix = f"/ed{ed}" if ed else ""
        prefixes = [preferred_prefix] + [p for p in ("laws", "rada") if p != preferred_prefix]
        last_error = None
        for prefix in prefixes:
            url = f"{DATA_HOST}/{prefix}/show/{encoded}{suffix}.htm"
            try:
                response = self.get(url, allow_404=True)
            except ManualOnlyError as exc:
                last_error = str(exc)
                continue
            if response is None:
                continue
            doc = decode_text(response.content, preferred="utf-8")
            if "Текст документа від" not in doc:
                last_error = f"{url}: відповідь не схожа на HTML-текст редакції"
                continue
            return doc, prefix, dict(response.headers)
        raise ManualOnlyError(f"HTML endpoint для {nreg} ({ed or 'поточна редакція'}) недоступний. {last_error or ''}")

    def fetch_verified_text(self, nreg: str, ed: str | None, preferred_prefix: str,
                            *, expected_current_ed: str | None = None,
                            allow_unversioned_current: bool = False,
                            allow_conditional: bool = False) -> tuple[str, str, dict[str, str], str, str]:
        """Лише TXT API; повертає body, prefix, headers, actual_date, source."""
        source = "txt-api"
        body, prefix, headers, _size = self.fetch_edition_text(nreg, ed, preferred_prefix)
        actual = validate_document_date(
            headers, requested_ed=ed, expected_current_ed=expected_current_ed,
            allow_unversioned_current=allow_unversioned_current,
            allow_conditional=allow_conditional,
        )
        return body, prefix, headers, actual, source

    def fetch_doc_update(self, *, force: bool = False,
                         max_age_days: int = 0) -> tuple[dict[str, set[str]], dict[str, Any]]:
        """Завантажує/перевіряє кеш повного doc-update.txt через Last-Modified.

        v4.2.6: max_age_days > 0 — кеш, отриманий (або підтверджений 304) не раніше ніж max_age_days днів тому,
        використовується без запиту (≈17 MiB щодня для первинного завантаження нових актів)."""
        cache_path = self.cache_dir / "doc-update.txt"
        fetched_on = str(self.state.get("doc_update_fetched_on") or "")
        if max_age_days > 0 and not force and cache_path.exists() and fetched_on:
            try:
                age = (dt.date.today() - dt.date.fromisoformat(fetched_on)).days
            except ValueError:
                age = None
            if age is not None and 0 <= age < max_age_days:
                raw = cache_path.read_bytes()
                self.stats["cache_hits"] += 1
                mapping, stats = parse_doc_update(raw)
                stats.update({"last_modified": self.state.get("doc_update_last_modified", ""),
                              "used_cache": True, "bytes": len(raw), "cache_age_days": age})
                return mapping, stats
        last_modified = "" if force else str(self.state.get("doc_update_last_modified") or "")
        headers = {"If-Modified-Since": last_modified} if last_modified and cache_path.exists() else {}
        response = self.get(DOC_UPDATE_URL, headers=headers, allow_404=True, allow_304=True)
        if response is None:
            raise SyncError(f"Не вдалося отримати офіційний набір редакцій: {DOC_UPDATE_URL}")
        if response.status_code == 304:
            if not cache_path.exists():
                # Без локального тіла 304 не допомагає; повтор без умови.
                response = self.get(DOC_UPDATE_URL, allow_404=True)
                if response is None:
                    raise SyncError("Сервер повернув 304, але локальний кеш doc-update відсутній.")
                raw = response.content
            else:
                raw = cache_path.read_bytes()
                self.stats["cache_hits"] += 1
            used_cache = True
        else:
            raw = response.content
            atomic_write(cache_path, raw)
            lm = header_value(response.headers, "Last-Modified") or ""
            if lm:
                self.state["doc_update_last_modified"] = lm
            used_cache = False
        self.state["doc_update_fetched_on"] = dt.date.today().isoformat()
        self._save_state()
        mapping, stats = parse_doc_update(raw)
        stats.update({
            "last_modified": self.state.get("doc_update_last_modified", ""),
            "used_cache": used_cache,
            "bytes": len(raw),
        })
        return mapping, stats

    def fetch_podia(self, *, refresh: bool = False) -> dict[str, str]:
        """Офіційний довідник назв подій podia.txt (не podia.dat).

        Перевіряється на сервері через If-Modified-Since не частіше разу на добу
        (або щоразу з refresh=True); метадані — у state.json (podia_*). Якщо сервер
        недоступний, використовується кеш із попередженням у stats.
        """
        if self._podia is not None and not refresh:
            return self._podia
        cache_path = self.cache_dir / "podia.txt"
        today = dt.date.today().isoformat()
        cached = parse_podia(cache_path.read_bytes()) if cache_path.exists() else {}
        if cached and not refresh and self.state.get("podia_checked_on") == today:
            self.stats["cache_hits"] += 1
            self._podia = cached
            return cached
        lm = str(self.state.get("podia_last_modified") or "")
        headers = {"If-Modified-Since": lm} if lm and cached else {}
        try:
            response = self.get(PODIA_URL, headers=headers, allow_404=True, allow_304=True)
        except BudgetExceeded:
            raise
        except SyncError:
            if cached:
                self.stats["cache_hits"] += 1
                self._podia = cached
                return cached
            raise
        if response is None or response.status_code == 304:
            self.stats["cache_hits"] += 1
            parsed = cached
        else:
            parsed = parse_podia(response.content)
            if not parsed:
                raise SyncError("Офіційний podia.txt не вдалося розібрати; кеш не перезаписано.")
            atomic_write(cache_path, response.content)
            self.state["podia_last_modified"] = header_value(response.headers, "Last-Modified") or ""
            self.state["podia_sha256"] = hashlib.sha256(response.content).hexdigest()
            self.state["podia_fetched_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            self.state["podia_entries"] = len(parsed)
        self.state["podia_checked_on"] = today
        self._save_state()
        self._podia = parsed
        return parsed

    def save_request_log(self, path: Path) -> None:
        if self.request_log_path is not None and Path(path) == self.request_log_path:
            return  # v4.2.6: уже дописано після кожного запиту
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            for rec in self.request_log:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")



def load_perelik(root: Path) -> list[dict[str, str]]:
    path = root / "perelik_aktiv.csv"
    if not path.exists():
        raise SyncError(f"Не знайдено {path}. Вкажіть --root на корінь репозиторію.")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def status_text(value: Any) -> str:
    numeric = "" if value is None else str(value).strip()
    return STATUS_BY_ID.get(numeric, numeric)


def resolve_status(raw_api: dict[str, Any] | None, existing: dict[str, Any] | None) -> tuple[str, str, str]:
    """Повертає (stan, status_id, попередження).

    * поля status немає у відповіді API → зберігається попередній stan (задокументований fallback);
    * status = null → так само попередній stan, з попередженням;
    * status = 0 → stan порожній («не визначено»), старий стан не успадковується;
    * відомий ID → назва зі STATUS_BY_ID;
    * невідомий ID → stan порожній, сирий ID у api.status_id і попередження.
    """
    raw_api = raw_api or {}
    old = str((existing or {}).get("stan") or "")
    if "status" not in raw_api:
        return old, "", "API не передало поле status; стан залишено з попередньої картки" if old else ""
    value = raw_api.get("status")
    if value is None:
        return old, "", "API передало status=null; стан залишено з попередньої картки" if old else ""
    sid = str(value).strip()
    if sid in STATUS_BY_ID:
        return STATUS_BY_ID[sid], sid, ""
    return "", sid, f"невідомий status={sid}; назву не приписано, сирий ID збережено в api.status_id"


def _event_key(event: dict[str, Any]) -> tuple[str, str, tuple[str, ...]]:
    return (
        str(event.get("data", "")),
        str(event.get("podid", "")),
        tuple(sorted(str(x) for x in (event.get("pidstava") or []))),
    )


def _is_edition_event(event: dict[str, Any]) -> bool:
    podid = str(event.get("podid", ""))
    desc = str(event.get("opys", "")).strip().lower()
    return podid in {"0", "6"} or desc.startswith("редакція") or desc.startswith("нова редакція")


def _event_label_core(event: dict[str, Any]) -> str:
    desc = re.sub(r"\s+", " ", str(event.get("opys", "")).strip()).casefold()
    desc = re.sub(r"\s+стан:\s*.*$", "", desc)
    desc = re.sub(r",?\s*\d+\s*кб.*$", "", desc)
    desc = re.sub(r",\s*підстава\s*[-–—:].*$", "", desc)
    desc = re.sub(r"\s+(?:поточна|наступна|попередня|остання|перша) редакція.*$", "", desc)
    known = (
        "визнання неконституційними окремих положень",
        "визнання конституційними окремих положень",
        "набрання чинності", "втрата чинності", "введення в дію",
        "зупинення дії", "відновлення дії", "тлумачення", "прийняття",
    )
    for label in known:
        if desc.startswith(label):
            return label
    return desc.strip(" ;,:.-")


def _event_semantic_key(event: dict[str, Any]) -> tuple[Any, ...]:
    date = parse_yyyymmdd(event.get("data"))
    label = _event_label_core(event)
    if ", підстава" in str(event.get("opys", "")).lower():
        basis = _basis_from_description(str(event.get("opys", "")))
    else:
        basis = [str(x) for x in (event.get("pidstava") or [])]
    return date, label, tuple(sorted(basis))


def merge_events(new_events: list[dict[str, Any]], old_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Зберігає старі розгорнуті описи, не дублює записи про ті самі події."""
    merged: list[dict[str, Any]] = []
    seen_full: set[tuple[Any, ...]] = set()
    old_identity: set[tuple[str | None, str]] = set()
    # Події, збережені v4+ з API, мають podid: їх зіставляємо за (дата, podid), щоб
    # зміна назви в podia.txt оновлювала підпис, а не створювала дубль.
    new_by_podid = {}
    for ev in new_events or []:
        if isinstance(ev, dict) and str(ev.get("podid", "?")) not in ("", "?"):
            new_by_podid[(parse_yyyymmdd(ev.get("data")), str(ev.get("podid")))] = ev
    consumed: set[int] = set()
    for event in old_events or []:
        if isinstance(event, dict) and str(event.get("podid", "")) not in ("", "?") and not _is_edition_event(event):
            match = new_by_podid.get((parse_yyyymmdd(event.get("data")), str(event.get("podid"))))
            if match is not None:
                upd = dict(event)
                old_opys = str(event.get("opys", ""))
                tail = re.search(r",\s*підстава\s*[-–—:].*$", old_opys)
                upd["opys"] = _description_label(match.get("opys", "")) + (tail.group(0) if tail else "")
                key = _event_semantic_key(upd)
                if key not in seen_full:
                    seen_full.add(key)
                    old_identity.add((key[0], key[1]))
                    merged.append(upd)
                consumed.add(id(match))
                continue
        if not isinstance(event, dict) or _is_edition_event(event):
            continue
        event_date = parse_yyyymmdd(event.get("data"))
        if not event_date or event_date.startswith("3000"):
            continue
        key = _event_semantic_key(event)
        if key in seen_full:
            continue
        seen_full.add(key)
        old_identity.add((key[0], key[1]))
        merged.append(dict(event))
    for event in new_events or []:
        if not isinstance(event, dict) or _is_edition_event(event) or id(event) in consumed:
            continue
        date = parse_yyyymmdd(event.get("data"))
        if not date or date.startswith("3000"):
            continue
        key = _event_semantic_key(event)
        identity = (key[0], key[1])
        # Якщо для цієї дати й типу події вже є старий опис, залишаємо його:
        # зазвичай він має офіційний номер підстави та додаткові реквізити.
        if identity in old_identity:
            continue
        if key in seen_full:
            continue
        seen_full.add(key)
        merged.append(dict(event))
    return sorted(merged, key=lambda e: (parse_yyyymmdd(e.get("data")) or "99999999", str(e.get("podid", ""))))


def _description_label(value: Any) -> str:
    text = re.sub(r"\s+стан:\s*.*$", "", str(value or "").strip(), flags=re.I)
    text = re.sub(r",?\s*\d+\s*кб.*$", "", text, flags=re.I)
    text = re.sub(r",\s*підстава\s*[-–—:].*$", "", text, flags=re.I)
    text = re.sub(r"\s+(?:поточна|наступна|попередня|остання|перша) редакція.*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _is_generic_edition_description(value: Any) -> bool:
    label = _description_label(value).casefold()
    return label in {"редакція", "поточна редакція (datred із json-картки)", "редакція (за набором відкритих даних «редакції нормативних документів»)"}


def _merge_edition_metadata(new_item: dict[str, Any], old_item: dict[str, Any] | None) -> dict[str, Any]:
    item = dict(new_item)
    if not old_item:
        return item
    # Старі офіційні підстави з архіву переважають технічні nreg з API.
    old_basis = list(old_item.get("pidstava") or [])
    if old_basis:
        item["pidstava"] = old_basis
    if old_item.get("pidstava_nreg"):
        item["pidstava_nreg"] = list(old_item.get("pidstava_nreg") or [])

    old_desc = str(old_item.get("opys") or "").strip()
    new_desc = str(item.get("opys") or "").strip()
    if old_desc:
        old_label = _description_label(old_desc).casefold()
        new_label = _description_label(new_desc).casefold()
        if not new_desc or _is_generic_edition_description(new_desc):
            # API не дала типу редакції: залишаємо старий повний опис.
            item["opys"] = old_desc
        elif old_label and new_label and old_label.startswith(new_label) and len(old_label) > len(new_label):
            # Старий запис має розширену назву (орган, вид акта, реквізити).
            item["opys"] = old_desc
        elif old_basis and "підстава" not in new_desc.lower():
            # Новий podid точніший за старий загальний «Редакція», але підставу
            # беремо зі старої картки, не змінюючи її написання.
            item["opys"] = new_desc + ", підстава - " + ", ".join(old_basis)
    if not item.get("comment") and old_item.get("comment"):
        item["comment"] = old_item["comment"]
    # Метадані завантаження тексту (SHA-256, DocumentDate, джерело) не губимо між запусками.
    for key in ("sha256", "document_date", "document_date_osnova", "text_source", "otrymano"):
        if old_item.get(key) and not item.get(key):
            item[key] = old_item[key]
    if item.get("ed", "").startswith("3000") and old_item.get("data_na_saiti") and not item.get("comment"):
        item["data_na_saiti"] = old_item["data_na_saiti"]
    return item


def _desc_with_basis(desc: str, basis: list[str]) -> str:
    """Збирає опис з мітки події та остаточних (офіційних) номерів підстав.

    Прибирає з опису стару частину «, підстава - …» (у т. ч. сирі nreg з API)
    і хвости на кшталт «Стан: …», «NN кб», «поточна редакція».
    """
    label = _description_label(desc) or "Редакція"
    if label.casefold().startswith(("попередня редакція", "поточна редакція", "наступна редакція")):
        label = "Редакція"  # артефакт старої HTML-картки (zbir.js), а не тип редакції
    return label + (", підстава - " + ", ".join(basis) if basis else "")


def _is_informative_description(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text) and not _is_generic_edition_description(text)


_SHA_RE = re.compile(r"SHA-256:\s*([0-9a-f]{64})")
_DOCDATE_RE = re.compile(r"^# DocumentDate:\s*([^|]+?)\s*(?:\||$)", re.M)
_LEGACY_DATE_RE = re.compile(r"\|\s*редакція від (\d{2}\.\d{2}\.\d{4})\s*\|")
_SOURCE_RE = re.compile(r"^# Джерело:\s*(\S+)", re.M)


def split_text_file(data: str) -> tuple[list[str], str]:
    """Розділяє файл редакції на рядки шапки ('# ...') і тіло (як у npa.py)."""
    lines = data.split("\n")
    k = 0
    while k < len(lines) and lines[k].startswith("# "):
        k += 1
    rest = lines[k:]
    if rest and rest[0] == "":
        rest = rest[1:]
    if rest and rest[-1] == "":
        rest = rest[:-1]
    return lines[:k], "\n".join(rest)


_RADA_HOSTS = ("zakon.rada.gov.ua", "data.rada.gov.ua")


def classify_text_file(path: Path, ed: str | None, nreg: str | None = None,
                       expected_sha: str | None = None) -> tuple[str, str]:
    """Перевіряє цілісність і походження наявного файла редакції. Нічого не змінює.

    verified — шапка v4/v4.1 з SHA-256, хеш тіла збігається, DocumentDate і джерело
    відповідають редакції. SHA-256 підтверджує лише незмінність після збереження;
    походження — сукупність endpoint (джерело в шапці), DocumentDate і журналу.
    legacy_unverified — старий файл (браузерний імпорт) без SHA/DocumentDate; дата
    в шапці не суперечить імені. corrupt / date_mismatch / missing — див. ТЗ v4.1, розд. 5.
    v4.2.8: текст ручного джерела (у шапці — не zakon/data.rada.gov.ua, напр. PDF сайту ВРП) звіряється з SHA-256
    із картки (expected_sha): збіг — verified, розбіжність — corrupt, без запису — legacy_unverified.
    """
    if not path.exists():
        return "missing", "файла немає"
    try:
        # CRLF → LF: git на Windows (core.autocrlf) міняє лише закінчення рядків, не зміст;
        # SHA-256 у шапці рахується від тіла з LF (як його повертає clean_plain_text).
        data = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return "corrupt", "файл не є коректним UTF-8"
    except OSError as exc:
        return "corrupt", f"не читається: {exc}"
    header_lines, body = split_text_file(data)
    header = "\n".join(header_lines)
    if not body.strip():
        return "corrupt", "порожнє тіло тексту"
    if looks_like_html(body):
        return "corrupt", "тіло схоже на HTML"
    src = _SOURCE_RE.search(header)
    src_url = src.group(1) if src else ""
    if src_url and (urlparse(src_url).hostname or "") not in _RADA_HOSTS and not _SHA_RE.search(header):
        if not expected_sha:
            return "legacy_unverified", f"текст ручного джерела ({urlparse(src_url).hostname}) без SHA-256 у картці"
        digests = {hashlib.sha256(x.encode("utf-8")).hexdigest() for x in (body, body + "\n")}
        if expected_sha in digests:
            return "verified", f"SHA-256 збігається із записаним у картці (ручне джерело: {urlparse(src_url).hostname})"
        return "corrupt", "SHA-256 тексту ручного джерела не збігається із записаним у картці"
    if ed and src_url:
        if not src_url.rstrip("/").endswith(f"/ed{ed}"):
            return "date_mismatch", f"джерело в шапці {src_url} не відповідає редакції {ed}"
    if nreg and src_url and f"/show/{nreg}" not in src_url:
        return "corrupt", f"джерело в шапці {src_url} не відповідає акту {nreg}"
    sha = _SHA_RE.search(header)
    if sha:
        actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if actual != sha.group(1):
            return "corrupt", "SHA-256 тіла не збігається із записаним у шапці"
        dd = _DOCDATE_RE.search(header)
        label = dd.group(1).strip() if dd else ""
        if not label:
            return "corrupt", "у шапці з SHA-256 немає DocumentDate"
        if ed and ed.startswith("3000"):
            if f"умовна редакція {ed}" not in label:
                return "date_mismatch", f"DocumentDate «{label}» не підтверджує умовну редакцію {ed}"
        elif ed and do_1970(ed) and label == _do_1970_label(ed):
            return "verified", "SHA-256 збігається; дату редакції до 1970 року портал не передає"
        elif ed:
            if parse_yyyymmdd(label) != (edition_date(ed) or ed):
                return "date_mismatch", f"DocumentDate {label} ≠ редакція {date_display(ed)}"
        return "verified", "SHA-256 і DocumentDate збігаються"
    legacy = _LEGACY_DATE_RE.search(header_lines[0] if header_lines else "")
    if ed and legacy and not ed.startswith("3000") and parse_yyyymmdd(legacy.group(1)) != (edition_date(ed) or ed):
        return "date_mismatch", f"у шапці «редакція від {legacy.group(1)}», а файл {ed}"
    return "legacy_unverified", "старий файл без SHA-256/DocumentDate"


def text_counts(editions: list[dict[str, Any]], expected: Iterable[str]) -> dict[str, Any]:
    expected = [e for e in expected if e]
    by_ed = {x.get("ed"): x for x in editions}
    counts = {state: 0 for state in TEXT_STATES}
    for ed in expected:
        st = (by_ed.get(ed) or {}).get("text_status") or "missing"
        counts[st] = counts.get(st, 0) + 1
    counts["expected"] = len(expected)
    return counts


def normalized_card(root: Path, nreg: str, row: dict[str, str], parsed: dict[str, Any],
                    retrieved_at: str, existing: dict[str, Any] | None = None,
                    raw_api: dict[str, Any] | None = None,
                    source: str = "json-card",
                    warnings: list[str] | None = None,
                    doc_update_modified: str | None = None) -> dict[str, Any]:
    existing = existing or {}
    name = parsed.get("nazva") or existing.get("nazva") or row.get("nazva") or nreg
    if any(x in name for x in ("�", "Ð", "Ñ")):
        name = existing.get("nazva") or row.get("nazva") or name
    status, status_id, status_warning = resolve_status(raw_api, existing)
    if status_warning and warnings is not None:
        warnings.append(status_warning)
    old_editions = {x.get("ed"): x for x in existing.get("redaktsii", []) if x.get("ed")}
    adir = root / "akty" / slug(nreg)
    existing_files = skh.redaktsii(adir)
    editions: list[dict[str, Any]] = []
    for incoming in parsed.get("redaktsii", []):
        ed = incoming.get("ed")
        if not ed:
            continue
        merged = _merge_edition_metadata(incoming, old_editions.get(ed))
        conditional = ed.startswith("3000")
        editions.append({
            "ed": ed,
            "data": None if conditional else date_display(ed),
            "umovna": conditional,
            "data_na_saiti": merged.get("data_na_saiti") or (merged.get("comment") if conditional else date_display(ed)) or "дата залежить від події",
            "opys": (_desc_with_basis(merged.get("opys") or "Редакція", list(merged.get("pidstava") or []))
                     if merged.get("pidstava") else (merged.get("opys") or "Редакція")),
            "podid": str(merged.get("podid") or ""),
            "pidstava": list(merged.get("pidstava") or []),
            "pidstava_nreg": list(merged.get("pidstava_nreg") or []),
            "basis_unresolved": list(merged.get("basis_unresolved") or []),
            "comment": merged.get("comment") or "",
            "tekst": ed in existing_files,
            "text_status": (classify_text_file(skh.tekst_path(adir, ed), ed, nreg)[0]
                            if ed in existing_files else "missing"),
            "bez_posylannia": bool(merged.get("bez_posylannia")),
            "source": merged.get("source", "api"),
            "snapshot_only": bool(merged.get("snapshot_only")),
            **{k: merged[k] for k in ("sha256", "document_date", "document_date_osnova", "text_source", "otrymano") if merged.get(k)},
        })
        _apply_manual(editions[-1], old_editions.get(ed))
    # Bulk дати для документів без історії залишаються єдиним snapshot, а не редакціями.
    bulk_only = list(parsed.get("bulk_only_dates") or [])
    if not editions and bulk_only:
        date = max(bulk_only)
        if date not in {x["ed"] for x in editions}:
            editions.append({
                "ed": date, "data": date_display(date), "umovna": False,
                "data_na_saiti": date_display(date),
                "opys": "Єдиний збережений текст (дата з doc-update; повна історія редакцій відсутня)",
                "podid": "", "pidstava": [], "pidstava_nreg": [],
                "basis_unresolved": [], "comment": "", "tekst": date in existing_files,
                "text_status": (classify_text_file(skh.tekst_path(adir, date), date, nreg)[0]
                                if date in existing_files else "missing"),
                "bez_posylannia": True, "source": "doc-update-single-snapshot",
                "snapshot_only": True,
            })
    # Старі дати не видаляємо, навіть якщо нова картка/набір тимчасово їх не повернув.
    present = {x["ed"] for x in editions}
    for ed, old in old_editions.items():
        if ed in present:
            continue
        old_copy = dict(old)
        old_copy["tekst"] = (ed in existing_files)
        old_copy["text_status"] = (classify_text_file(skh.tekst_path(adir, ed), ed, nreg)[0]
                                   if ed in existing_files else "missing")
        old_copy["source"] = old_copy.get("source") or "archive-only"
        _apply_manual(old_copy, old)
        editions.append(old_copy)
    editions.sort(key=edition_sort_key)

    prefix = str(parsed.get("prefiks") or "laws")
    # Посилання лишається читабельним; URL-кодування використовується лише в HTTP-запитах.
    dzherelo = f"{PUBLIC_HOST}/{prefix}/show/{nreg}"
    mode = row.get("rezhym", existing.get("rezhym", "povna"))
    base_mode, vid = rezhym_osnova(mode)
    catalog_complete = bool(parsed.get("edition_catalog_complete", parsed.get("history_complete", False)))
    snapshot = any(x.get("snapshot_only") for x in editions)
    # Сумісне поле для npa.py: історію редакцій підтверджено (каталог повний, режим povna, не snapshot).
    history_complete = catalog_complete and mode == "povna" and not snapshot
    if vid:
        history_reason = (f"режим «{mode}»: тексти редакцій зберігаються з {date_display(vid)} "
                          "(і редакція, чинна на цю дату); раніші — лише в переліку редакцій")
    elif base_mode != "povna":
        history_reason = f"режим «{mode}»: зберігається не вся історія редакцій"
    elif snapshot:
        history_reason = "єдиний snapshot без історії редакцій"
    else:
        history_reason = parsed.get("catalog_reason") or ""
    expected_texts = [e for e in choose_editions(mode, editions) if e]
    tcounts = text_counts(editions, expected_texts)
    all_texts_verified = bool(expected_texts) and tcounts["verified"] == tcounts["expected"]
    old_api = existing.get("api") or {}
    card = {
        "nreg": nreg, "nazva": name, "stan": status,
        "rezhym": row.get("rezhym", existing.get("rezhym", "povna")),
        "dzherelo": dzherelo,
        "perevireno": retrieved_at,
        "redaktsii": editions,
        "podii": merge_events(parsed.get("podii", []), existing.get("podii", [])),
        "bez_redaktsii": not bool(editions),
        "api": {
            "datred": parsed.get("datred"), "edcnt": parsed.get("edcnt"),
            "orgdat": parse_yyyymmdd((raw_api or {}).get("orgdat") or parsed.get("orgdat")),
            "orgnum": str((raw_api or {}).get("orgnum") or parsed.get("orgnum") or ""),
            "poddat": parsed.get("poddat"), "status_id": status_id,
            "pidstava_nreg": parsed.get("pidstava_nreg", []),
            "source": source, "history_complete": history_complete,
            "history_reason": history_reason,
            "edition_catalog_complete": catalog_complete,
            "unresolved_edition_ids": list(parsed.get("unresolved_edition_ids") or []),
            "invalid_source_records": list(parsed.get("invalid_source_records") or []),
            "resolved_edition_ids": list(old_api.get("resolved_edition_ids") or []),
            "separate_edition_ids": list(old_api.get("separate_edition_ids") or []),
            "counts": dict(parsed.get("counts") or {}),
            "texts": tcounts,
            "all_texts_verified": all_texts_verified,
            "doc_update_modified": doc_update_modified or old_api.get("doc_update_modified") or "",
            "sync_version": VERSION,
            "checked_at": retrieved_at,
            "snapshot_only": snapshot,
        },
    }
    return card


def _apply_manual(item: dict[str, Any], old: dict[str, Any] | None) -> None:
    """Переносить порядок у межах дня і ручну правку (pravka) зі старої картки.

    Ручна правка має перевагу над описом і підставою з API та старої картки: її вносить
    власник після звірки з карткою сайту, коли API змішує дані (2343-12, 18.01.2013)."""
    if not old:
        return
    if old.get("poriadok_u_dni") not in (None, "", 0):
        item["poriadok_u_dni"] = old["poriadok_u_dni"]
    for key in ("api_text_issue", "api_check", "api_text_fix", "zadnim_chyslom"):
        if old.get(key) and not item.get(key):
            item[key] = old[key]
    pr = old.get("ruchna_pravka")
    if isinstance(pr, dict) and (pr.get("opys") or pr.get("pidstava") is not None):
        basis = list(pr.get("pidstava") or [])
        item["pidstava"] = basis
        item["opys"] = _desc_with_basis(pr.get("opys") or item.get("opys") or "Редакція", basis)
        item["ruchna_pravka"] = pr


_REZHYM_Z_DATY_RE = re.compile(r"povna:(\d{4})-?(\d{2})-?(\d{2})")


def rezhym_osnova(mode: str | None) -> tuple[str, str | None]:
    """v4.4.0: режим «povna:РРРР-ММ-ДД» — повна історія з дати (Податковий кодекс з 01.01.2021).
    Повертає (базовий режим, дата РРРРММДД | None)."""
    m = _REZHYM_Z_DATY_RE.fullmatch(str(mode or "").strip())
    if m:
        return "povna", m.group(1) + m.group(2) + m.group(3)
    return str(mode or "povna").strip(), None


def _vid_filter(ids: list[str], vid: str | None) -> list[str]:
    """Редакції з дати vid і редакція, чинна на vid (остання раніша), — щоб норму на vid теж було видно."""
    if not vid:
        return ids
    datovani = [(edition_date(x) or x[:8], x) for x in ids]
    pislia = [x for d, x in datovani if d >= vid]
    pered = [x for d, x in datovani if d < vid]
    return ([pered[-1]] if pered else []) + pislia


def choose_editions(mode: str, editions: list[dict[str, Any]], today: dt.date | None = None,
                    include_conditional: bool = False) -> list[str | None]:
    today = today or dt.date.today()
    mode, vid = rezhym_osnova(mode)
    real_ids = [x["ed"] for x in sorted(editions, key=edition_sort_key)
                if x.get("ed") and not x["ed"].startswith("3000")]
    conditional_ids = [x["ed"] for x in editions if x.get("ed", "").startswith("3000")]
    if mode == "povna":
        real_ids = _vid_filter(real_ids, vid)
        selected: list[str | None] = real_ids if real_ids else [None]
        return selected + (conditional_ids if include_conditional else [])
    eligible = [ed for ed in real_ids if dt.datetime.strptime(edition_date(ed) or ed[:8], "%Y%m%d").date() <= today]
    if mode in ("chynna", "odyn"):
        return [eligible[-1]] if eligible else ([None] if not real_ids else [])
    return []


def existing_text_editions(root: Path, nreg: str) -> set[str]:
    return skh.redaktsii(root / "akty" / slug(nreg))


def write_text_file(root: Path, nreg: str, card: dict[str, Any], ed: str | None,
                    text: str, info: dict[str, Any] | None, actual_date: str,
                    digest: str, *, osnova_daty: str = "") -> Path:
    try:
        skh.vymahaty_txt(root / "akty" / slug(nreg), "запис тексту")
    except skh.SkhovyshcheError as exc:
        raise SyncError(str(exc))
    folder = root / "akty" / slug(nreg) / "red"
    folder.mkdir(parents=True, exist_ok=True)
    key = ed or "bez_redaktsii"
    path = folder / f"{key}.txt"
    if ed:
        display = date_display(ed) or (info or {}).get("data_na_saiti") or "дата залежить від події"
        desc = (info or {}).get("opys", "Редакція")
        bases = ", ".join((info or {}).get("pidstava") or []) or "—"
        doc_date_label = (f"умовна редакція {ed} (штучний DocumentDate перевірено)" if ed.startswith("3000")
                          else _do_1970_label(ed) if osnova_daty else date_display(actual_date))
        header = (
            f"# {card['nazva']} | {desc} | {display}\n"
            f"# Підстава: {bases}\n"
            f"# Джерело: {card['dzherelo']}/ed{ed} (© Верховна Рада України; data.rada.gov.ua)\n"
            f"# DocumentDate: {doc_date_label} | SHA-256: {digest}\n"
        )
    else:
        header = (
            f"# {card['nazva']} | поточний текст від {date_display(actual_date)}\n"
            f"# Джерело: {card['dzherelo']} (© Верховна Рада України; data.rada.gov.ua)\n"
            f"# DocumentDate: {date_display(actual_date)} | SHA-256: {digest}\n"
        )
    payload = (header + "\n" + text.rstrip() + "\n").encode("utf-8")
    atomic_write(path, payload)
    return path


def _load_old_card(root: Path, nreg: str) -> dict[str, Any] | None:
    path = root / "akty" / slug(nreg) / "kartka.json"
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SyncError(f"Стара картка {path} пошкоджена; її не перезаписано: {exc}") from exc
    return value if isinstance(value, dict) else None


def sync_one(client: RadaHTTP, root: Path, row: dict[str, str],
             bulk_editions: Iterable[str] = (), *, bulk_invalid: Iterable[str] = (), force: bool = False,
             only_ed: str | None = None, dry_run: bool = False,
             include_conditional: bool = False,
             doc_update_modified: str | None = None) -> dict[str, Any]:
    nreg = str(row.get("nreg", "")).strip()
    mode = str(row.get("rezhym", "povna")).strip()
    if not nreg or mode == "nemaie":
        return {"nreg": nreg, "status": "пропущено", "reason": "немає номера або режим nemaie"}
    if rezhym_osnova(mode)[0] not in {"povna", "chynna", "odyn"}:
        raise SyncError(f"Невідомий режим зберігання {mode!r} для {nreg}.")

    old_card = _load_old_card(root, nreg)
    podia = client.fetch_podia()
    parsed, card_meta = client.fetch_card(nreg)
    old_api_meta = (old_card or {}).get("api") or {}
    resolved_ids = [str(x.get("raw")) for x in (list(old_api_meta.get("resolved_edition_ids") or [])
                                                + list(old_api_meta.get("separate_edition_ids") or []))
                    if isinstance(x, dict) and x.get("raw")]
    parsed = parse_json_card(card_meta["raw"], fallback_title=(row.get("nazva") or nreg),
                             podia=podia, bulk_editions=bulk_editions, bulk_invalid=bulk_invalid,
                             resolved_ids=resolved_ids)
    parsed["prefiks"] = card_meta.get("prefix", "laws")
    client.enrich_basis(parsed, old_card)
    if old_card and old_card.get("redaktsii") and not parsed.get("redaktsii"):
        raise SyncError("Нова картка не містить редакцій, хоча стара їх мала; картку не перезаписано.")

    retrieved_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    info_messages: list[str] = []
    card = normalized_card(root, nreg, row, parsed, retrieved_at, old_card,
                           card_meta.get("raw"), source=card_meta.get("source", "json-card"),
                           warnings=info_messages, doc_update_modified=doc_update_modified)
    editions = card.get("redaktsii", [])
    if parsed.get("unresolved_edition_ids"):
        info_messages.append("повноту історії НЕ підтверджено: " + str(parsed.get("catalog_reason")))

    if only_ed:
        requested = valid_edition_id(only_ed)
        if not requested:
            raise SyncError(f"Некоректна дата редакції {only_ed}; очікується YYYYMMDD або YYYY-MM-DD.")
        if requested.startswith("3000") and not include_conditional:
            raise SyncError("Для умовної редакції додайте --include-conditional; за замовчуванням вони не зберігаються.")
        if requested not in {x["ed"] for x in editions}:
            raise SyncError(f"Редакції {requested} немає в картці або наборі відкритих даних.")
        selected: list[str | None] = [requested]
    else:
        selected = choose_editions(mode, editions, include_conditional=include_conditional)
        # v4.5.9: редакції до 1970 року — останніми: їхній текст порівнюється з рештою (osnova_do_1970).
        selected.sort(key=do_1970)

    if parsed.get("invalid_source_ids"):
        info_messages.append("у наборі doc-update пропущено записи з некоректною датою редакції: "
                             + ", ".join(parsed["invalid_source_ids"]))
    conditional = [x["ed"] for x in editions if str(x.get("ed", "")).startswith("3000")]
    if conditional and rezhym_osnova(mode)[0] == "povna" and not include_conditional:
        info_messages.append(
            "умовні редакції не включено до звичайної синхронізації: " + ", ".join(conditional) +
            "; їхні умови збережено в kartka.json"
        )

    written: list[str] = []
    skipped: list[str] = []
    failed: list[str] = []
    for ed in selected:
        info = next((x for x in editions if x.get("ed") == ed), None) if ed else None
        key = ed or "bez_redaktsii"
        target = skh.tekst_path(root / "akty" / slug(nreg), key)
        if target.exists() and not force:
            skipped.append(key)
            state = (info or {}).get("text_status") or classify_text_file(target, ed, nreg)[0]
            if info is not None:
                info["tekst"] = True
                info["text_status"] = state
                if state == "verified" and not info.get("sha256"):
                    msg = restore_tekst_meta(root, nreg, editions, ed, key, target, info)
                    if msg:
                        info_messages.append(msg)
            if state in ("corrupt", "date_mismatch"):
                detail = classify_text_file(target, ed, nreg)[1]
                info_messages.append(f"{key}: наявний текст {state} ({detail}); не перезаписано — "
                                     "перевірте verify і відновіть через verify --repair")
            continue
        if dry_run:
            written.append(key)
            continue
        try:
            expected_current = parsed.get("datred") if ed is None else None
            body, actual_prefix, headers, actual_date, text_source = client.fetch_verified_text(
                nreg, ed, parsed.get("prefiks", "laws"),
                expected_current_ed=expected_current,
                allow_unversioned_current=(ed is None),
                allow_conditional=bool(include_conditional),
            )
            osnova = osnova_do_1970(root, nreg, ed, headers, body, editions)
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if len(body.strip()) < 20:
                info_messages.append(f"{key}: короткий текст ({len(body)} символів); перевірте його окремо")
            if actual_prefix != card_meta.get("prefix", "laws"):
                card["dzherelo"] = f"{PUBLIC_HOST}/{actual_prefix}/show/{nreg}"
            lost: list[str] = []
            fix: dict[str, Any] = {}
            fix_report: dict[str, Any] = {}
            if ed:
                prev_body = previous_text(root, nreg, editions, ed)
                if prev_body:
                    lost = text_loss(prev_body, body)
                lost += [x for x in struktura_loss(body) if x not in lost]   # v4.5.0: і без попередньої редакції
                if lost:
                    # v4.1.9: верхні індекси — з HTML API тієї самої редакції.
                    fixed_body, fix = html_superscript_fix(
                        client, nreg, ed, actual_prefix, body, prev_body,
                        allow_conditional=bool(include_conditional))
                    if fix.get("budget"):
                        raise BudgetExceeded(fix["problem"])
                    if fixed_body is not None:
                        body, lost, fix_report = fixed_body, [], fix
                        text_source = text_source + "+html-api"
                        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                    else:
                        lost = drop_confirmed_symbols(lost, fix)
            path = write_text_file(root, nreg, card, ed, body, info, actual_date, digest, osnova_daty=osnova)
            written.append(str(path.relative_to(root)))
            if info is not None:
                info["tekst"] = True
                info["text_status"] = "verified"
                info["sha256"] = digest
                info["document_date"] = actual_date
                info.pop("document_date_osnova", None)
                if osnova:
                    info["document_date_osnova"] = osnova
                info["text_source"] = text_source
                info["otrymano"] = zaraz_kyiv()
                info.pop("zadnim_chyslom", None)
                if lost:
                    info["api_text_issue"] = (f"TXT API втрачає {loss_label(lost)} (" + ", ".join(lost[:5])
                                              + " — порівняно з попередньою редакцією); номери з верхніми "
                                              "індексами і формули звіряти із сайтом")
                    info["api_check"] = {"checked_at": fix.get("checked_at", ""), "api_sha256": digest,
                                         "vtracheni_indeksy": lost[:10], "versiia": VERSION, "html": str(fix.get("problem", ""))[:300]}
                else:
                    info.pop("api_text_issue", None)
                    info.pop("api_check", None)
                if fix_report:
                    info["api_text_fix"] = fix_report
                else:
                    info.pop("api_text_fix", None)
                save_tekst_meta(root, nreg, key, info)
            if lost:
                info_messages.append(f"{key}: [УВАГА] у тексті API втрачено {loss_label(lost)} ({', '.join(lost[:5])}) — "
                                     f"HTML API: {fix.get('problem', '')}; збережено з позначкою api_text_issue; "
                                     "звірити із сайтом")
            elif fix_report:
                info_messages.append(f"{key}: верхні індекси відновлено за HTML API ({fix_report['vidnovleno_indeksiv']})")
        except BudgetExceeded:
            raise
        except (SyncError, requests.RequestException) as exc:
            failed.append(key)
            info_messages.append(f"{key}: НЕ збережено — {exc}")

    expected_texts = [e for e in choose_editions(mode, editions) if e]
    card["api"]["texts"] = text_counts(editions, expected_texts)
    card["api"]["all_texts_verified"] = (bool(expected_texts)
                                         and card["api"]["texts"]["verified"] == card["api"]["texts"]["expected"])
    if not dry_run:
        # Для snapshot-only документа зберігаємо саме один датований текст;
        # старий bez_redaktsii.txt не видаляємо автоматично.
        path = root / "akty" / slug(nreg) / "kartka.json"
        payload = (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        if not (path.exists() and _same_card_except_times(path, card)):
            atomic_write(path, payload)

    basis_unresolved = sorted({x for e in editions for x in e.get("basis_unresolved", [])})
    return {
        "nreg": nreg, "title": card.get("nazva", nreg), "mode": mode,
        "editions_in_card": len(editions), "selected": len(selected),
        "written": written, "skipped": skipped, "failed": failed,
        "warnings": info_messages, "basis_unresolved": basis_unresolved,
        "card_source": card_meta.get("source"), "datred": parsed.get("datred"),
        "status": "ok" if not failed else "частково",
        "catalog_complete": parsed.get("edition_catalog_complete"),
        "texts": card["api"]["texts"],
    }


def _strip_times(card: dict[str, Any]) -> dict[str, Any]:
    c = json.loads(json.dumps(card, ensure_ascii=False))
    c.pop("perevireno", None)
    (c.get("api") or {}).pop("checked_at", None)
    return c


def _same_card_except_times(path: Path, card: dict[str, Any]) -> bool:
    """Ідемпотентність: картку не перезаписуємо, якщо змінилися лише часові мітки.

    Виняток: якщо перевірка старіша за 7 днів, мітку «perevireno» оновлюємо, бо npa.py
    за нею попереджає про застарілість архіву.
    """
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    try:
        old_checked = dt.datetime.fromisoformat(str(old.get("perevireno", ""))[:19])
        if (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - old_checked).days >= 7:
            return False
    except ValueError:
        return False
    return _strip_times(old) == _strip_times(card)


def do_probe(client: RadaHTTP, root: Path, nreg: str, ed: str | None,
             save: bool = False) -> int:
    print(f"Перевірка JSON/TXT API для {nreg}")
    podia = client.fetch_podia()
    parsed, meta = client.fetch_card(nreg)
    parsed = parse_json_card(meta["raw"], podia=podia)
    print(f"[OK] Картка: {meta['source']} ({meta['url']})")
    print(f"     Назва: {parsed.get('nazva') or '—'}")
    print(f"     Редакцій: {len(parsed['redaktsii'])}; юридичних подій: {len(parsed['podii'])}")
    print(f"     datred: {date_display(parsed.get('datred')) or 'не надано'}; edcnt: {parsed.get('edcnt')}")

    expected_current = parsed.get("datred")
    current_body, current_prefix, current_headers, current_actual, current_source = client.fetch_verified_text(
        nreg, None, parsed.get("prefiks", "laws"), expected_current_ed=expected_current,
        allow_unversioned_current=not bool(expected_current),
    )
    print(f"[OK] Поточний текст через {current_source}: DocumentDate={date_display(current_actual)}; "
          f"символів={len(current_body):,}")

    if ed is None:
        normal_ids = [x["ed"] for x in parsed["redaktsii"] if not x["ed"].startswith("3000")]
        historical = [x for x in normal_ids if x != parsed.get("datred")]
        if not historical:
            print("[ІНФО] Історичної редакції в картці не виявлено; перевірено лише поточний текст/snapshot.")
            return 0
        ed = historical[-1]
    requested = valid_edition_id(ed)
    if not requested:
        raise SyncError(f"Некоректна дата редакції: {ed}")
    if requested not in {x["ed"] for x in parsed["redaktsii"]}:
        raise SyncError(f"Редакції {requested} немає в отриманій картці.")

    historical_body, hist_prefix, hist_headers, historical_actual, hist_source = client.fetch_verified_text(
        nreg, requested, parsed.get("prefiks", "laws"),
        allow_conditional=requested.startswith("3000"),
    )
    if requested.startswith("3000"):
        print(f"[OK] Умовна редакція: {requested}; штучний DocumentDate підтверджує 1100-{requested[4:6]}-{requested[6:8]}; "
              f"джерело={hist_source}; символів={len(historical_body):,}. Звичайним запуском не зберігається.")
    else:
        print(f"[OK] Історичний текст через {hist_source}: DocumentDate={date_display(historical_actual)}; "
              f"символів={len(historical_body):,}")
    same = hashlib.sha256(current_body.encode("utf-8")).digest() == hashlib.sha256(historical_body.encode("utf-8")).digest()
    print("[ІНФО] Поточний та запитаний тексти однакові (це очікувано, якщо ed є поточним)." if same else
          "[OK] Поточний та історичний тексти відрізняються.")

    if save:
        out = root / "tests" / "probe-output-v4_1"
        out.mkdir(parents=True, exist_ok=True)
        prefix = slug(nreg)
        (out / f"{prefix}-current.txt").write_text(current_body, encoding="utf-8")
        (out / f"{prefix}-{requested}.txt").write_text(historical_body, encoding="utf-8")
        (out / f"{prefix}-card.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        report = [
            f"nreg: {nreg}", f"edition: {requested}", f"card_source: {meta['source']}",
            f"card_url: {meta['url']}", f"current_document_date: {current_actual}",
            f"historical_document_date: {historical_actual}",
            f"current_source: {current_source}", f"historical_source: {hist_source}",
            f"current_chars: {len(current_body)}", f"historical_chars: {len(historical_body)}",
            f"same_text: {same}", "verification: exact DocumentDate/banner date validated",
        ]
        (out / f"{prefix}-probe.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"[OK] Відповіді збережено в {out}")
    return 0


def _card_dates_from_metadata(root: Path, nreg: str) -> tuple[set[str], str | None, dict[str, Any] | None]:
    card = _load_old_card(root, nreg)
    if not card:
        return set(), None, None
    dates = {x.get("ed") for x in card.get("redaktsii", [])
             if x.get("ed") and valid_edition_id(x.get("ed")) and not str(x.get("ed")).startswith("3000")}
    today = dt.date.today().strftime("%Y%m%d")
    dated = sorted(x for x in dates if x <= today)
    datred_api = parse_yyyymmdd((card.get("api") or {}).get("datred"))
    # Не вважаємо майбутній datred чинним станом на сьогодні.
    datred = datred_api if datred_api and datred_api <= today else (dated[-1] if dated else None)
    return dates, datred, card


def _local_dates(root: Path, nreg: str) -> set[str]:
    return existing_text_editions(root, nreg) - {"bez_redaktsii"}


def load_manual_only(root: Path) -> dict[str, dict[str, Any]]:
    path = root / MANUAL_ONLY_PATH
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    items = data.get("akty", data) if isinstance(data, dict) else {}
    return {k: v for k, v in items.items() if isinstance(v, dict)} if isinstance(items, dict) else {}


def save_manual_only(root: Path, items: dict[str, dict[str, Any]]) -> None:
    payload = {
        "opys": ("Акти поза JSON/TXT API data.rada.gov.ua. Статус встановлено фактичною відповіддю API "
                 "(HTTP 302/404 або картка без даних), а не відсутністю в doc-update. "
                 "Оновлюються вручну власником архіву; автоматичне сканування zakon.rada.gov.ua "
                 "заборонене robots.txt і не виконується."),
        "akty": dict(sorted(items.items())),
    }
    atomic_write(root / MANUAL_ONLY_PATH, (json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def _auto_manual_reason(entry: dict[str, Any]) -> bool:
    """v4.2.11: причина в реєстрі ручних актів записана синхронізатором (відповідь API), а не власником."""
    reason = str(entry.get("reason") or "")
    if not reason or reason == "endpoint недоступний" or reason == entry.get("api_reason"):
        return True
    if reason.startswith(("HTTP ", "Картка ")):
        return True
    return any(str(h).endswith(reason) for h in entry.get("http") or [])


def manual_only_entry(root: Path, nreg: str, row: dict[str, Any], prev: dict[str, Any] | None,
                      evidence: dict[str, Any], fallback: str) -> dict[str, Any]:
    """Запис реєстру dani/manual_only.json після відповіді API «акт поза API».

    v4.2.11 (16.12.2026): запис не замінюється цілком. Поля попереднього запису зберігаються; оновлюються лише
    відповідь API (http, checked_at). Причину, яку записав власник, не перезаписує відповідь API — вона йде
    в api_reason. Якщо такої причини немає, а акт має ручне джерело поза zakon/data.rada.gov.ua (dzherelo
    картки, напр. PDF сайту ВРП), причина береться з ruchna_perevirka картки (chomu_vruchnu; sposib).
    Реальний випадок: Регламент ВРП (vrp_52-0-15-17) — sync --changed 16.12.2026 замінив причину власника
    на «HTTP 302 → https://data.rada.gov.ua/go/a».
    """
    prev = dict(prev or {})
    card = _load_old_card(root, nreg) or {}
    auto = str(evidence.get("reason") or fallback)
    owner = None if _auto_manual_reason(prev) else str(prev.get("reason"))
    dzherelo = str(card.get("dzherelo") or "")
    rp = card.get("ruchna_perevirka") if isinstance(card.get("ruchna_perevirka"), dict) else {}
    if (not owner and dzherelo and (urlparse(dzherelo).hostname or "") not in _RADA_HOSTS
            and rp.get("chomu_vruchnu")):
        owner = "; ".join(str(x) for x in (rp.get("chomu_vruchnu"), rp.get("sposib")) if x)
    entry = prev
    entry["nazva"] = prev.get("nazva") or row.get("nazva") or row.get("skorocheno") or nreg
    entry["http"] = evidence.get("http", [])
    entry["checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    entry["dzherelo"] = prev.get("dzherelo") or dzherelo or f"{PUBLIC_HOST}/laws/show/{nreg}"
    if owner:
        entry["reason"] = owner
        entry["api_reason"] = auto
    else:
        entry["reason"] = auto
        entry.pop("api_reason", None)
    return entry


def _manual_recent(entry: dict[str, Any] | None, days: int = MANUAL_RECHECK_DAYS) -> bool:
    if not entry:
        return False
    try:
        checked = dt.datetime.fromisoformat(str(entry.get("checked_at", ""))[:19])
    except ValueError:
        return False
    return (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - checked).days < days


def record_check(root: Path, nregs: Iterable[str], how: str) -> None:
    """dani/perevirka.json: коли кожен акт востаннє звірено з API/doc-update.

    --changed звіряє незмінені акти за doc-update, не запитуючи їхніх карток, тому
    kartka.json/perevireno для них не оновлюється; дата звірки — тут (її читає npa.py v4.1).
    """
    path = root / "dani" / "perevirka.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        data = {}
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for n in nregs:
        data[n] = {"checked_at": now, "how": how}
    atomic_write(path, (json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def _is_row_changed(root: Path, row: dict[str, str], bulk_dates: set[str],
                    modified: str | None = None, modified_unparsed: bool = False,
                    manual_entry: dict[str, Any] | None = None) -> tuple[bool, str]:
    nreg = row["nreg"].strip()
    known_dates, old_datred, card = _card_dates_from_metadata(root, nreg)
    files = _local_dates(root, nreg)
    mode = row.get("rezhym", "povna")
    if card is None:
        return True, "картки ще немає"
    if manual_entry and _manual_recent(manual_entry):
        return False, (f"оновлювати вручну: {manual_entry.get('reason', 'API не обслуговує акт')} "
                       f"(перевірено {str(manual_entry.get('checked_at', ''))[:10]})")
    if not bulk_dates and not modified:
        # Відсутність у doc-update не доводить непідтримки API: перевіряємо JSON-картку.
        return True, ("немає в doc-update; перевіряю JSON-картку"
                      + ("" if not manual_entry else " (ручний статус застарів)"))
    api = card.get("api") or {}
    old_mod = str(api.get("doc_update_modified") or "")
    if modified_unparsed:
        # Будь-який нерозпізнаний modified у рядках акта — перевіряємо картку, навіть якщо інші
        # значення розпізнано: невідомий рядок міг бути саме зміною (v4.1.1).
        return True, ("modified у doc-update частково невідомого формату; перевіряю JSON-картку"
                      if modified else "modified у doc-update невідомого формату; перевіряю JSON-картку")
    if modified and not old_mod:
        return True, "у картці ще немає базового modified (перший запуск v4.1)"
    if modified and old_mod and modified != old_mod:
        return True, f"modified змінився: {old_mod} → {modified}"
    today_str = dt.date.today().strftime("%Y%m%d")
    eligible_bulk = {d for d in bulk_dates if d <= today_str}
    latest_bulk = max(eligible_bulk) if eligible_bulk else None
    if mode == "chynna":
        # Для chynna важлива лише остання редакція, яка вже настала.
        # Майбутні редакції в doc-update не повинні робити акт зміненим сьогодні.
        target = latest_bulk or (old_datred if old_datred and old_datred <= today_str else None)
        if target and old_datred != target:
            return True, f"datred змінилася: {old_datred or '—'} → {target}"
        if target and target not in files:
            return True, f"немає тексту чинної редакції {target}"
        return False, "чинна редакція не змінилася; майбутні редакції та історичні файли не враховуються"
    if mode == "odyn":
        target = latest_bulk or old_datred
        if target and old_datred != target:
            return True, f"оновилася дата єдиного snapshot: {old_datred or '—'} → {target}"
        return (bool(target) and target not in files), ("відсутній файл єдиного snapshot" if target and target not in files else "snapshot актуальний")
    missing_metadata = bulk_dates - known_dates
    missing_text = known_dates - files
    _bm, vid = rezhym_osnova(mode)
    if vid:
        # v4.4.0: «povna з дати» — тексти раніших редакцій не очікуються
        expected = {edition_date(e) or e[:8] for e in choose_editions(mode, card.get("redaktsii", [])) if e}
        missing_text = expected - files
    if missing_metadata or missing_text:
        why = []
        if missing_metadata:
            why.append(f"{len(missing_metadata)} дат не описано в kartka.json")
        if missing_text:
            why.append(f"{len(missing_text)} текстів відсутні")
        return True, "; ".join(why)
    # Незмінений modified не доводить цілісності старих файлів (див. verify).
    return False, "modified і редакції не змінилися"


def make_client(args: argparse.Namespace, root: Path) -> RadaHTTP:
    client = RadaHTTP(root, pause_min=args.pause_min, pause_max=args.pause_max,
                      timeout=args.timeout, daily_budget=int(args.daily_budget_mb * 1024 * 1024))
    if getattr(args, "request_log", None):
        client.request_log_path = Path(args.request_log)
    return client


def print_traffic(client: RadaHTTP, budget_mb: float) -> None:
    st = client.stats
    print(f"  HTTP-запитів: {st['requests']}; завантажено {st['bytes_downloaded'] / 1024 / 1024:.2f} MiB "
          f"(після декомпресії; може відрізнятися від обліку сервера); 304: {st['responses_304']}; "
          f"з кешу: {st['cache_hits']}; перервано: {st['interrupted']}; невдалих: {st['failed']}")
    print(f"  використано локального бюджету за добу: {client.bytes_today / 1024 / 1024:.2f} / {budget_mb:.0f} MiB")


def run_sync(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    rows = load_perelik(root)
    rows = [r for r in rows if r.get("nreg", "").strip() and r.get("rezhym") != "nemaie"]
    if args.nreg:
        rows = [r for r in rows if r.get("nreg", "").strip() == args.nreg]
        if not rows:
            raise SyncError(f"{args.nreg} відсутній у perelik_aktiv.csv або має режим nemaie.")

    client = make_client(args, root)
    try:
        return _run_sync(args, root, rows, client)
    except BudgetExceeded:
        print("NPA_STOP=budget", file=sys.stderr)
        raise
    finally:
        if client.blocked:
            print("NPA_STOP=blocked", file=sys.stderr)
        if getattr(args, "request_log", None):
            client.save_request_log(Path(args.request_log))


def _run_sync(args: argparse.Namespace, root: Path, rows: list[dict[str, str]], client: RadaHTTP) -> int:
    bulk_map: dict[str, set[str]] = {}
    bulk_invalid_map: dict[str, list[str]] = {}
    modified_map: dict[str, str] = {}
    modified_unparsed: dict[str, list[str]] = {}
    try:
        max_age = 0 if args.changed else int(getattr(args, "doc_update_max_age_days", 0) or 0)
        bulk_map, bulk_stats = client.fetch_doc_update(force=args.refresh_doc_update, max_age_days=max_age)
        bulk_invalid_map = bulk_stats.get("invalid_by_nreg", {})
        modified_map = bulk_stats.get("modified_by_nreg", {})
        modified_unparsed = bulk_stats.get("modified_unparsed", {})
        print(f"doc-update: {bulk_stats['documents']:,} документів, {bulk_stats['rows']:,} рядків, "
              f"{bulk_stats['invalid_rows']:,} некоректних ed, {bulk_stats.get('invalid_modified', 0):,} нерозібраних modified; "
              f"Last-Modified файла={bulk_stats['last_modified'] or 'не надано'}; "
              f"кеш={'так' if bulk_stats['used_cache'] else 'ні'}"
              + (f" (отримано {bulk_stats['cache_age_days']} дн. тому; --doc-update-max-age-days)"
                 if "cache_age_days" in bulk_stats else "") + ".")
        if bulk_stats.get("modified_samples"):
            print("  зразки modified: " + " | ".join(bulk_stats["modified_samples"][:3]))
    except BudgetExceeded:
        raise
    except SyncError as exc:
        if client.blocked:
            raise
        if args.changed:
            raise SyncError(f"Для --changed потрібен повний набір doc-update; {exc}") from exc
        print(f"[УВАГА] doc-update недоступний; використаю лише JSON-картки: {exc}", file=sys.stderr)

    manual_reg = load_manual_only(root)
    unchanged: list[str] = []
    if args.changed:
        changed_rows = []
        for row in rows:
            nreg = row["nreg"].strip()
            changed, why = _is_row_changed(root, row, bulk_map.get(nreg, set()),
                                           modified=modified_map.get(nreg),
                                           modified_unparsed=bool(modified_unparsed.get(nreg)),
                                           manual_entry=manual_reg.get(nreg))
            if changed:
                changed_rows.append(row)
                print(f"{nreg}: перевірити — {why}")
            elif "вручну" in why:
                print(f"{nreg}: {why}")
            else:
                unchanged.append(nreg)
        print(f"Актів для перевірки: {len(changed_rows)} із {len(rows)}.")
        if unchanged and not args.dry_run:
            record_check(root, unchanged, "doc-update: без змін")
        rows = changed_rows
        if not rows:
            print("Нових редакцій, змін карток і відсутніх текстів не виявлено.")
            print_traffic(client, args.daily_budget_mb)
            return 0

    total_written = total_skipped = total_failed = 0
    total_warnings = 0
    manual: list[str] = []
    hard_errors = 0
    stopped = False
    checked_ok: list[str] = []
    for row in rows:
        nreg = row.get("nreg", "").strip()
        try:
            result = sync_one(client, root, row, bulk_map.get(nreg, set()),
                              bulk_invalid=bulk_invalid_map.get(nreg, []), force=args.force, only_ed=args.ed,
                              dry_run=args.dry_run, include_conditional=args.include_conditional,
                              doc_update_modified=modified_map.get(nreg))
            t = result.get("texts") or {}
            print(f"{nreg}: {result['status']} — {result.get('title', result.get('reason', ''))} "
                  f"[картка: {result.get('card_source', '—')}; каталог {'повний' if result.get('catalog_complete') else 'НЕ підтверджено'}; "
                  f"тексти: {t.get('verified', 0)} перевірено, {t.get('legacy_unverified', 0)} legacy, "
                  f"{t.get('corrupt', 0) + t.get('date_mismatch', 0)} проблемних, {t.get('missing', 0)} відсутніх з {t.get('expected', 0)}]")
            if result.get("written"):
                print("  записано/до запису: " + ", ".join(result["written"][:12]))
                total_written += len(result["written"])
            total_skipped += len(result.get("skipped", []))
            total_failed += len(result.get("failed", []))
            for warning in result.get("warnings", []):
                print("  [ІНФО] " + warning)
                total_warnings += 1
            if result.get("basis_unresolved"):
                print("  [УВАГА] не вдалося підтвердити офіційний номер підстави редакції; збережено сирий nreg: "
                      + ", ".join(result["basis_unresolved"][:12]))
            if nreg in manual_reg and not args.dry_run:
                manual_reg.pop(nreg, None)
                save_manual_only(root, manual_reg)
                print(f"  [ІНФО] {nreg} тепер обслуговується API; знято з реєстру ручних актів")
            if result.get("status") == "ok":
                checked_ok.append(nreg)
        except ManualOnlyError as exc:
            manual.append(nreg)
            print(f"{nreg}: ОНОВЛЮВАТИ ВРУЧНУ — {exc}")
            if not args.dry_run and client.manual_evidence.get(nreg):
                manual_reg[nreg] = manual_only_entry(root, nreg, row, manual_reg.get(nreg),
                                                     client.manual_evidence[nreg], str(exc))
                save_manual_only(root, manual_reg)
        except BudgetExceeded as exc:
            print(f"ЗУПИНКА ЗА БЮДЖЕТОМ ТРАФІКУ: {exc}", file=sys.stderr)
            n_red = len(skh.redaktsii(root / "akty" / slug(nreg)))
            print(f"{nreg}: зупинено за бюджетом — у теці акта {n_red} текстів; картку буде записано, коли "
                  "завантажено всі тексти (наступний запуск продовжить з цього акта)")
            stopped = True
            break
        except SyncError as exc:
            print(f"{nreg}: ПОМИЛКА — {exc}", file=sys.stderr)
            hard_errors += 1
            if client.blocked:
                print("Подальші запити зупинено.", file=sys.stderr)
                stopped = True
                break
    if checked_ok and not args.dry_run:
        record_check(root, checked_ok, "JSON-картка")

    print("\nПідсумок:")
    print(f"  нових/планових файлів: {total_written}")
    print(f"  вже наявних файлів: {total_skipped}")
    print(f"  текстів, які не вдалося зберегти: {total_failed}")
    print(f"  інформаційних повідомлень: {total_warnings}")
    print(f"  справжніх помилок: {hard_errors + total_failed}")
    print(f"  документів, які потребують ручної перевірки: {len(manual)}" + (f" ({', '.join(manual)})" if manual else ""))
    print_traffic(client, args.daily_budget_mb)
    # Штатні попередження та документи поза API не роблять запуск помилковим.
    return 1 if hard_errors or total_failed or stopped else 0


def _rows_for(root: Path, nreg: str | None) -> list[dict[str, str]]:
    rows = [r for r in load_perelik(root) if r.get("nreg", "").strip() and r.get("rezhym") != "nemaie"]
    if nreg:
        rows = [r for r in rows if r["nreg"].strip() == nreg]
        if not rows:
            raise SyncError(f"{nreg} відсутній у perelik_aktiv.csv або має режим nemaie.")
    return rows


def audit_act(root: Path, row: dict[str, str], include_conditional: bool = False) -> dict[str, Any]:
    """Класифікує всі файли редакцій акта й очікувані, але відсутні тексти.

    v4.4.1: з include_conditional (verify --include-conditional) умовні редакції 3000xxxx актів у режимі povna теж
    очікувані — verify --repair дозавантажує відсутні (рішення власника 18.12.2026: 58 умовних редакцій без тексту)."""
    nreg = row["nreg"].strip()
    mode = row.get("rezhym", "povna")
    card = _load_old_card(root, nreg) or {}
    editions = card.get("redaktsii", [])
    adir = root / "akty" / slug(nreg)
    files = skh.redaktsii(adir)
    expected = [e for e in choose_editions(mode, editions, include_conditional=include_conditional) if e] \
        if editions else []
    items: list[dict[str, str]] = []
    for ed in sorted(files | set(expected)):
        e = None if ed == "bez_redaktsii" else ed
        entry = next((x for x in editions if (x.get("ed") or "bez_redaktsii") == ed), None) or {}
        state, detail = classify_text_file(skh.tekst_path(adir, ed), e, nreg, expected_sha=entry.get("sha256"))
        items.append({"ed": ed, "state": state, "detail": detail, "expected": ed in expected})
    counts = {state: sum(1 for x in items if x["state"] == state) for state in TEXT_STATES}
    return {"nreg": nreg, "mode": mode, "items": items, "counts": counts, "card": bool(card),
            "missing_card": not bool(card)}


def load_spysok(path: str, nreg: str | None) -> set[str]:
    """v4.5.3: перелік редакцій для verify --spysok — JSON-список, JSON {"nreg": …, "redaktsii": […]} або текст
    (ідентифікатори через пробіл, кому чи з нового рядка). Для пакетів додаткових комп'ютерів: кожне місце
    завантажує лише свої редакції акта, решту відсутніх не чіпає."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except ValueError:
        data = re.split(r"[\s,;]+", raw)
    if isinstance(data, dict):
        if data.get("nreg") and nreg and str(data["nreg"]).strip() != nreg:
            raise SyncError(f"--spysok: перелік для {data['nreg']}, а запуск для {nreg}")
        data = data.get("redaktsii") or []
    if not isinstance(data, list):
        raise SyncError("--spysok: очікується список ідентифікаторів редакцій")
    eds: set[str] = set()
    for x in data:
        x = str(x).strip()
        if not x:
            continue
        ed = valid_edition_id(x)
        if not ed:
            raise SyncError(f"--spysok: некоректний ідентифікатор редакції {x!r}")
        eds.add(ed)
    if not eds:
        raise SyncError("--spysok: перелік порожній")
    return eds


OTHER_PRYCHYNY = ("poshkodzheni", "rishennia_vlasnyka", "povtorna_perevirka", "struktura", "chynna", "zadnim_chyslom")


def other_targets(root, report, include_conditional, prychyny=None, nechytani=None):
    """Черга для NAS без запису стану. Структуру перевіряє repair і за відсутності втрат.

    v4.5.7: prychyny (dict) — кількість цілей за причиною (OTHER_PRYCHYNY; кожна ціль — за першою причиною в
    цьому порядку); nechytani (list) — тексти з позначкою «nechytanyi:» у dani/struktura.json (не цілі)."""
    decisions = load_pryiniaty_api(root)
    try:
        cache = json.loads((root / "dani" / STRUKTURA_FILE).read_text(encoding="utf-8"))
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, ValueError):
        cache = {}
    out = set()
    onovlennia = {(n, it["ed"]): it["onovlennia"] for n, it in chynni_targets(root, report, set())}   # v4.6.0
    for row in report:
        n = row["nreg"]
        card = _load_old_card(root, n) or {}
        entries = {x.get("ed"): x for x in card.get("redaktsii", [])}
        saved = cache.get(n)
        if not isinstance(saved, dict):
            saved = {}
        for it in row["items"]:
            ed, state = it["ed"], it["state"]
            if ed.startswith("3000") and not include_conditional:
                continue
            entry = entries.get(ed, {})
            sha = entry.get("sha256")
            if state == "verified" and sha and saved.get(ed) == NECHYTANYI + sha:
                if nechytani is not None:
                    nechytani.append([n, ed])
                continue
            if state in ("corrupt", "date_mismatch"):
                why = "poshkodzheni"
            elif state == "legacy_unverified" and (n, ed) in decisions:
                why = "rishennia_vlasnyka"
            elif state in ("legacy_unverified", "verified") and needs_issue_recheck(entry):
                why = "povtorna_perevirka"
            elif (state == "verified" and ed != "bez_redaktsii" and sha
                  and saved.get(ed) != sha and "верхні індекси" not in (entry.get("api_text_issue") or "")):
                why = "struktura"
            elif (n, ed) in onovlennia:
                why = onovlennia[(n, ed)]
            else:
                continue
            if (n, ed) not in out:
                out.add((n, ed))
                if prychyny is not None:
                    prychyny[why] = prychyny.get(why, 0) + 1
    return sorted(out)


def run_verify(args: argparse.Namespace) -> int:
    """Аудит цілісності текстів. Без --repair нічого не змінює й мережі не використовує."""
    root = args.root.resolve()
    spysok: set[str] | None = None
    if getattr(args, "spysok", None):
        if not args.nreg:
            raise SyncError("--spysok потребує --nreg: перелік стосується редакцій одного акта")
        spysok = load_spysok(args.spysok, args.nreg)
        print(f"--spysok: лише {len(spysok)} редакцій {args.nreg} з переліку {args.spysok}; "
              "інші відсутні тексти цим запуском не відновлюються")
    rows = _rows_for(root, args.nreg)
    total = {state: 0 for state in TEXT_STATES}
    report: list[dict[str, Any]] = []
    problems: list[tuple[str, dict[str, str]]] = []
    missing_cards: list[str] = []
    for row in rows:
        res = audit_act(root, row, include_conditional=bool(getattr(args, "include_conditional", False)))
        report.append(res)
        for k, v in res["counts"].items():
            total[k] += v
        line = ", ".join(f"{k} {v}" for k, v in res["counts"].items() if v)
        print(f"{res['nreg']:14} {res['mode']:6} {line or 'файлів немає'}")
        if res["missing_card"]:
            missing_cards.append(res["nreg"])
            print(f"    ⚠ missing_card: немає akty/{slug(res['nreg'])}/kartka.json — очікуваний набір редакцій "
                  f"неможливо перевірити; спершу sync --nreg {res['nreg']}")
        for it in res["items"]:
            if spysok is not None and it["ed"] not in spysok:
                continue   # v4.5.3: поза переліком --spysok — не ціль і не проблема цього запуску
            if it["state"] in ("corrupt", "date_mismatch") or (it["state"] == "missing" and it["expected"]):
                problems.append((res["nreg"], it))
                print(f"    {it['ed']}: {it['state']} — {it['detail']}")
    print("\nРазом: " + ", ".join(f"{k} {v}" for k, v in total.items())
          + f"; актів без картки (missing_card): {len(missing_cards)}"
          + (f" ({', '.join(missing_cards)})" if missing_cards else ""))
    print("legacy_unverified — старі файли браузерного імпорту без SHA-256/DocumentDate: їх не видалено й не "
          "перезаписано; для цитування звіряти з офіційним джерелом за посиланням у шапці файла.")
    if args.json:
        future, progress = maibutni_targets(root, report, set(), include_conditional=args.include_conditional)
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        prychyny = {k: 0 for k in OTHER_PRYCHYNY}
        nechytani: list[list[str]] = []
        cili = other_targets(root, report, args.include_conditional, prychyny, nechytani)
        Path(args.json).write_text(json.dumps({"other_targets": cili, "other_prychyny": prychyny,
                                               "nechytani": nechytani,
                                               "future_targets": [[n, it["ed"]] for n, it in future],
                                               "future_kept": [[n, ed] for n, st in progress.items() for ed in st["kept"]],
                                               "version": VERSION, "total": total, "missing_card": missing_cards,
                                               "akty": report},
                                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"Звіт: {args.json}")
    if not args.repair:
        # Ненульовий код, якщо є хоч один очікуваний відсутній, пошкоджений або з невірною датою текст,
        # або для акта з переліку немає kartka.json (v4.1.2). Відсутні файли поза очікуваним набором
        # режиму до problems не потрапляють.
        return 1 if problems or missing_cards else 0
    if missing_cards:
        print("Відновлення неможливе для актів без kartka.json: " + ", ".join(missing_cards)
              + ". Спершу sync --nreg <номер>; інші цілі відновлюються як звичайно.")

    # --repair: лише явний запит; завантаження з перевіркою DocumentDate, атомарний запис.
    accept = None
    if getattr(args, "pryiniaty_api", False):
        # v4.2.4: прийняти текст API для однієї редакції за рішенням власника.
        if not (args.include_legacy and args.nreg and getattr(args, "ed", None) and getattr(args, "prychyna", None)):
            print("--pryiniaty-api потребує --repair --include-legacy --nreg НОМЕР --ed РЕДАКЦІЯ --prychyna «…»")
            return 2
        want = str(args.ed).strip()
        targets = [(r["nreg"], it) for r in report for it in r["items"]
                   if it["ed"] == want and it["state"] == "legacy_unverified"]
        if len(targets) != 1:
            print(f"{args.nreg} {want}: редакції зі старим текстом (legacy_unverified) не знайдено — нічого не змінено")
            return 2
        accept = (targets[0][0], want)
    else:
        targets = [(n, it) for n, it in problems if it["state"] in ("corrupt", "date_mismatch", "missing")]
    # v4.2.4: рішення власника «прийняти текст API» — з командного рядка або з dani/pryiniaty_api.json
    # ({"<nreg>": {"<ed>": "що звірено і коли"}}), щоб щоденна порція NAS застосувала їх сама.
    prychyny: dict[tuple[str, str], str] = {}
    if accept is not None:
        prychyny[accept] = str(args.prychyna)
    elif args.include_legacy:
        prychyny = load_pryiniaty_api(root)
    if accept is None and args.include_legacy:
        targets += [(r["nreg"], it) for r in report for it in r["items"] if it["state"] == "legacy_unverified"]
    maibutni_pending: dict[str, dict[str, Any]] = {}
    if accept is None and (getattr(args, "api_text_issue", False) or args.include_legacy):
        # v4.2.2: і з --include-legacy — щоденна порція сама один раз перевіряє позначки попередніх версій.
        # v4.1.9: повторна перевірка редакцій з позначкою api_text_issue (старий текст залишено або
        # збережено текст API з втратою верхніх індексів) — з відновленням індексів за HTML API.
        seen = {(n, it["ed"]) for n, it in targets}
        n_before = len(targets)
        for r in report:
            c = _load_old_card(root, r["nreg"]) or {}
            # v4.2.2: лише втрата верхніх індексів (розбіжність змісту HTML не виправляє) і лише ті, що цією
            # версією ще не перевірялися — щоб після зупинки за бюджетом наступний запуск не починав спочатку.
            flagged = {x.get("ed") for x in c.get("redaktsii", [])
                       if needs_issue_recheck(x)
                       or ("верхні індекси" in (x.get("api_text_issue") or "") and getattr(args, "force", False))}
            targets += [(r["nreg"], it) for it in r["items"]
                        if it["ed"] in flagged and it["state"] in ("legacy_unverified", "verified")
                        and (r["nreg"], it["ed"]) not in seen]
        if args.include_legacy:
            # v4.5.1: одноразова структурна перевірка збережених текстів (struktura_targets).
            targets += struktura_targets(root, report, {(n, it["ed"]) for n, it in targets})
            # v4.6.0: чинна редакція після зміни акта на порталі і редакції, змінені заднім числом (chynni_targets).
            targets += chynni_targets(root, report, {(n, it["ed"]) for n, it in targets}, mezha_mib=ZADNIM_MIB_ZA_ZAPUSK)
            # v4.5.2: майбутні й умовні редакції — повторно, коли акт змінився на порталі (maibutni_targets).
            m_targets, maibutni_pending = maibutni_targets(
                root, report, {(n, it["ed"]) for n, it in targets},
                include_conditional=bool(args.include_conditional))
            targets += m_targets
        recheck = {(n, it["ed"]) for n, it in targets[n_before:]}
        # Ті самі редакції, що вже потрапили до цілей через --include-legacy: перевірити повторно теж.
        for r in report:
            c = _load_old_card(root, r["nreg"]) or {}
            recheck |= {(r["nreg"], x.get("ed")) for x in c.get("redaktsii", []) if needs_issue_recheck(x)}
    else:
        recheck = set()
    if spysok is not None:
        targets = [(n, it) for n, it in targets if it["ed"] in spysok]
    if accept is not None:
        _, maibutni_pending = maibutni_targets(root, report, set(), include_conditional=args.include_conditional)
    retained: set[tuple[str, str]] = set()
    if not targets:
        zapysaty_maibutni(root, maibutni_pending, set())
        print("Відновлювати нічого.")
        return 1 if missing_cards else 0
    client = make_client(args, root)
    fixed = failed = skipped = kept = bez_zmin = 0
    vidkhyleni = getattr(args, "vidkhyleni", None)
    stopped = ""
    done: set[tuple[str, str]] = set()
    try:
        for nreg, it in targets:
            if stopped:
                break
            ed = None if it["ed"] == "bez_redaktsii" else it["ed"]
            card = _load_old_card(root, nreg)
            if not card:
                print(f"{nreg} {it['ed']}: немає kartka.json — пропущено")
                skipped += 1
                continue
            info = next((x for x in card.get("redaktsii", []) if x.get("ed") == ed), None)
            if ed and ed.startswith("3000") and not args.include_conditional:
                print(f"{nreg} {ed}: умовна редакція — потрібен --include-conditional; пропущено")
                skipped += 1
                continue
            accepted = (nreg, it["ed"]) in prychyny and it["state"] == "legacy_unverified"
            prychyna = prychyny.get((nreg, it["ed"]), "")
            if (it["state"] == "legacy_unverified" and info is not None and info.get("api_text_issue")
                    and not getattr(args, "force", False) and (nreg, it["ed"]) not in recheck and not accepted):
                print(f"{nreg} {it['ed']}: текст API раніше визнано неточним ({info['api_text_issue'][:80]}…); "
                      "пропущено (повторно — лише з --force)")
                skipped += 1
                continue
            fix_report: dict[str, Any] = {}
            fix: dict[str, Any] = {}
            lost: list[str] = []
            fetch_kw = dict(expected_current_ed=(card.get("api") or {}).get("datred") if ed is None else None,
                            allow_unversioned_current=(ed is None), allow_conditional=bool(args.include_conditional))
            try:
                body, prefix, headers, actual, source = client.fetch_verified_text(
                    nreg, ed, (re.search(r"/(laws|rada)/show/", card.get("dzherelo", "")) or [None, "laws"])[1],
                    **fetch_kw)
                osnova = osnova_do_1970(root, nreg, ed, headers, body, card.get("redaktsii", []))
            except BudgetExceeded as exc:
                print(f"ЗУПИНКА ЗА БЮДЖЕТОМ: {exc}")
                stopped = "бюджет трафіку"
                break
            except SyncError as exc:
                print(f"{nreg} {it['ed']}: НЕ відновлено — {exc}")
                failed += 1
                if client.blocked:
                    stopped = client.blocked
                continue
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            text_path = skh.tekst_path(root / "akty" / slug(nreg), it['ed'])
            if accepted:
                # v4.2.4: власник звірив редакцію із сайтом і прийняв текст API; зміст зі старим не порівнюється.
                old_body = split_text_file(text_path.read_bytes().decode("utf-8"))[1] if text_path.exists() else ""
                lost = text_loss(old_body, body) if old_body else []
                lost += [x for x in struktura_loss(body) if x not in lost]   # v4.5.0
                if lost:
                    fixed_body, fix = html_superscript_fix(client, nreg, ed, prefix, body, None, **fetch_kw)
                    if fix.get("budget") or fix.get("blocked"):
                        print(f"ЗУПИНКА: {fix['problem']}")
                        stopped = "бюджет трафіку" if fix.get("budget") else fix["blocked"]
                        break
                    if fixed_body is not None:
                        body, source, fix_report = fixed_body, source + "+html-api", fix
                        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                        lost = text_loss(old_body, body)
                    else:
                        lost = drop_confirmed_symbols(lost, fix)
                if info is not None:
                    info["pryiniato_vlasnykom"] = {"data": dt.date.today().isoformat(), "prychyna": prychyna,
                                                   "versiia": VERSION}
                    if lost:
                        info["api_text_issue"] = (f"TXT API втрачає {loss_label(lost)} (" + ", ".join(lost[:5])
                                                  + "); текст API прийнято власником — номери з верхніми індексами "
                                                    "звіряти із сайтом")
                        info["api_check"] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                             "api_sha256": digest, "vtracheni_indeksy": lost[:10], "versiia": VERSION,
                                             "html": str(fix.get("problem", ""))[:300]}
                print(f"{nreg} {it['ed']}: текст API прийнято за рішенням власника ({prychyna[:120]})")
            elif it["state"] == "legacy_unverified" and text_path.exists():
                # v4.1.8: старий текст замінюється лише за збігу змісту і без втрати верхніх індексів.
                old_body = split_text_file(text_path.read_bytes().decode("utf-8"))[1]
                same, why = legacy_matches_api(old_body, body)
                lost = text_loss(old_body, body)
                html_note = ""
                if lost:
                    # v4.1.9: верхні індекси — з HTML API тієї самої редакції; далі ті самі дві перевірки.
                    fixed_body, fix = html_superscript_fix(client, nreg, ed, prefix, body, old_body, **fetch_kw)
                    if fix.get("budget") or fix.get("blocked"):
                        print(f"ЗУПИНКА: {fix['problem']}")
                        stopped = "бюджет трафіку" if fix.get("budget") else fix["blocked"]
                        break
                    if fixed_body is not None:
                        same2, why2 = legacy_matches_api(old_body, fixed_body)
                        if same2 and not text_loss(old_body, fixed_body):
                            body, source, same, why, lost, fix_report = fixed_body, source + "+html-api", True, "", [], fix
                            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                        else:
                            html_note = "; HTML API: зміст після відновлення індексів не збігся зі старим текстом"
                            why = why2 or why
                    else:
                        html_note = f"; HTML API: {fix.get('problem', '')}"
                        lost = drop_confirmed_symbols(lost, fix)
                if lost or not same:
                    # v4.2.4: TXT API неточний — текст HTML API тієї самої редакції, якщо він збігається зі старим.
                    hbody, hrep = html_text_for_legacy(client, nreg, ed, prefix, old_body, **fetch_kw)
                    if hrep.get("budget") or hrep.get("blocked"):
                        print(f"ЗУПИНКА: {hrep['problem']}")
                        stopped = "бюджет трафіку" if hrep.get("budget") else hrep["blocked"]
                        break
                    if hbody is not None:
                        txt_issue = "; ".join(x for x in (
                            ("втрачено верхні індекси (" + ", ".join(lost[:5]) + ")") if lost else "",
                            ("зміст відрізняється: " + why) if (not same and why) else "") if x)
                        hrep["txt_api"] = {"sha256": digest, "problema": txt_issue[:300]}
                        body, source, same, why, lost, fix_report = hbody, "html-api", True, "", [], hrep
                        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                        print(f"{nreg} {it['ed']}: TXT API неточний ({txt_issue[:100]}) — збережено текст HTML API, "
                              "що збігся зі старим текстом")
                    else:
                        html_note = f"; HTML API: {hrep.get('problem', '')}"
                if lost or not same:
                    issue = (f"TXT API втрачає {loss_label(lost)} (" + ", ".join(lost[:5]) + ")") if lost else \
                            "зміст TXT API відрізняється від тексту браузерного імпорту"
                    print(f"{nreg} {it['ed']}: залишено старий текст — {issue}{html_note}" + (f"; {why[:220]}" if why else ""))
                    if info is not None:
                        info["api_text_issue"] = keep_issue_text(
                            info, issue + "; залишено текст браузерного імпорту, звірити із сайтом")
                        info["api_check"] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                             "api_sha256": digest, "zbih_zmistu": same,
                                             "vtracheni_indeksy": lost[:10], "versiia": VERSION, "rozbizhnist": why[:400]}
                        fail = zberehty_vidkhylenyi(vidkhyleni, nreg, it["ed"], body, digest)
                        if fail:
                            info["api_check"]["vidkhylenyi"] = fail
                        if html_note:
                            info["api_check"]["html"] = html_note[2:][:300]
                        atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                                     (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
                    kept += 1
                    retained.add((nreg, it["ed"]))
                    continue
            elif ed and info is not None:
                zberezhenyi = it.get("onovlennia") in ONOVLENNIA_ZBEREZHENYKH and text_path.exists()
                old_body = split_text_file(text_path.read_bytes().decode("utf-8"))[1] if zberezhenyi else ""
                if zberezhenyi:
                    bez, why = digest == sha_txt_api(info), ""
                    if not bez and info.get("text_source") == "html-api":
                        # TXT API цієї редакції був неточний; новий TXT не доводить, що виправлено саме ваду.
                        hbody, hrep = html_text_for_legacy(client, nreg, ed, prefix, old_body, **fetch_kw)
                        if hrep.get("budget") or hrep.get("blocked"):
                            print(f"ЗУПИНКА: {hrep['problem']}")
                            stopped = "бюджет трафіку" if hrep.get("budget") else hrep["blocked"]
                            break
                        if hbody is None and "зміст HTML теж відрізняється" not in hrep.get("problem", ""):
                            print(f"{nreg} {ed}: НЕ відновлено — HTML API: {hrep.get('problem', '')}")
                            failed += 1
                            continue
                        bez = hbody is not None
                        if bez:
                            info.setdefault("api_text_fix", {})["txt_api"] = {"sha256": digest, "problema": "TXT API змінився, HTML API — ні"}
                        else:
                            why = legacy_matches_api(old_body, body)[1]
                            info["api_text_issue"] = keep_issue_text(info, "TXT і HTML API змінилися після завантаження; "
                                                                     "залишено збережений текст HTML API, звірити із сайтом")
                            info["api_check"] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                                 "api_sha256": digest, "versiia": VERSION, "rozbizhnist": why[:400]}
                            fail = zberehty_vidkhylenyi(vidkhyleni, nreg, ed, body, digest)
                            if fail:
                                info["api_check"]["vidkhylenyi"] = fail
                            print(f"{nreg} {ed}: залишено старий текст — TXT і HTML API змінилися, потрібна звірка; {why[:220]}")
                    if bez or why:
                        info["otrymano"] = zaraz_kyiv()
                        info.pop("zadnim_chyslom", None)
                        atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                                     (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
                        if bez:
                            bez_zmin += 1
                            print(f"{nreg} {ed}: текст на порталі не змінився")
                        else:
                            kept += 1
                            retained.add((nreg, ed))
                        continue
                elif it.get("onovlennia") and info.get("sha256") and info.get("sha256") != digest:
                    print(f"{nreg} {it['ed']}: [ЗМІНА] текст редакції, що ще не набрала чинності, на порталі змінився "
                          "(пізніший закон) — замінено новим")
                prev_body = previous_text(root, nreg, card.get("redaktsii", []), ed)
                lost = text_loss(prev_body, body) if prev_body else []
                lost += [x for x in struktura_loss(body) if x not in lost]   # v4.5.0: і для акта з одним текстом
                if zberezhenyi:
                    # v4.6.0: і відносно власного попереднього тексту, де індекси вже відновлено.
                    lost += [x for x in text_loss(old_body, body) if x not in lost]
                if lost:
                    fixed_body, fix = html_superscript_fix(client, nreg, ed, prefix, body,
                                                           old_body if zberezhenyi else prev_body, **fetch_kw)
                    if fix.get("budget") or fix.get("blocked"):
                        print(f"ЗУПИНКА: {fix['problem']}")
                        stopped = "бюджет трафіку" if fix.get("budget") else fix["blocked"]
                        break
                    if fixed_body is not None:
                        body, source, lost, fix_report = fixed_body, source + "+html-api", [], fix
                        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                    else:
                        if zberezhenyi and not fix.get("dzherelo"):
                            # HTML API не відповів: збережений текст з індексами кращий за новий без них — наступного разу
                            print(f"{nreg} {ed}: НЕ відновлено — HTML API: {fix.get('problem', '')}; залишено збережений текст")
                            failed += 1
                            continue
                        lost = drop_confirmed_symbols(lost, fix)
                if lost:
                    info["api_text_issue"] = keep_issue_text(info, (f"TXT API втрачає {loss_label(lost)} (" + ", ".join(lost[:5])
                                              + "); номери з верхніми індексами і формули звіряти із сайтом"))
                    info["api_check"] = {"checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                         "api_sha256": digest, "vtracheni_indeksy": lost[:10], "versiia": VERSION,
                                         "html": str(fix.get("problem", ""))[:300]}
                    print(f"{nreg} {it['ed']}: [УВАГА] у тексті API втрачено {loss_label(lost)} ({', '.join(lost[:5])}); "
                          f"HTML API: {fix.get('problem', '')}")
                if zberezhenyi:
                    same, why = legacy_matches_api(old_body, body)
                    print(f"{nreg} {ed}: [ЗМІНА] портал змінив текст редакції, що вже набрала чинності, — "
                          + ("лише примітки чи реквізити" if same else f"замінено новим; {why[:220]}"))
                    if not same and it["onovlennia"] == "chynna":
                        poper = poznachyty_zadnim_chyslom(root, nreg, card, ed, old_body, body, why)
                        if poper:
                            print(f"{nreg}: попередні редакції з тими самими рядками — повторно: {len(poper)} "
                                  f"({', '.join(poper[-5:])})")
            write_text_file(root, nreg, card, ed, body, info, actual, digest, osnova_daty=osnova)
            if info is not None:
                info.update({"tekst": True, "text_status": "verified", "sha256": digest,
                             "document_date": actual, "text_source": source, "otrymano": zaraz_kyiv()})
                info.pop("zadnim_chyslom", None)
                info.pop("document_date_osnova", None)
                if osnova:
                    info["document_date_osnova"] = osnova
                    print(f"{nreg} {ed}: {osnova}")
                if not lost:
                    info.pop("api_text_issue", None)
                    info.pop("api_check", None)
                if not fix_report:
                    info.pop("api_text_fix", None)
                else:
                    info["api_text_fix"] = fix_report
                    if fix_report.get("osnova") != "html-zbih-zi-starym":
                        print(f"{nreg} {it['ed']}: верхні індекси відновлено за HTML API "
                              f"({fix_report['vidnovleno_indeksiv']})")
                atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                             (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
            fixed += 1
            done.add((nreg, it["ed"]))
            print(f"{nreg} {it['ed']}: відновлено ({it['state']} → verified)")
    finally:
        if args.request_log:
            client.save_request_log(Path(args.request_log))
        if stopped or client.blocked:
            print("NPA_STOP=budget" if stopped == "бюджет трафіку" else "NPA_STOP=blocked", file=sys.stderr)
        zapysaty_maibutni(root, maibutni_pending, done, retained)
    remaining = len(targets) - fixed - kept - bez_zmin
    print(f"Ціль: {len(targets)}; відновлено: {fixed}; без змін на порталі: {bez_zmin}; "
          f"залишено старий текст: {kept}; не вдалося: {failed}; "
          f"пропущено: {skipped}; "
          f"залишилося невідновленими: {remaining}" + (f" (зупинка: {stopped})" if stopped else ""))
    print_traffic(client, args.daily_budget_mb)
    # Повний успіх — лише якщо відновлено всі цілі (v4.1.1) і немає актів без картки (v4.1.2).
    return 0 if remaining == 0 and not missing_cards else 1


def txt_response_problem(resp: Any) -> str:
    """Причина, з якої відповідь TXT API не можна вважати текстом редакції ('' — придатна).

    Вимоги (v4.1.2): саме HTTP 200; Content-Type, якщо наданий, без «html»; тіло непорожнє і не HTML.
    Конкретного MIME-типу (text/plain) не вимагаємо: офіційний API може віддавати TXT з іншим.
    """
    if resp is None:
        return "немає відповіді"
    if getattr(resp, "status_code", None) != 200:
        return f"HTTP {getattr(resp, 'status_code', '?')} замість 200"
    ctype = str(header_value(resp.headers, "Content-Type") or "").lower()
    if "html" in ctype:
        return f"Content-Type {ctype} — HTML, а не текст"
    body = clean_plain_text(decode_text(resp.content))
    if not body.strip():
        return "порожнє тіло відповіді"
    if looks_like_html(body):
        return "тіло відповіді — HTML-сторінка"
    return ""


def run_anomaly(args: argparse.Namespace) -> int:
    """Перевіряє некоректний ідентифікатор редакції через офіційний TXT API.

    Висновок «duplicate_of» робиться лише тоді, коли сервер повертає для ed{raw} текст
    з DocumentDate D, D — коректна редакція з картки, raw починається з D, D не є поточною
    редакцією (тобто це не «мовчазна підміна» чинним текстом) і SHA-256 тексту збігається
    з текстом ed{D}. В інших випадках — inconclusive; повнота лишається непідтвердженою.
    З --record доказ записується в kartka.json (api.resolved_edition_ids).
    """
    root = args.root.resolve()
    nreg, raw = args.nreg, str(args.raw).strip()
    card = _load_old_card(root, nreg)
    if not card:
        raise SyncError(f"Немає kartka.json для {nreg}.")
    record_separate = bool(getattr(args, "record_separate", False))
    if record_separate:
        if getattr(args, "record", False):
            raise SyncError("--record і --record-separate взаємовиключні.")
        if getattr(args, "order", None) not in ("before", "after"):
            raise SyncError("Для --record-separate вкажіть --order before або --order after "
                            "(місце редакції серед редакцій того самого дня за карткою сайту).")
        if not SAME_DAY_RE.fullmatch(raw) or not edition_date(raw):
            raise SyncError(f"{raw}: окрема редакція того самого дня має 9–10 цифр, перші 8 — дата.")
    client = make_client(args, root)
    evidence: dict[str, Any] = {"raw": raw, "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    body: str | None = None
    try:
        parsed, meta = client.fetch_card(nreg)
        raw_eds = [str(x.get("datred") if isinstance(x, dict) else x) for x in _records(meta["raw"].get("eds"))]
        evidence["in_json_eds"] = raw in raw_eds
        evidence["edcnt"] = meta["raw"].get("edcnt")
        evidence["datred"] = parse_yyyymmdd(meta["raw"].get("datred"))
        valid = {x["ed"] for x in parsed["redaktsii"]}
        url = f"{DATA_HOST}/laws/show/{encode_nreg(nreg)}/ed{raw}.txt"
        try:
            resp = client.get(url, allow_404=True)
        except BudgetExceeded:
            raise
        except SyncError as exc:
            resp = False
            evidence.update({"http": "error", "verdict": "inconclusive", "why": f"запит ed{raw} не вдався: {str(exc)[:200]}"})
        if resp is False:
            pass
        elif resp is None:
            evidence.update({"http": 404, "verdict": "inconclusive", "why": "TXT API повертає 404"})
        elif txt_response_problem(resp):
            evidence.update({"http": resp.status_code, "verdict": "inconclusive",
                             "why": f"відповідь на ed{raw} не є текстом редакції: {txt_response_problem(resp)}"})
        else:
            dd = _date_from_http_header(header_value(resp.headers, "DocumentDate"))
            body = clean_plain_text(decode_text(resp.content))
            sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
            evidence.update({"http": resp.status_code, "document_date": dd or "", "sha256": sha,
                             "chars": len(body)})
            if not dd:
                evidence.update({"verdict": "inconclusive", "why": "немає коректного DocumentDate"})
            elif dd == evidence["datred"]:
                evidence.update({"verdict": "inconclusive",
                                 "why": "сервер повернув поточну редакцію (ймовірна мовчазна підміна)"})
            elif dd in valid and raw.startswith(dd):
                evidence["reference_ed"] = dd
                try:
                    ref = client.get(f"{DATA_HOST}/laws/show/{encode_nreg(nreg)}/ed{dd}.txt", allow_404=True)
                except BudgetExceeded:
                    raise
                except SyncError as exc:   # напр. 302 → ManualOnlyError: висновок контрольований
                    ref = None
                    evidence["reference_error"] = str(exc)[:200]
                if ref is not None and txt_response_problem(ref):
                    evidence["reference_error"] = "контрольна відповідь не є текстом редакції: " + txt_response_problem(ref)
                    ref = None
                if ref is None:
                    evidence.update({"verdict": "inconclusive",
                                     "why": "контрольна редакція ed{0} недоступна: {1}".format(
                                         dd, evidence.get("reference_error", "HTTP 404"))})
                    ref_dd = ref_sha = None
                else:
                    ref_dd = _date_from_http_header(header_value(ref.headers, "DocumentDate"))
                    ref_sha = hashlib.sha256(clean_plain_text(decode_text(ref.content)).encode("utf-8")).hexdigest()
                    evidence.update({"reference_document_date": ref_dd or "", "reference_sha256": ref_sha})
                if ref is None:
                    pass
                elif ref_dd == dd and ref_sha == sha:
                    evidence.update({"verdict": f"duplicate_of:{dd}",
                                     "why": f"ed{raw} і ed{dd} повертають той самий текст редакції від {date_display(dd)}"})
                else:
                    evidence.update({"verdict": "inconclusive", "why": f"тексти ed{raw} і ed{dd} відрізняються"})
            else:
                evidence.update({"verdict": "inconclusive",
                                 "why": f"DocumentDate {dd} не є префіксом {raw} або не входить до каталогу"})
    finally:
        if args.request_log:
            client.save_request_log(Path(args.request_log))
    print(json.dumps(evidence, ensure_ascii=False, indent=1))
    if args.record and str(evidence.get("verdict", "")).startswith("duplicate_of:") \
            and evidence.get("sha256") and evidence.get("sha256") == evidence.get("reference_sha256"):
        api = card.setdefault("api", {})
        lst = [x for x in api.get("resolved_edition_ids", []) if isinstance(x, dict) and x.get("raw") != raw]
        lst.append(evidence)
        api["resolved_edition_ids"] = lst
        atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                     (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        print("Доказ записано в kartka.json (api.resolved_edition_ids); повноту перерахує наступний sync.")
    elif args.record:
        print("Висновок не є доказом дубліката — у картку нічого не записано.")
    if record_separate:
        problem = _separate_problem(evidence, raw, body)
        if problem:
            print(f"Окрему редакцію НЕ записано: {problem}")
            print_traffic(client, args.daily_budget_mb)
            return 1
        _record_separate(root, nreg, card, raw, body or "", evidence, args)
    print_traffic(client, args.daily_budget_mb)
    return 0


def _separate_problem(evidence: dict[str, Any], raw: str, body: str | None) -> str:
    """'' — доказ окремої редакції того самого дня достатній; інакше причина відмови."""
    day = edition_date(raw)
    if body is None or not evidence.get("sha256"):
        return "текст ed{0} не отримано ({1})".format(raw, evidence.get("why", "немає відповіді"))
    if evidence.get("document_date") != day:
        return f"DocumentDate {evidence.get('document_date') or '—'} не збігається з датою {day} у ідентифікаторі"
    if evidence.get("reference_ed") != day:
        return evidence.get("why") or f"дата {day} відсутня серед коректних редакцій картки"
    if not evidence.get("reference_sha256"):
        return "контрольний текст ed{0} недоступний: {1}".format(day, evidence.get("reference_error", "—"))
    if evidence.get("reference_document_date") != day:
        return f"контрольний текст має DocumentDate {evidence.get('reference_document_date') or '—'}"
    if evidence["reference_sha256"] == evidence["sha256"]:
        return "тексти однакові — це дублікат; використайте --record"
    return ""


def _record_separate(root: Path, nreg: str, card: dict[str, Any], raw: str, body: str,
                     evidence: dict[str, Any], args: argparse.Namespace) -> None:
    """Записує окрему редакцію того самого дня: текст, рядок у картці, доказ у api."""
    day = edition_date(raw) or raw[:8]
    basis = split_pidstava(getattr(args, "pidstava", None) or "")
    label = str(getattr(args, "opys", None) or "Редакція").strip()
    order = -1 if args.order == "before" else 1
    info = {"opys": _desc_with_basis(label, basis), "pidstava": basis}
    write_text_file(root, nreg, card, raw, body, info, day, evidence["sha256"])
    item = {
        "ed": raw, "data": date_display(day), "umovna": False, "data_na_saiti": date_display(day),
        "opys": info["opys"], "podid": "", "pidstava": basis, "pidstava_nreg": [],
        "basis_unresolved": [],
        "comment": (f"окрема редакція того самого дня; ідентифікатор порталу {raw}; "
                    f"{'перед' if order < 0 else 'після'} ed{day} за карткою сайту"),
        "tekst": True, "text_status": "verified", "bez_posylannia": False,
        "source": "api-separate", "snapshot_only": False, "poriadok_u_dni": order,
        "sha256": evidence["sha256"], "document_date": day,
        "text_source": f"{DATA_HOST}/laws/show/{encode_nreg(nreg)}/ed{raw}.txt",
    }
    eds = [x for x in card.get("redaktsii", []) if x.get("ed") != raw]
    eds.append(item)
    eds.sort(key=edition_sort_key)
    card["redaktsii"] = eds
    api = card.setdefault("api", {})
    rec = dict(evidence)
    rec.update({"order": args.order, "opys": label, "pidstava": basis,
                "verdict": f"separate_same_day:{day}"})
    api["separate_edition_ids"] = [x for x in api.get("separate_edition_ids", [])
                                   if isinstance(x, dict) and x.get("raw") != raw] + [rec]
    api["unresolved_edition_ids"] = [x for x in api.get("unresolved_edition_ids", []) if x != raw]
    atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                 (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print(f"Окрему редакцію записано: akty/{slug(nreg)}/red/{raw}.txt і kartka.json "
          f"({'перед' if order < 0 else 'після'} {day}); повноту каталогу перерахує наступний sync.")


def run_pravka(args: argparse.Namespace) -> int:
    """Ручне виправлення опису й підстави редакції в kartka.json (без мережі).

    Тіло тексту не змінюється (SHA-256 лишається чинним); у шапці файла замінюється
    лише старий опис і рядок «# Підстава:». Правка зберігається в ruchna_pravka і має
    перевагу під час наступних sync."""
    root = args.root.resolve()
    nreg, ed = args.nreg, str(args.ed).strip()
    card = _load_old_card(root, nreg)
    if not card:
        raise SyncError(f"Немає kartka.json для {nreg}.")
    item = next((x for x in card.get("redaktsii", []) if x.get("ed") == ed), None)
    if item is None:
        raise SyncError(f"Редакції {ed} немає в картці {nreg}.")
    prychyna = str(args.prychyna or "").strip()
    if not prychyna:
        raise SyncError("Вкажіть --prychyna (звідки взято виправлення).")
    basis = split_pidstava(args.pidstava) if args.pidstava is not None else list(item.get("pidstava") or [])
    label = _description_label(args.opys) if args.opys else (_description_label(item.get("opys")) or "Редакція")
    old_opys = str(item.get("opys") or "")
    old_basis = list(item.get("pidstava") or [])
    new_opys = _desc_with_basis(label, basis)
    item["ruchna_pravka"] = {"opys": label, "pidstava": basis, "prychyna": prychyna,
                             "zapysano": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                             "bulo": {"opys": old_opys, "pidstava": old_basis}}
    item["opys"], item["pidstava"] = new_opys, basis
    adir = root / "akty" / slug(nreg)
    path = skh.tekst_path(adir, ed)
    header_note = "файла тексту немає"
    if path.exists():
        data = path.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in data else "\n"
        lines = data.split(nl)
        k = 0
        changed = False
        while k < len(lines) and lines[k].startswith("# "):
            if k == 0 and old_opys and old_opys in lines[0]:
                lines[0] = lines[0].replace(old_opys, new_opys)
                changed = True
            elif lines[k].startswith("# Підстава:"):
                lines[k] = "# Підстава: " + (", ".join(basis) or "—")
                changed = True
            k += 1
        if changed:
            if skh.format_akta(adir) == "abzatsy":
                skh.zapysaty(adir, ed, nl.join(lines).encode("utf-8"))  # v4.3.0: тексти репозиторію — абзацами
            else:
                atomic_write(path, nl.join(lines).encode("utf-8"))
            header_note = "шапку файла оновлено (тіло без змін)"
        else:
            header_note = "шапку файла не змінено (старий опис у ній не знайдено)"
    atomic_write(root / "akty" / slug(nreg) / "kartka.json",
                 (json.dumps(card, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    print(f"{nreg} {ed}: «{old_opys}» → «{new_opys}»; {header_note}.")
    return 0


def run_status(args: argparse.Namespace) -> int:
    """Таблиця стану всіх актів: API / вручну, повнота каталогу, тексти (без мережі)."""
    root = args.root.resolve()
    manual = load_manual_only(root)
    lines = ["| nreg | Акт | Режим | Доступ | edcnt | Редакцій у картці | Каталог | Невирішені ID | "
             "Тексти: перевірено / legacy / проблемні / відсутні з очікуваних |",
             "|---|---|---|---|---|---|---|---|---|"]
    tot = {"api": 0, "manual": 0, "unknown": 0}
    for row in _rows_for(root, args.nreg):
        nreg = row["nreg"].strip()
        card = _load_old_card(root, nreg) or {}
        api = card.get("api") or {}
        if nreg in manual:
            access = "вручну"; tot["manual"] += 1
        elif api.get("sync_version") or api.get("source") == "json-card":
            access = "API"; tot["api"] += 1
        else:
            access = "не перевірено"; tot["unknown"] += 1
        res = audit_act(root, row)
        c = res["counts"]
        exp = [x for x in res["items"] if x["expected"]]
        ce = {st: sum(1 for x in exp if x["state"] == st) for st in TEXT_STATES}
        if access == "вручну":
            catalog = "—"
        elif api.get("edition_catalog_complete") is True:
            catalog = "повний"
        elif api.get("edition_catalog_complete") is False:
            catalog = "НЕ підтверджено: " + str(api.get("history_reason") or "")[:60]
        else:
            catalog = "невідомо (картка до v4.1)"
        lines.append(
            f"| {nreg} | {(row.get('skorocheno') or row.get('nazva') or '')[:40]} | {row.get('rezhym')} | {access} | "
            f"{api.get('edcnt', '—')} | {len(card.get('redaktsii', []))} | {catalog} | "
            f"{', '.join(api.get('unresolved_edition_ids') or []) or '—'} | "
            f"{ce['verified']} / {ce['legacy_unverified']} / {ce['corrupt'] + ce['date_mismatch']} / {ce['missing']} з {len(exp)}"
            f"{' (+' + str(c['verified'] + c['legacy_unverified'] - ce['verified'] - ce['legacy_unverified']) + ' інших файлів)' if (c['verified'] + c['legacy_unverified']) > (ce['verified'] + ce['legacy_unverified']) else ''} |")
    head = (f"Стан архіву (sync_api v{VERSION}): API — {tot['api']}, вручну — {tot['manual']}, "
            f"не перевірено — {tot['unknown']}.\n\n")
    out = head + "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(out, encoding="utf-8")
        print(f"Записано: {args.out}")
    else:
        print(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"Безпечна синхронізація npa-redaktsii через офіційний JSON/TXT API (v{VERSION})")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1], help="корінь npa-redaktsii")
    parser.add_argument("--pause-min", type=float, default=5.0, help="мінімальна пауза між запитами")
    parser.add_argument("--pause-max", type=float, default=7.0, help="максимальна пауза між запитами")
    parser.add_argument("--timeout", type=float, default=60.0, help="тайм-аут HTTP-запиту")
    parser.add_argument("--daily-budget-mb", type=float, default=150.0, help="локальний денний бюджет MiB")
    parser.add_argument("--vidkhyleni", type=Path, help="v4.6.0: тека для текстів TXT API, які verify --repair не прийняв "
                        "(старий текст лишився): vidkhylenyi_<акт>_<ед>_<sha12>.txt")
    parser.add_argument("--request-log", help="дописати журнал HTTP-запитів (JSONL) у цей файл")
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("probe", help="перевірити JSON/TXT API для акта")
    probe.add_argument("--nreg", default="2747-15")
    probe.add_argument("--ed", help="історична дата YYYYMMDD або умовна 3000xxxx")
    probe.add_argument("--save", action="store_true", help="зберегти тестові відповіді поза основним архівом")
    sync = sub.add_parser("sync", help="синхронізувати акти з perelik_aktiv.csv")
    sync.add_argument("--nreg", help="один акт")
    sync.add_argument("--all", action="store_true", help="перевірити всі акти")
    sync.add_argument("--changed", action="store_true", help="лише зміни: нові редакції, modified картки, відсутні тексти")
    sync.add_argument("--ed", help="завантажити одну редакцію YYYYMMDD або 3000xxxx")
    sync.add_argument("--force", action="store_true", help="перезаписати вже наявний текст після валідації")
    sync.add_argument("--dry-run", action="store_true", help="показати план без запису")
    sync.add_argument("--refresh-doc-update", action="store_true", help="оновити повний кеш doc-update")
    sync.add_argument("--doc-update-max-age-days", type=int, default=0,
                      help="v4.2.6: не запитувати doc-update, якщо кеш отримано менш ніж N днів тому "
                           "(первинне завантаження нових актів; для --changed не діє)")
    sync.add_argument("--include-conditional", action="store_true", help="дозволити умовні редакції 3000xxxx з перевіркою штучного DocumentDate")
    ver = sub.add_parser("verify", help="аудит цілісності наявних текстів (без змін; --repair — відновити)")
    ver.add_argument("--nreg", help="один акт")
    ver.add_argument("--json", help="записати повний звіт у JSON")
    ver.add_argument("--repair", action="store_true", help="заново завантажити corrupt/date_mismatch/відсутні тексти з перевіркою DocumentDate")
    ver.add_argument("--include-legacy", action="store_true", help="з --repair: також замінити legacy_unverified (лише явним рішенням власника)")
    ver.add_argument("--include-conditional", action="store_true", help="умовні редакції 3000xxxx актів у режимі povna — очікувані (v4.4.1); з --repair — завантажити й перевірити їх")
    ver.add_argument("--force", action="store_true",
                     help="з --repair --include-legacy: повторно перевірити редакції з позначкою api_text_issue")
    ver.add_argument("--api-text-issue", action="store_true",
                     help="з --repair: повторно перевірити редакції з позначкою про втрату верхніх індексів, "
                          "ще не перевірені цією версією (індекси — з HTML API тієї самої редакції)")
    ver.add_argument("--spysok", help="з --nreg: лише редакції з цього файла (JSON-список, JSON з полем "
                     "\"redaktsii\" або текст) — для порцій на кількох комп'ютерах (v4.5.3)")
    ver.add_argument("--ed", help="з --pryiniaty-api: ідентифікатор редакції, напр. 20280101")
    ver.add_argument("--pryiniaty-api", action="store_true",
                     help="з --repair --include-legacy --nreg --ed: прийняти текст API однієї редакції за рішенням "
                          "власника після звірки із сайтом (без порівняння зі старим текстом)")
    ver.add_argument("--prychyna", help="з --pryiniaty-api: що звірено і коли, напр. «звірено із сайтом 11.12.2026»")
    an = sub.add_parser("anomaly", help="перевірити некоректний ідентифікатор редакції через TXT API")
    an.add_argument("--nreg", required=True)
    an.add_argument("--raw", required=True, help="сирий ідентифікатор, напр. 201301186")
    an.add_argument("--record", action="store_true", help="записати доказ дубліката в kartka.json")
    an.add_argument("--record-separate", action="store_true",
                    help="записати як окрему редакцію того самого дня (текст відмінний від ed<дата>)")
    an.add_argument("--order", choices=("before", "after"),
                    help="з --record-separate: місце серед редакцій того самого дня за карткою сайту")
    an.add_argument("--opys", help="з --record-separate: вид редакції з картки сайту, напр. «Нова редакція»")
    an.add_argument("--pidstava", help="з --record-separate: підстава з картки сайту, напр. «4212-VI»")
    pr = sub.add_parser("pravka", help="виправити опис і підставу редакції в kartka.json (без мережі)")
    pr.add_argument("--nreg", required=True)
    pr.add_argument("--ed", required=True, help="ідентифікатор редакції, напр. 20130118")
    pr.add_argument("--opys", help="вид редакції, напр. «Редакція» або «Нова редакція»")
    pr.add_argument("--pidstava", help="підстава через кому, напр. «5405-VI, 5410-VI, 5518-VI»")
    pr.add_argument("--prychyna", required=True, help="звідки взято виправлення")
    stt = sub.add_parser("status", help="таблиця стану всіх актів (без мережі)")
    stt.add_argument("--nreg", help="один акт")
    stt.add_argument("--out", help="записати Markdown у файл")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # v4.2.6: вивід у файл — порядково, щоб журнал не губився, якщо вікно закрито посеред запуску.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError, OSError):
            pass
    if args.pause_min < 0 or args.pause_max < args.pause_min:
        raise SystemExit("Некоректні --pause-min / --pause-max")
    if args.daily_budget_mb <= 0:
        raise SystemExit("--daily-budget-mb має бути додатним")
    try:
        if args.command == "probe":
            client = make_client(args, args.root.resolve())
            try:
                return do_probe(client, args.root.resolve(), args.nreg, args.ed, args.save)
            finally:
                if args.request_log:
                    client.save_request_log(Path(args.request_log))
        if args.command == "sync":
            if not (args.nreg or args.all or args.changed):
                raise SystemExit("Вкажіть --nreg НОМЕР, --all або --changed")
            if sum(bool(x) for x in (args.all, args.changed)) > 1:
                raise SystemExit("Не поєднуйте --all і --changed")
            if args.all and args.nreg:
                raise SystemExit("Не поєднуйте --all і --nreg; для одного акта використовуйте лише --nreg")
            return run_sync(args)
        if args.command == "verify":
            return run_verify(args)
        if args.command == "anomaly":
            return run_anomaly(args)
        if args.command == "status":
            return run_status(args)
        if args.command == "pravka":
            return run_pravka(args)
    except SyncError as exc:
        print(f"ПОМИЛКА: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
