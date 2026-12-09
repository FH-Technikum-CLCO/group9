from datetime import date
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from app import create_app
from storage import SQLiteStorage


class CloudBudgetTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "test.sqlite3"
        self.config = {"TESTING": True, "DATABASE": self.database, "SEED_DEMO": False, "STORAGE_BACKEND": "sqlite"}
        self.client = create_app(self.config).test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["csrf_token"]

    def post(self, url, **data):
        return self.client.post(url, data={"csrf_token": self.token, **data})

    def add_expense(self, **overrides):
        data = {"description": "Campus lunch", "amount": "12,34", "category": "Food",
                "date": "2026-03-02", **overrides}
        return self.post("/expenses/new?month=2026-03", **data)

    def test_create_edit_move_and_delete(self):
        created = self.add_expense()
        self.assertEqual(created.status_code, 303)
        response = self.client.get(created.location)
        self.assertIn("Campus lunch", response.get_data(as_text=True))
        self.assertIn("€12.34", response.get_data(as_text=True))
        expense_id = SQLiteStorage(self.database).expenses("2026-03")[0].id
        edit_url = f"/expenses/{expense_id}/edit?month=2026-03"
        self.assertIn('value="12.34"', self.client.get(edit_url).get_data(as_text=True))
        edited = self.post(edit_url, description="Train ticket", amount="19.90",
                           category="Transport", date="2026-04-02")
        self.assertEqual(edited.status_code, 303)
        self.assertIn("month=2026-04", edited.location)
        store = SQLiteStorage(self.database)
        self.assertEqual(store.expenses("2026-03"), [])
        self.assertEqual(store.get(expense_id).cents, 1990)
        delete_url = f"/expenses/{expense_id}/delete?month=2026-04"
        self.assertEqual(self.post(delete_url).status_code, 303)
        self.assertEqual(self.post(delete_url).status_code, 404)
        self.assertEqual(store.expenses("2026-04"), [])

    def test_monthly_budget_and_category_filter(self):
        self.add_expense()
        self.add_expense(description="Bike repair", amount="30", category="Transport")
        self.add_expense(description="Other month", date="2026-04-01")
        self.assertEqual(self.post("/budget?month=2026-03", amount="40").status_code, 303)
        response = self.client.get("/?month=2026-03&category=Food").get_data(as_text=True)
        for expected in ["Campus lunch", "€42.34", "-€2.34", "Over budget", 'data-cents="3000"']:
            self.assertIn(expected, response)
        for excluded in ["Bike repair", "Other month"]:
            self.assertNotIn(excluded, response)
        self.assertIn("Not set", self.client.get("/?month=2026-04").get_data(as_text=True))
        self.assertEqual(self.post("/budget?month=2026-03", amount="0").status_code, 303)
        self.assertEqual(SQLiteStorage(self.database).budget("2026-03"), 0)

    def test_expense_validation(self):
        response = self.add_expense(description=" ", amount="1.001", category="Fake", date="2026-02-30")
        self.assertEqual(response.status_code, 422)
        for field in ["description", "amount", "category", "date"]:
            self.assertIn(f'id="{field}-error"', response.get_data(as_text=True))
        self.assertEqual(self.add_expense(amount="0").status_code, 422)
        self.assertEqual(SQLiteStorage(self.database).expenses("2026-03"), [])

    def test_budget_and_filter_validation(self):
        self.assertEqual(self.post("/budget?month=2026-03", amount="-9").status_code, 422)
        self.assertIsNone(SQLiteStorage(self.database).budget("2026-03"))
        self.assertEqual(self.client.get("/?month=2026-13").status_code, 400)
        self.assertEqual(self.client.get("/?category=Fake").status_code, 400)

    def test_form_token_required(self):
        page = self.client.get("/expenses/new").get_data(as_text=True)
        self.assertEqual(re.search(r'name="csrf_token" value="([^"]+)"', page)[1], self.token)
        response = self.client.post("/expenses/new")
        self.assertEqual(response.status_code, 400)
        self.assertIn("This form expired", response.get_data(as_text=True))

    def test_demo_seed_only_once(self):
        config = {**self.config, "SEED_DEMO": True}
        create_app(config)
        month = date.today().isoformat()[:7]
        store = SQLiteStorage(self.database)
        records = store.expenses(month)
        self.assertEqual(len(records), 6)
        for record in records:
            store.delete(record.id)
        create_app(config)
        self.assertEqual(store.expenses(month), [])
        self.assertEqual(store.budget(month), 95000)


if __name__ == "__main__":
    unittest.main()
