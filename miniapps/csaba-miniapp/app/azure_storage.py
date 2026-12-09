"""Azure Table Storage implementation of the CloudBudget storage contract."""
from azure.core.exceptions import ResourceNotFoundError
from azure.data.tables import TableClient, UpdateMode
from azure.identity import ManagedIdentityCredential

from storage import Expense


class AzureTableStorage:
    PARTITION = "cloudbudget"

    def __init__(self, expenses: TableClient, budgets: TableClient):
        self.expense_table = expenses
        self.budget_table = budgets

    @classmethod
    def from_endpoint(
        cls, endpoint: str, expenses_table: str, budgets_table: str, *, client_id: str | None = None
    ):
        credential = ManagedIdentityCredential(client_id=client_id)
        return cls(
            TableClient(endpoint, expenses_table, credential=credential),
            TableClient(endpoint, budgets_table, credential=credential),
        )

    @staticmethod
    def _expense(entity):
        return Expense(
            id=entity["RowKey"], description=entity["Description"],
            cents=entity["Cents"], category=entity["Category"], date=entity["ExpenseDate"],
        )

    def expenses(self, month):
        entities = self.expense_table.query_entities(
            "PartitionKey eq @partition and Month eq @month",
            parameters={"partition": self.PARTITION, "month": month},
        )
        records = sorted((self._expense(entity) for entity in entities), key=lambda record: record.id)
        return sorted(records, key=lambda record: record.date, reverse=True)

    def _get_entity(self, table, row_key):
        try:
            return table.get_entity(self.PARTITION, row_key)
        except ResourceNotFoundError as error:
            if getattr(error, "error_code", None) in {"EntityNotFound", "ResourceNotFound"}:
                return None
            raise

    def get(self, expense_id):
        entity = self._get_entity(self.expense_table, expense_id)
        return self._expense(entity) if entity is not None else None

    def save(self, expense, *, new):
        entity = {
            "PartitionKey": self.PARTITION, "RowKey": expense.id,
            "Description": expense.description, "Cents": expense.cents,
            "Category": expense.category, "ExpenseDate": expense.date,
            "Month": expense.date[:7],
        }
        if new:
            self.expense_table.create_entity(entity)
        else:
            try:
                self.expense_table.update_entity(entity, mode=UpdateMode.REPLACE)
            except ResourceNotFoundError as error:
                if getattr(error, "error_code", None) in {"EntityNotFound", "ResourceNotFound"}:
                    return False
                raise
        return True

    def delete(self, expense_id):
        # The SDK treats deleting a missing row as success.
        if self._get_entity(self.expense_table, expense_id) is None:
            return False
        self.expense_table.delete_entity(self.PARTITION, expense_id)
        return True

    def budget(self, month):
        entity = self._get_entity(self.budget_table, month)
        return entity["Cents"] if entity is not None else None

    def set_budget(self, month, cents):
        self.budget_table.upsert_entity(
            {"PartitionKey": self.PARTITION, "RowKey": month, "Cents": cents},
            mode=UpdateMode.REPLACE,
        )
