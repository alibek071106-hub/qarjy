from pathlib import Path
import tempfile
import unittest

from qarjy.store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.database = Path(self.folder.name) / "qarjy.db"
        self.store = Store(self.database)
        self.addCleanup(self.store.close)
        self.wallet = self.store.save_account(
            {"name": "Әмиян", "kind": "cash", "opening_cents": 100_000}
        )
        self.bank = self.store.save_account(
            {"name": "Карта", "kind": "bank", "opening_cents": 300_000}
        )
        self.food = self.store.save_category({"name": "Азық-түлік", "kind": "expense"})
        self.salary = self.store.save_category({"name": "Жалақы", "kind": "income"})

    def expense(self, **overrides):
        return {
            "on_date": "2026-01-10",
            "kind": "expense",
            "amount_cents": 35_000,
            "account_id": self.wallet,
            "category_id": self.food,
            "note": "Дүкеннен азық-түлік",
            **overrides,
        }

    def test_balances_and_monthly_summary_include_transfer_on_both_accounts(self):
        self.store.save_transaction(self.expense())
        self.store.save_transaction(
            {
                "on_date": "2026-01-09",
                "kind": "income",
                "amount_cents": 500_000,
                "account_id": self.bank,
                "category_id": self.salary,
                "note": "Жалақы",
            }
        )
        transfer_id = self.store.save_transaction(
            {
                "on_date": "2026-01-10",
                "kind": "transfer",
                "amount_cents": 200_000,
                "account_id": self.bank,
                "to_account_id": self.wallet,
                "note": "Қолма-қол алу",
            }
        )

        balances = {row["id"]: row["balance_cents"] for row in self.store.list_accounts()}
        self.assertEqual(balances, {self.wallet: 265_000, self.bank: 600_000})
        summary = self.store.monthly_summary("2026-01")
        self.assertEqual(summary["income_cents"], 500_000)
        self.assertEqual(summary["expense_cents"], 35_000)
        self.assertEqual(summary["net_cents"], 465_000)
        self.assertEqual(summary["balance_cents"], 865_000)
        transfer = self.store.get_transaction(transfer_id)
        self.assertEqual(transfer["account_id"], self.bank)
        self.assertEqual(transfer["to_account_id"], self.wallet)
        self.assertIsNone(transfer["category_id"])

        self.store.delete_transaction(transfer_id)
        balances = {row["id"]: row["balance_cents"] for row in self.store.list_accounts()}
        self.assertEqual(balances, {self.wallet: 65_000, self.bank: 800_000})

    def test_editing_expense_updates_budget_and_category_totals(self):
        tx_id = self.store.save_transaction(self.expense())
        self.store.save_transaction(self.expense(on_date="2026-02-01", amount_cents=7500))
        budget_id = self.store.save_budget(
            {"month": "2026-01", "category_id": self.food, "limit_cents": 50_000}
        )
        budget, = self.store.list_budgets("2026-01")
        self.assertEqual(budget["id"], budget_id)
        self.assertEqual(budget["category_name"], "Азық-түлік")
        self.assertEqual(budget["spent_cents"], 35_000)
        self.assertEqual(budget["remaining_cents"], 15_000)

        self.assertEqual(
            self.store.save_transaction(self.expense(amount_cents=52_000), item_id=tx_id),
            tx_id,
        )
        budget, = self.store.list_budgets("2026-01")
        self.assertEqual(budget["spent_cents"], 52_000)
        self.assertEqual(budget["remaining_cents"], -2000)
        total, = self.store.category_totals("2026-01")
        self.assertEqual(total["category_id"], self.food)
        self.assertEqual(total["amount_cents"], 52_000)
        self.store.delete_budget(budget_id)
        self.assertEqual(self.store.list_budgets("2026-01"), [])

    def test_filters_find_a_single_joined_transaction(self):
        first = self.store.save_transaction(self.expense(on_date="2026-01-01", note="Базар"))
        self.store.save_transaction(self.expense(on_date="2026-01-31", note="Дүкен"))
        self.store.save_transaction(self.expense(on_date="2026-02-01", note="Базар"))
        matching, = self.store.list_transactions(
            kind="expense",
            account_id=self.wallet,
            category_id=self.food,
            start="2026-01-01",
            end="2026-01-31",
            search="Базар",
        )
        self.assertEqual(matching["id"], first)
        self.assertEqual(matching["account_name"], "Әмиян")
        self.assertEqual(matching["category_name"], "Азық-түлік")
        just_end, = self.store.list_transactions(start="2026-01-31", end="2026-01-31")
        self.assertEqual(just_end["on_date"], "2026-01-31")

    def test_rejects_invalid_transactions_and_referenced_deletions(self):
        invalid = [
            self.expense(amount_cents=-1),
            self.expense(amount_cents=True),
            self.expense(amount_cents=1.5),
            self.expense(on_date="2026-2-01"),
            self.expense(on_date="2026-02-30"),
            self.expense(category_id=self.salary),
            self.expense(account_id=99999),
            self.expense(kind="transfer", category_id=None, to_account_id=self.wallet),
        ]
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.store.save_transaction(row)
        self.assertEqual(self.store.list_transactions(), [])
        with self.assertRaises(ValueError):
            self.store.monthly_summary("2026-13")

        operation = self.store.save_transaction(self.expense())
        with self.assertRaises(ValueError):
            self.store.delete_account(self.wallet)
        with self.assertRaises(ValueError):
            self.store.delete_category(self.food)
        self.assertEqual(self.store.get_transaction(operation)["account_id"], self.wallet)

    def test_import_is_atomic(self):
        import_rows = [
            self.expense(note="Импортталған операция"),
            self.expense(amount_cents=0),
        ]
        with self.assertRaises(ValueError):
            self.store.import_transactions(import_rows)
        self.assertEqual(self.store.list_transactions(), [])
        self.store.import_transactions([import_rows[0]])
        row, = self.store.list_transactions()
        self.assertEqual(row["note"], "Импортталған операция")

    def test_savings_goal_tracks_positive_contributions(self):
        goal_id = self.store.save_goal(
            {"name": "Жол жүру", "target_cents": 20_000, "due_date": "2026-10-01"}
        )
        self.store.add_contribution(goal_id, 5_500, "2026-01-02")
        self.store.add_contribution(goal_id, 2_000, "2026-02-01")
        with self.assertRaises(ValueError):
            self.store.add_contribution(goal_id, -1, "2026-02-01")

        goal, = self.store.list_goals()
        self.assertEqual(goal["saved_cents"], 7_500)
        self.assertEqual(
            sum(row["amount_cents"] for row in self.store.list_contributions(goal_id)),
            7_500,
        )
        self.store.delete_goal(goal_id)
        self.assertEqual(self.store.list_goals(), [])

    def test_recurring_monthly_clamps_to_short_month_and_restores_anchor(self):
        template = self.expense()
        del template["on_date"]
        template.update(
            name="Тұрақты шығын", next_date="2026-01-31", frequency="monthly", active=True
        )
        self.store.save_recurring(template)
        self.assertEqual(self.store.apply_recurring("2026-03-31"), 3)
        self.assertEqual(self.store.apply_recurring("2026-03-31"), 0)
        self.assertEqual(
            sorted(row["on_date"] for row in self.store.list_transactions()),
            ["2026-01-31", "2026-02-28", "2026-03-31"],
        )
        remaining, = self.store.list_recurring()
        self.assertEqual(remaining["next_date"], "2026-04-30")

    def test_recurring_weekly_ignores_inactive_templates(self):
        values = self.expense()
        del values["on_date"]
        values.update(name="Апта сайын", next_date="2026-01-01", frequency="weekly")
        self.store.save_recurring(values)
        self.store.save_recurring({**values, "name": "Тоқтатылған", "active": False})

        self.assertEqual(self.store.apply_recurring("2026-01-14"), 2)
        self.assertEqual(
            sorted(row["on_date"] for row in self.store.list_transactions()),
            ["2026-01-01", "2026-01-08"],
        )

    def test_seed_demo_does_not_duplicate_data(self):
        demo = Store(self.database.with_name("demo.db"))
        try:
            self.assertEqual(demo.list_accounts(), [])
            demo.seed_demo()
            first = (demo.list_accounts(), demo.list_categories(), demo.list_transactions())
            self.assertTrue(all(first))
            demo.seed_demo()
            self.assertEqual(
                first, (demo.list_accounts(), demo.list_categories(), demo.list_transactions())
            )
        finally:
            demo.close()

    def test_backup_contains_transactions_and_does_not_change_live_store(self):
        self.store.save_transaction(self.expense())
        backup_file = self.database.with_name("backup.db")
        self.store.backup_to(backup_file)
        backed_up = Store(backup_file)
        try:
            self.assertEqual(backed_up.conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            saved, = backed_up.list_transactions()
            self.assertEqual(saved["amount_cents"], 35_000)
            self.assertEqual(saved["account_name"], "Әмиян")
        finally:
            backed_up.close()
        self.assertEqual(len(self.store.list_transactions()), 1)


if __name__ == "__main__":
    unittest.main()
