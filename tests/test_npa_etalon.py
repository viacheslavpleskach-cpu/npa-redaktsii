"""npa.py: еталонні відповіді всіх команд на маленькому штучному архіві (дата «сьогодні» — 22.12.2026).

Еталон — tests/fixtures/npa_etalon.txt: команда, код виходу, повний вивід; кожну відповідь прочитано й звірено зі змістом
архіву нижче. Після навмисної зміни npa.py: `python3 -I tests/test_npa_etalon.py --onovyty`, потім ПРОЧИТАТИ різницю
(git diff) — еталон не підтверджує сам себе.
Автор: В'ячеслав Плескач. 22.12.2026.
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import shlex
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SKRYPTY = HERE.parent / "skrypty"
ETALON = HERE / "fixtures" / "npa_etalon.txt"
SOHODNI = dt.date(2026, 12, 22)


def _modul(nazva):
    spec = importlib.util.spec_from_file_location(nazva + "_etalon", SKRYPTY / (nazva + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Data(dt.date):
    @classmethod
    def today(cls):
        return SOHODNI


SHAPKA = "# Акт | редакція\n# Підстава: —\n\n"
KP_2015 = """КОДЕКС ПРО ПРИКЛАДИ
Стаття 1. Мета
Стаття 2. Строки
Розділ I ЗАГАЛЬНІ ПОЛОЖЕННЯ
Стаття 1. Мета
1. Кодекс визначає обов'язок суду.
Стаття 2. Строки
1. Строк — десять днів.
Стаття 21. Поновлення строку
1. Строк поновлюють.
Стаття 3. Заява
1. Заяву подають письмово. { Частина перша в редакції Закону N 5-VIII ( 5-19 ) }
"""
KP_2017 = """КОДЕКС ПРО ПРИКЛАДИ
Розділ I ЗАГАЛЬНІ ПОЛОЖЕННЯ
Стаття 1. Мета
1. Кодекс визначає обов’язок суду.
Стаття 2. Строки
1. Строк — п'ятнадцять днів.
{Частина перша статті 2 із змінами, внесеними згідно із Законом № 7-VIII від 03.10.2017}
Стаття 3. Заява
1. Заяву подають письмово.
{Частина перша в редакції Закону № 5-VIII від 01.01.2015}
Стаття 4. Рeзерв
1. Резeрвiстам, які служать.
Розділ II ОСКАРЖЕННЯ
Стаття 5. Скарга
1. Скаргу подають у розумний строк.
Прикінцеві положення
1. Внести зміни до Закону про суд:
Стаття 5. Суддя
Суддя незалежний.
Стаття 9. Інше
Зміни до іншого акта.
"""
KP_2020 = KP_2017.replace("п'ятнадцять", "п’ятнадцять").replace("1. Скаргу подають у розумний строк.", "1. Скаргу подають у розумний строк.\n{Положення частини першої статті 5 визнано неконституційним згідно з Рішенням КСУ № 1-р/2020}")
KP_0615 = KP_2020.replace("Стаття 4. Рeзерв", "{Статтю 3 доповнено згідно із Законом № 11-IX від 01.06.2020}\nСтаття 4. Рeзерв")
KP_0615B = KP_0615.replace("подають письмово", "подають письмово або електронно").replace("№ 11-IX від 01.06.2020}", "№ 11-IX від 01.06.2020, № 12-IX від 02.06.2020}")
KP_2021 = KP_0615B.replace("Розділ II", "Стаття 4-1. Нова норма\n1. Норма.\nСтаття 4-1. Нова норма (інша)\n1. Інша норма.\nРозділ II")
KP_2023 = KP_2021.replace("п’ятнадцять днів", "двадцять днів").replace("Стаття 4. Рeзерв\n1. Резeрвiстам, які служать.\n", "")
KP_2027 = KP_2023.replace("двадцять", "тридцять")
KP_UMOV = KP_2023.replace("двадцять", "сорок")


def red(ed, tekst, opys=None, pid=(), **kw):
    umovna = ed.startswith("3000")
    d = "" if umovna or ed == "bez_redaktsii" else f"{ed[6:8]}.{ed[4:6]}.{ed[:4]}"
    e = {"ed": ed, "data": d or None, "data_na_saiti": d or "з дня припинення воєнного стану", "tekst": tekst is not None,
         "opys": opys or "Редакція" + (", підстава - " + ", ".join(pid) if pid else ""), "pidstava": list(pid)}
    return {**e, "_t": tekst, **kw}


def stattia(*rr):
    return "\n".join(rr) + "\n"


# номер: (скорочення, назва, режим, псевдоніми, картка) — картка None: не завантажено
AKTY = {
    "1-20": ("КП", "Кодекс про приклади", "povna", "Кодекс прикладів|КПр", dict(
        podii=[{"data": "20.12.2014", "opys": "Прийняття"}, {"data": "01.02.2015", "opys": "Набрання чинності"}],
        api={"history_complete": False, "history_reason": "невирішені ідентифікатори: 201901010"},
        redaktsii=[
            red("20150101", KP_2015, "Прийняття", text_status="legacy_unverified"),
            red("20171215", KP_2017, "Нова редакція, підстава - 7-VIII", ["7-VIII"], text_status="verified"),
            red("20200101", KP_2020, None, ["10-IX", "9-IX"], text_status="verified"),
            red("20200615", KP_0615, None, ["11-IX"], text_status="verified"),
            red("202006151", KP_0615B, None, ["12-IX", "13-IX"], text_status="verified"),
            red("20210101", KP_2021, None, ["14-IX"], api_text_issue="TXT API втрачає верхні індекси (4-1)"),
            red("20220101", None, None, ["15-IX"], text_status="missing"),
            red("20230101", KP_2023, None, ["16-IX"], text_status="verified"),
            red("20270101", KP_2027, None, ["17-IX"], text_status="verified"),
            red("30000101", KP_UMOV, None, ["18-IX"], text_status="verified")])),
    "2-20": ("КУпр (до 01.01.2019, ст. 1–50)", "Кодекс про проступки (статті 1 – 50)", "povna", "КУпр", dict(redaktsii=[
        red("20100101", stattia("Стаття 1. Проступок", "Старий текст.", "Стаття 50. Кінець", "Кінець.")),
        red("20180101", stattia("Стаття 1. Проступок", "Новий текст.", "Стаття 50. Кінець", "Кінець."), None, ["20-IX"])])),
    "3-20": ("КУпр (до 01.01.2019, ст. 51–90)", "Кодекс про проступки (статті 51-90)", "povna", "КУпр", dict(redaktsii=[
        red("20100101", stattia("Стаття 51. Провадження", "Новий текст провадження."))])),
    "4-20": ("КУпр", "Кодекс про проступки", "povna", "", dict(redaktsii=[
        red("20190101", stattia("Стаття 1. Проступок", "Чинний текст.", "Стаття 50. Кінець", "Кінець.", "Стаття 51. Провадження", "Чинне провадження."), None, ["21-IX"])])),
    "5-20": ("Постанова про знімок", "Постанова про знімок", "odyn", "", dict(api={}, redaktsii=[
        red("20190501", stattia("1. Один пункт.", "2. Другий пункт."), text_status="corrupt")])),
    "vrp_6": ("Регламент", "Регламент ради", "chynna", "", dict(dzherelo="https://hcj.gov.ua/r.pdf", stan="", redaktsii=[
        red("20261105", stattia("5.3-1. Пункт про строк.", "5.4. Пункт про строк."), text_status="date_mismatch")])),
    "7-20": ("Лист", "Лист без редакцій", "odyn", "", dict(bez_redaktsii=True, tekst_bez="Текст листа про строк.\n", redaktsii=[])),
    "8-20": ("Втрачений", "Закон, що втратив чинність", "povna", "", dict(
        podii=[{"data": "01.01.2022", "opys": "Втрата чинності, підстава - 30-IX"}, {"data": "невідомо", "opys": "Набрання чинності"}],
        stan="Втратив чинність", redaktsii=[red("20100101", stattia("Стаття 1. А", "Б."))])),
    "9-20": ("Нечинний", "Закон зі станом без дати", "povna", "", dict(stan="Втратив чинність", redaktsii=[
        red("20100101", stattia("Стаття 1. А", "Б."))])),
    "10-20": ("ПКпр", "Податковий приклад", "povna:2021-01-01", "", dict(
        api={"history_complete": False, "history_reason": "режим"}, redaktsii=[
            red("20110101", None), red("20201201", stattia("Стаття 1. Ставка", "1 відсоток."), None, ["40-IX"]),
            red("20210601", stattia("Стаття 1. Ставка", "2 відсотки."), None, ["41-IX"])])),
    "11-20": ("Новий", "Закон новий, ще не завантажений", "povna", "", None),
    "": ("Немає", "Положення поза сайтом", "nemaie", "", None),
    "12-20": ("Закон про суд", "Закон про суд", "povna", "", dict(redaktsii=[
        red("20160930", stattia("Стаття 7. Суд 2016", "Новий."), None, ["50-IX"])])),
    "12-10": ("Закон про суд (2010)", "Закон про суд 2010 року", "povna", "", dict(redaktsii=[
        red("20100730", stattia("Стаття 7. Суд 2010", "Старий."))])),
    "995_004": ("ЄКпр", "Конвенція (з протоколами)", "povna", "", dict(redaktsii=[
        red("20210801", stattia("ЗМІСТ", "ПРОТОКОЛ", "СТАТТЯ 6", "Право на суд.", "СТАТТЯ 7", "Покарання."), document_date_osnova="дату портал не передає",
            text_status="verified")])),
    "13-20": ("Порядок", "Порядок надсилання", "povna", "", dict(redaktsii=[
        red("20200101", stattia("1. Повістку надсилають  судом.", "2. Обов`язок сторони.", "3. Строк — один день.")),
        red("20240101", stattia("1. Повістку надсилають судом.", "3. Строк — два дні."), None, ["60-2024-п"])])),
    "14-20": ("Зміни (ЄСІКС)", "Закон про зміни ЄСІКС", "povna", "Зміни", dict(redaktsii=[red("20200101", "Т\n")])),
    "15-20": ("Зміни (строки)", "Закон про зміни строків", "povna", "Зміни", dict(redaktsii=[red("20200101", "Т\n")])),
    "16-20": ("Лише перелік", "Закон без жодного тексту", "povna", "", dict(redaktsii=[red("20200101", None), red("20210101", None)])),
    "17-20": ("Сьогодні", "Закон із редакцією від сьогодні", "povna", "", dict(perevireno="2026-12-22T05:00:00+00:00", redaktsii=[
        red("20200101", stattia("Стаття 1. Перша", "А.")),
        red("20221101", stattia("Стаття 1. Перша", "Б."), None, ["70-IX"]),
        red("20261222", stattia("Стаття 1. " + "Довга назва статті " * 5 + "кінець", "В."), None, ["71-IX"]),
        red("20270201", None, None, ["72-IX"])])),
    "18-20": ("Прикінцеві", "Закон з двома заголовками", "povna", "", dict(redaktsii=[
        red("20200101", stattia("Розділ I", "Стаття 1. А", "Текст.", "Розділ VI ПРИКІНЦЕВІ ТА ПЕРЕХІДНІ ПОЛОЖЕННЯ", "1. Зміни до Кодексу:",
                                "Стаття 172-5. Порушення", "Штраф.", "2. Інші зміни.", "Стаття 172-5. Порушення (друга)", "Арешт."))])),
    "19-20": ("Лише чинний", "Закон, від якого збережено чинний текст", "chynna", "", dict(redaktsii=[
        red("20200101", stattia("Стаття 1. А", "Б."))])),
    "22-20": ("Частково", "Закон, що втратив чинність частково", "povna", "", dict(stan="Втратив чинність крім окремих положень",
        podii=[{"data": "01.01.2022", "opys": "Втрата чинності"}], redaktsii=[red("20100101", stattia("Стаття 1. А", "Б."))])),
    "23-20": ("Зупинений", "Закон, дію якого зупиняли", "povna", "", dict(stan="Дію відновлено", podii=[
        {"data": "01.01.2010", "opys": "Прийняття"}, {"data": "невідомо", "opys": "Зупинення дії"},
        {"data": "01.01.2023", "opys": "Зупинення дії, підстава - 80-IX"}, {"data": "01.01.2024", "opys": "Відновлення дії"},
        {"data": "01.01.2025", "opys": "Відновлення дії"}, {"data": "01.01.2025", "opys": "Зупинення дії, підстава - 81-IX"},
        {"data": "01.01.2026", "opys": "Тлумачення"}], redaktsii=[red("20100101", stattia("Стаття 1. А", "Б."))])),
    "20-20": ("Вилучений", "Акт, якого більше немає на сайті", "nemaie", "", None),
    "21-20": ("Конвенція-2", "Конвенція про приклади (з протоколами)", "povna", "", dict(redaktsii=[
        red("20200101", stattia("Стаття 1. Права", *[f"{i}. Пункт." for i in range(1, 45)], "Протокол № 1", "Стаття 1. Власність", "Мирне володіння."))])),
}

KOMANDY = """
akty
redaktsii КП
redaktsii Регламент
redaktsii ПКпр
redaktsii Сьогодні
redaktsii Новий
stattia КП 1
stattia "Кодекс прикладів" 2 --na 01.01.2016
stattia КП 21 --na 01.01.2016
stattia КП 2-1 --na 01.01.2016
stattia КП 2 --na 10.01.2015
stattia КП 2 --na 31.12.2014
stattia КП 2 --na 01.02.2015
stattia КП 3 --na 15.06.2020
stattia КП 3 --na 2020-06-16
stattia КП 4 --na 15.12.2017
stattia КП 5 --na 15.12.2017
stattia КП 5 --na 01.01.2020
stattia КП 5 --na 15.12.2017 --rozdil прикінц
stattia КП 5 --na 15.12.2017 --rozdil "Розділ VII"
stattia КП 9 --na 20200101
stattia КП 4-1 --na 01.01.2021
stattia КП 4-1 --na 01.01.2020
stattia КП 4 --na 01.01.2022
stattia КП 4
stattia КП 2 --na 01.01.2027
stattia КП 2 --na 31.12.2026
stattia КУпр 1 --na 01.01.2015
stattia КУпр 51 --na 01.01.2018
stattia КУпр 51 --na 01.01.2019
stattia КУпр 50 --na 01.01.2015
stattia КУпр 90 --na 01.01.2015
stattia КУпр 95 --na 01.01.2015
stattia КУпр 1 --na 01.01.2009
stattia "Постанова про знімок" 1 --na 01.05.2019
stattia 5-20 1 --na 30.04.2019
stattia Регламент 5 --na 05.11.2026
stattia Лист 1
stattia Втрачений 1 --na 31.12.2021
stattia Втрачений 1 --na 01.01.2022
stattia Частково 1 --na 01.01.2021
stattia Частково 1 --na 01.01.2023
stattia Зупинений 1 --na 31.12.2022
stattia Зупинений 1 --na 01.01.2023
stattia Зупинений 1 --na 31.12.2023
stattia Зупинений 1 --na 01.01.2024
stattia Зупинений 1
stattia Нечинний 1 --na 01.01.2015
stattia ПКпр 1 --na 01.01.2015
stattia ПКпр 1 --na 31.12.2020
stattia ПКпр 1 --na 01.01.2021
stattia Новий 1
stattia Немає 1
stattia Невідомий 1
stattia " " 1
stattia Зміни 1
stattia "Закон про суд" 7 --na 01.01.2015
stattia "Закон про суд" 7 --na 30.07.2010
stattia "Закон про суд" 7 --na 30.09.2016
stattia "Закон про суд" 7 --na 29.07.2010
stattia 12-20 7 --na 01.01.2015
stattia "Лише чинний" 1
stattia Вилучений 1
stattia надсилання 1
stattia (ЄСІКС) 1
stattia Конвенція-2 1 --rozdil протокол
stattia Конвенція-2 1 --rozdil "№ 7"
stattia Сьогодні 1
stattia Сьогодні 2
stattia Сьогодні 1 --na 21.12.2026
stattia КП 1 --na 20.12.2026
stattia КП 1 --na 21.12.2026
stattia Прикінцеві 172-5
stattia Прикінцеві 1
stattia ЄКпр "ст. 6"
stattia КП 1 --na 32.01.2020
tekst КП --ed 20200615
tekst КП --ed 20210101
tekst КП --ed 30000101
tekst КП --ed 20190101
tekst КП --na 01.01.2022
tekst КП --na 01.01.2014
tekst КУпр --na 01.01.2015
tekst Новий
zminy КП 2
zminy КП 3
zminy КП 4
zminy КП 5
zminy КП 99
zminy КП 2 --z 2018 --po 2022
zminy КП 2 --z 2024 --po 2025
zminy КП 4 --z 01.06.2020 --po 31.12.2023
zminy КП 4 --z 01.06.2023
zminy КП 1 --po 2016
zminy КП 2 --z 2024 --po 2018
zminy КП 2 --z 01.01.2023 --po 01.01.2023
zminy КП 9
zminy КП 2 --z 02.01.2022 --po 31.12.2022
zminy КП 2 --z 01.01.2022 --po 01.01.2022
zminy КП 2 --po 2022
zminy КП 2 --z 2014 --po 2016
zminy "Лише чинний" 1
zminy 4-20 50
zminy 4-20 51
zminy Сьогодні 1
zminy 2-20 50
zminy 3-20 90
zminy Регламент 1 --z 2027
zminy Прикінцеві 172-5
zminy КУпр 1
zminy 2-20 1
zminy 3-20 51
zminy ПКпр 1
zminy Регламент 5
zminy "Лише перелік" 1
chastota КП
chastota КП --z 2018 --po 2026
chastota КП --z 16.12.2017 --po 2027 --z-prymitkamy --top 2
chastota КП --z 2018 --korotko --statti 2,4,77
chastota КП --z 2026 --po 2018 --statti "ст. 2, 9" --korotko
chastota КП --z 2023 --po 2023
chastota КП --z 2024 --po 2025
chastota КП --z 01.01.2021 --po 01.01.2022
chastota КП --z 01.01.2020 --po 01.01.2023 --korotko
chastota Сьогодні
chastota Сьогодні --z 2020 --po 2020
chastota 2-20 --z 01.01.2010
chastota 2-20 --z 02.01.2010
chastota ПКпр --z 01.12.2020
chastota ПКпр --z 15.12.2020
chastota КУпр
chastota 2-20
chastota ПКпр
chastota ПКпр --z 2021
chastota ПКпр --z 2015 --po 2020
chastota Регламент
chastota Порядок
chastota Лист
porivniaty КП 2 --z 01.03.2015 --po 01.01.2018
porivniaty КП 2 --z 01.01.2018 --po 01.03.2015
porivniaty КП 2 --z 01.01.2018 --po 01.02.2020
porivniaty КП 2 --z 14.12.2017 --po 15.12.2017
porivniaty КП 2 --z 15.12.2017 --po 15.12.2017
porivniaty КП 2 --z 15.12.2017 --po 16.12.2017
porivniaty КП 3 --z 01.03.2015 --po 01.02.2020
porivniaty КП 5 --z 01.01.2018 --po 01.02.2020
porivniaty КП 3 --z 01.02.2020 --po 01.07.2020
porivniaty КП 1 --z 01.02.2020 --po 01.03.2020
porivniaty КП 88 --z 01.02.2020 --po 01.03.2020
porivniaty КП 88 --z 01.02.2020 --po 01.03.2021
porivniaty КП 1 --z 01.02.2020 --po 01.03.2021
porivniaty КП 4-1 --z 01.02.2020 --po 01.03.2021
porivniaty КП 4 --z 01.02.2020 --po 01.03.2023
porivniaty КП 4 --z 01.02.2020 --po 01.03.2022
porivniaty КП 4 --z 01.02.2014 --po 01.03.2022
porivniaty КП 9 --z 01.02.2016 --po 01.03.2021
porivniaty КУпр 1 --z 01.02.2015 --po 01.03.2022
porivniaty Порядок 1 --z 01.02.2020 --po 01.03.2024
poshuk КП "обов'язок суду" --na 01.02.2020
poshuk КП "резервістам, які" --na 01.02.2020
poshuk КП "строк*" --na 01.02.2020 --max 1
poshuk КП "розумними строками" --na 01.02.2020
poshuk КП "строк розумн*" --na 01.02.2020 --slova
poshuk КП "електронно"
poshuk КП "нічого такого"
poshuk КП "зміни до" --na 01.02.2020
poshuk КП "строк*" --na 01.02.2020 --max 3
poshuk КП "розумним строком" --na 01.02.2020
poshuk КП "строком розумним"
poshuk КП "стро* розум* дуже" --slova
poshuk КП "розумн* скарг*" --na 01.02.2020
poshuk КП "подав заяву №5" --na 01.02.2020
poshuk КУпр "текст" --na 01.01.2015
poshuk Порядок "надсилають судом" --na 01.02.2020
poshuk Порядок "обов’язок" --na 01.02.2020
poshuk Лист строк
poshuk КП "*"
poshuk КП строк --na 01.01.2022
poshuk КП строк --na 01.01.2014
poshuk Новий строк
"""


def pobuduvaty(root: Path):
    H = _modul("skhovyshche")
    (root / "dani").mkdir(parents=True)
    rows = ["nreg;skorocheno;nazva;rezhym;aliasy;vysnovkiv;prymitka"]
    for n, (skor, nazva, rezhym, al, k) in AKTY.items():
        rows.append(f"{n};{skor};{nazva};{rezhym};{al};0;{'лише на сайті ДСА' if not n else ''}")
        if k is None:
            continue
        k = dict(k)
        d = root / "akty" / n
        d.mkdir(parents=True)
        rr = [dict(r) for r in k["redaktsii"]]
        teksty = {r["ed"]: r.pop("_t") for r in rr}
        if "tekst_bez" in k:
            teksty["bez_redaktsii"] = k.pop("tekst_bez")
        for ed, t in teksty.items():
            if t is None:
                continue
            if n == "13-20":                    # один акт — у форматі txt
                (d / "red").mkdir(exist_ok=True)
                (d / "red" / f"{ed}.txt").write_bytes((SHAPKA + t).encode())
            else:
                H.zapysaty(d, ed, (SHAPKA + t).encode())
        (d / "kartka.json").write_text(json.dumps({
            "nreg": n, "nazva": nazva, "stan": "Чинний", "rezhym": rezhym, "bez_redaktsii": False, "podii": [],
            "dzherelo": f"https://zakon.rada.gov.ua/laws/show/{n}", "perevireno": "2026-12-01T05:00:00+00:00",
            "api": {"history_complete": True}, **k, "redaktsii": rr}, ensure_ascii=False), encoding="utf-8")
    (root / "perelik_aktiv.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (root / "dani" / "perevirka.json").write_text(json.dumps({"1-20": {"checked_at": "2026-12-20T05:00:00+00:00"},
                                                             "2-20": {"checked_at": "зіпсовано"}}), encoding="utf-8")


def modul_npa(root: Path):
    npa = _modul("npa")
    npa.KORIN = str(root)
    npa.tempfile = mock.Mock(gettempdir=lambda: str(root / "tmp"))
    npa.dt = mock.Mock(wraps=dt, date=Data, datetime=dt.datetime)
    return npa


def zapusk(npa, root, argv):
    o, kod = io.StringIO(), 0
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o), mock.patch.object(sys, "argv", ["npa.py", *argv]):
        try:
            npa.main()
        except SystemExit as e:
            kod = e.code if isinstance(e.code, int) else 1 if e.code else 0
            if isinstance(e.code, str):
                print(e.code, file=o)
    return f"код {kod}\n" + o.getvalue().replace(str(root), "<архів>")


def usi_vidpovidi(root):
    npa = modul_npa(root)
    return {k: zapusk(npa, root, shlex.split(k)) for k in KOMANDY.strip().split("\n")}


def prochytaty_etalon():
    bloky = ETALON.read_text(encoding="utf-8").split("\n$ ")[1:]
    return {b.split("\n", 1)[0]: b.split("\n", 1)[1] for b in bloky}


class Etalon(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.root)
        pobuduvaty(cls.root)
        cls.npa = modul_npa(cls.root)

    def test_vidpovidi(self):
        etalon = prochytaty_etalon()
        self.assertEqual(list(etalon), KOMANDY.strip().split("\n"))
        for k, ochikuvano in etalon.items():
            with self.subTest(komanda=k):
                self.assertEqual(zapusk(self.npa, self.root, shlex.split(k)).rstrip("\n"), ochikuvano.rstrip("\n"))

    def test_csv_chastoty(self):
        f = self.root / "r.csv"
        self.assertIn("Файл: <архів>/r.csv", zapusk(self.npa, self.root, ["chastota", "КП", "--z", "2018", "--csv", str(f)]))
        rows = f.read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(rows[0], "Стаття;Назва;Кількість змін;Дата набрання чинності редакції;Закон;Вид")
        self.assertIn("2;Строки;1;01.01.2023;16-IX;змінено", rows)

    def test_tekst_pobaitovo(self):
        for ed in ("20200615", "202006151"):
            self.assertEqual(Path(self.npa.fail_tekstu("1-20", ed)).read_bytes(),
                             (SHAPKA + {"20200615": KP_0615, "202006151": KP_0615B}[ed]).encode())
        self.assertEqual(self.npa.fail_tekstu("13-20", "20200101"), str(self.root / "akty/13-20/red/20200101.txt"))
        self.assertIsNone(self.npa.fail_tekstu("13-20", "20200102"))


if __name__ == "__main__":
    if "--onovyty" in sys.argv:
        with tempfile.TemporaryDirectory() as t:
            r = Path(t) / "a"
            pobuduvaty(r)
            ETALON.write_text("Еталонні відповіді npa.py (див. test_npa_etalon.py). Автор: В'ячеслав Плескач.\n"
                              + "".join(f"\n$ {k}\n{v.rstrip(chr(10))}\n" for k, v in usi_vidpovidi(r).items()), encoding="utf-8")
    else:
        unittest.main()
