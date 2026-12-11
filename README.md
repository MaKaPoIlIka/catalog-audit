# Catalog Audit

**Catch catalog CSV problems before importing them into a store.**

A read-only Python command-line tool that reports duplicate SKUs, empty identifiers, invalid prices and incorrect column counts. It produces JSON with physical source row numbers, so questionable records can be reviewed without changing the original file.

## Example

Requires Python 3.10+; no packages or API keys are needed. All sample products are fictional.

```sh
python catalog_audit.py examples/catalog.csv
```

The included example has **6 data rows, 2 valid rows and 4 issues**. Both copies of a duplicate SKU are excluded from the price range. Identifiers remain strings: `001` and `1` are different SKUs.

Save a new report:

```sh
python catalog_audit.py examples/catalog.csv --output report.json
```

An existing output file is never overwritten. The source file is opened for reading only.

Custom column names, Windows-1251 input and comma decimals:

```sh
python catalog_audit.py supplier.csv --sku Артикул --price Цена --encoding cp1251 --delimiter ";" --decimal ","
```

Delimiter autodetection accepts comma, semicolon or Tab; use `--delimiter tab` for an explicit tab separator. Header matching is case-sensitive after trimming surrounding whitespace. SKU matching is case-sensitive after trimming; original file contents remain intact.

## Reports and exit codes

JSON includes row counts, distinct nonempty SKU count, an exact decimal price range for valid rows and a list of issues. Each issue includes a physical row number, code, column and original value. `issue_count` counts findings, so one row may have several issues. `unique_skus` counts identifiers even when their rows have issues.

| Exit code | Meaning |
| --- | --- |
| `0` | Audit completed without findings |
| `1` | Audit completed; review the reported issues |
| `2` | Input/output, encoding, format or size error |

The example intentionally returns `1`; this signals findings, not a program crash. `examples/clean.csv` returns `0`.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests exercise duplicate exclusion, leading zeroes, exact prices, multiline rows, encoding, malformed CSV, file limits, CLI exit codes and refusal to overwrite files. A GitHub Actions workflow runs the suite on Python 3.10 and 3.13.

## Scope

This is a portfolio prototype built with AI assistance, not a paid client case. It does not repair data, infer products from names, read XLSX/PDF or validate taxes, currencies and packaging. Prices must be nonnegative decimal numbers with at most four fractional digits and twelve integer digits; thousands separators, currency symbols and scientific notation are rejected. Select comma decimals explicitly. Limits: 8 MiB and 25,000 nonblank data rows. Use UTF-8 by default or opt into Windows-1251.

Files stay on your machine. Reports contain source values: use the fictional examples when sharing a demonstration.

## По-русски

Проверка CSV-каталога перед импортом: дубли артикулов, пустые значения, некорректные цены и число столбцов. Исходник не меняется. Результат — JSON с номерами строк и списком ошибок. Пример выше содержит 6 строк, из них 2 проходят проверку. Для русских колонок задайте `--sku Артикул --price Цена`; для десятичной запятой добавьте `--decimal ","`.
