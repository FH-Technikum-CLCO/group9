from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import create_autospec, patch

from azure.core.exceptions import HttpResponseError, ResourceNotFoundError
from azure.data.tables import TableClient, UpdateMode

from app import create_app
from azure_storage import AzureTableStorage
from storage import Expense


def missing(code="EntityNotFound"):
    error = ResourceNotFoundError(message=code)
    error.error_code = code
    return error


class AzureTableStorageTests(unittest.TestCase):
    def setUp(self):
        self.expenses = create_autospec(TableClient, instance=True)
        self.budgets = create_autospec(TableClient, instance=True)
        self.storage = AzureTableStorage(self.expenses, self.budgets)
        self.entity = {
            "PartitionKey": "cloudbudget", "RowKey": "expense-1",
            "Description": "Campus lunch", "Cents": 1234, "Category": "Food",
            "ExpenseDate": "2026-03-02", "Month": "2026-03",
        }
        self.expense = Expense("expense-1", "Campus lunch", 1234, "Food", "2026-03-02")

    def test_clients_use_same_managed_identity(self):
        with patch("azure_storage.ManagedIdentityCredential") as credential, patch(
            "azure_storage.TableClient", side_effect=[self.expenses, self.budgets]
        ) as client:
            endpoint = "https://cloudbudget.table.core.windows.net"
            storage = AzureTableStorage.from_endpoint(endpoint, "expenseTable", "budgetTable")
            credential.assert_called_once_with(client_id=None)
            self.assertEqual(client.call_count, 2)
            client.assert_any_call(endpoint, "expenseTable", credential=credential.return_value)
            client.assert_any_call(endpoint, "budgetTable", credential=credential.return_value)
            self.assertIs(storage.expense_table, self.expenses)
            self.assertIs(storage.budget_table, self.budgets)

    def test_user_assigned_client_id_reaches_managed_identity_credential(self):
        client_id = "12345678-1234-1234-1234-123456789abc"
        with patch("azure_storage.ManagedIdentityCredential") as credential, patch("azure_storage.TableClient"):
            AzureTableStorage.from_endpoint(
                "https://cloudbudget.table.core.windows.net", "expenses", "budgets", client_id=client_id
            )
        credential.assert_called_once_with(client_id=client_id)

    def test_query_is_parameterized_and_order_matches_sqlite(self):
        self.expenses.query_entities.return_value = iter([
            {**self.entity, "RowKey": "expense-3", "ExpenseDate": "2026-03-01"},
            {**self.entity, "RowKey": "expense-2"},
            self.entity,
        ])
        result = self.storage.expenses("2026-03")
        self.assertEqual([expense.id for expense in result], ["expense-1", "expense-2", "expense-3"])
        self.assertEqual(result[0], self.expense)
        self.expenses.query_entities.assert_called_once_with(
            "PartitionKey eq @partition and Month eq @month",
            parameters={"partition": "cloudbudget", "month": "2026-03"},
        )

    def test_create_and_update_across_months(self):
        self.assertTrue(self.storage.save(self.expense, new=True))
        self.expenses.create_entity.assert_called_once_with(self.entity)
        moved = Expense("expense-1", "Campus lunch", 1299, "Food", "2026-04-02")
        self.assertTrue(self.storage.save(moved, new=False))
        self.expenses.update_entity.assert_called_once_with(
            {**self.entity, "Cents": 1299, "ExpenseDate": "2026-04-02", "Month": "2026-04"},
            mode=UpdateMode.REPLACE,
        )
        self.expenses.update_entity.side_effect = missing()
        self.assertFalse(self.storage.save(moved, new=False))

    def test_get_and_delete_existing_or_missing_expense(self):
        self.expenses.get_entity.return_value = self.entity
        self.assertEqual(self.storage.get("expense-1"), self.expense)
        self.assertTrue(self.storage.delete("expense-1"))
        self.expenses.delete_entity.assert_called_once_with("cloudbudget", "expense-1")
        self.expenses.get_entity.side_effect = missing()
        self.assertIsNone(self.storage.get("expense-1"))
        self.assertFalse(self.storage.delete("expense-1"))
        self.expenses.delete_entity.assert_called_once()

    def test_budget_distinguishes_unset_from_zero(self):
        self.budgets.get_entity.return_value = {"Cents": 0}
        self.assertEqual(self.storage.budget("2026-03"), 0)
        self.budgets.get_entity.assert_called_once_with("cloudbudget", "2026-03")
        self.budgets.get_entity.side_effect = missing("ResourceNotFound")
        self.assertIsNone(self.storage.budget("2026-03"))
        self.storage.set_budget("2026-03", 95000)
        self.budgets.upsert_entity.assert_called_once_with(
            {"PartitionKey": "cloudbudget", "RowKey": "2026-03", "Cents": 95000},
            mode=UpdateMode.REPLACE,
        )

    def test_missing_table_is_a_failure(self):
        self.budgets.get_entity.side_effect = missing("TableNotFound")
        with self.assertRaises(ResourceNotFoundError):
            self.storage.budget("2026-03")
        self.expenses.update_entity.side_effect = missing("TableNotFound")
        with self.assertRaises(ResourceNotFoundError):
            self.storage.save(self.expense, new=False)


class AzureAppConfigurationTests(unittest.TestCase):
    def test_azure_environment_selects_managed_storage_and_reports_errors(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "unexpected.sqlite3"
            backend = create_autospec(AzureTableStorage, instance=True)
            backend.expenses.side_effect = HttpResponseError(message="Authorization failed")
            environment = {
                "CONTAINER_APP_NAME": "cloudbudget-test",
                "AZURE_CLIENT_ID": "12345678-1234-1234-1234-123456789abc",
                "CLOUDBUDGET_STORAGE": "azure", "CLOUDBUDGET_SECRET_KEY": "test-key-" * 4,
                "CLOUDBUDGET_TABLE_ENDPOINT": "https://cloudbudget.table.core.windows.net/",
                "CLOUDBUDGET_EXPENSES_TABLE": "myExpenses", "CLOUDBUDGET_BUDGETS_TABLE": "myBudgets",
            }
            with patch.dict("os.environ", environment), patch(
                "app.AzureTableStorage.from_endpoint", return_value=backend
            ) as factory:
                app = create_app({"TESTING": True, "DATABASE": database})
            factory.assert_called_once_with(
                environment["CLOUDBUDGET_TABLE_ENDPOINT"], "myExpenses", "myBudgets",
                client_id=environment["AZURE_CLIENT_ID"],
            )
            with self.assertLogs(app.logger, "ERROR"):
                response = app.test_client().get("/?month=2026-03")
            self.assertEqual(response.status_code, 503)
            self.assertIn(b"Storage unavailable", response.data)
            self.assertIn("Secure", response.headers["Set-Cookie"])
            self.assertFalse(database.exists())
            backend.save.assert_not_called()

    def test_azure_requires_a_resolved_secret_and_endpoint(self):
        config = {"TESTING": True, "STORAGE_BACKEND": "azure", "TABLE_ENDPOINT": ""}
        for secret in (None, "short", "@Microsoft.KeyVault(SecretUri=https://example.vault.azure.net/secrets/flask)"):
            with self.subTest(secret=secret), self.assertRaisesRegex(ValueError, "resolved CLOUDBUDGET_SECRET_KEY"):
                create_app({**config, "SECRET_KEY": secret})
        with self.assertRaisesRegex(ValueError, "CLOUDBUDGET_TABLE_ENDPOINT"):
            create_app({**config, "SECRET_KEY": "test-key-" * 4})

    def test_container_apps_rejects_missing_or_sqlite_storage_selection(self):
        for backend in (None, "sqlite"):
            environment = {"CONTAINER_APP_NAME": "cloudbudget-test"}
            if backend is not None:
                environment["CLOUDBUDGET_STORAGE"] = backend
            with self.subTest(backend=backend), patch.dict("os.environ", environment, clear=True):
                with self.assertRaisesRegex(ValueError, "requires CLOUDBUDGET_STORAGE=azure"):
                    create_app({"TESTING": True})

    def test_azure_rejects_invalid_or_duplicate_tables(self):
        config = {
            "TESTING": True, "STORAGE_BACKEND": "azure", "SECRET_KEY": "test-key-" * 4,
            "TABLE_ENDPOINT": "https://cloudbudget.table.core.windows.net",
            "BUDGETS_TABLE": "Budgets",
        }
        for table, message in (("", "CLOUDBUDGET_EXPENSES_TABLE"),
                               ("bad-name", "CLOUDBUDGET_EXPENSES_TABLE"),
                               ("budgets", "separate Azure Storage tables")):
            with self.subTest(table=table), self.assertRaisesRegex(ValueError, message):
                create_app({**config, "EXPENSES_TABLE": table})

    def test_container_apps_requires_a_valid_managed_identity_client_id(self):
        config = {
            "TESTING": True, "CONTAINER_APPS": True, "STORAGE_BACKEND": "azure",
            "SECRET_KEY": "test-key-" * 4, "TABLE_ENDPOINT": "https://cloudbudget.table.core.windows.net",
        }
        for client_id in (None, "invalid"):
            with self.subTest(client_id=client_id), self.assertRaisesRegex(ValueError, "AZURE_CLIENT_ID"):
                create_app({**config, "AZURE_CLIENT_ID": client_id})

    def test_unknown_backend_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "CLOUDBUDGET_STORAGE"):
            create_app({"TESTING": True, "STORAGE_BACKEND": "unknown"})
