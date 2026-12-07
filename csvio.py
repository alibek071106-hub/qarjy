"""Exchange transaction history as UTF-8 CSV with names instead of database IDs.

Dates are ISO dates and amounts are positive tenge values with up to two decimal
places. Import into a database with the corresponding accounts and categories.
An import appends the transactions, so importing the same file twice adds them twice.
"""

from __future__ import annotations

import csv
import os
import re
import tempfile
import unicodedata
from datetime import date
from pathlib import Path

from .store import MAX_CENTS

HEADERS = ("date", "type", "amount", "account", "to_account", "category", "note")
KINDS = {"income", "expense", "transfer"}
AMOUNT = re.compile(r"([0-9]+)(?:[.,]([0-9]{1,2}))?")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _normalized(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def _decimal(cents: int) -> str:
    whole, fraction = divmod(cents, 100)
    return f"{whole}.{fraction:02d}"


def _write(path: str | Path, rows) -> int:
    target = Path(path)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8-sig", newline="", dir=target.parent, delete=False
        ) as output:
            pending = Path(output.name)
            writer = csv.writer(output)
            writer.writerow(HEADERS)
            count = 0
            for row in rows:
                writer.writerow(row)
                count += 1
        os.replace(pending, target)
        return count
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def export_csv(store, path: str | Path) -> int:
    """Write every transaction and return the number written."""
    database = getattr(store, "path", None)
    if isinstance(database, Path) and Path(path).resolve() == database.resolve():
        raise ValueError("Choose a CSV destination different from the Qarjy database")
    rows = (
        (
            tx["on_date"],
            tx["kind"],
            _decimal(tx["amount_cents"]),
            tx["account_name"],
            tx["to_account_name"] or "",
            tx["category_name"] or "",
            tx["note"] or "",
        )
        for tx in store.list_transactions()
    )
    return _write(path, rows)


def export_csv_template(path: str | Path) -> int:
    """Write a header-only import template, without sample transactions."""
    return _write(path, ())


def _find_name(raw, entries, label):
    if not raw:
        raise ValueError(f"{label} is required")
    exact = [entry["id"] for entry in entries if raw == entry["name"]]
    if len(exact) == 1:
        return exact[0]
    name = _normalized(raw)
    matches = [entry["id"] for entry in entries if name == _normalized(entry["name"])]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError(f"{label} is ambiguous: {raw}")
    raise ValueError(f"unknown {label.lower()}: {raw}")


def _positive_cents(raw):
    match = AMOUNT.fullmatch(raw)
    if match is None:
        raise ValueError("amount must be positive with up to two decimal places")
    whole, fraction = match.groups()
    significant = whole.lstrip("0") or "0"
    if len(significant) > len(str(MAX_CENTS // 100)):
        raise ValueError("amount is outside the supported range")
    cents = int(significant) * 100 + int((fraction or "").ljust(2, "0"))
    if not 0 < cents <= MAX_CENTS:
        raise ValueError("amount is outside the supported range")
    return cents


def _transaction(fields, accounts, categories):
    day = fields["date"].strip()
    if not DATE.fullmatch(day):
        raise ValueError("date must use YYYY-MM-DD")
    date.fromisoformat(day)

    kind = _normalized(fields["type"])
    if kind not in KINDS:
        raise ValueError("type must be income, expense, or transfer")

    cents = _positive_cents(fields["amount"].strip())
    note = fields["note"].strip()
    if "\x00" in note or len(note) > 600:
        raise ValueError("note must contain at most 600 characters without NUL")
    account = _find_name(fields["account"].strip(), accounts, "Account")
    to_account = None
    category = None
    to_name = fields["to_account"].strip()
    category_name = fields["category"].strip()
    if kind == "transfer":
        if category_name:
            raise ValueError("a transfer cannot have a category")
        to_account = _find_name(to_name, accounts, "Destination account")
        if to_account == account:
            raise ValueError("source and destination accounts must differ")
    else:
        if to_name:
            raise ValueError("only transfers can have a destination account")
        valid_categories = [entry for entry in categories if entry["kind"] == kind]
        category = _find_name(category_name, valid_categories, "Category")

    return {
        "on_date": day,
        "kind": kind,
        "amount_cents": cents,
        "account_id": account,
        "to_account_id": to_account,
        "category_id": category,
        "note": note,
    }


def _read(path, accounts, categories):
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, strict=True)
            header = tuple(_normalized(name) for name in next(reader, ()))
            if len(header) != len(HEADERS) or set(header) != set(HEADERS):
                raise ValueError(f"CSV headers must be {', '.join(HEADERS)}")
            rows = []
            for values in reader:
                if not values or (len(values) == 1 and not values[0].strip()):
                    continue
                try:
                    if len(values) != len(header):
                        raise ValueError(f"expected {len(header)} fields, got {len(values)}")
                    rows.append(_transaction(dict(zip(header, values)), accounts, categories))
                except ValueError as error:
                    raise ValueError(f"CSV row {reader.line_num}: {error}") from error
            return rows
    except UnicodeDecodeError as error:
        raise ValueError("CSV must be encoded as UTF-8") from error
    except csv.Error as error:
        raise ValueError(f"Invalid CSV near row {reader.line_num}: {error}") from error


def import_csv(store, path: str | Path) -> int:
    """Validate every row, then append them using one atomic storage call."""
    rows = _read(path, store.list_accounts(), store.list_categories())
    return store.import_transactions(rows) if rows else 0
