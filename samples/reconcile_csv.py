#!/usr/bin/env python3
"""LeadPulse synthetic-data demo: compare two CSV exports by unique ID and amount.
Run: python3 reconcile_csv.py --self-test
Run: python3 reconcile_csv.py source.csv report.csv
Run: python3 reconcile_csv.py source.csv report.csv --repair-out corrected.csv
CSV schema: record_id,amount. JSON audit output; repair writes a NEW CSV only.
Use repair only after confirming the source export is authoritative.
"""
import argparse
import csv
import io
import json
import sys
import unittest
from decimal import Decimal, InvalidOperation
from pathlib import Path

CENT = Decimal('0.01')
MAX_ROWS = 100_000


def read_export(stream):
    reader = csv.DictReader(stream, strict=True)
    if reader.fieldnames is None or len(reader.fieldnames) != 2 or set(reader.fieldnames) != {'record_id', 'amount'}:
        raise ValueError('Expected exactly record_id,amount columns')
    records = {}
    for i, row in enumerate(reader, start=2):
        if i > MAX_ROWS + 1:
            raise ValueError(f'Record limit exceeded ({MAX_ROWS})')
        if None in row or any(row[k] is None for k in ('record_id', 'amount')):
            raise ValueError(f'Line {i}: malformed row')
        key = row['record_id'].strip()
        raw = row['amount'].strip()
        if not key:
            raise ValueError(f'Line {i}: blank record ID')
        if key in records:
            raise ValueError(f'Line {i}: duplicate record ID {key!r}')
        try:
            amount = Decimal(raw)
            if not amount.is_finite() or abs(amount) > Decimal('1000000000000') or amount != amount.quantize(CENT):
                raise ValueError
            amount = amount.quantize(CENT)
        except (ValueError, InvalidOperation):
            raise ValueError(f'Line {i}: expected finite monetary amount with at most 2 decimals') from None
        records[key] = amount
    return records


def audit(source, report):
    missing = sorted(source.keys() - report.keys())
    extra = sorted(report.keys() - source.keys())
    common = sorted(source.keys() & report.keys())
    changes = [{'record_id': k, 'source_amount': str(source[k]), 'report_amount': str(report[k]), 'difference': str(report[k] - source[k])} for k in common if source[k] != report[k]]
    source_total = sum(source.values(), Decimal('0.00'))
    report_total = sum(report.values(), Decimal('0.00'))
    return {'source_records': len(source), 'report_records': len(report), 'source_total': str(source_total), 'report_total': str(report_total), 'net_difference': str(report_total - source_total), 'missing_ids': missing, 'extra_ids': extra, 'amount_mismatches': changes, 'status': 'PASS' if not (missing or extra or changes) else 'FAIL'}

def repair(source, report):
    """Produce a new record set matching the explicitly authoritative source."""
    before = audit(source, report)
    corrected = dict(report)
    actions = []
    for key in before['missing_ids']:
        corrected[key] = source[key]
        actions.append({'action': 'ADD', 'record_id': key, 'before_amount': None, 'after_amount': str(source[key])})
    for key in before['extra_ids']:
        amount = corrected.pop(key)
        actions.append({'action': 'REMOVE', 'record_id': key, 'before_amount': str(amount), 'after_amount': None})
    for entry in before['amount_mismatches']:
        key = entry['record_id']
        corrected[key] = source[key]
        actions.append({'action': 'UPDATE', 'record_id': key, 'before_amount': entry['report_amount'], 'after_amount': entry['source_amount']})
    after = audit(source, corrected)
    if after['status'] != 'PASS':
        raise ValueError('Repair verification failed')
    return corrected, {'status': 'PASS', 'before': before, 'changes': actions, 'after': after}


def corrected_csv(records):
    """Serialize a new export; reject IDs that may be interpreted as formulas."""
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['record_id', 'amount'])
    for key, amount in sorted(records.items()):
        if key.startswith(('=', '+', '-', '@')) or any(ord(c) < 32 for c in key):
            raise ValueError('Unsafe spreadsheet record ID; use diagnostic JSON instead')
        writer.writerow([key, str(amount)])
    data = buffer.getvalue()
    if read_export(io.StringIO(data)) != records:
        raise ValueError('Corrected CSV failed round-trip verification')
    return data


class DemoTests(unittest.TestCase):
    def parse(self, text):
        return read_export(io.StringIO('record_id,amount\n' + text))

    def test_exact_match(self):
        a = self.parse('001,10.01\n002,-2.00\n')
        self.assertEqual(audit(a,a)['status'], 'PASS')
        self.assertEqual(audit(a,a)['source_total'], '8.01')

    def test_offsetting_errors_not_hidden_by_equal_totals(self):
        a = self.parse('001,100\n002,200\n')
        b = self.parse('001,120\n002,180\n')
        r = audit(a,b)
        self.assertEqual(r['net_difference'], '0.00')
        self.assertEqual(r['status'],'FAIL')
        self.assertEqual(len(r['amount_mismatches']),2)

    def test_missing_and_extra_keys(self):
        r = audit(self.parse('001,10\n002,5\n'),self.parse('001,10\n003,5\n'))
        self.assertEqual(r['missing_ids'], ['002'])
        self.assertEqual(r['extra_ids'], ['003'])
        self.assertEqual(r['status'], 'FAIL')

    def test_duplicate_id_rejected(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):
            self.parse('001,5\n001,5\n')

    def test_blank_id_rejected(self):
        with self.assertRaisesRegex(ValueError,'blank'):
            self.parse(' ,1\n')

    def test_invalid_amounts_rejected(self):
        for bad in ('NaN','Infinity','12.345','abc','1e20'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse('001,' + bad + '\n')

    def test_schema_rejected(self):
        with self.assertRaisesRegex(ValueError,'Expected'):
            read_export(io.StringIO('id,total\n1,2\n'))
        with self.assertRaisesRegex(ValueError,'malformed'):
            self.parse('001,10,unexpected\n')

    def test_reordered_input_and_leading_zero_ids(self):
        a = self.parse('001,10\n1,20\n')
        b = self.parse('1,20\n001,10\n')
        self.assertEqual(audit(a,b)['status'],'PASS')
        self.assertEqual(len(a),2)

    def test_repair_three_discrepancies(self):
        source = self.parse('A,100\nB,200\n')
        report = self.parse('A,120\nC,180\n')
        corrected, evidence = repair(source, report)
        self.assertEqual(corrected, source)
        self.assertEqual(evidence['before']['net_difference'], '0.00')
        self.assertEqual(evidence['before']['status'], 'FAIL')
        self.assertEqual(evidence['after']['status'], 'PASS')
        self.assertEqual([a['action'] for a in evidence['changes']], ['ADD', 'REMOVE', 'UPDATE'])
        self.assertEqual(report, self.parse('A,120\nC,180\n'))

    def test_repair_idempotent(self):
        source = self.parse('001,10\n002,20\n')
        corrected, evidence = repair(source, source)
        self.assertEqual(corrected, source)
        self.assertEqual(evidence['changes'], [])
        self.assertEqual(evidence['after']['status'], 'PASS')

    def test_corrected_csv_round_trip(self):
        source = self.parse('001,10.01\n002,-2.00\n')
        self.assertEqual(read_export(io.StringIO(corrected_csv(source))), source)

    def test_formula_like_id_rejected_on_csv_export(self):
        with self.assertRaisesRegex(ValueError, 'Unsafe spreadsheet'):
            corrected_csv(self.parse('=1+1,10\n'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path)
    parser.add_argument('report', nargs='?', type=Path)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--repair-out', type=Path, help='Write a new corrected CSV, treating source as authoritative; never overwrite an existing file')
    args = parser.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DemoTests))
        return 0 if result.wasSuccessful() else 2
    if not args.source or not args.report:
        parser.error('provide two CSV exports, or --self-test')
    try:
        with args.source.open(encoding='utf-8-sig', newline='') as source, args.report.open(encoding='utf-8-sig', newline='') as report:
            source_records, report_records = read_export(source), read_export(report)
        if args.repair_out is not None:
            corrected, results = repair(source_records, report_records)
            csv_data = corrected_csv(corrected)
            with args.repair_out.open('x', encoding='utf-8', newline='') as output:
                output.write(csv_data)
            results['corrected_csv'] = str(args.repair_out)
        else:
            results = audit(source_records, report_records)
        print(json.dumps(results, indent=2, ensure_ascii=True))
        return 0 if results['status'] == 'PASS' else 1
    except (OSError, ValueError, csv.Error) as exc:
        print(json.dumps({'status':'INVALID_INPUT','error':str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
