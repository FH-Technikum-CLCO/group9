"""Storage contract and local SQLite implementation."""
from contextlib import contextmanager
from dataclasses import dataclass
import sqlite3
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class Expense:
    id: str
    description: str
    cents: int
    category: str
    date: str


class Storage(Protocol):
    def expenses(self, month: str) -> list[Expense]: ...
    def get(self, expense_id: str) -> Expense | None: ...
    def save(self, expense: Expense, *, new: bool) -> bool: ...
    def delete(self, expense_id: str) -> bool: ...
    def budget(self, month: str) -> int | None: ...
    def set_budget(self, month: str, cents: int) -> None: ...


class SQLiteStorage:
    def __init__(self, path, demo_date=None):
        self.path = path
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS expenses (
                    id TEXT PRIMARY KEY, description TEXT NOT NULL,
                    cents INTEGER NOT NULL CHECK (cents > 0),
                    category TEXT NOT NULL, date TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS expenses_date ON expenses(date);
                CREATE TABLE IF NOT EXISTS budgets (
                    month TEXT PRIMARY KEY, cents INTEGER NOT NULL CHECK (cents >= 0)
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY);
            """)
            if demo_date and db.execute(
                "INSERT OR IGNORE INTO settings VALUES ('demo_loaded')"
            ).rowcount:
                self.seed(db, demo_date)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def seed(self, db, today):
        samples = [
            ("Apartment share", 48500, "Housing", 1),
            ("Weekly groceries", 6425, "Food", 3),
            ("Metro pass", 3360, "Transport", 4),
            ("Data science handbook", 4290, "Education", 6),
            ("Cinema tickets", 2400, "Leisure", 8),
            ("Coffee with friends", 1240, "Food", 10),
        ]
        rows = [
            (uuid4().hex, description, cents, category,
             today.replace(day=min(day, today.day)).isoformat())
            for description, cents, category, day in samples
        ]
        db.executemany("INSERT INTO expenses VALUES (?, ?, ?, ?, ?)", rows)
        db.execute("INSERT OR IGNORE INTO budgets VALUES (?, ?)", (today.isoformat()[:7], 95000))

    def expenses(self, month):
        with self.connection() as db:
            return [Expense(**row) for row in db.execute(
                "SELECT * FROM expenses WHERE date BETWEEN ? AND ? ORDER BY date DESC, id",
                (month + "-01", month + "-31"),
            )]

    def get(self, expense_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            return Expense(**row) if row else None

    def save(self, expense, *, new):
        fields = (expense.description, expense.cents, expense.category, expense.date, expense.id)
        with self.connection() as db:
            if new:
                db.execute("INSERT INTO expenses (description, cents, category, date, id) VALUES (?, ?, ?, ?, ?)", fields)
                return True
            return bool(db.execute(
                "UPDATE expenses SET description=?, cents=?, category=?, date=? WHERE id=?", fields
            ).rowcount)

    def delete(self, expense_id):
        with self.connection() as db:
            return bool(db.execute("DELETE FROM expenses WHERE id=?", (expense_id,)).rowcount)

    def budget(self, month):
        with self.connection() as db:
            row = db.execute("SELECT cents FROM budgets WHERE month=?", (month,)).fetchone()
            return row["cents"] if row else None

    def set_budget(self, month, cents):
        with self.connection() as db:
            db.execute(
                "INSERT INTO budgets VALUES (?, ?) ON CONFLICT(month) DO UPDATE SET cents=excluded.cents",
                (month, cents),
            )
