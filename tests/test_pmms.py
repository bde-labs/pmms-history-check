from pathlib import Path
import subprocess
import sys
import unittest
from datetime import date

from pmms_history_check.errors import InputError
from pmms_history_check.evaluate import evaluate
from pmms_history_check.history import parse_history_text
from pmms_history_check.pubcal import parse_calendar_text
from pmms_history_check.rules import COLUMNS, classify_label, derived_window, thanksgiving
from pmms_history_check.textio import decode_utf8

HEADER = ','.join(COLUMNS)
CAL = 'publication,begin,end\n12/24/2025,12/18/2025,12/23/2025\n12/31/2025,12/25/2025,12/30/2025\n1/8/2026,1/1/2026,1/7/2026\n'
ROOT = Path(__file__).resolve().parent.parent


def run(rows, cal=None, as_of=None, windows=False):
    return evaluate(parse_history_text(HEADER + '\n' + ''.join(row + '\n' for row in rows)), parse_calendar_text(cal) if cal is not None else None, as_of, windows)


def findings(lines):
    return [line for line in lines[1:] if 'methodology-break' not in line]


class Tests(unittest.TestCase):
    def test_clean_mixed_lengths(self):
        lines, code = run(['11/3/2022,6.95,0.8,6.29,0.9,5.95,0.2,2.75,0.31', '"11/17/2022","6.61","","5.98"', '"9/17/2026","6.35","","5.50","","","",""'])
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], '- - shape info: field-count-runs: 9 x 1, 4 x 1, 8 x 1')
        self.assertFalse(any(' error:' in x or ' warn:' in x for x in lines))

    def test_bad_field_count(self):
        for n in (1, 2, 3, 5, 6, 7, 10):
            with self.subTest(n=n):
                lines, code = run([','.join(['11/3/2022'] + ['6.95'] * (n - 1))])
                self.assertEqual(lines[1:], [f'2 2022-11-03 shape error: bad-field-count: {n} fields; expected 4, 8 or 9'])
                self.assertEqual(code, 1)

    def test_space_cell_is_null(self):
        self.assertEqual(run(['4/9/1971,7.31, ,,,,,,']), (['- - shape info: field-count-runs: 9 x 1'], 0))

    def test_number_grammar_and_ranges(self):
        for column, value in [('pmms30', '12.875'), ('pmms30', '25'), ('pmms51p', '0.0'), ('pmms30p', '0'), ('pmms51spread', '-0.44'), ('pmms51spread', '-25'), ('pmms51m', '2.75')]:
            cells = ['11/3/2022'] + ['6.00'] * 8
            cells[COLUMNS.index(column)] = value
            self.assertEqual(run([','.join(cells)])[1], 0)
        for value in ['abc', '1.', '.5', '+5', '1e2', '05.1', '7.1234', '100', '7,1', '7"1', '- 1', '١']:
            cell = value if ',' in value or '"' in value else '"' + value + '"'
            lines, code = run(['11/3/2022,' + cell + ',,,,,,,'])
            self.assertEqual(code, 1, value)
            self.assertTrue(any(' shape error:' in line for line in lines), value)
        for column, value in [('pmms30', '0'), ('pmms30', '0.00'), ('pmms30', '25.01'), ('pmms30', '-0.5'), ('pmms30p', '-0.1'), ('pmms51spread', '-25.5'), ('pmms51m', '0')]:
            cells = ['11/3/2022'] + [''] * 8
            cells[COLUMNS.index(column)] = value
            self.assertEqual(run([','.join(cells)])[1], 1)
        self.assertEqual(findings(run(['11/3/2022,abc,,,,,,,'])[0]), ['2 2022-11-03 shape error: bad-number: pmms30 is not a decimal number'])
        for column, value, bound in [('pmms30','25.01','0 < value <= 25'), ('pmms30p','-0.1','0 <= value <= 25'), ('pmms51spread','-25.5','-25 <= value <= 25')]:
            cells = ['11/3/2022'] + [''] * 8
            cells[COLUMNS.index(column)] = value
            self.assertEqual(findings(run([','.join(cells)])[0]), [f'2 2022-11-03 shape error: rate-range: {column}={value} is outside {bound}'])

    def test_friday_then_thursday(self):
        lines, code = run([d + ',,,,,,,,' for d in ('12/26/2003', '12/31/2003', '1/8/2004')])
        self.assertEqual(code, 0)
        self.assertEqual(lines[1:], ['3 2003-12-31 date-label info: irregular-early-date: Wednesday label before 2004-01-08 (Friday expected)'])

    def test_holiday_wednesdays(self):
        for d in [date(2025,12,24), date(2025,12,31), date(2026,11,25), date(2024,7,3), date(2025,6,18), date(2022,11,23)]:
            self.assertEqual(classify_label(d), 'holiday-wed')
        for d, expected in [(date(2026,3,4),'wednesday-unexplained'), (date(2004,12,22),'wednesday-unexplained'), (date(2026,3,3),'unexpected-weekday'), (date(1993,12,4),'irregular-early-date'), (date(2003,12,26),'friday'), (date(2026,3,5),'thursday')]:
            self.assertEqual(classify_label(d), expected)
        lines, code = run(['"12/24/2025","6.18","","5.50"','"12/31/2025","6.15","","5.44"','"11/25/2026","6.28","","5.61"'])
        self.assertEqual((findings(lines), code), ([], 0))
        lines, code = run(['12/22/2004,5.81,0.6,5.22,0.6,,,,'])
        self.assertEqual((findings(lines), code), (['2 2004-12-22 date-label warn: wednesday-unexplained: Wednesday label and the next day is not a listed Thursday holiday'], 0))
        lines, code = run(['"3/3/2026","6.00","","5.40"'])
        self.assertEqual((findings(lines), code), (['2 2026-03-03 date-label error: unexpected-weekday: Tuesday label from 2004-01-08 (Thursday expected, or Wednesday before a listed Thursday holiday)'], 1))

    def test_veterans_day_rule(self):
        for d, expected in [(date(2021,11,10),'holiday-wed'), (date(2010,11,11),'thursday'), (date(2004,11,11),'thursday'), (date(2021,11,11),'holiday-thursday'), (date(2025,6,19),'holiday-thursday'), (date(2014,6,19),'thursday')]:
            self.assertEqual(classify_label(d), expected)
        lines, code = run(['11/11/2021,3.98,0.7,3.15,0.7,3.11,0.3,2.80,0.05'])
        self.assertEqual((findings(lines), code), (['2 2021-11-11 date-label warn: holiday-thursday: Thursday label on a listed holiday (Wednesday publication expected)'], 0))

    def test_thanksgiving_dates(self):
        for year, day in [(2004,25),(2022,24),(2025,27),(2026,26)]:
            self.assertEqual(thanksgiving(year), date(year,11,day))

    def test_retired_columns(self):
        for col in ('pmms30p','pmms15p','pmms51','pmms51p','pmms51m','pmms51spread'):
            cells = ['11/17/2022'] + [''] * 8
            cells[COLUMNS.index(col)] = '0.5'
            lines, code = run([','.join(cells)])
            self.assertEqual(lines[1], f'2 2022-11-17 columns-by-era error: retired-column-value: {col} has a value after 2022-11-10')
            self.assertEqual(code, 1)
        lines, code = run(['11/10/2022,7,1,6,1,5,1,2,1'])
        self.assertEqual((findings(lines), code), ([], 0))
        lines, code = run(['8/23/1991,,,8,,,,,','8/30/1991,,,8,,,,,'])
        self.assertEqual((findings(lines), code), (['2 1991-08-23 columns-by-era error: column-before-start: pmms15 has a value before 1991-08-30'], 1))
        lines, code = run(['12/31/2015,,,,,,,,0.25'])
        self.assertEqual((findings(lines), code), (['2 2015-12-31 columns-by-era warn: early-spread-value: pmms51spread has a value before 2016-01-07'], 0))
        lines, code = run(['11/10/2022,,,,,,,,','"11/17/2022","6.61","","5.98"','12/1/2022,,,,,,,,'])
        self.assertEqual((lines[1:], code), (['3 2022-11-17 columns-by-era info: methodology-break: survey now from Loan Product Advisor applications; do not splice without a flag'], 0))

    def test_duplicate_order_and_bad_dates(self):
        lines, code = run([d + ',,,,,,,,' for d in ('12/15/2022','12/15/2022','13/1/2022','12/8/2022')])
        self.assertEqual(findings(lines), ['3 2022-12-15 date-label error: duplicate-date: same date as line 2', '4 - shape error: bad-date: date is not M/D/YYYY or not a real date', '5 2022-12-08 date-label error: date-order: earlier than line 3 (2022-12-15)'])
        self.assertEqual(code, 1)
        for d in ['2022-11-03','13/1/2022','2/30/2022','11/3/22','"11/3/2022','011/3/2022','11/3/2022 ','0/3/2022']:
            lines, code = run([d + ',,,,,,,,'])
            self.assertEqual((findings(lines), code), (['2 - shape error: bad-date: date is not M/D/YYYY or not a real date'], 1))
        self.assertEqual(run(['03/07/2024,,,,,,,,'])[1], 0)

    def test_calendar_windows(self):
        rows = ['"12/24/2025","6.18","","5.50"','"12/31/2025","6.15","","5.44"','"1/8/2026","6.16","","5.46"']
        lines, code = run(rows, CAL)
        self.assertEqual((findings(lines), code), (['cal:2 2025-12-24 calendar info: uncovered-day: no survey window covers this day', 'cal:3 2025-12-31 calendar info: uncovered-day: no survey window covers this day'], 0))
        lines, code = run(rows, CAL, windows=True)
        self.assertEqual(code, 0)
        self.assertIn('3 2025-12-31 window info: survey-window: 2025-12-25..2025-12-30 (calendar)', lines)
        self.assertEqual([x for x in lines if 'uncovered-day' in x], ['cal:2 2025-12-24 calendar info: uncovered-day: no survey window covers this day', 'cal:3 2025-12-31 calendar info: uncovered-day: no survey window covers this day'])

    def test_bad_window_and_gap(self):
        cal = 'publication,begin,end\n12/24/2025,12/18/2025,12/23/2025\n12/31/2025,12/23/2025,12/30/2025\n1/8/2026,1/2/2026,1/7/2026\n1/15/2026,1/8/2026,1/13/2026\n1/22/2026,1/23/2026,1/21/2026\n'
        lines, code = run([], cal)
        self.assertEqual(code, 1)
        self.assertEqual(lines[1:], [
            'cal:3 2025-12-31 calendar error: bad-window: window does not begin on a Thursday',
            'cal:3 2025-12-31 calendar warn: window-gap: window begins 0 days after the previous window ends (2025-12-23); 1 or 2 expected',
            'cal:4 2026-01-08 calendar error: bad-window: window does not begin on a Thursday',
            'cal:4 2026-01-08 calendar warn: window-gap: window begins 3 days after the previous window ends (2025-12-30); 1 or 2 expected',
            'cal:5 2026-01-15 calendar error: bad-window: window does not end the day before publication',
            'cal:6 2026-01-22 calendar error: bad-window: window begins after it ends',
            'cal:6 2026-01-22 calendar error: bad-window: window does not begin on a Thursday',
            'cal:6 2026-01-22 calendar warn: window-gap: window begins 10 days after the previous window ends (2026-01-13); 1 or 2 expected',
        ])

    def test_not_in_calendar_only_inside_range(self):
        lines, code = run(['"' + d + '","6.00","","5.40"' for d in ('12/18/2025','12/24/2025','12/31/2025','1/2/2026','1/8/2026','9/17/2026')], CAL)
        self.assertEqual([x for x in lines if 'not-in-calendar' in x], ['5 2026-01-02 calendar error: not-in-calendar: date is not a publication date in the calendar'])
        self.assertEqual(code, 1)

    def test_missing_week(self):
        rows = ['"12/24/2025","6.18","","5.50"','"1/8/2026","6.16","","5.46"']
        missing = 'cal:3 2025-12-31 calendar error: missing-week: calendar publication date has no data row'
        for as_of in (None, date(2026,1,8)):
            lines, code = run(rows, CAL, as_of)
            self.assertEqual(([x for x in lines if 'missing-week' in x], code), ([missing], 1))
        for sample, as_of, expected_code in [(rows,date(2025,12,24),0), (rows[:1],None,0), (['13/1/2022,,,','1/8/2026,,,,,'],None,1)]:
            lines, code = run(sample, CAL, as_of)
            self.assertEqual(([x for x in lines if 'missing-week' in x], code), ([], expected_code))
        for sample, expected_code in [([], 0), (['13/1/2022,,,', '1/8/2026,,,,,'], 1)]:
            lines, code = run(sample, CAL, date(2026, 1, 8))
            self.assertEqual(([x for x in lines if 'missing-week' in x], code), ([], expected_code))
        lines, code = run(['12/24/2025,abc,,'], CAL, date(2026, 1, 8))
        self.assertEqual(([x for x in lines if 'missing-week' in x], code), ([missing, 'cal:4 2026-01-08 calendar error: missing-week: calendar publication date has no data row'], 1))
        lines, code = run(rows + ['"12/18/2025","6.20","","5.50"'], CAL)
        self.assertEqual(([x for x in lines if 'missing-week' in x], code), ([missing], 1))

    def test_derived_windows(self):
        for day, expected in [(date(2026,11,25),(date(2026,11,19),date(2026,11,24))), (date(2026,12,3),(date(2026,11,26),date(2026,12,2))), (date(2004,12,22),(date(2004,12,16),date(2004,12,21))), (date(2003,12,26),None), (date(2026,3,3),None)]:
            self.assertEqual(derived_window(day), expected)
        lines, code = run(['12/26/2003,,,,,,,,','11/25/2026,,,,,,,'], windows=True)
        self.assertEqual(findings(lines), ['2 2003-12-26 window info: survey-window: unknown (no calendar row and no date rule for this label)', '3 2026-11-25 window info: survey-window: 2026-11-19..2026-11-24 (date rule)'])
        self.assertEqual(code, 0)

    def test_text_decoding_and_header(self):
        text = decode_utf8(b'\xef\xbb\xbf' + (HEADER + '\r\n11/3/2022,,,,,,,,\r\n11/10/2022,,,,,,,,\r\n').encode(), 'x')
        rows = parse_history_text(text)
        self.assertEqual([x[0] for x in rows], [2,3])
        self.assertEqual(evaluate(rows,None,None,False), (['- - shape info: field-count-runs: 9 x 2'], 0))
        self.assertEqual(len(parse_history_text(HEADER+'\n11/3/2022,,,\r\n11/10/2022,,,')),2)
        self.assertEqual(run([]), (['- - shape info: field-count-runs: none'],0))
        for data in (b'\xff\xfe', b'date,\xc3'):
            with self.assertRaises(InputError): decode_utf8(data, 'x')
        for text in ('','\n',HEADER+' ', '"'+HEADER+'"', HEADER.upper(), HEADER+',x', '\ufeff'+HEADER, '\n'+HEADER):
            with self.assertRaises(InputError): parse_history_text(text)
        self.assertEqual(findings(run(['11/3/2022,6.95\r,,6.29,,,,,'])[0]), ['2 2022-11-03 shape error: bad-number: pmms30 is not a decimal number'])

    def test_calendar_parse_errors(self):
        self.assertEqual(len(parse_calendar_text(CAL.replace('\n','\r\n'))),3)
        header = 'publication,begin,end\n'
        for text in ('',header,'wrong\n',header+'1/1/2026,1/1/2026',header+'1/1/2026,1/1/2026,1/1/2026,x',header+'2026-01-01,1/1/2026,1/1/2026',header+'13/1/2026,1/1/2026,1/1/2026',header+'"1/1/2026",1/1/2026,1/1/2026',CAL+'1/8/2026,1/1/2026,1/7/2026',CAL+'1/1/2026,1/1/2026,1/1/2026',CAL+'\n',CAL.rstrip()+'\r'):
            with self.assertRaises(InputError): parse_calendar_text(text)

    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', '-m', 'pmms_history_check', *args], cwd=ROOT, capture_output=True, text=True)

    def test_cli_clean_sample_exit_0(self):
        result = self.cli('samples/clean/history.csv','--calendar','samples/clean/calendar.csv','--windows')
        self.assertEqual((result.returncode,result.stdout), (0,(ROOT/'samples/clean/expected.txt').read_text()))

    def test_cli_bad_sample_exit_1(self):
        result = self.cli('samples/bad/history.csv','--calendar','samples/bad/calendar.csv')
        self.assertEqual((result.returncode,result.stdout), (1,(ROOT/'samples/bad/expected.txt').read_text()))

    def test_cli_as_of(self):
        result = self.cli('samples/bad/history.csv','--calendar','samples/bad/calendar.csv','--as-of','2025-12-24')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('missing-week', result.stdout)

    def test_cli_exit_codes(self):
        self.assertEqual(self.cli('samples/clean/history.csv').returncode,0)
        self.assertEqual(self.cli('samples/bad/history.csv').returncode,1)
        for args in [('samples/clean/calendar.csv',),('missing.csv',),('samples/clean/history.csv','--calendar','samples/clean/history.csv'),('samples/clean/history.csv','--as-of','2026-13-01','--calendar','samples/clean/calendar.csv'),('samples/clean/history.csv','--as-of','1/8/2026','--calendar','samples/clean/calendar.csv'),('samples/clean/history.csv','--as-of','2026-01-01'),()]:
            result = self.cli(*args)
            self.assertEqual(result.returncode,2)
            self.assertEqual(result.stdout,'')
            self.assertTrue(result.stderr)
