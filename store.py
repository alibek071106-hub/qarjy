"""Local SQLite storage and financial operations for Qarjy."""

from __future__ import annotations

import calendar
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path


SCHEMA_VERSION = 1
MAX_CENTS = 999_999_999_999
DIRECTIONS = {"income", "expense"}
TRANSACTION_KINDS = DIRECTIONS | {"transfer"}

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK(length(trim(name)) > 0),
    kind TEXT NOT NULL CHECK(length(trim(kind)) > 0),
    opening_cents INTEGER NOT NULL CHECK(typeof(opening_cents) = 'integer'
                                         AND abs(opening_cents) <= {MAX_CENTS})
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE CHECK(length(trim(name)) > 0),
    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
    UNIQUE (kind, name)
);
CREATE TABLE IF NOT EXISTS recurring (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    next_date TEXT NOT NULL,
    frequency TEXT NOT NULL CHECK(frequency IN ('monthly', 'weekly')),
    anchor_day INTEGER NOT NULL CHECK(anchor_day BETWEEN 1 AND 31),
    active INTEGER NOT NULL CHECK(active IN (0, 1)),
    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense', 'transfer')),
    amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents) = 'integer'
                                        AND amount_cents BETWEEN 1 AND {MAX_CENTS}),
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    to_account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    category_id INTEGER REFERENCES categories(id) ON DELETE RESTRICT,
    note TEXT NOT NULL DEFAULT '',
    CHECK ((kind = 'transfer' AND to_account_id IS NOT NULL
            AND to_account_id <> account_id AND category_id IS NULL)
        OR (kind <> 'transfer' AND category_id IS NOT NULL AND to_account_id IS NULL))
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    on_date TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('income', 'expense', 'transfer')),
    amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents) = 'integer'
                                        AND amount_cents BETWEEN 1 AND {MAX_CENTS}),
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    to_account_id INTEGER REFERENCES accounts(id) ON DELETE RESTRICT,
    category_id INTEGER REFERENCES categories(id) ON DELETE RESTRICT,
    note TEXT NOT NULL DEFAULT '',
    recurring_id INTEGER REFERENCES recurring(id) ON DELETE SET NULL,
    CHECK ((kind = 'transfer' AND to_account_id IS NOT NULL
            AND to_account_id <> account_id AND category_id IS NULL)
        OR (kind <> 'transfer' AND category_id IS NOT NULL AND to_account_id IS NULL)),
    UNIQUE (recurring_id, on_date)
);
CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY,
    month TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    limit_cents INTEGER NOT NULL CHECK(typeof(limit_cents) = 'integer'
                                       AND limit_cents BETWEEN 1 AND {MAX_CENTS}),
    UNIQUE (month, category_id)
);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
    target_cents INTEGER NOT NULL CHECK(typeof(target_cents) = 'integer'
                                        AND target_cents BETWEEN 1 AND {MAX_CENTS}),
    due_date TEXT
);
CREATE TABLE IF NOT EXISTS contributions (
    id INTEGER PRIMARY KEY,
    goal_id INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    on_date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents) = 'integer'
                                        AND amount_cents BETWEEN 1 AND {MAX_CENTS})
);
CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS transaction_date ON transactions(on_date, id);
CREATE INDEX IF NOT EXISTS transaction_category ON transactions(category_id, on_date);
CREATE INDEX IF NOT EXISTS transaction_account ON transactions(account_id);
CREATE INDEX IF NOT EXISTS transaction_receiver ON transactions(to_account_id);
CREATE INDEX IF NOT EXISTS contribution_goal ON contributions(goal_id, on_date);
CREATE INDEX IF NOT EXISTS recurring_due ON recurring(active, next_date);

CREATE TRIGGER IF NOT EXISTS transaction_category_insert
BEFORE INSERT ON transactions
WHEN NEW.kind <> 'transfer' AND NOT EXISTS (
    SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = NEW.kind
)
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS transaction_category_update
BEFORE UPDATE OF category_id, kind ON transactions
WHEN NEW.kind <> 'transfer' AND NOT EXISTS (
    SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = NEW.kind
)
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS recurring_category_insert
BEFORE INSERT ON recurring
WHEN NEW.kind <> 'transfer' AND NOT EXISTS (
    SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = NEW.kind
)
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS recurring_category_update
BEFORE UPDATE OF category_id, kind ON recurring
WHEN NEW.kind <> 'transfer' AND NOT EXISTS (
    SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = NEW.kind
)
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS budget_category_insert
BEFORE INSERT ON budgets
WHEN NOT EXISTS (SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = 'expense')
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS budget_category_update
BEFORE UPDATE OF category_id ON budgets
WHEN NOT EXISTS (SELECT 1 FROM categories WHERE id = NEW.category_id AND kind = 'expense')
BEGIN SELECT RAISE(ABORT, 'category_kind'); END;

CREATE TRIGGER IF NOT EXISTS category_kind_update
BEFORE UPDATE OF kind ON categories
WHEN OLD.kind <> NEW.kind AND (
    EXISTS (SELECT 1 FROM transactions WHERE category_id = OLD.id)
    OR EXISTS (SELECT 1 FROM recurring WHERE category_id = OLD.id)
    OR EXISTS (SELECT 1 FROM budgets WHERE category_id = OLD.id)
)
BEGIN SELECT RAISE(ABORT, 'category_used'); END;
"""

_TRANSACTION_SELECT = """
    SELECT t.*, a.name AS account_name, destination.name AS to_account_name,
           c.name AS category_name
    FROM transactions AS t
    JOIN accounts AS a ON a.id = t.account_id
    LEFT JOIN accounts AS destination ON destination.id = t.to_account_id
    LEFT JOIN categories AS c ON c.id = t.category_id
"""

_RECURRING_SELECT = """
    SELECT r.*, a.name AS account_name, destination.name AS to_account_name,
           c.name AS category_name
    FROM recurring AS r
    JOIN accounts AS a ON a.id = r.account_id
    LEFT JOIN accounts AS destination ON destination.id = r.to_account_id
    LEFT JOIN categories AS c ON c.id = r.category_id
"""


def _text(value, label, size, *, optional=False):
    if value is None and optional:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{label} мәтін болуы керек.")
    value = value.strip()
    if not optional and not value:
        raise ValueError(f"{label} өрісін толтырыңыз.")
    if "\x00" in value:
        raise ValueError(f"{label} өрісінде жарамсыз таңба бар.")
    if len(value) > size:
        raise ValueError(f"{label} өрісіне {size} таңбадан артық енгізуге болмайды.")
    return value


def _integer(value, label, low, high):
    if isinstance(value, bool):
        raise ValueError(f"{label} бүтін сан болуы керек.")
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]{1,19}", value.strip()):
        value = int(value.strip())
    if not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{label} мәні рұқсат етілген ауқымнан тыс.")
    return value


def _id(value):
    return _integer(value, "Жазба нөмірі", 1, 2**63 - 1)


def _money(value, label="Сома", *, opening=False):
    return _integer(value, label, -MAX_CENTS if opening else 1, MAX_CENTS)


def _day(value):
    if type(value) is date:
        return value.isoformat()
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return value
        except ValueError:
            pass
    raise ValueError("Күн ЖЖЖЖ-АА-КК пішімінде болуы керек.")


def _month_range(month):
    if not isinstance(month, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", month):
        raise ValueError("Ай ЖЖЖЖ-АА пішімінде болуы керек.")
    start = date.fromisoformat(_day(month + "-01"))
    last_day = calendar.monthrange(start.year, start.month)[1]
    return start.isoformat(), start.replace(day=last_day).isoformat()


def _kind(value, *, allow_transfer=False):
    choices = TRANSACTION_KINDS if allow_transfer else DIRECTIONS
    if not isinstance(value, str) or value not in choices:
        raise ValueError("Операция түрін таңдаңыз.")
    return value


def _transaction_fields(data):
    kind = _kind(data.get("kind"), allow_transfer=True)
    account_id = _id(data.get("account_id"))
    if kind == "transfer":
        destination = _id(data.get("to_account_id"))
        if destination == account_id:
            raise ValueError("Аударым үшін екі түрлі шот таңдаңыз.")
        if data.get("category_id") not in (None, ""):
            raise ValueError("Аударымға санат таңдалмайды.")
        category = None
    else:
        if data.get("to_account_id") not in (None, ""):
            raise ValueError("Кіріс пен шығынға қабылдаушы шот таңдалмайды.")
        destination = None
        category = _id(data.get("category_id"))
    return {
        "kind": kind,
        "amount_cents": _money(data.get("amount_cents")),
        "account_id": account_id,
        "to_account_id": destination,
        "category_id": category,
        "note": _text(data.get("note"), "Сипаттама", 600, optional=True),
    }


def _next_due(used_date, frequency, anchor_day):
    if frequency == "weekly":
        try:
            return used_date + timedelta(days=7)
        except OverflowError:
            return None
    year, month = used_date.year, used_date.month + 1
    if month == 13:
        year, month = year + 1, 1
    if year > date.max.year:
        return None
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


class Store:
    """SQLite application repository. Each mutation commits as a single unit."""

    def __init__(self, path):
        self.path = ":memory:" if str(path) == ":memory:" else Path(path).expanduser()
        if isinstance(self.path, Path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        try:
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.execute("PRAGMA busy_timeout = 10000")
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise ValueError("Бұл дерекқорды ашу үшін Qarjy қолданбасын жаңартыңыз.")
            self.conn.execute("PRAGMA journal_mode = WAL")
            if version == 0:
                self.conn.executescript(
                    "BEGIN IMMEDIATE;\n" + _SCHEMA
                    + f"\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
                )
        except BaseException:
            self.conn.close()
            raise

    def close(self):
        self.conn.close()

    @contextmanager
    def _write(self):
        try:
            self.conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            raise ValueError("Дерекқор қазір қолжетімсіз.") from error
        try:
            yield
            self.conn.commit()
        except sqlite3.IntegrityError as error:
            self.conn.rollback()
            message = str(error)
            if "UNIQUE constraint failed" in message:
                reason = "Осындай жазба бұрын қосылған."
            elif "category_kind" in message:
                reason = "Таңдалған санат операция түріне сәйкес келмейді."
            elif "category_used" in message or "FOREIGN KEY" in message:
                reason = "Байланысты шотты, санатты немесе жазбаны тексеріңіз."
            else:
                reason = "Жазба дерекқор талаптарына сәйкес келмейді."
            raise ValueError(reason) from error
        except BaseException:
            self.conn.rollback()
            raise

    def _list(self, sql, args=()):
        return [dict(row) for row in self.conn.execute(sql, args)]

    def _save(self, table, values, item_id=None):
        columns = tuple(values)
        args = tuple(values.values())
        if item_id is None:
            placeholders = ", ".join("?" for _ in columns)
            cursor = self.conn.execute(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})", args
            )
            return cursor.lastrowid
        item_id = _id(item_id)
        assignments = ", ".join(f"{column} = ?" for column in columns)
        cursor = self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?", (*args, item_id)
        )
        if cursor.rowcount != 1:
            raise ValueError("Жазба табылмады.")
        return item_id

    def _delete(self, table, item_id):
        with self._write():
            cursor = self.conn.execute(f"DELETE FROM {table} WHERE id = ?", (_id(item_id),))
            if cursor.rowcount != 1:
                raise ValueError("Жазба табылмады.")

    def _unique_name(self, table, name, item_id, kind=None):
        where = "WHERE kind = ?" if kind else ""
        args = (kind,) if kind else ()
        for row in self.conn.execute(f"SELECT id, name FROM {table} {where}", args):
            if row["id"] != item_id and row["name"].casefold() == name.casefold():
                raise ValueError("Осындай атау бұрын қолданылған.")

    def list_accounts(self):
        return self._list("""
            WITH changes AS (
                SELECT account_id AS id,
                       SUM(CASE WHEN kind = 'income' THEN amount_cents ELSE -amount_cents END) AS delta
                FROM transactions GROUP BY account_id
                UNION ALL
                SELECT to_account_id, SUM(amount_cents)
                FROM transactions WHERE kind = 'transfer' GROUP BY to_account_id
            )
            SELECT a.*, a.opening_cents + COALESCE(SUM(changes.delta), 0) AS balance_cents
            FROM accounts AS a LEFT JOIN changes ON changes.id = a.id
            GROUP BY a.id ORDER BY a.id
        """)

    def save_account(self, data, item_id=None):
        values = {
            "name": _text(data.get("name"), "Шот атауы", 100),
            "kind": _text(data.get("kind", "cash"), "Шот түрі", 80),
            "opening_cents": _money(data.get("opening_cents", 0), "Бастапқы қалдық", opening=True),
        }
        item_id = _id(item_id) if item_id is not None else None
        with self._write():
            self._unique_name("accounts", values["name"], item_id)
            return self._save("accounts", values, item_id)

    def delete_account(self, item_id):
        self._delete("accounts", item_id)

    def list_categories(self, kind=None):
        if kind is None:
            return self._list("SELECT * FROM categories ORDER BY kind, id")
        return self._list("SELECT * FROM categories WHERE kind = ? ORDER BY id", (_kind(kind),))

    def save_category(self, data, item_id=None):
        values = {
            "name": _text(data.get("name"), "Санат атауы", 100),
            "kind": _kind(data.get("kind")),
        }
        item_id = _id(item_id) if item_id is not None else None
        with self._write():
            self._unique_name("categories", values["name"], item_id, values["kind"])
            return self._save("categories", values, item_id)

    def delete_category(self, item_id):
        self._delete("categories", item_id)

    def list_transactions(self, *, kind=None, account_id=None, category_id=None,
                          start=None, end=None, search=""):
        where = []
        args = []
        if kind is not None:
            where.append("t.kind = ?")
            args.append(_kind(kind, allow_transfer=True))
        if account_id is not None:
            item_id = _id(account_id)
            where.append("(t.account_id = ? OR t.to_account_id = ?)")
            args.extend((item_id, item_id))
        if category_id is not None:
            where.append("t.category_id = ?")
            args.append(_id(category_id))
        start = _day(start) if start is not None else None
        end = _day(end) if end is not None else None
        if start is not None and end is not None and start > end:
            raise ValueError("Аралықтың басталу және аяқталу күндерін тексеріңіз.")
        if start is not None:
            where.append("t.on_date >= ?")
            args.append(start)
        if end is not None:
            where.append("t.on_date <= ?")
            args.append(end)
        clause = " WHERE " + " AND ".join(where) if where else ""
        result = self._list(_TRANSACTION_SELECT + clause + " ORDER BY t.on_date DESC, t.id DESC", args)
        needle = _text(search, "Іздеу", 600, optional=True).casefold()
        if not needle:
            return result
        fields = ("note", "account_name", "to_account_name", "category_name")
        return [row for row in result if any(needle in (row[key] or "").casefold() for key in fields)]

    def get_transaction(self, item_id):
        row = self.conn.execute(_TRANSACTION_SELECT + " WHERE t.id = ?", (_id(item_id),)).fetchone()
        return dict(row) if row is not None else None

    def save_transaction(self, data, item_id=None):
        values = {"on_date": _day(data.get("on_date")), **_transaction_fields(data)}
        with self._write():
            return self._save("transactions", values, item_id)

    def delete_transaction(self, item_id):
        self._delete("transactions", item_id)

    def import_transactions(self, rows):
        values = [{"on_date": _day(row.get("on_date")), **_transaction_fields(row)} for row in rows]
        with self._write():
            for row in values:
                self._save("transactions", row)
        return len(values)

    def list_budgets(self, month):
        start, end = _month_range(month)
        return self._list("""
            WITH spent AS (
                SELECT category_id, SUM(amount_cents) AS amount
                FROM transactions
                WHERE kind = 'expense' AND on_date BETWEEN ? AND ?
                GROUP BY category_id
            )
            SELECT b.*, c.name AS category_name, COALESCE(spent.amount, 0) AS spent_cents,
                   b.limit_cents - COALESCE(spent.amount, 0) AS remaining_cents
            FROM budgets AS b
            JOIN categories AS c ON c.id = b.category_id
            LEFT JOIN spent ON spent.category_id = b.category_id
            WHERE b.month = ?
            ORDER BY b.id
        """, (start, end, month))

    def save_budget(self, data, item_id=None):
        month = data.get("month")
        _month_range(month)
        values = {
            "month": month,
            "category_id": _id(data.get("category_id")),
            "limit_cents": _money(data.get("limit_cents"), "Лимит"),
        }
        with self._write():
            return self._save("budgets", values, item_id)

    def delete_budget(self, item_id):
        self._delete("budgets", item_id)

    def list_goals(self):
        return self._list("""
            SELECT g.*, COALESCE(SUM(c.amount_cents), 0) AS saved_cents
            FROM goals AS g LEFT JOIN contributions AS c ON c.goal_id = g.id
            GROUP BY g.id ORDER BY g.id
        """)

    def save_goal(self, data, item_id=None):
        due_date = data.get("due_date")
        values = {
            "name": _text(data.get("name"), "Мақсат атауы", 100),
            "target_cents": _money(data.get("target_cents"), "Мақсат сомасы"),
            "due_date": _day(due_date) if due_date not in (None, "") else None,
        }
        with self._write():
            return self._save("goals", values, item_id)

    def delete_goal(self, item_id):
        self._delete("goals", item_id)

    def add_contribution(self, goal_id, amount_cents, on_date):
        values = {
            "goal_id": _id(goal_id),
            "amount_cents": _money(amount_cents),
            "on_date": _day(on_date),
        }
        with self._write():
            return self._save("contributions", values)

    def list_contributions(self, goal_id):
        return self._list(
            "SELECT * FROM contributions WHERE goal_id = ? ORDER BY on_date DESC, id DESC",
            (_id(goal_id),),
        )

    def list_recurring(self):
        return self._list(_RECURRING_SELECT + " ORDER BY r.next_date, r.id")

    def save_recurring(self, data, item_id=None):
        frequency = data.get("frequency")
        if frequency not in ("monthly", "weekly"):
            raise ValueError("Апталық немесе айлық қайталауды таңдаңыз.")
        active = data.get("active", True)
        if not isinstance(active, (bool, int)) or active not in (0, 1):
            raise ValueError("Қайталау күйін тексеріңіз.")
        next_date = _day(data.get("next_date"))
        values = {
            "name": _text(data.get("name"), "Қайталау атауы", 100),
            "next_date": next_date,
            "frequency": frequency,
            "anchor_day": date.fromisoformat(next_date).day,
            "active": int(active),
            **_transaction_fields(data),
        }
        with self._write():
            if item_id is not None:
                previous = self.conn.execute(
                    "SELECT next_date, anchor_day FROM recurring WHERE id = ?", (_id(item_id),)
                ).fetchone()
                if previous and previous["next_date"] == next_date:
                    values["anchor_day"] = previous["anchor_day"]
            return self._save("recurring", values, item_id)

    def delete_recurring(self, item_id):
        self._delete("recurring", item_id)

    def apply_recurring(self, as_of):
        through = date.fromisoformat(_day(as_of))
        created = 0
        with self._write():
            due = self.conn.execute(
                "SELECT * FROM recurring WHERE active = 1 AND next_date <= ? ORDER BY next_date, id",
                (through.isoformat(),),
            ).fetchall()
            for rule in due:
                next_day = date.fromisoformat(rule["next_date"])
                last_day = next_day
                while next_day is not None and next_day <= through:
                    cursor = self.conn.execute("""
                        INSERT INTO transactions
                            (on_date, kind, amount_cents, account_id, to_account_id, category_id, note, recurring_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(recurring_id, on_date) DO NOTHING
                    """, (
                        next_day.isoformat(), rule["kind"], rule["amount_cents"], rule["account_id"],
                        rule["to_account_id"], rule["category_id"], rule["note"], rule["id"],
                    ))
                    created += cursor.rowcount
                    last_day = next_day
                    next_day = _next_due(next_day, rule["frequency"], rule["anchor_day"])
                self.conn.execute(
                    "UPDATE recurring SET next_date = ?, active = ? WHERE id = ?",
                    ((next_day or last_day).isoformat(), int(next_day is not None), rule["id"]),
                )
        return created

    def monthly_summary(self, month):
        start, end = _month_range(month)
        row = self.conn.execute("""
            SELECT COALESCE(SUM(CASE WHEN kind = 'income' AND on_date >= ? THEN amount_cents END), 0)
                       AS income_cents,
                   COALESCE(SUM(CASE WHEN kind = 'expense' AND on_date >= ? THEN amount_cents END), 0)
                       AS expense_cents,
                   (SELECT COALESCE(SUM(opening_cents), 0) FROM accounts)
                   + COALESCE(SUM(CASE WHEN kind = 'income' THEN amount_cents
                                       WHEN kind = 'expense' THEN -amount_cents END), 0)
                       AS balance_cents
            FROM transactions WHERE on_date <= ?
        """, (start, start, end)).fetchone()
        result = dict(row)
        result["net_cents"] = result["income_cents"] - result["expense_cents"]
        return result

    def category_totals(self, month, kind="expense"):
        start, end = _month_range(month)
        return self._list("""
            SELECT c.id AS category_id, c.name AS category_name, SUM(t.amount_cents) AS amount_cents
            FROM transactions AS t JOIN categories AS c ON c.id = t.category_id
            WHERE t.kind = ? AND t.on_date BETWEEN ? AND ?
            GROUP BY c.id ORDER BY amount_cents DESC, c.id
        """, (_kind(kind), start, end))

    def backup_to(self, path):
        destination = Path(path).expanduser().resolve()
        if isinstance(self.path, Path) and (
            destination == self.path.resolve()
            or (destination.exists() and self.path.exists() and destination.samefile(self.path))
        ):
            raise ValueError("Көшірмені басқа файлға сақтаңыз.")
        if any(Path(f"{destination}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
            raise ValueError("Көшірме файлы қазір басқа бағдарламада ашық.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, filename = tempfile.mkstemp(prefix=".qarjy-backup-", dir=destination.parent)
        os.close(fd)
        staged = Path(filename)
        try:
            target = sqlite3.connect(staged, isolation_level=None)
            try:
                self.conn.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Сақтық көшірмені тексеру сәтсіз аяқталды.")
                if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise ValueError("Сақтық көшірмедегі деректер байланысы бұзылған.")
                target.execute("PRAGMA journal_mode = DELETE")
            finally:
                target.close()
            staged.replace(destination)
        except (OSError, sqlite3.Error) as error:
            raise ValueError("Сақтық көшірмені жазу мүмкін болмады.") from error
        finally:
            staged.unlink(missing_ok=True)
        return destination

    def seed_demo(self):
        """Populate an untouched profile with repeatable classroom examples."""
        today = date.today()
        month = today.isoformat()[:7]

        def day(number):
            return today.replace(day=min(number, today.day)).isoformat()

        with self._write():
            seeded = self.conn.execute("SELECT 1 FROM app_meta WHERE key = 'demo_seeded'").fetchone()
            populated = self.conn.execute("""
                SELECT EXISTS (SELECT 1 FROM accounts) OR EXISTS (SELECT 1 FROM categories)
                       OR EXISTS (SELECT 1 FROM goals)
            """).fetchone()[0]
            if seeded or populated:
                return 0

            card = self._save("accounts", {"name": "Банк картасы", "kind": "bank", "opening_cents": 0})
            cash = self._save("accounts", {"name": "Қолма-қол", "kind": "cash", "opening_cents": 0})
            saving = self._save("accounts", {"name": "Жинақ шоты", "kind": "savings", "opening_cents": 0})
            categories = {}
            for key, name, kind in (
                ("food", "Азық-түлік", "expense"), ("transport", "Көлік", "expense"),
                ("cafe", "Кафе", "expense"), ("home", "Тұрғын үй", "expense"),
                ("other", "Басқа шығын", "expense"), ("salary", "Жалақы", "income"),
                ("other_income", "Басқа кіріс", "income"),
            ):
                categories[key] = self._save("categories", {"name": name, "kind": kind})

            examples = [
                ("income", 275_000, "salary", "Айлық жалақы", 1, card, None),
                ("expense", 74_500, "home", "Пәтерақы", 2, card, None),
                ("expense", 17_600, "food", "Апталық азық-түлік", 3, card, None),
                ("expense", 15_000, "food", "Дүкендегі сатып алу", 8, card, None),
                ("expense", 9_400, "food", "Супермаркет", 14, card, None),
                ("expense", 12_800, "transport", "Көлік картасын толтыру", 4, card, None),
                ("expense", 1_200, "transport", "Жол ақысы", 12, cash, None),
                ("expense", 5_900, "cafe", "Түскі ас", 6, card, None),
                ("expense", 2_100, "cafe", "Дәмхана", 11, cash, None),
                ("expense", 24_000, "other", "Оқу құралдары", 7, card, None),
                ("transfer", 15_000, None, "Қолма-қол ақша алу", 3, card, cash),
                ("transfer", 25_000, None, "Жинақ шотына аудару", 10, card, saving),
            ]
            for kind, amount, key, note, number, account_id, receiver in examples:
                self._save("transactions", {
                    "on_date": day(number), "kind": kind, "amount_cents": amount * 100,
                    "category_id": categories.get(key), "account_id": account_id,
                    "to_account_id": receiver, "note": note,
                })
            for key, limit in (("food", 60_000), ("transport", 25_000), ("cafe", 20_000)):
                self._save("budgets", {
                    "month": month, "category_id": categories[key], "limit_cents": limit * 100,
                })
            goal = self._save("goals", {
                "name": "Ноутбук", "target_cents": 180_000 * 100, "due_date": None,
            })
            self._save("contributions", {"goal_id": goal, "amount_cents": 25_000 * 100, "on_date": day(10)})
            self.conn.execute("INSERT INTO app_meta (key, value) VALUES ('demo_seeded', '1')")
            return len(examples)
