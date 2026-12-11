"""Read-only validation of supplier CSV catalogs. Standard library only."""

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 25_000


class CatalogError(ValueError):
    """The input cannot be audited safely."""


def audit_text(text, *, sku="SKU", price="Price", delimiter=None, decimal="."):
    """Return a JSON-serializable report; never change input values."""
    if decimal not in (".", ","):
        raise CatalogError("Decimal separator must be '.' or ','.")
    text = text.removeprefix("\ufeff")
    if not text.strip():
        raise CatalogError("The file is empty.")
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t").delimiter
        except csv.Error as exc:
            raise CatalogError("Cannot detect delimiter; specify --delimiter.") from exc
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        headers = next(reader)
    except (csv.Error, StopIteration) as exc:
        raise CatalogError("Cannot read the CSV header.") from exc
    headers = [value.strip() for value in headers]
    if any(not value for value in headers):
        raise CatalogError("Column names must not be empty.")
    if len({value.casefold() for value in headers}) != len(headers):
        raise CatalogError("Duplicate column names are ambiguous.")
    if sku == price or sku not in headers or price not in headers:
        raise CatalogError("Choose two different existing SKU and price columns.")
    sku_index, price_index = headers.index(sku), headers.index(price)
    issues, occurrences, prices = [], defaultdict(list), []
    rows = 0

    def issue(line, code, column, value):
        issues.append({"row": line, "code": code, "column": column, "value": value})

    try:
        while True:
            line = reader.line_num + 1
            try:
                values = next(reader)
            except StopIteration:
                break
            if not any(value.strip() for value in values):
                continue
            rows += 1
            if rows > MAX_ROWS:
                raise CatalogError(f"More than {MAX_ROWS:,} data rows.")
            identifier = values[sku_index].strip() if len(values) > sku_index else ""
            if identifier:
                occurrences[identifier].append(line)
            if len(values) != len(headers):
                issue(line, "COLUMN_COUNT", "", str(len(values)))
                continue
            if not identifier:
                issue(line, "EMPTY_SKU", sku, values[sku_index])
            raw_price = values[price_index].strip()
            pattern = rf"[0-9]+(?:{re.escape(decimal)}[0-9]{{1,4}})?"
            if not raw_price:
                issue(line, "EMPTY_PRICE", price, values[price_index])
            elif not re.fullmatch(pattern, raw_price):
                issue(line, "INVALID_PRICE", price, values[price_index])
            elif len(raw_price.split(decimal)[0]) > 12:
                issue(line, "PRICE_TOO_LARGE", price, values[price_index])
            else:
                prices.append((line, Decimal(raw_price.replace(decimal, "."))))
    except csv.Error as exc:
        raise CatalogError(f"Malformed CSV near physical row {reader.line_num}.") from exc
    if not rows:
        raise CatalogError("No data rows.")
    for identifier, lines in occurrences.items():
        if len(lines) > 1:
            for line in lines:
                issue(line, "DUPLICATE_SKU", sku, identifier)
    issues.sort(key=lambda item: (item["row"], item["code"]))
    bad_rows = {item["row"] for item in issues}
    valid_prices = [value for line, value in prices if line not in bad_rows]
    return {
        "schema_version": 1,
        "row_count": rows,
        "valid_rows": rows - len(bad_rows),
        "unique_skus": len(occurrences),
        "issue_count": len(issues),
        "price_range": {
            "min": str(min(valid_prices)) if valid_prices else None,
            "max": str(max(valid_prices)) if valid_prices else None,
        },
        "issues": issues,
    }


def audit_file(path, *, encoding="utf-8-sig", **options):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise CatalogError("The file exceeds 8 MiB.")
    return audit_text(raw.decode(encoding), **options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--sku", default="SKU", help="Exact identifier column name")
    parser.add_argument("--price", default="Price", help="Exact price column name")
    parser.add_argument("--delimiter", choices=[",", ";", "tab"])
    parser.add_argument("--decimal", choices=[".", ","], default=".")
    parser.add_argument("--encoding", choices=["utf-8-sig", "cp1251"], default="utf-8-sig")
    parser.add_argument("--output", type=Path, help="Create a new JSON file; existing files are not overwritten")
    args = parser.parse_args(argv)
    try:
        report = audit_file(
            args.input, encoding=args.encoding, sku=args.sku, price=args.price,
            delimiter="\t" if args.delimiter == "tab" else args.delimiter,
            decimal=args.decimal,
        )
        output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as destination:
                destination.write(output)
        else:
            sys.stdout.write(output)
        return 1 if report["issues"] else 0
    except (OSError, UnicodeError, CatalogError) as exc:
        print(f"catalog-audit: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
