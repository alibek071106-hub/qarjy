import csv
import tempfile
import unittest
from pathlib import Path

from qarjy.assistant import SUGGESTIONS, answer
from qarjy.csvio import HEADERS, export_csv, export_csv_template, import_csv
from qarjy.store import Store


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.store = self._store("main.db")
        self.card, self.cash, self.food, self.salary = self._references(self.store)

    def _store(self, name):
        database = Store(self.directory / name)
        self.addCleanup(database.close)
        return database

    @staticmethod
    def _references(store):
        card = store.save_account({"name": "Банк картасы", "opening_cents": 12_500})
        cash = store.save_account({"name": "Қолма-қол"})
        food = store.save_category({"name": "Азық-түлік", "kind": "expense"})
        salary = store.save_category({"name": "Жалақы", "kind": "income"})
        return card, cash, food, salary

    def _expense(self, when="2026-11-10", amount=8_731):
        self.store.save_transaction({
            "kind": "expense", "on_date": when, "account_id": self.card,
            "category_id": self.food, "amount_cents": amount, "note": 'Нан, "сүт"\nЖеміс',
        })

    def _csv(self, *rows, header=HEADERS):
        path = self.directory / "transactions.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def test_assistant_budgets_and_localized_category_matching(self):
        self._expense()
        self.store.save_budget({"month": "2026-11", "category_id": self.food, "limit_cents": 8_000})
        self.assertIn("87,31 ₸", answer(self.store, SUGGESTIONS[0], "2026-11"))
        detail = answer(self.store, "Азық-түлікке қанша бюджет қалды?", "2026-11")
        self.assertIn("−7,31 ₸", detail)
        self.assertIn("Азық-түлік", detail)
        self.assertIn("−7,31 ₸", answer(self.store, "Азық-түлікке қанша қалды?", "2026-11"))
        self.assertIn("бюджет белгіленбеген", answer(self.store, "Бюджетте қанша қалды?", "2026-10"))
        self.assertIn("₸87.31", answer(self.store, "How much did I spend on groceries?", "2026-11"))
        self.assertIn("87,31 ₸", answer(self.store, "Сколько я потратил на продукты?", "2026-11"))

    def test_assistant_cross_year_comparison_and_explicit_month(self):
        self._expense("2026-01-20", 8_731)
        self._expense("2025-12-10", 5_000)
        result = answer(self.store, "Compare spending to last month", "2026-01")
        self.assertIn("2025-12", result)
        self.assertIn("₸37.31", result)
        self.assertIn("₸50.00", answer(self.store, "Spending for 2025-12", "2026-01"))
        self.assertIn("2025-12", answer(self.store, "Расходы в прошлом месяце", "2026-01"))
        self.assertIn("YYYY-MM", answer(self.store, "Spending in 2026-14", "2026-01"))

    def test_assistant_read_only_accounts_goals_and_active_schedules(self):
        goal = self.store.save_goal({"name": "Саяхат", "target_cents": 50_000})
        self.store.add_contribution(goal, 20_000, "2026-11-12")
        schedule = {
            "name": "Интернет", "next_date": "2026-12-04", "frequency": "monthly",
            "kind": "expense", "account_id": self.card, "category_id": self.food,
            "amount_cents": 4_321,
        }
        self.store.save_recurring(schedule)
        self.store.save_recurring({**schedule, "name": "Өшірілген", "active": False})
        self.assertIn("300,00 ₸", answer(self.store, "Саяхат жинақ мақсатым", "2026-11"))
        self.assertIn("₸125.00", answer(self.store, "What is my bank card account balance?", "2026-11"))
        self.assertIn("Қолма-қол", answer(self.store, "остатки по счетам", "2026-11"))
        recurring = answer(self.store, "Қайталанатын операциялар", "2026-11")
        self.assertIn("2026-12-04", recurring)
        self.assertNotIn("Өшірілген", recurring)
        self.assertEqual(self.store.list_transactions(), [])

    def test_assistant_unknown_topics_show_supported_examples(self):
        self.assertIn("recorded spending", answer(self.store, "What should I invest in?", "2026-11"))
        self.assertIn("көрсете аламын", answer(self.store, "", "2026-11"))

    def test_csv_roundtrip_preserves_utf8_notes_cents_and_transfer(self):
        self._expense()
        self.store.save_transaction({
            "kind": "income", "on_date": "2026-11-01", "account_id": self.card,
            "category_id": self.salary, "amount_cents": 101, "note": "Сыйақы",
        })
        self.store.save_transaction({
            "kind": "transfer", "on_date": "2026-11-13", "account_id": self.card,
            "to_account_id": self.cash, "amount_cents": 10_005, "note": "Аударым",
        })
        target = self.directory / "export.csv"
        self.assertEqual(export_csv(self.store, target), 3)
        self.assertTrue(target.read_bytes().startswith(b"\xef\xbb\xbf"))
        second = self._store("second.db")
        second.save_account({"name": "Different account"})
        bank, cash, food, _ = self._references(second)
        self.assertEqual(import_csv(second, target), 3)
        transfer, expense, income = second.list_transactions()
        self.assertEqual((transfer["account_id"], transfer["to_account_id"]), (bank, cash))
        self.assertIsNone(transfer["category_id"])
        self.assertEqual(transfer["amount_cents"], 10_005)
        self.assertEqual(expense["category_id"], food)
        self.assertEqual(expense["note"], 'Нан, "сүт"\nЖеміс')
        self.assertEqual(income["amount_cents"], 101)

    def test_csv_validates_all_rows_before_writing(self):
        good = ("2026-11-14", "expense", "22.80", "Банк картасы", "", "Азық-түлік", "Дүкен")
        for bad in (
            (*good[:3], "Missing Account", *good[4:]),
            (*good[:2], "1.000", *good[3:]),
            (*good[:2], "10000000000.00", *good[3:]),
            (*good[:-1], "a" * 601),
            ("2026-02-30", *good[1:]),
            ("2026-11-14", "transfer", "1", "Банк картасы", "Банк картасы", "", ""),
            ("2026-11-14", "income", "10", "Банк картасы", "", "Азық-түлік", ""),
            ("", "", ""),
        ):
            with self.subTest(row=bad):
                with self.assertRaisesRegex(ValueError, "CSV row 3"):
                    import_csv(self.store, self._csv(good, bad))
                self.assertEqual(self.store.list_transactions(), [])

    def test_csv_normalizes_headers_and_accepts_quoted_decimal_comma(self):
        path = self._csv(
            ("Банк картасы", "", "Азық-түлік", "2026-11-14", "Expense", "25,05", "Базар"),
            header=(" Account", "TO_ACCOUNT", "Category", "DATE ", "type", "Amount", "NOTE"),
        )
        self.assertEqual(import_csv(self.store, path), 1)
        self.assertEqual(self.store.list_transactions()[0]["amount_cents"], 2505)

    def test_csv_template_and_database_path_protection(self):
        path = self.directory / "template.csv"
        self.assertEqual(export_csv_template(path), 0)
        self.assertEqual(import_csv(self.store, path), 0)
        with self.assertRaises(ValueError):
            export_csv(self.store, self.store.path)
        self.assertEqual(len(self.store.list_accounts()), 2)


if __name__ == "__main__":
    unittest.main()
