from datetime import date
import os
from pathlib import Path
import re
from secrets import compare_digest, token_hex
from uuid import UUID, uuid4

from azure.core.exceptions import AzureError
from flask import abort, Flask, redirect, render_template, request, session, url_for

from azure_storage import AzureTableStorage

from storage import Expense, SQLiteStorage, Storage


CATEGORIES = {
    "Housing": "#34d399",
    "Food": "#60a5fa",
    "Transport": "#a78bfa",
    "Education": "#fbbf24",
    "Leisure": "#f472b6",
    "Health": "#22d3ee",
    "Other": "#94a3b8",
}


def money(cents):
    euros, remainder = divmod(abs(cents), 100)
    sign = "-" if cents < 0 else ""
    return f"{sign}€{euros:,}.{remainder:02d}"


def amount_input(cents):
    return money(cents).replace("€", "").replace(",", "")


def parse_amount(value, *, budget=False):
    if not re.fullmatch(r"[0-9]{1,7}(?:[.,][0-9]{1,2})?", value.strip()):
        raise ValueError("Enter a EUR amount with up to two decimal places, such as 12.50.")
    euros, _, fraction = value.strip().replace(",", ".").partition(".")
    cents = int(euros) * 100 + int(fraction.ljust(2, "0"))
    if not budget and cents == 0:
        raise ValueError("The expense amount must be greater than zero.")
    return cents


def valid_date(value):
    return bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)) and date.fromisoformat(value)


def create_app(config=None, *, storage: Storage | None = None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=Path(app.instance_path) / "cloudbudget.sqlite3",
        SEED_DEMO=os.getenv("CLOUDBUDGET_DEMO", "1") != "0",
        SECRET_KEY=os.getenv("CLOUDBUDGET_SECRET_KEY"),
        STORAGE_BACKEND=os.getenv("CLOUDBUDGET_STORAGE", "sqlite"),
        CONTAINER_APPS=bool(os.getenv("CONTAINER_APP_NAME")),
        AZURE_CLIENT_ID=os.getenv("AZURE_CLIENT_ID"),
        TABLE_ENDPOINT=os.getenv("CLOUDBUDGET_TABLE_ENDPOINT", ""),
        EXPENSES_TABLE=os.getenv("CLOUDBUDGET_EXPENSES_TABLE", "expenses"),
        BUDGETS_TABLE=os.getenv("CLOUDBUDGET_BUDGETS_TABLE", "budgets"),
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    backend = app.config["STORAGE_BACKEND"]
    if app.config["CONTAINER_APPS"] and backend != "azure":
        raise ValueError("Azure Container Apps requires CLOUDBUDGET_STORAGE=azure.")
    if backend not in {"sqlite", "azure"}:
        raise ValueError("CLOUDBUDGET_STORAGE must be sqlite or azure.")

    if backend == "azure":
        secret = app.config["SECRET_KEY"] or ""
        if len(secret.strip()) < 32 or secret.strip().startswith("@Microsoft.KeyVault("):
            raise ValueError("Azure storage requires a resolved CLOUDBUDGET_SECRET_KEY of at least 32 characters.")
        app.config["SESSION_COOKIE_SECURE"] = True
    else:
        app.config["SECRET_KEY"] = app.config["SECRET_KEY"] or token_hex(32)
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    if storage is None:
        if backend == "azure":
            endpoint = app.config["TABLE_ENDPOINT"]
            if not re.fullmatch(r"https://[a-z0-9]{3,24}[.]table[.]core[.]windows[.]net/?", endpoint):
                raise ValueError("CLOUDBUDGET_TABLE_ENDPOINT must be an HTTPS Azure Storage table endpoint.")
            expenses_table = app.config["EXPENSES_TABLE"]
            budgets_table = app.config["BUDGETS_TABLE"]
            for setting, name in (
                ("CLOUDBUDGET_EXPENSES_TABLE", expenses_table),
                ("CLOUDBUDGET_BUDGETS_TABLE", budgets_table),
            ):
                if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9]{2,62}", name):
                    raise ValueError(f"{setting} must be a valid Azure Storage table name.")
            if expenses_table.lower() == budgets_table.lower():
                raise ValueError("Use separate Azure Storage tables for expenses and budgets.")
            client_id = app.config["AZURE_CLIENT_ID"]
            if app.config["CONTAINER_APPS"] or client_id:
                try:
                    client_id = str(UUID(client_id or ""))
                except ValueError:
                    raise ValueError("AZURE_CLIENT_ID must be the managed identity client UUID.") from None
            storage = AzureTableStorage.from_endpoint(
                endpoint, expenses_table, budgets_table, client_id=client_id
            )
        else:
            Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
            storage = SQLiteStorage(app.config["DATABASE"], date.today() if app.config["SEED_DEMO"] else None)

    app.jinja_env.filters.update(money=money, amount_input=amount_input)

    @app.before_request
    def protect_forms():
        if request.method == "POST":
            expected = session.get("csrf_token", "")
            supplied = request.form.get("csrf_token", "").encode()
            if not expected or not compare_digest(expected.encode(), supplied):
                abort(400, description="This form expired. Return to the dashboard and try again.")

    @app.context_processor
    def shared_values():
        if "csrf_token" not in session:
            session["csrf_token"] = token_hex(32)
        return {"csrf_token": session["csrf_token"], "categories": CATEGORIES}

    def selection():
        month = request.args.get("month", date.today().isoformat()[:7])
        category = request.args.get("category", "")
        try:
            if not valid_date(month + "-01"):
                raise ValueError
        except ValueError:
            abort(400, description="Choose a valid month.")
        if category and category not in CATEGORIES:
            abort(400, description="Choose a category from the list.")
        return month, category

    def dashboard_url(month, category):
        return url_for("dashboard", month=month, category=category)

    @app.get("/")
    def dashboard():
        month, category = selection()
        expenses = storage.expenses(month)
        breakdown = {}
        for expense in expenses:
            breakdown[expense.category] = breakdown.get(expense.category, 0) + expense.cents
        breakdown = dict(sorted(breakdown.items(), key=lambda item: -item[1]))
        total = sum(breakdown.values())
        budget = storage.budget(month)
        visible = [expense for expense in expenses if not category or expense.category == category]
        return render_template(
            "dashboard.html", month=month, category=category, expenses=visible,
            total=total, budget=budget, breakdown=breakdown,
            month_label=date.fromisoformat(month + "-01").strftime("%B %Y"),
        )

    @app.route("/expenses/new", methods=["GET", "POST"])
    @app.route("/expenses/<expense_id>/edit", methods=["GET", "POST"])
    def expense_form(expense_id=None):
        month, category = selection()
        expense = storage.get(expense_id) if expense_id else None
        if expense_id and expense is None:
            abort(404, description="This expense could not be found.")
        today = date.today().isoformat()
        values = {
            "description": expense.description if expense else "",
            "amount": amount_input(expense.cents) if expense else "",
            "category": expense.category if expense else category,
            "date": expense.date if expense else (today if today.startswith(month) else month + "-01"),
        }
        errors = {}
        if request.method == "POST":
            values = {field: request.form.get(field, "").strip() for field in values}
            if not 1 <= len(values["description"]) <= 120:
                errors["description"] = "Enter a description between 1 and 120 characters."
            try:
                cents = parse_amount(values["amount"])
            except ValueError as error:
                errors["amount"] = str(error)
            if values["category"] not in CATEGORIES:
                errors["category"] = "Choose a category from the list."
            try:
                if not valid_date(values["date"]):
                    raise ValueError
            except ValueError:
                errors["date"] = "Enter a valid calendar date."
            if not errors:
                record = Expense(expense_id or uuid4().hex, values["description"], cents,
                                 values["category"], values["date"])
                if not storage.save(record, new=expense is None):
                    abort(404, description="This expense could not be found.")
                new_category = category if category == record.category else ""
                return redirect(dashboard_url(record.date[:7], new_category), code=303)
        return render_template(
            "form.html", title="Edit expense" if expense else "Add expense",
            values=values, errors=errors, back=dashboard_url(month, category),
        ), 422 if errors else 200

    @app.post("/expenses/<expense_id>/delete")
    def delete_expense(expense_id):
        month, category = selection()
        if not storage.delete(expense_id):
            abort(404, description="This expense could not be found.")
        return redirect(dashboard_url(month, category), code=303)

    @app.route("/budget", methods=["GET", "POST"])
    def budget_form():
        month, category = selection()
        budget = storage.budget(month)
        amount = amount_input(budget) if budget is not None else ""
        errors = {}
        if request.method == "POST":
            amount = request.form.get("amount", "").strip()
            try:
                cents = parse_amount(amount, budget=True)
            except ValueError as error:
                errors["amount"] = str(error)
            else:
                storage.set_budget(month, cents)
                return redirect(dashboard_url(month, category), code=303)
        return render_template(
            "form.html", title="Set monthly budget", budget_month=month,
            values={"amount": amount}, errors=errors, back=dashboard_url(month, category),
        ), 422 if errors else 200

    @app.errorhandler(AzureError)
    def storage_error(error):
        app.logger.error("Azure Table Storage request failed (%s).", type(error).__name__)
        return render_template(
            "error.html", error={
                "name": "Storage unavailable",
                "description": "CloudBudget could not reach its storage. Try again later.",
            },
        ), 503

    @app.errorhandler(400)
    @app.errorhandler(404)
    def show_error(error):
        return render_template("error.html", error=error), error.code

    return app
