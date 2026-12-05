import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from preferences import Preferences
from controller import ExpenseTrackerController
from datetime import datetime
from tkcalendar import Calendar, DateEntry
import pandas as pd
import matplotlib.pyplot as plt
from ttkthemes import ThemedStyle
import sv_ttk
from locale_kr import format_won, parse_amount

class ExpenseTrackerView:
    def __init__(self, root, controller):
        self.root = root
        self.root.title("자취생 가계부")
        self.controller = controller

        self.style = ThemedStyle(self.root)
        sv_ttk.set_theme("dark")  # Apply "dark" theme from sv_ttk

        # Continue with your existing setup
        self.setup_tabs()
        self.setup_export_buttons()
        self.setup_settings_tab()

        self.preferences = Preferences(self.root, self.controller, self.update_categories)
        self.load_categories()

    def setup_tabs(self):
        self.tabs = ttk.Notebook(self.root)
        self.tabs.grid(row=0, column=0, sticky=(tk.W, tk.E))

        tab_names = ["지출 입력", "지출 내역", "수입", "검색", "리포트"]
        tab_frames = [ttk.Frame(self.tabs) for _ in range(len(tab_names))]
        for frame, name in zip(tab_frames, tab_names):
            self.tabs.add(frame, text=name)

        self.setup_add_expense_form(tab_frames[0])
        self.setup_income_tab(tab_frames[2])  # before the expense table, which refreshes the summary
        self.setup_expense_table(tab_frames[1])
        self.setup_filter_form(tab_frames[3])
        self.setup_report_form(tab_frames[4])

    # ---------- income tab (new) ----------
    INCOME_SOURCES = ["용돈", "아르바이트", "장학금", "기타"]

    def setup_income_tab(self, frame):
        # This month's summary: income, expense, balance
        self.summary_label = ttk.Label(frame, text="", font=("", 13, "bold"))
        self.summary_label.grid(row=0, column=0, columnspan=4, sticky=tk.W, padx=10, pady=(10, 5))

        ttk.Label(frame, text="금액(원):").grid(row=1, column=0, sticky=tk.W, padx=10, pady=5)
        self.income_amount_entry = ttk.Entry(frame, width=16)
        self.income_amount_entry.grid(row=1, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="항목:").grid(row=1, column=2, sticky=tk.W, padx=10, pady=5)
        # Combobox: pick a common source or type a new one
        self.income_source = ttk.Combobox(frame, values=self.INCOME_SOURCES, width=12)
        self.income_source.set(self.INCOME_SOURCES[0])
        self.income_source.grid(row=1, column=3, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="날짜:").grid(row=2, column=0, sticky=tk.W, padx=10, pady=5)
        self.income_date_entry = DateEntry(frame, width=12, locale='ko_KR', date_pattern='yyyy-mm-dd')
        self.income_date_entry.grid(row=2, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="메모:").grid(row=2, column=2, sticky=tk.W, padx=10, pady=5)
        self.income_desc_entry = ttk.Entry(frame, width=16)
        self.income_desc_entry.grid(row=2, column=3, sticky=tk.W, padx=10, pady=5)

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=4, pady=5)
        ttk.Button(buttons, text="수입 추가", command=self.add_income).grid(row=0, column=0, padx=5)
        ttk.Button(buttons, text="선택 삭제", command=self.delete_selected_income).grid(row=0, column=1, padx=5)

        columns = ('금액', '항목', '날짜', '메모')
        self.income_tree = ttk.Treeview(frame, columns=columns, show='headings', height=7)
        for col in columns:
            self.income_tree.heading(col, text=col)
            self.income_tree.column(col, minwidth=0, width=110)
        self.income_tree.grid(row=4, column=0, columnspan=4, sticky=(tk.W, tk.E), padx=10, pady=5)

        self.load_incomes()

    def refresh_summary(self):
        income, expense, balance = self.controller.get_month_summary()
        month = datetime.today().month
        self.summary_label.config(
            text=f"{month}월  수입 {format_won(income)}  ·  지출 {format_won(expense)}  ·  잔액 {format_won(balance)}")

    def load_incomes(self):
        for item in self.income_tree.get_children():
            self.income_tree.delete(item)
        for income_id, amount, source, date, description in self.controller.get_incomes():
            self.income_tree.insert("", tk.END, iid=str(income_id),
                                    values=(format_won(amount), source, date, description))
        self.refresh_summary()

    def add_income(self):
        try:
            amount = parse_amount(self.income_amount_entry.get())
            source = self.income_source.get().strip()
            date = self.income_date_entry.get_date().strftime("%Y-%m-%d")
            self.controller.add_income(amount, source, date, self.income_desc_entry.get().strip())
        except ValueError as e:
            messagebox.showerror("오류", str(e))
            return
        self.income_amount_entry.delete(0, tk.END)
        self.income_desc_entry.delete(0, tk.END)
        self.load_incomes()

    def delete_selected_income(self):
        selection = self.income_tree.selection()
        if not selection:
            messagebox.showwarning("안내", "목록에서 수입을 먼저 선택하세요.")
            return
        if messagebox.askyesno("삭제 확인", "선택한 수입을 삭제할까요?"):
            self.controller.delete_income(int(selection[0]))
            self.load_incomes()

    def setup_add_expense_form(self, frame):
        field_width = 16  # Width for all fields (Amount, Category, Date)

        ttk.Label(frame, text="금액(원):").grid(row=0, column=0, sticky=tk.W, padx=10, pady=5)
        self.amount_entry = ttk.Entry(frame, width=field_width)
        self.amount_entry.grid(row=0, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="카테고리:").grid(row=1, column=0, sticky=tk.W, padx=10, pady=5)
        self.category_var = tk.StringVar()
        categories = self.controller.get_categories()
        # Pre-select the first category so the user does not start with an empty choice
        self.category_menu = ttk.OptionMenu(frame, self.category_var, categories[0] if categories else "", *categories)
        self.category_menu.config(width=13)
        self.category_menu.grid(row=1, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="날짜:").grid(row=2, column=0, sticky=tk.W, padx=10, pady=5)
        self.date_entry = DateEntry(frame, width=12, background='darkblue',
                                    foreground='white', borderwidth=2,
                                    locale='ko_KR', date_pattern='yyyy-mm-dd')
        self.date_entry.grid(row=2, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(frame, text="메모:").grid(row=3, column=0, sticky=tk.W, padx=10, pady=10)
        # tk.Text is not styled by the dark theme, so give it visible colors explicitly
        self.description_entry = tk.Text(frame, width=18, height=2, bg="#2b2b2b", fg="white",
                                         insertbackground="white", relief=tk.FLAT,
                                         highlightthickness=1, highlightbackground="#555555")
        self.description_entry.grid(row=3, column=1, sticky=tk.W, padx=10, pady=10)

        self.add_button = ttk.Button(frame, text="지출 추가", command=self.add_expense)
        self.add_button.grid(row=4, columnspan=2, pady=10)

    def setup_expense_table(self, frame):
        columns = ('금액', '카테고리', '날짜', '메모')
        self.tree = ttk.Treeview(frame, columns=columns, show='headings')

        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, minwidth=0, width=100)

        self.tree.grid(row=0, column=0, sticky=(tk.W, tk.E))
        frame.columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda event: self.edit_selected_expense())  # double-click to edit

        button_frame = ttk.Frame(frame)
        button_frame.grid(row=1, column=0, pady=10)
        self.load_button = ttk.Button(button_frame, text="새로고침", command=self.load_expenses)
        self.load_button.grid(row=0, column=0, padx=5)
        self.edit_button = ttk.Button(button_frame, text="수정", command=self.edit_selected_expense)
        self.edit_button.grid(row=0, column=1, padx=5)
        self.delete_button = ttk.Button(button_frame, text="삭제", command=self.delete_selected_expense)
        self.delete_button.grid(row=0, column=2, padx=5)
        self.load_expenses()  # show the list right away instead of waiting for a click

    def setup_filter_form(self, frame):
        # Category filter
        ttk.Label(frame, text="카테고리:").grid(row=0, column=0, sticky=tk.W)
        self.filter_category_var = tk.StringVar(value="All")
        # "All" must also be in the option list so it can be chosen again after picking a category
        self.filter_category_menu = ttk.OptionMenu(frame, self.filter_category_var, "All", "All", *self.controller.get_categories())
        self.filter_category_var.set("전체")
        self.filter_category_menu['menu'].entryconfigure(0, label="전체", command=tk._setit(self.filter_category_var, "전체"))
        self.filter_category_menu.grid(row=0, column=1, sticky=(tk.W, tk.E))

        # Date range filter
        ttk.Label(frame, text="기간:").grid(row=0, column=2, sticky=tk.W)
        self.start_date_entry = DateEntry(frame, width=12, background='darkblue', foreground='white', borderwidth=2,
                                          locale='ko_KR', date_pattern='yyyy-mm-dd')
        self.start_date_entry.set_date(datetime.today().replace(day=1))  # default: first day of this month
        self.start_date_entry.grid(row=0, column=3, sticky=(tk.W, tk.E))
        self.end_date_entry = DateEntry(frame, width=12, background='darkblue', foreground='white', borderwidth=2,
                                        locale='ko_KR', date_pattern='yyyy-mm-dd')
        self.end_date_entry.grid(row=0, column=4, sticky=(tk.W, tk.E))

        # Amount range filter
        ttk.Label(frame, text="금액 범위(원):").grid(row=1, column=0, sticky=tk.W)
        self.min_amount_entry = ttk.Entry(frame, width=10)
        self.min_amount_entry.grid(row=1, column=1, sticky=(tk.W, tk.E))
        self.max_amount_entry = ttk.Entry(frame, width=10)
        self.max_amount_entry.grid(row=1, column=2, sticky=(tk.W, tk.E))

        # Filter button
        self.filter_button = ttk.Button(frame, text="검색", command=self.filter_expenses)
        self.filter_button.grid(row=1, column=4, padx=10, pady=5, sticky=tk.W)

        # Treeview for displaying filtered expenses
        columns = ('금액', '카테고리', '날짜', '메모')
        self.filtered_tree = ttk.Treeview(frame, columns=columns, show='headings')

        for col in columns:
            self.filtered_tree.heading(col, text=col)
            self.filtered_tree.column(col, minwidth=0, width=100)

        self.filtered_tree.grid(row=2, column=0, columnspan=5, sticky=(tk.W, tk.E))

    def setup_report_form(self, frame):
        self.report_frame = ttk.Frame(frame, padding="10")
        self.report_frame.grid(row=4, column=0, sticky=(tk.W, tk.E))

        self.pie_chart_button = ttk.Button(self.report_frame, text="카테고리별 지출", command=self.plot_expense_distribution)
        self.pie_chart_button.grid(row=0, column=0, padx=10)

        self.bar_chart_button = ttk.Button(self.report_frame, text="월별 지출", command=self.plot_monthly_expenses)
        self.bar_chart_button.grid(row=0, column=1, padx=10)

    def plot_expense_distribution(self):
        try:
            expenses = self.controller.get_expenses_charts()
            df = pd.DataFrame(expenses, columns=['id', 'Amount', 'Category', 'Date', 'Description'])
            category_expenses = df.groupby('Category')['Amount'].sum()

            # Configure Matplotlib for dark theme (keep the Korean font after changing style)
            font = plt.rcParams['font.family']
            plt.style.use('bmh')
            plt.rcParams['font.family'] = font

            plt.figure(figsize=(8, 6))
            plt.pie(category_expenses, labels=category_expenses.index, autopct='%1.1f%%', startangle=140)
            plt.axis('equal')
            plt.title('카테고리별 지출 비율')
            plt.show()
        except Exception as e:
            messagebox.showerror("오류", f"그래프를 그리는 중 오류가 발생했습니다: {e}")

    def plot_monthly_expenses(self):
        try:
            expenses = self.controller.get_expenses_charts()
            df = pd.DataFrame(expenses, columns=['id', 'Amount', 'Category', 'Date', 'Description'])
            df['Date'] = pd.to_datetime(df['Date'])
            df['Month'] = df['Date'].dt.to_period('M')
            monthly_expenses = df.groupby('Month')['Amount'].sum()

            # Configure Matplotlib for dark theme (keep the Korean font after changing style)
            font = plt.rcParams['font.family']
            plt.style.use('bmh')
            plt.rcParams['font.family'] = font

            plt.figure(figsize=(10, 6))
            plt.bar(monthly_expenses.index.astype(str), monthly_expenses.values)
            plt.xlabel('월')
            plt.ylabel('지출 합계(원)')
            plt.title('월별 지출')
            plt.xticks(rotation=45)
            plt.tight_layout()
            plt.show()
        except Exception as e:
            messagebox.showerror("오류", f"그래프를 그리는 중 오류가 발생했습니다: {e}")


    def setup_settings_tab(self):
        settings_frame = ttk.Frame(self.tabs)
        self.tabs.add(settings_frame, text="설정")

        ttk.Label(settings_frame, text="새 카테고리:").grid(row=0, column=0, sticky=tk.W)
        self.new_category_entry = ttk.Entry(settings_frame, width=25)
        self.new_category_entry.grid(row=0, column=1, sticky=(tk.W, tk.E))
        self.add_category_button = ttk.Button(settings_frame, text="추가", command=self.add_new_category)
        self.add_category_button.grid(row=0, column=2, padx=10)

        self.category_listbox = tk.Listbox(settings_frame, selectmode=tk.SINGLE)
        self.category_listbox.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E))

        self.remove_category_button = ttk.Button(settings_frame, text="삭제", command=self.remove_category)
        self.remove_category_button.grid(row=1, column=2, padx=10)

    def update_category_menu(self, frame=None):
        if frame is None:
            frame = self.tabs.nametowidget(self.tabs.tabs()[0])
        categories = self.controller.get_categories()
        if hasattr(self, 'category_var'):
            self.category_var.set(categories[0] if categories else "")
            if hasattr(self, 'category_menu'):
                self.category_menu['menu'].delete(0, 'end')
                for category in categories:
                    self.category_menu['menu'].add_command(label=category, command=tk._setit(self.category_var, category))
            else:
                self.category_menu = ttk.OptionMenu(frame, self.category_var, categories[0] if categories else "", *categories)
                self.category_menu.grid(row=1, column=1, sticky=(tk.W, tk.E))


    def update_categories(self):
        self.update_category_menu(self.tabs.winfo_children()[0])
        self.load_categories()

    def clear_entries(self):
        self.amount_entry.delete(0, tk.END)
        categories = self.controller.get_categories()
        self.category_var.set(categories[0] if categories else '')
        self.date_entry.set_date(datetime.today())  # reset to today instead of leaving it empty
        self.description_entry.delete("1.0", tk.END)  # Text widget uses line.column indexes

    def clear_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

    def clear_filtered_tree(self):
        for item in self.filtered_tree.get_children():
            self.filtered_tree.delete(item)

    def setup_export_buttons(self):
        ttk.Label(self.root, text="내보내기:").grid(row=1, column=0, pady=10)
        self.export_csv_button = ttk.Button(self.root, text="CSV로 내보내기", command=self.export_to_csv)
        self.export_csv_button.grid(row=1, column=0, padx=10, sticky=tk.W)

        self.export_pdf_button = ttk.Button(self.root, text="PDF로 내보내기", command=self.export_to_pdf)
        self.export_pdf_button.grid(row=1, column=0, padx=10, sticky=tk.E)

        self.export_sqlite_button = ttk.Button(self.root, text="DB로 내보내기", command=self.export_to_sqlite)
        self.export_sqlite_button.grid(row=1, column=0, padx=10)

    def export_to_csv(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if file_path:
            try:
                self.controller.export_to_csv(file_path)
                messagebox.showinfo("완료", f"{file_path}에 저장했습니다.")
            except Exception as e:
                messagebox.showerror("오류", f"CSV로 내보내는 중 오류가 발생했습니다: {e}")

    def export_to_pdf(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if file_path:
            try:
                self.controller.export_to_pdf(file_path)
                messagebox.showinfo("완료", f"{file_path}에 저장했습니다.")
            except Exception as e:
                messagebox.showerror("오류", f"PDF로 내보내는 중 오류가 발생했습니다: {e}")

    def export_to_sqlite(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".db", filetypes=[("SQLite files", "*.db")])
        if file_path:
            try:
                self.controller.export_to_sqlite(file_path)
                messagebox.showinfo("완료", f"{file_path}에 저장했습니다.")
            except Exception as e:
                messagebox.showerror("오류", f"DB로 내보내는 중 오류가 발생했습니다: {e}")

    def add_new_category(self):
        category = self.new_category_entry.get().strip()
        if category:
            self.controller.add_category(category)
            self.preferences.add_category(category)  # Notify Preferences to add category
            self.update_categories()  # Update categories in both tabs

    def remove_category(self):
        category_index = self.category_listbox.curselection()
        if category_index:
            category = self.category_listbox.get(category_index[0])
            self.controller.remove_category(category)
            self.preferences.remove_category(category)  # Notify Preferences to remove category
            self.update_categories()  # Update categories in both tabs

    def load_categories(self):
        categories = self.controller.get_categories()
        self.category_listbox.delete(0, tk.END)
        for category in categories:
            self.category_listbox.insert(tk.END, category)

    def add_expense(self):
        amount = self.amount_entry.get().strip()
        category = self.category_var.get()
        date = self.date_entry.get_date().strftime("%Y-%m-%d")
        description = self.description_entry.get("1.0", "end-1c").strip()  # for Text widget
        # description = self.description_entry.get().strip()  # for Entry widget

        try:
            # Validate inputs
            # Description is optional; amount, category and date are required
            if not (amount and category and date):
                raise ValueError("메모를 제외한 모든 항목을 입력하세요.")

            amount = parse_amount(amount)  # accepts '8,500' or '8500원'

            # Add expense using controller
            self.controller.add_expense(amount, category, date, description)
            messagebox.showinfo("완료", f"{category} {format_won(amount)} 지출을 추가했습니다.")
            self.clear_entries()
            self.load_expenses()
        except ValueError as ve:
            messagebox.showerror("오류", str(ve))
        except Exception as e:
            messagebox.showerror("오류", f"지출을 추가하는 중 오류가 발생했습니다: {e}")
                

    def load_expenses(self):
        self.clear_tree()
        expenses = self.controller.get_expenses()
        for expense_id, amount, category, date, description in expenses:
            # iid = database id, so the selected row maps back to the record
            self.tree.insert("", tk.END, iid=str(expense_id),
                             values=(format_won(amount), category, date, description))
        children = self.tree.get_children()
        if children:
            self.tree.see(children[-1])  # scroll to the newest entry
        self.refresh_summary()  # expenses changed, so update this month's balance

    def _selected_expense_id(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("안내", "목록에서 지출을 먼저 선택하세요.")
            return None
        return int(selection[0])

    def delete_selected_expense(self):
        expense_id = self._selected_expense_id()
        if expense_id is None:
            return
        _, amount, category, date, _ = self.controller.get_expense(expense_id)
        if messagebox.askyesno("삭제 확인", f"{date} {category} {format_won(amount)} 지출을 삭제할까요?"):
            self.controller.delete_expense(expense_id)
            self.load_expenses()

    def edit_selected_expense(self):
        expense_id = self._selected_expense_id()
        if expense_id is None:
            return
        _, amount, category, date, description = self.controller.get_expense(expense_id)

        dialog = tk.Toplevel(self.root)
        dialog.title("지출 수정")
        dialog.transient(self.root)
        dialog.grab_set()  # block the main window until this dialog closes

        ttk.Label(dialog, text="금액(원):").grid(row=0, column=0, sticky=tk.W, padx=10, pady=5)
        amount_entry = ttk.Entry(dialog, width=16)
        amount_entry.insert(0, f"{int(round(amount)):,}")
        amount_entry.grid(row=0, column=1, padx=10, pady=5)

        ttk.Label(dialog, text="카테고리:").grid(row=1, column=0, sticky=tk.W, padx=10, pady=5)
        category_var = tk.StringVar(value=category)
        categories = self.controller.get_categories()
        if category not in categories:
            categories.append(category)
        ttk.OptionMenu(dialog, category_var, category, *categories).grid(row=1, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(dialog, text="날짜:").grid(row=2, column=0, sticky=tk.W, padx=10, pady=5)
        date_entry = DateEntry(dialog, width=12, locale='ko_KR', date_pattern='yyyy-mm-dd')
        date_entry.set_date(datetime.strptime(date, "%Y-%m-%d"))
        date_entry.grid(row=2, column=1, sticky=tk.W, padx=10, pady=5)

        ttk.Label(dialog, text="메모:").grid(row=3, column=0, sticky=tk.W, padx=10, pady=5)
        description_entry = ttk.Entry(dialog, width=20)
        description_entry.insert(0, description or "")
        description_entry.grid(row=3, column=1, padx=10, pady=5)

        def save():
            try:
                self.controller.update_expense(expense_id, parse_amount(amount_entry.get()), category_var.get(),
                                               date_entry.get_date().strftime("%Y-%m-%d"),
                                               description_entry.get().strip())
            except ValueError as e:
                messagebox.showerror("오류", str(e), parent=dialog)
                return
            dialog.destroy()
            self.load_expenses()

        buttons = ttk.Frame(dialog)
        buttons.grid(row=4, column=0, columnspan=2, pady=10)
        ttk.Button(buttons, text="저장", command=save).grid(row=0, column=0, padx=5)
        ttk.Button(buttons, text="취소", command=dialog.destroy).grid(row=0, column=1, padx=5)

    def filter_expenses(self):
        category = self.filter_category_var.get()
        if category == "전체":
            category = "All"
        start_date = self.start_date_entry.get_date().strftime('%Y-%m-%d')
        end_date = self.end_date_entry.get_date().strftime('%Y-%m-%d')
        min_amount = self.min_amount_entry.get()
        max_amount = self.max_amount_entry.get()

        try:
            # Convert date strings to datetime objects if they are not empty
            if start_date:
                start_date = datetime.strptime(start_date, "%Y-%m-%d").date().strftime("%Y-%m-%d")
            if end_date:
                end_date = datetime.strptime(end_date, "%Y-%m-%d").date().strftime("%Y-%m-%d")

            # Amount range must be numeric if given
            for value in (min_amount, max_amount):
                if value:
                    float(value)

            # Call controller method with formatted dates
            filtered_expenses = self.controller.filter_expenses(category, start_date, end_date, min_amount, max_amount)

            # Show the results in the table (the original code never displayed them)
            self.display_filtered_expenses(filtered_expenses)

        except ValueError as e:
            messagebox.showerror("오류", f"검색 조건이 올바르지 않습니다: {e}")

        except Exception as e:
            messagebox.showerror("오류", f"검색 중 오류가 발생했습니다: {e}")

    def display_filtered_expenses(self, expenses):
        self.clear_filtered_tree()
        for _, amount, category, date, description in expenses:
            self.filtered_tree.insert("", tk.END, values=(format_won(amount), category, date, description))


