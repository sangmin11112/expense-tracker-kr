import sqlite3
from tkinter import ttk, messagebox
import data  # read data.DB_FILE at run time: it changes when the sample data is used

class Preferences(ttk.Frame):
    def __init__(self, parent, controller, update_categories):
        super().__init__(parent)
        self.parent = parent
        self.controller = controller
        self.update_categories = update_categories

        self.conn = None
        self.cursor = None
        self.connect_to_database()
        self.create_categories_table()
        self.load_categories_from_db()

        self.setup_ui()

    def connect_to_database(self):
        try:
            self.conn = sqlite3.connect(data.DB_FILE)
            self.cursor = self.conn.cursor()
        except sqlite3.Error as e:
            print(f"Error connecting to database: {e}")
            messagebox.showerror("Database Error", f"Error connecting to database: {e}")

    def create_categories_table(self):
        try:
            self.cursor.execute('''CREATE TABLE IF NOT EXISTS categories (
                                    id INTEGER PRIMARY KEY,
                                    name TEXT UNIQUE)''')
            self.conn.commit()
        except sqlite3.Error as e:
            print(f"Error creating categories table: {e}")
            messagebox.showerror("Database Error", f"Error creating categories table: {e}")

    def load_categories_from_db(self):
        try:
            self.cursor.execute('SELECT name FROM categories')
            self.categories = [row[0] for row in self.cursor.fetchall()]
        except sqlite3.Error as e:
            print(f"Error loading categories from database: {e}")
            messagebox.showerror("Database Error", f"Error loading categories from database: {e}")

    def add_category(self, category):
        # The controller has already saved the category, so inserting it again here
        # always raised IntegrityError. Only warn when it existed before, then refresh.
        if category in self.categories:
            messagebox.showerror("오류", "이미 있는 카테고리입니다.")
            return
        self.load_categories_from_db()

    def remove_category(self, category):
        # The controller has already deleted it; just refresh the cached list
        self.load_categories_from_db()

    def setup_ui(self):
        ttk.Label(self, text="Preferences Panel").pack(padx=10, pady=10)
        ttk.Button(self, text="Add Category", command=self.add_category_button_click).pack(padx=10, pady=10)

        ttk.Label(self, text="Categories:").pack(padx=10, pady=5)
        for category in self.categories:
            ttk.Label(self, text=category).pack(padx=10, pady=2)

    def add_category_button_click(self):
        category = "New Category"
        self.add_category(category)
        self.setup_ui()

    def close_connection(self):
        try:
            self.conn.close()
        except sqlite3.Error as e:
            print(f"Error closing database connection: {e}")
            messagebox.showerror("Database Error", f"Error closing database connection: {e}")
