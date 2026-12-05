import sqlite3
import os
import shutil
import tempfile
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.backends.backend_pdf
from tkinter import filedialog
from locale_kr import CATEGORY_KR

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
USER_DB = os.path.join(DATA_DIR, 'my_ledger.db')      # personal data, never committed (.gitignore)
SAMPLE_DB = os.path.join(DATA_DIR, 'sample.db')       # 3 months of made-up data for demos
LEGACY_DB = os.path.join(DATA_DIR, 'expenses.db')     # file name used by the original project

DB_FILE = USER_DB


def prepare_user_db():
    """On first run, carry over data from the original expenses.db if it is there."""
    if not os.path.exists(USER_DB) and os.path.exists(LEGACY_DB):
        shutil.copyfile(LEGACY_DB, USER_DB)


def use_sample_db():
    """Open a temporary copy of the sample data, so demos never change sample.db itself."""
    global DB_FILE
    handle, path = tempfile.mkstemp(suffix='.db')
    os.close(handle)
    shutil.copyfile(SAMPLE_DB, path)
    DB_FILE = path


class ExpenseModel:
    def __init__(self):
        try:
            self.conn = sqlite3.connect(DB_FILE)
            self.cursor = self.conn.cursor()
            self.create_tables_if_not_exist()
            self.translate_categories_to_korean()
        except sqlite3.Error as e:
            print(f"Error connecting to SQLite database: {e}")

    def create_tables_if_not_exist(self):
        try:
            self.cursor.execute('''CREATE TABLE IF NOT EXISTS expenses (
                                    id INTEGER PRIMARY KEY,
                                    amount REAL,
                                    category TEXT,
                                    date TEXT,
                                    description TEXT)''')

            self.cursor.execute('''CREATE TABLE IF NOT EXISTS categories (
                                    id INTEGER PRIMARY KEY,
                                    name TEXT UNIQUE)''')

            # New: income records (allowance, part-time job, scholarship, ...)
            self.cursor.execute('''CREATE TABLE IF NOT EXISTS incomes (
                                    id INTEGER PRIMARY KEY,
                                    amount REAL,
                                    source TEXT,
                                    date TEXT,
                                    description TEXT)''')
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"Error creating tables: {e}")

    def translate_categories_to_korean(self):
        """Rename the original English categories to Korean in both tables (runs once)."""
        try:
            for eng, kor in CATEGORY_KR.items():
                self.cursor.execute('SELECT 1 FROM categories WHERE name=?', (kor,))
                if self.cursor.fetchone():
                    self.cursor.execute('DELETE FROM categories WHERE name=?', (eng,))
                else:
                    self.cursor.execute('UPDATE categories SET name=? WHERE name=?', (kor, eng))
                self.cursor.execute('UPDATE expenses SET category=? WHERE category=?', (kor, eng))
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"Error translating categories: {e}")

    def add_expense(self, amount, category, date, description):
        try:
            self.cursor.execute('INSERT INTO expenses (amount, category, date, description) VALUES (?, ?, ?, ?)',
                                (amount, category, date, description))
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"Error adding expense: {e}")

    def get_expenses(self):
        try:
            # id is needed so the GUI can edit or delete a specific row
            self.cursor.execute('SELECT id, amount, category, date, description FROM expenses ORDER BY date, id')
            return self.cursor.fetchall()
        except sqlite3.Error as e:
            print(f"Error fetching expenses: {e}")
            return []

    def get_expense(self, expense_id):
        self.cursor.execute('SELECT id, amount, category, date, description FROM expenses WHERE id=?', (expense_id,))
        return self.cursor.fetchone()

    def update_expense(self, expense_id, amount, category, date, description):
        self.cursor.execute('UPDATE expenses SET amount=?, category=?, date=?, description=? WHERE id=?',
                            (amount, category, date, description, expense_id))
        self.conn.commit()

    def delete_expense(self, expense_id):
        self.cursor.execute('DELETE FROM expenses WHERE id=?', (expense_id,))
        self.conn.commit()
        
    def get_expenses_charts(self):
        try:
            self.cursor.execute('SELECT * FROM expenses')
            return self.cursor.fetchall()
        except sqlite3.Error as e:
            print(f"Error fetching expenses: {e}")
            return []

    def add_category(self, category):
        try:
            self.cursor.execute('INSERT INTO categories (name) VALUES (?)', (category,))
            self.conn.commit()
        except sqlite3.IntegrityError:
            print(f"Category '{category}' already exists.")
        except sqlite3.Error as e:
            print(f"Error adding category: {e}")

    def remove_category(self, category):
        try:
            self.cursor.execute('DELETE FROM categories WHERE name=?', (category,))
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"Error removing category: {e}")

    def get_categories(self):
        try:
            self.cursor.execute('SELECT name FROM categories')
            return [row[0] for row in self.cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"Error fetching categories: {e}")
            return []

    def export_to_csv(self, file_path):
        try:
            self.cursor.execute('SELECT * FROM expenses')
            rows = self.cursor.fetchall()

            df = pd.DataFrame(rows, columns=['번호', '금액', '카테고리', '날짜', '메모'])
            df.to_csv(file_path, index=False, encoding='utf-8-sig')  # utf-8-sig so Excel shows Korean
            print(f"Data exported to {file_path} successfully.")
        except sqlite3.Error as e:
            print(f"Error exporting to CSV: {e}")

    def export_to_pdf(self, file_path):
        try:
            self.cursor.execute('SELECT * FROM expenses')
            rows = self.cursor.fetchall()

            df = pd.DataFrame(rows, columns=['번호', '금액', '카테고리', '날짜', '메모'])
            df['금액'] = df['금액'].apply(lambda a: f"{int(round(a)):,}원")

            fig = plt.figure(figsize=(10, 8))
            ax = fig.add_subplot(111)
            ax.axis('off')
            table = ax.table(cellText=df.values, colLabels=df.columns, cellLoc='center', loc='center')

            pdf = matplotlib.backends.backend_pdf.PdfPages(file_path)
            pdf.savefig(fig)
            pdf.close()
            print(f"Data exported to {file_path} successfully.")
        except sqlite3.Error as e:
            print(f"Error exporting to PDF: {e}")

    def export_to_sqlite(self, file_path):
        try:
            conn_export = sqlite3.connect(file_path)
            cursor_export = conn_export.cursor()
            
            self.cursor.execute('SELECT amount, category, date, description FROM expenses')
            rows = self.cursor.fetchall()

            cursor_export.execute('''CREATE TABLE IF NOT EXISTS expenses (
                                    id INTEGER PRIMARY KEY,
                                    amount REAL,
                                    category TEXT,
                                    date TEXT,
                                    description TEXT)''')

            cursor_export.executemany('INSERT INTO expenses (amount, category, date, description) VALUES (?, ?, ?, ?)', rows)
            conn_export.commit()
            conn_export.close()
            print(f"Data exported to {file_path} successfully.")
        except sqlite3.Error as e:
            print(f"Error exporting to SQLite: {e}")

    # ---------- incomes ----------
    def add_income(self, amount, source, date, description):
        self.cursor.execute('INSERT INTO incomes (amount, source, date, description) VALUES (?, ?, ?, ?)',
                            (amount, source, date, description))
        self.conn.commit()

    def get_incomes(self):
        self.cursor.execute('SELECT id, amount, source, date, description FROM incomes ORDER BY date, id')
        return self.cursor.fetchall()

    def delete_income(self, income_id):
        self.cursor.execute('DELETE FROM incomes WHERE id=?', (income_id,))
        self.conn.commit()

    def get_month_totals(self, year_month):
        """Total income and expense for one month, e.g. year_month='2026-12'."""
        like = f"{year_month}-%"
        self.cursor.execute('SELECT COALESCE(SUM(amount), 0) FROM incomes WHERE date LIKE ?', (like,))
        income = self.cursor.fetchone()[0]
        self.cursor.execute('SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE date LIKE ?', (like,))
        expense = self.cursor.fetchone()[0]
        return income, expense

    def close_connection(self):
        try:
            self.conn.close()
            print("Database connection closed.")
        except sqlite3.Error as e:
            print(f"Error closing connection: {e}")
