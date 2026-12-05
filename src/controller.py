import pandas as pd
import matplotlib.pyplot as plt
from tkinter import filedialog
from data import ExpenseModel
from budget import BudgetManager, TOTAL
from recurring import RecurringManager
import importer
from report import MonthlyReport, save_pdf
from datetime import datetime, date
import sqlite3

class ExpenseTrackerController:
    def __init__(self):
        self.model = ExpenseModel()
        self.budget = BudgetManager(self.model.conn)  # new: monthly budgets
        self.recurring = RecurringManager(self.model.conn)  # new: fixed monthly costs
        self.merchant_rules = importer.MerchantRules(self.model.conn)  # new: learned categories
        self.report = MonthlyReport(self.model.conn)  # new: monthly report
        
    def validate_date(self, date_str):
        """
        Validate and normalize the date format to '%Y-%m-%d'.
        
        Args:
        - date_str (str): Date string in format '%Y-%m-%d'.
        
        Returns:
        - str: Validated date string in format '%Y-%m-%d'.
        
        Raises:
        - ValueError: If date format is not valid.
        """
        if not date_str:
            return datetime.today().date().strftime("%Y-%m-%d")  # Default to today's date if empty

        # The GUI and the stored data both use YYYY-MM-DD, so validate that format
        try:
            return datetime.strptime(date_str, '%Y-%m-%d').date().strftime("%Y-%m-%d")
        except ValueError:
            raise ValueError("날짜 형식이 올바르지 않습니다. YYYY-MM-DD 형식으로 입력하세요.")

    def _validate_expense(self, amount, category, date_str):
        """Shared checks for adding and editing. Returns (amount, date)."""
        if not (amount and category and date_str):
            raise ValueError("메모를 제외한 모든 항목을 입력하세요.")
        amount = float(amount)
        if amount <= 0:
            raise ValueError("금액은 0보다 커야 합니다.")
        return amount, self.validate_date(date_str)

    def get_expense(self, expense_id):
        return self.model.get_expense(expense_id)

    def update_expense(self, expense_id, amount, category, date_str, description):
        amount, date = self._validate_expense(amount, category, date_str)
        self.model.update_expense(expense_id, amount, category, date, description)

    def delete_expense(self, expense_id):
        self.model.delete_expense(expense_id)

    def add_expense(self, amount, category, date_str, description):
        """
        Add an expense to the model after validating inputs and date format.
        
        Args:
        - amount (str or float): Amount of the expense.
        - category (str): Category of the expense.
        - date_str (str): Date of the expense in format '%Y-%m-%d'.
        - description (str): Description of the expense.
        
        Raises:
        - ValueError: If any required field is missing or if amount is not numeric.
        - Exception: For any unexpected errors during the addition of expense.
        """
        try:
            # Validate inputs
            if not (amount and category and date_str):
                raise ValueError("메모를 제외한 모든 항목을 입력하세요.")

            # Convert amount to float (if it's not already)
            amount = float(amount)
            if amount <= 0:
                raise ValueError("금액은 0보다 커야 합니다.")

            # Validate and normalize date format
            date = self.validate_date(date_str)

            # Add expense to model
            self.model.add_expense(amount, category, date, description)

        except ValueError as ve:
            print(f"Error adding expense: {ve}")
            raise  # Re-raise the ValueError to propagate it to the caller (e.g., the GUI)

        except Exception as e:
            print(f"Error adding expense: {e}")
            raise Exception("지출을 추가하는 중 알 수 없는 오류가 발생했습니다.")


        
    def get_expenses(self):
        try:
            return self.model.get_expenses()
        except Exception as e:
            print(f"Error getting expenses: {e}")
            return []
        
    def get_expenses_charts(self):
        try:
            return self.model.get_expenses_charts()
        except Exception as e:
            print(f"Error getting expenses: {e}")
            return []

    def get_categories(self):
        try:
            return self.model.get_categories()
        except Exception as e:
            print(f"Error getting categories: {e}")
            return []

    def add_category(self, category):
        try:
            self.model.add_category(category)
        except Exception as e:
            print(f"Error adding category: {e}")

    def remove_category(self, category):
        try:
            self.model.remove_category(category)
        except Exception as e:
            print(f"Error removing category: {e}")
            
    def load_expenses(self):
        try:
            return self.model.get_expenses()
        except Exception as e:
            print(f"Error loading expenses: {e}")
            return []

    def filter_expenses(self, category, start_date, end_date, min_amount, max_amount):
        try:
            # Each row is (id, amount, category, date, description)
            AMOUNT, CATEGORY, DATE = 1, 2, 3
            expenses = self.model.get_expenses()

            # Filter by category
            if category and category != 'All':
                expenses = [expense for expense in expenses if expense[CATEGORY] == category]

            # Filter by date range
            if start_date:
                start_date = datetime.strptime(start_date, '%Y-%m-%d')
                expenses = [expense for expense in expenses if datetime.strptime(expense[DATE], '%Y-%m-%d') >= start_date]

            if end_date:
                end_date = datetime.strptime(end_date, '%Y-%m-%d')
                expenses = [expense for expense in expenses if datetime.strptime(expense[DATE], '%Y-%m-%d') <= end_date]

            # Filter by amount range
            if min_amount:
                expenses = [expense for expense in expenses if expense[AMOUNT] >= float(min_amount)]

            if max_amount:
                expenses = [expense for expense in expenses if expense[AMOUNT] <= float(max_amount)]

            return expenses
        except Exception as e:
            print(f"Error filtering expenses: {e}")
            return []

    def plot_expense_distribution(self):
        try:
            return self.model.plot_expense_distribution()
        except Exception as e:
            print(f"Error plotting expense distribution: {e}")

    def plot_monthly_expenses(self):
        try:
            return self.model.plot_monthly_expenses()
        except Exception as e:
            print(f"Error plotting monthly expenses: {e}")

    # ---------- incomes ----------
    def add_income(self, amount, source, date_str, description):
        amount, date = self._validate_expense(amount, source, date_str)  # same rules as expenses
        self.model.add_income(amount, source, date, description)

    def get_incomes(self):
        return self.model.get_incomes()

    def delete_income(self, income_id):
        self.model.delete_income(income_id)

    def get_month_summary(self, year_month=None):
        """(income, expense, balance) for a month; defaults to the current month."""
        year_month = year_month or datetime.today().strftime("%Y-%m")
        income, expense = self.model.get_month_totals(year_month)
        return income, expense, income - expense

    # ---------- budgets ----------
    def set_budget(self, category, amount):
        """category=None means the whole-month budget."""
        amount = float(amount)
        if amount <= 0:
            raise ValueError("예산은 0보다 커야 합니다.")
        self.budget.set_budget(category or TOTAL, amount)

    def delete_budget(self, category):
        self.budget.delete_budget(category or TOTAL)

    def get_budget_status(self):
        return self.budget.status()

    def get_budget_alerts(self):
        return self.budget.alerts()

    def get_daily_allowance(self):
        # fixed costs that have not been paid yet this month are set aside first
        daily = self.budget.daily_allowance(reserved=self.recurring.reserved_amount())
        if daily is not None:
            daily["reserved"] = self.recurring.reserved_amount()
        return daily

    # ---------- fixed monthly costs ----------
    def add_recurring(self, name, amount, category, day, record_this_month=False):
        if not name:
            raise ValueError("고정지출 이름을 입력하세요.")
        if not category:
            raise ValueError("카테고리를 선택하세요.")
        amount = float(amount)
        if amount <= 0:
            raise ValueError("금액은 0보다 커야 합니다.")
        if not 1 <= int(day) <= 31:
            raise ValueError("날짜는 1일부터 31일 사이여야 합니다.")
        self.recurring.add(name, amount, category, int(day), record_this_month)

    def delete_recurring(self, item_id):
        self.recurring.delete(item_id)

    def apply_recurring(self):
        return self.recurring.apply()

    def get_recurring_status(self):
        return self.recurring.status()

    def get_upcoming_recurring(self, within=3):
        return self.recurring.upcoming(within=within)

    # ---------- monthly report ----------
    def get_report_months(self):
        months = self.report.months()
        this_month = datetime.today().strftime("%Y-%m")
        return months if this_month in months else [this_month] + months

    def build_report(self, year_month):
        return self.report.build(year_month)

    def save_report_pdf(self, year_month, path):
        save_pdf(self.report.build(year_month), path)

    # ---------- bank / card statement import ----------
    def read_statement(self, path, password=None):
        """Parse a statement file; raises importer.PasswordRequired for locked Excel files."""
        return importer.read_statement(path, password, learned=self.merchant_rules.get())

    def _exists(self, table, amount, day, name):
        cursor = self.model.cursor
        cursor.execute(f'SELECT 1 FROM {table} WHERE amount=? AND date=? AND description=?', (amount, day, name))
        return cursor.fetchone() is not None

    def save_statement(self, items, changed_merchants=()):
        """Save the checked items, skipping ones already recorded. Returns (saved, skipped)."""
        saved = skipped = 0
        for item in items:
            table = "expenses" if item["kind"] == "지출" else "incomes"
            if self._exists(table, item["amount"], item["date"], item["name"]):
                skipped += 1
                continue
            if item["kind"] == "지출":
                self.model.add_expense(item["amount"], item["category"], item["date"], item["name"])
                if item["category"] not in self.get_categories():
                    self.add_category(item["category"])
            else:
                self.model.add_income(item["amount"], item["category"], item["date"], item["name"])
            saved += 1
        # remember categories the user corrected, for next time
        for merchant, category in changed_merchants:
            self.merchant_rules.learn(merchant, category)
        return saved, skipped

    def export_to_csv(self, file_path):
        try:
            return self.model.export_to_csv(file_path)
        except Exception as e:
            print(f"Error exporting to CSV: {e}")

    def export_to_pdf(self, file_path):
        try:
            return self.model.export_to_pdf(file_path)
        except Exception as e:
            print(f"Error exporting to PDF: {e}")

    def export_to_sqlite(self, file_path):
        try:
            return self.model.export_to_sqlite(file_path)
        except Exception as e:
            print(f"Error exporting to SQLite: {e}")
