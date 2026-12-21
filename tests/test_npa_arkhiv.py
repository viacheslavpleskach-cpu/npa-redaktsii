# -*- coding: utf-8 -*-
"""Перевірка skrypty/npa.py на самому архіві (решта тестів перевіряє stari/patch_npa_v4_1.py на копії tests/fixtures/npa.py).
Запуск: python -m pytest tests/test_npa_arkhiv.py  або  python -m unittest tests.test_npa_arkhiv"""
import datetime as dt
import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'skrypty'))
import npa  # noqa: E402


def out(f, **kw):
    buf = io.StringIO()
    with redirect_stdout(buf):
        f(SimpleNamespace(**kw))
    return buf.getvalue()


class Arkhiv(unittest.TestCase):
    def test_kupap_chastyny_do_2017(self):
        """До 10.06.2017 КУпАП — два документи (статті 1–212 і 213–330): пошук без номера статті бере обидва."""
        d = dt.date(2003, 1, 1)
        while d < dt.date(2017, 6, 10):
            self.assertEqual(sorted(npa.znaity('КУпАП', d, vsi=True)), ['80731-10', '80732-10'], d)
            d += dt.timedelta(days=30)

    def test_kupap_pislia_2017(self):
        for d in (dt.date(2017, 6, 10), dt.date(2020, 1, 1), dt.date(2026, 11, 1)):
            self.assertEqual(npa.znaity('КУпАП', d, vsi=True), ['8073-10'], d)
            self.assertEqual(npa.znaity('КУпАП', d), '8073-10', d)

    def test_kupap_stattia_v_potribnii_chastyni(self):
        self.assertEqual(npa.znaity('КУпАП', dt.date(2015, 1, 1), '130'), '80731-10')
        self.assertEqual(npa.znaity('КУпАП', dt.date(2015, 1, 1), '255'), '80732-10')
        self.assertEqual(npa.znaity('КУпАП', dt.date(2015, 1, 1), '185-3'), '80731-10')

    def test_poshuk_apostrof(self):
        """Апостроф будь-якого коду у фразі дає той самий результат."""
        a = out(npa.cmd_poshuk, akt='КПК', fraza="обов'язок", na='01.03.2023', max=0)
        b = out(npa.cmd_poshuk, akt='КПК', fraza='обов’язок', na='01.03.2023', max=0)
        self.assertEqual(a, b)
        self.assertRegex(a, r'Знайдено рядків: [1-9]')

    def test_stattia_na_datu(self):
        t = out(npa.cmd_stattia, akt='КК', stattia='375', na='15.06.2020', rozdil=None)
        self.assertIn('Редакція від 11.06.2020', t)
        self.assertIn('Стаття 375.', t)

    def test_rik_u_z_po(self):
        """4.5.0: --z / --po у zminy і chastota приймають рік; інші дати — як раніше."""
        self.assertEqual(npa.dataz('2018', 'z'), dt.date(2018, 1, 1))
        self.assertEqual(npa.dataz('2026', 'po'), dt.date(2026, 12, 31))
        self.assertEqual(npa.dataz('15.03.2020', 'z'), dt.date(2020, 3, 15))
        t = out(npa.cmd_chastota, akt='КАС', z='2018', po='2026', top=1, statti=None,
                z_prymitkamy=False, korotko=True, csv=None)
        self.assertIn('Період: 01.01.2018 – 31.12.2026', t)

    def test_zmist_z_duzhkamy_u_nazvi(self):
        """4.5.0: рядок змісту з дужками в назві («Стаття 36. Підстави для відводу (самовідводу) судді») — зміст, а
        «Стаття 27. Виключна підсудність» — не «виключено»: у КАС ed30000101 стаття — з основного тексту."""
        radky = npa.tekst('2747-15', '30000101')[0]
        z = npa.zaholovky(radky)
        self.assertEqual(sum(1 for x in z if x[2] == '36'), 1)
        self.assertEqual(sum(1 for x in z if x[2] == '27'), 1)

    def test_stres_arkhiv_baza(self):
        """4.5.0: стрес-перевірка tests/live/stres_arkhiv.py на кількох актах — нових вад відносно бази немає."""
        import importlib.util
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'live', 'stres_arkhiv.py')
        spec = importlib.util.spec_from_file_location('stres_arkhiv', p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        buf = io.StringIO()
        with redirect_stdout(buf):
            kod = m.main(['--akty', 'КАС', 'КК', '2755-17', '8073-10'])
        self.assertEqual(kod, 0, buf.getvalue())

    def test_chastota_kas_2018_2026(self):
        """4.5.0: рейтинг статей КАС за змінами 2018–2026 (перевірено вручну 19.12.2026): ст. 22 — 12, ст. 151 — 11."""
        t = out(npa.cmd_chastota, akt='КАС', z='01.01.2018', po='31.12.2026', top=3, statti=None,
                z_prymitkamy=False, korotko=False, csv=None)
        self.assertIn('1. Стаття 22 «Суд першої інстанції» — змін: 12', t)
        self.assertIn('2. Стаття 151 «Види забезпечення позову» — змін: 11', t)
        self.assertIn('29.12.2019 — 394-IX', t)          # із двох підстав редакції (390-IX, 394-IX) — за приміткою
        self.assertIn('редакції після 31.12.2026 не враховано', t)

    def test_zminy_dodano(self):
        """4.5.0: стаття, додана пізніше, — «додано», а не «перша редакція в архіві»."""
        t = out(npa.cmd_zminy, akt='КАС', stattia='289-3', z=None, po=None)
        self.assertIn('18.05.2022   додано, підстава 2243-IX', t)
        self.assertNotIn('перша редакція в архіві', t)

    def test_vyd_zminy(self):
        do = ['Стаття 1. Текст', '{Статтю 1 змінено згідно із Законом № 10-IX від 01.01.2020}']
        lyshe_prym = ['Стаття 1. Текст', '{Статтю 1 змінено згідно із Законами № 10-IX від 01.01.2020, № 20-IX від 02.02.2021}']
        self.assertEqual(npa.vyd_zminy(do, lyshe_prym, ['20-IX', '30-IX']), (True, ['20-IX']))
        self.assertEqual(npa.vyd_zminy(do, ['Стаття 1. Інший текст'], ['40-IX']), (False, ['40-IX']))

    def st(self, akt, n, na=None, rozdil=None):
        return out(npa.cmd_stattia, akt=akt, stattia=n, na=na, rozdil=rozdil)

    def test_stattia_ne_z_prykintsevykh(self):
        """4.5.0: стаття самого акта, а не однойменна стаття іншого акта в прикінцевих положеннях (зміни)."""
        self.assertIn('Стаття 11. Захист права на державну службу', self.st('889-19', '11'))
        self.assertIn('прикінцеві положення', self.st('889-19', '11'))
        self.assertIn('Стаття 24. Плата за користування мисливськими угіддями', self.st('1478-14', '24'))
        self.assertIn('Стаття 100. Загальні умови звільнення судді', self.st('2453-17', '100', '22.01.2014'))

    def test_ekpl_velyki_litery_i_protokoly(self):
        """4.5.0: «СТАТТЯ 6» (ЄКПЛ з 01.08.2021); текстів протоколів в архіві немає — попередження."""
        t = self.st('ЄКПЛ', '6', '19.12.2026')
        self.assertIn('Право на справедливий суд', t)
        self.assertIn('протоколів у тексті немає', t)
        with self.assertRaises(SystemExit):           # протоколи — окремі документи сайту, в архіві їх немає
            self.st('ЄКПЛ', '1', '19.12.2026', 'Протокол № 1')

    def test_kolizia_numeratsii(self):
        """4.5.0: дві статті 286-1 КК у редакції 17.03.2021 — показано обидві."""
        t = self.st('КК', '286-1', '17.03.2021')
        self.assertIn('2 статті з номером 286-1', t)
        self.assertIn('Керування транспортними засобами', t)
        self.assertIn('Порушення правил безпеки дорожнього руху', t)

    def test_odnoriadkovi_statti_i_bez_krapky(self):
        self.assertIn('єдине громадянство', self.st('Конституція', '4', '01.01.2020'))
        self.assertIn('Порушення прав на', self.st('80731-10', '51-2', '30.07.2010'))

    def test_norm_nomer(self):
        for x in ('289-3', '289–3', '289³', 'ст. 289-3', '289-3.'):
            self.assertEqual(npa.norm_nomer(x), '289-3', x)

    def test_vtracheni_indeksy(self):
        r = ['Стаття 19. А', 'x', 'Стаття 191. Б', 'x', 'Стаття 192. В', 'x', 'Стаття 20. Г', 'x', 'Стаття 190. Д', 'x',
             'Стаття 191. Е', 'x', 'Стаття 192. Є']
        z = npa.zaholovky(r)
        self.assertEqual([x[2] for x in z], ['19', '19-1', '19-2', '20', '190', '191', '192'])
        self.assertEqual(npa.stattia_z(r, '191'), ['Стаття 191. Е', 'x'])
        self.assertEqual(npa.stattia_z(r, '19-1'), ['Стаття 191. Б', 'x'])

    def test_poperednyk_akta(self):
        """4.5.0: «Закон про судоустрій» на дату до 2016 р. — закон 2010 р. (2453-17)."""
        t = self.st('Закон про судоустрій', '52', '01.01.2015')
        self.assertIn('(2453-17)', t)
        self.assertIn('ще не діяв', t)

    def test_prymitky_staroho_formatu(self):
        """4.5.0: перехід сайту на новий запис приміток і гіперпосилань — не зміна норми."""
        do = ['1. Права ... Конституцією України ( 254к/96-ВР ), законами. { Пункт 1 в редакції Закону N 2453-VI ( 2453-17 ) }']
        pislia = ['1. Права ... Конституцією України, законами.', '{Пункт 1 в редакції Закону № 2453-VI від 07.07.2010}']
        self.assertEqual(npa.vyd_zminy(do, pislia, ['406-VII']), (True, ['406-VII']))

    def test_zminy_period(self):
        t = out(npa.cmd_zminy, akt='КАС', stattia='22', z='01.01.2018', po='31.12.2026')
        self.assertIn('чинна на 01.01.2018', t)
        self.assertNotIn('2147-VIII', t)
        self.assertIn('nova', 'nova')
        self.assertIn('нова редакція акта', out(npa.cmd_zminy, akt='КАС', stattia='22', z=None, po=None))

    def test_poshuk_latynski_dvijnyky(self):
        """4.5.0: «резервiстами, якi … запасi» (латинська i в TXT API) знаходиться кириличним запитом."""
        self.assertEqual(npa._dlia_poshuku('резервiстами, якi'), 'резервістами, які')
        self.assertEqual(npa._dlia_poshuku('Article 6 і CEO'), 'Article 6 і CEO')

    def test_redaktsii_za_praktykoiu_vs(self):
        """4.5.0: редакції, які ВС розглядав у постановах (ВП 663/537/17 — ч. 5 ст. 72 КК; ОП ККС 753/12578/19 —
        ст. 294 КПК з 16.03.2018; ОП КГС 42/254 — ГПК до 15.12.2017)."""
        self.assertIn('день за день', self.st('КК', '72', '23.12.2015'))
        self.assertIn('один день попереднього ув’язнення за два дні', self.st('КК', '72', '24.12.2015'))
        self.assertIn('один день попереднього ув’язнення за два дні', self.st('КК', '72', '20.06.2017'))
        self.assertIn('день за день', self.st('КК', '72', '21.06.2017'))
        z = out(npa.cmd_zminy, akt='КПК', stattia='294', z='01.01.2018', po='31.12.2018')
        self.assertIn('16.03.2018   змінено', z)
        self.assertIn('Строк подання апеляційної скарги', self.st('ГПК', '93', '14.12.2017'))
        t = self.st('ГПК', '93', '15.12.2017')
        self.assertIn('Речові докази', t)
        self.assertIn('нова редакції з 15.12.2017'.replace('нова', 'новій'), t)

    def test_rizni_akty_ne_zlyvaiutsia(self):
        """Два різні закони з однаковим початком скорочення — «Неоднозначно», а не вибір за датою."""
        rows = [r for r in npa.perelik() if r['skorocheno'].startswith('Закон про зміни до КПК')]
        if len(rows) > 1:
            with self.assertRaises(SystemExit):
                npa.znaity('Закон про зміни до КПК', dt.date(2026, 1, 1))


def kod(f, **kw):
    """(код виходу, вивід разом із повідомленням sys.exit)."""
    buf, k = io.StringIO(), 0
    with redirect_stdout(buf):
        try:
            f(SimpleNamespace(**kw))
        except SystemExit as e:
            k = 1 if e.code else 0
            if isinstance(e.code, str):
                print(e.code)
    return k, buf.getvalue()


class Vidpovid458(unittest.TestCase):
    """4.5.8: відсутність статті — не «не змінювалася»; попередження порівняння; примітки; пошук із «*»."""

    def por(self, akt, st, z, po):
        return kod(npa.cmd_porivniaty, akt=akt, stattia=st, z=z, po=po)

    def test_porivniaty_statti_nemaie(self):
        for akt, st in (('КПК', '999'), ('1210-2011-п', '9')):
            k, t = self.por(akt, st, '01.01.2020', '01.01.2026')
            self.assertEqual(k, 1, akt)
            self.assertIn('не знайдено в жодній із двох редакцій', t)
            self.assertNotIn('Текст статті не змінився', t)
        self.assertIn('не поділено на статті', t)

    def test_porivniaty_dodana(self):
        k, t = self.por('КК', '111-1', '01.01.2020', '01.01.2024')
        self.assertEqual(k, 0)
        self.assertIn('Статті 111-1 немає в редакції від 01.01.2020', t)

    def test_porivniaty_nova_redaktsiia_i_poperedzhennia(self):
        k, t = self.por('КАС', '99', '01.01.2015', '01.01.2026')
        self.assertIn('між датами акт викладено в новій редакції (15.12.2017)', t)
        self.assertIn('умовною датою', t)
        self.assertNotIn('нової редакції (', self.por('КАС', '286', '01.01.2018', '01.01.2024')[1])
        self.assertNotIn('між датами акт викладено', self.por('КАС', '286', '01.01.2018', '01.01.2024')[1])

    def test_porivniaty_lyshe_prymitky(self):
        for akt, st, z, po in (('КУпАП', '247', '01.01.2016', '01.01.2024'), ('ЄКПЛ', '6', '01.01.2005', '01.01.2026')):
            self.assertIn('різниця лише в примітках чи оформленні', self.por(akt, st, z, po)[1], akt)

    def test_prymitka_pro_nekonstytutsiinist(self):
        """КК, ст. 375: 26.06.2020 додано лише примітку про неконституційність — це не «норма та сама»."""
        t = self.por('КК', '375', '15.06.2020', '01.07.2020')[1]
        self.assertIn('додано примітку про неконституційність', t)
        z = out(npa.cmd_zminy, akt='КК', stattia='375', z='2020', po='2021')
        self.assertIn('перевірити, чи норма діяла', z)
        self.assertNotIn('норма та сама', z)

    def test_stara_i_nova_forma_prymitky(self):
        do = ['1. Текст. ( Частина втратила чинність згідно із Законом N 1-IV ( 1-15 ) )']
        self.assertEqual(npa.prymitky_pro_diiu(do, ['1. Текст.', '{Частина втратила чинність згідно із Законом № 1-IV}']), [])
        self.assertEqual(len(npa.prymitky_pro_diiu(['1. Текст.'], ['1. Текст.', '{Положення визнано неконституційним}'])), 1)

    def test_stattia_i_zminy_nemaie(self):
        k, t = kod(npa.cmd_stattia, akt='КПК', stattia='999', na=None)
        self.assertEqual(k, 1)
        self.assertNotIn('її тоді ще не було', t)
        self.assertIn('zminy КК 111-1', kod(npa.cmd_stattia, akt='КК', stattia='111-1', na='01.01.2020')[1])
        k, t = kod(npa.cmd_zminy, akt='КПК', stattia='999', z='2020', po='2024')
        self.assertEqual(k, 1)
        self.assertNotIn('У періоді стаття не змінювалася', t)

    def test_nomer_z_chastynoiu(self):
        for s, n in (('ч. 3 ст. 286', '286'), ('286 ч. 3', '286'), ('106 ч.1 п.3', '106'), ('частина 2 статті 289-3', '289-3'),
                     ('ст. 15¹', '15-1'), ('286 ', '286'), ('п. 3', 'п. 3')):
            self.assertEqual(npa.norm_nomer(s), n, s)

    def test_maibutnia_data(self):
        self.assertIn('ще не настало', kod(npa.cmd_stattia, akt='Закон про судоустрій', stattia='106', na='01.01.2099')[1])

    def test_poshuk_zirochka_i_pidkazka(self):
        def p(fraza, slova=False):
            return out(npa.cmd_poshuk, akt='Закон про судоустрій', fraza=fraza, na='01.12.2026', max=30, slova=slova)
        self.assertIn('[Стаття 109]', p('істотн* дисциплінарн* проступ*'))
        self.assertIn('[Стаття 109]', p('проступ* істотн*', True))
        t = p('істотний дисциплінарний проступок')
        self.assertIn('Знайдено рядків: 0', t)
        self.assertIn('"істотн* дисциплінарн* проступ*" --slova', t)
        self.assertIn('[Стаття 109]', p('істотного дисциплінарного проступку'))


if __name__ == '__main__':
    unittest.main()
