import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from catalog_audit import CatalogError, audit_file, audit_text, main


class AuditTests(unittest.TestCase):
    def test_clean_data_and_exact_prices(self):
        result = audit_text('SKU;Price\n001;0.1001\n002;0.3003')
        self.assertEqual(result['valid_rows'], 2)
        self.assertEqual(result['unique_skus'], 2)
        self.assertEqual(result['price_range'], {'min': '0.1001', 'max': '0.3003'})

    def test_all_duplicate_rows_excluded_from_statistics(self):
        result = audit_text('SKU;Price\n001;1\n001;100\n002;3')
        self.assertEqual([x['row'] for x in result['issues']], [2, 3])
        self.assertEqual(result['valid_rows'], 1)
        self.assertEqual(result['price_range']['max'], '3')

    def test_leading_zeroes_case_and_whitespace(self):
        result = audit_text('SKU;Price\n001;1\n1;2\na;3\nA;4\n A ;5')
        self.assertEqual(result['unique_skus'], 4)
        self.assertEqual([x['value'] for x in result['issues']], ['A', 'A'])

    def test_missing_and_invalid_values(self):
        result = audit_text('SKU;Price\n;1\nA;\nB;-3\nC;NaN\nD;1e3\nE;1.23456\nF;1000000000000')
        self.assertEqual(result['valid_rows'], 0)
        self.assertEqual(result['issue_count'], 7)

    def test_comma_decimals_are_explicit(self):
        self.assertEqual(audit_text('SKU;Price\nA;1,20', decimal=',')['price_range']['min'], '1.20')
        self.assertEqual(audit_text('SKU;Price\nA;1,20')['issues'][0]['code'], 'INVALID_PRICE')

    def test_multiline_fields_keep_physical_row_numbers(self):
        result = audit_text('SKU;Name;Price\r\nA;"first\r\nsecond";1\r\nB;x;bad')
        self.assertEqual(result['issues'][0]['row'], 4)

    def test_bom_tabs_and_blank_rows(self):
        result = audit_text('\ufeffSKU\tPrice\n\n001\t0\n\t\n')
        self.assertEqual((result['row_count'], result['valid_rows']), (1, 1))

    def test_wrong_column_count_and_duplicates(self):
        result = audit_text('SKU;Price\nA;1;extra\nA;2')
        self.assertEqual(result['valid_rows'], 0)
        self.assertIn('COLUMN_COUNT', [x['code'] for x in result['issues']])

    def test_bad_headers_empty_file_and_malformed_quotes(self):
        for text in ['', 'SKU;sku\nA;1', 'SKU;\nA;1', 'SKU;Price\n', 'SKU;Price\nA;"1']:
            with self.subTest(text=text), self.assertRaises(CatalogError):
                audit_text(text)

    def test_custom_columns(self):
        self.assertEqual(audit_text('Артикул;Цена\n001;3', sku='Артикул', price='Цена')['valid_rows'], 1)
        with self.assertRaises(CatalogError):
            audit_text('ID;Cost\nA;1')

    def test_row_limit(self):
        with self.assertRaises(CatalogError):
            audit_text('SKU;Price\n' + ''.join(f'{i};1\n' for i in range(25_001)))

    def test_encoding_and_size_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'data.csv'
            path.write_bytes('SKU;Price\nТовар;1'.encode('cp1251'))
            self.assertEqual(audit_file(path, encoding='cp1251')['valid_rows'], 1)
            path.write_bytes(b'x' * (8 * 1024 * 1024 + 1))
            with self.assertRaises(CatalogError):
                audit_file(path)

    def test_cli_writes_new_report_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / 'data.csv', Path(folder) / 'report.json'
            original = b'SKU;Price\n001;bad\n'
            source.write_bytes(original)
            self.assertEqual(main([str(source), '--output', str(output)]), 1)
            self.assertEqual(json.loads(output.read_text())['issue_count'], 1)
            self.assertEqual(source.read_bytes(), original)
            saved = output.read_bytes()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([str(source), '--output', str(output)]), 2)
                self.assertEqual(main([str(source), '--output', str(source)]), 2)
            self.assertEqual(output.read_bytes(), saved)
            self.assertEqual(source.read_bytes(), original)

    def test_cli_exit_codes_and_json_stdout(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'ok.csv'
            source.write_text('SKU;Price\n001;1', encoding='utf-8')
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(main([str(source)]), 0)
            self.assertEqual(json.loads(stream.getvalue())['valid_rows'], 1)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([str(source.parent / 'missing.csv')]), 2)


if __name__ == '__main__':
    unittest.main()
