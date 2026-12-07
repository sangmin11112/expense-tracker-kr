"""Main window of the 자취생 가계부 app.

The original project used a single window with ttk tabs. This version rebuilds the
interface with customtkinter: a left sidebar for navigation, a home dashboard with
summary cards, and one page per feature. The data layer (controller/data) is reused.
"""
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date, timedelta

import customtkinter as ctk
import pandas as pd
from tkcalendar import DateEntry
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from preferences import Preferences
from locale_kr import format_won, parse_amount
from budget import level
from report import draw_summary
from importer import PasswordRequired
from tkinter import simpledialog

# ---------- look and feel ----------
ctk.set_appearance_mode("light")

if sys.platform == "darwin":
    FONT_FAMILY = "Apple SD Gothic Neo"
elif sys.platform.startswith("win"):
    FONT_FAMILY = "Malgun Gothic"
else:
    FONT_FAMILY = "Noto Sans CJK KR"

# Colors follow the shadcn/ui "zinc" theme (https://ui.shadcn.com/themes):
# white surfaces, 1px zinc-200 borders, near-black primary, zinc-500 secondary text.
COLOR = {
    "page": "#FFFFFF",        # background
    "sidebar": "#FAFAFA",     # sidebar
    "bg": "#F4F4F5",          # muted / secondary surfaces (tracks, hovers, list rows)
    "card": "#FFFFFF",        # card
    "border": "#E4E4E7",      # border / input
    "text": "#09090B",        # foreground
    "muted": "#71717A",       # muted-foreground
    "accent": "#18181B",      # primary
    "accent_hover": "#27272A",
    "accent_soft": "#F4F4F5", # accent (selected menu item)
    "expense": "#DC2626",
    "income": "#16A34A",
    "warn": "#B45309",
    "warn_soft": "#FFFBEB",
    "warn_border": "#FDE68A",
    "over_soft": "#FEF2F2",
    "over_border": "#FECACA",
}
RADIUS = 8        # --radius: 0.5rem (buttons and inputs use radius - 2px)

PAGES = [("home", "홈"), ("expense", "지출"), ("income", "수입"), ("budget", "예산"),
         ("recurring", "고정지출"), ("report", "리포트"), ("settings", "설정")]

PERIODS = ["전체 기간", "이번 달", "지난달", "최근 3개월"]


def font(size=14, weight="normal"):
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)


def month_range(offset=0):
    """First and last day of the month `offset` months from now (0 = this month)."""
    today = date.today()
    year, month = today.year, today.month + offset
    while month <= 0:
        month += 12
        year -= 1
    first = date(year, month, 1)
    next_first = date(year + (month == 12), month % 12 + 1, 1)
    return first, next_first - timedelta(days=1)


class Select(ctk.CTkComboBox):
    """shadcn-style <Select>: a read-only combobox drawn inside a 1px bordered frame.

    CTkOptionMenu has no border, and CTkComboBox paints its arrow button over its own
    border, so the border comes from the wrapper frame instead. grid()/pack() place the
    wrapper, so callers use it like any other widget."""

    def __init__(self, parent, values, width):
        self.wrapper = ctk.CTkFrame(parent, fg_color=COLOR["card"], corner_radius=RADIUS - 2,
                                    border_width=1, border_color=COLOR["border"])
        super().__init__(self.wrapper, values=values, width=width - 2, height=34, corner_radius=RADIUS - 3,
                         font=font(14), dropdown_font=font(14), state="readonly", border_width=0,
                         fg_color=COLOR["card"], button_color=COLOR["card"], button_hover_color=COLOR["bg"],
                         text_color=COLOR["text"], dropdown_fg_color=COLOR["card"],
                         dropdown_hover_color=COLOR["bg"], dropdown_text_color=COLOR["text"])
        ctk.CTkComboBox.pack(self, padx=1, pady=1)
        if values:
            self.set(values[0])
        self._entry.bind("<Button-1>", lambda e: self._open_dropdown_menu())  # open on click

    def grid(self, **kwargs):
        self.wrapper.grid(**kwargs)

    def pack(self, **kwargs):
        self.wrapper.pack(**kwargs)


class ExpenseTrackerView:
    def __init__(self, root, controller):
        self.root = root
        self.controller = controller
        self.root.title("자취생 가계부")
        self.root.geometry("1040x680")
        self.root.minsize(900, 600)
        self.root.configure(fg_color=COLOR["page"])
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        self.setup_table_style()
        self.setup_sidebar()

        self.pages = {}
        for key, _ in PAGES:
            page = ctk.CTkFrame(self.root, fg_color=COLOR["page"], corner_radius=0)
            page.grid_columnconfigure(0, weight=1)
            self.pages[key] = page

        self.setup_home_page(self.pages["home"])
        self.setup_expense_page(self.pages["expense"])
        self.setup_income_page(self.pages["income"])
        self.setup_budget_page(self.pages["budget"])
        self.setup_recurring_page(self.pages["recurring"])
        self.setup_report_page(self.pages["report"])
        self.setup_settings_page(self.pages["settings"])

        # kept from the original code: keeps its own cached category list
        self.preferences = Preferences(self.root, self.controller, self.update_categories)

        # record this month's fixed costs whose payment day has come
        recorded = self.controller.apply_recurring()
        self.show_page("home")
        if recorded:
            lines = "\n".join(f"· {d.month}/{d.day} {name} {format_won(amount)}" for name, amount, d in recorded)
            self.root.after(300, lambda: messagebox.showinfo("고정지출 자동 기록",
                                                             f"고정지출 {len(recorded)}건을 기록했어요.\n\n{lines}"))

    # ================================================================ layout
    def setup_table_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background=COLOR["card"], fieldbackground=COLOR["card"],
                        foreground=COLOR["text"], rowheight=36, borderwidth=0,
                        font=(FONT_FAMILY, 13))
        # shadcn table header: same background as rows, muted medium-weight text
        style.configure("Treeview.Heading", background=COLOR["card"], foreground=COLOR["muted"],
                        relief="flat", font=(FONT_FAMILY, 12, "bold"), padding=(8, 8),
                        bordercolor=COLOR["border"], lightcolor=COLOR["card"], darkcolor=COLOR["border"])
        style.map("Treeview", background=[("selected", COLOR["accent_soft"])],
                  foreground=[("selected", COLOR["text"])])
        style.map("Treeview.Heading", background=[("active", COLOR["bg"])])
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # no grey outer border
        # tkcalendar's DateEntry is a ttk widget: match it to the light theme
        style.configure("DateEntry", fieldbackground=COLOR["card"], background=COLOR["card"],
                        foreground=COLOR["text"], arrowcolor=COLOR["muted"], bordercolor=COLOR["border"],
                        lightcolor=COLOR["card"], darkcolor=COLOR["card"], padding=6, arrowsize=14)

    def setup_sidebar(self):
        sidebar = ctk.CTkFrame(self.root, width=210, corner_radius=0, fg_color=COLOR["sidebar"],
                               border_width=0)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.grid_propagate(False)
        # 1px right border like shadcn's sidebar
        ctk.CTkFrame(sidebar, width=1, corner_radius=0, fg_color=COLOR["border"]).place(
            relx=1, rely=0, relheight=1, anchor="ne")

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=14, pady=(22, 18))
        ctk.CTkLabel(brand, text="₩", width=32, height=32, corner_radius=RADIUS, fg_color=COLOR["accent"],
                     text_color="white", font=font(15, "bold")).pack(side="left")
        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=10)
        ctk.CTkLabel(names, text="자취생 가계부", font=font(14, "bold"), text_color=COLOR["text"],
                     height=18).pack(anchor="w")
        ctk.CTkLabel(names, text="이번 달도 알뜰하게", font=font(11), text_color=COLOR["muted"],
                     height=16).pack(anchor="w")

        ctk.CTkLabel(sidebar, text="메뉴", font=font(11), text_color=COLOR["muted"]).pack(
            anchor="w", padx=22, pady=(0, 2))
        self.nav_buttons = {}
        for key, label in PAGES:
            button = ctk.CTkButton(sidebar, text=label, anchor="w", height=34, corner_radius=RADIUS - 2,
                                   font=font(14), fg_color="transparent",
                                   text_color="#3F3F46", hover_color=COLOR["bg"],
                                   command=lambda k=key: self.show_page(k))
            button.pack(fill="x", padx=12, pady=1)
            self.nav_buttons[key] = button

    def show_page(self, key):
        for page in self.pages.values():
            page.grid_forget()
        self.pages[key].grid(row=0, column=1, sticky="nsew", padx=32, pady=26)
        for k, button in self.nav_buttons.items():
            selected = k == key
            button.configure(fg_color=COLOR["accent_soft"] if selected else "transparent",
                             text_color=COLOR["text"] if selected else "#3F3F46",
                             font=font(14, "bold" if selected else "normal"))
        self.refresh_all()

    def card(self, parent, **grid):
        frame = ctk.CTkFrame(parent, fg_color=COLOR["card"], corner_radius=RADIUS + 4,
                             border_width=1, border_color=COLOR["border"])
        frame.grid(sticky="nsew", **grid)
        return frame

    def page_title(self, parent, title, subtitle=""):
        ctk.CTkLabel(parent, text=title, font=font(26, "bold"),
                     text_color=COLOR["text"]).grid(row=0, column=0, sticky="w")
        if subtitle:
            ctk.CTkLabel(parent, text=subtitle, font=font(14),
                         text_color=COLOR["muted"]).grid(row=1, column=0, sticky="w", pady=(0, 18))

    def make_table(self, parent, columns, widths):
        holder = ctk.CTkFrame(parent, fg_color=COLOR["card"])
        tree = ttk.Treeview(holder, columns=columns, show="headings", selectmode="browse", height=8)
        for col, width in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, width=width, minwidth=60,
                        anchor="e" if col == "금액" else "w")
        scroll = ctk.CTkScrollbar(holder, command=tree.yview, width=12,
                                  button_color="#D4D4D8", button_hover_color="#A1A1AA")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return holder, tree

    def primary_button(self, parent, text, command, width=110):
        # shadcn <Button>: primary, h-9, rounded-md
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=36,
                             corner_radius=RADIUS - 2, font=font(14, "bold"), text_color="#FAFAFA",
                             fg_color=COLOR["accent"], hover_color=COLOR["accent_hover"])

    def secondary_button(self, parent, text, command, width=90):
        # shadcn <Button variant="outline">
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=36,
                             corner_radius=RADIUS - 2, font=font(14), fg_color=COLOR["card"],
                             text_color=COLOR["text"], hover_color=COLOR["bg"],
                             border_width=1, border_color=COLOR["border"])

    def entry(self, parent, placeholder, width=140):
        # shadcn <Input>
        return ctk.CTkEntry(parent, placeholder_text=placeholder, width=width, height=36,
                            corner_radius=RADIUS - 2, font=font(14), border_width=1,
                            border_color=COLOR["border"], fg_color=COLOR["card"], text_color=COLOR["text"],
                            placeholder_text_color=COLOR["muted"])

    def option(self, parent, values, width=130):
        return Select(parent, values, width)

    def make_date_entry(self, parent):
        return DateEntry(parent, width=11, locale="ko_KR", date_pattern="yyyy-mm-dd",
                         font=(FONT_FAMILY, 13), background=COLOR["accent"],
                         foreground="white", borderwidth=0, selectbackground=COLOR["accent"],
                         headersbackground=COLOR["card"], normalbackground=COLOR["card"],
                         weekendbackground=COLOR["card"], othermonthbackground=COLOR["bg"],
                         othermonthwebackground=COLOR["bg"])

    # ================================================================ home
    def setup_home_page(self, page):
        self.home_title = ctk.CTkLabel(page, text="", font=font(24, "bold"), text_color=COLOR["text"])
        self.home_title.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(page, text=datetime.today().strftime("%Y년 %m월 %d일"), font=font(13),
                     text_color=COLOR["muted"]).grid(row=1, column=0, sticky="w", pady=(0, 16))

        cards = ctk.CTkFrame(page, fg_color="transparent")
        cards.grid(row=2, column=0, sticky="ew")
        cards.grid_columnconfigure((0, 1, 2), weight=1, uniform="card")
        self.summary_values, self.summary_notes = {}, {}
        for col, (key, label, color) in enumerate([("today", "오늘 쓸 수 있는 돈", COLOR["accent"]),
                                                    ("expense", "이번 달 지출", COLOR["expense"]),
                                                    ("balance", "남은 돈 (수입 - 지출)", COLOR["text"])]):
            box = self.card(cards, row=0, column=col, padx=(0 if col == 0 else 8, 0))
            ctk.CTkLabel(box, text=label, font=font(13), text_color=COLOR["muted"]).pack(
                anchor="w", padx=20, pady=(18, 2))
            value = ctk.CTkLabel(box, text="0원", font=font(26, "bold"), text_color=color)
            value.pack(anchor="w", padx=20)
            if key == "expense":  # spending against the monthly budget
                self.budget_bar = ctk.CTkProgressBar(box, height=8, corner_radius=4, fg_color=COLOR["bg"])
                self.budget_bar.pack(fill="x", padx=20, pady=(8, 0))
            # wraplength + justify keep long notes inside the card instead of clipping them
            note = ctk.CTkLabel(box, text="", font=font(12), text_color=COLOR["muted"],
                                wraplength=230, justify="left", anchor="w")
            note.pack(anchor="w", padx=20, pady=(4, 16))
            self.summary_values[key], self.summary_notes[key] = value, note

        # warnings: budgets at 80% / 100%
        self.alert_box = ctk.CTkFrame(page, fg_color="transparent")
        self.alert_box.grid(row=3, column=0, sticky="ew")

        lower = ctk.CTkFrame(page, fg_color="transparent")
        lower.grid(row=4, column=0, sticky="nsew", pady=(16, 0))
        lower.grid_columnconfigure((0, 1), weight=1, uniform="lower")
        page.grid_rowconfigure(4, weight=1)

        # this month's spending by category
        self.category_box = self.card(lower, row=0, column=0, padx=(0, 8))
        # most recent expenses
        recent = self.card(lower, row=0, column=1, padx=(8, 0))
        header = ctk.CTkFrame(recent, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 6))
        ctk.CTkLabel(header, text="최근 지출", font=font(16, "bold"),
                     text_color=COLOR["text"]).pack(side="left")
        ctk.CTkButton(header, text="+ 지출 추가", width=90, height=30, corner_radius=8,
                      font=font(13, "bold"), fg_color=COLOR["accent"],
                      hover_color=COLOR["accent_hover"],
                      command=lambda: self.show_page("expense")).pack(side="right")
        self.recent_list = ctk.CTkFrame(recent, fg_color="transparent")
        self.recent_list.pack(fill="both", expand=True, padx=20, pady=(0, 14))

    def refresh_home(self):
        income, expense, balance = self.controller.get_month_summary()
        self.home_title.configure(text=f"{date.today().month}월 가계부")

        # card 1: today's allowance = (budget - spent before today) / days left
        daily = self.controller.get_daily_allowance()
        if daily is None:
            self.summary_values["today"].configure(text="예산 미설정", text_color=COLOR["muted"])
            self.summary_notes["today"].configure(text="예산 메뉴에서 월 예산을 정하면 계산해 드려요")
        else:
            left = daily["left_today"]
            self.summary_values["today"].configure(
                text=format_won(max(left, 0)) if left >= 0 else f"{format_won(-left)} 초과",
                text_color=COLOR["accent"] if left >= 0 else COLOR["expense"])
            self.summary_notes["today"].configure(
                text=f"하루 권장 {format_won(daily['per_day'])} · {daily['days_left']}일 남음\n"
                     f"오늘 {format_won(daily['spent_today'])} 사용"
                     + (f" · 고정지출 예정 {format_won(daily['reserved'])} 제외" if daily['reserved'] else ""))

        # card 2: this month's spending against the budget
        self.summary_values["expense"].configure(text=format_won(expense))
        if daily is None:
            self.budget_bar.set(0)
            self.summary_notes["expense"].configure(text="월 예산이 없어요")
        else:
            ratio = expense / daily["budget"]
            self.budget_bar.set(min(ratio, 1))
            self.budget_bar.configure(progress_color=self.ratio_color(ratio))
            self.summary_notes["expense"].configure(
                text=f"예산 {format_won(daily['budget'])} 중 {ratio:.0%} 사용")

        # card 3: income minus expense
        self.summary_values["balance"].configure(
            text=format_won(balance), text_color=COLOR["expense"] if balance < 0 else COLOR["text"])
        self.summary_notes["balance"].configure(text=f"이번 달 수입 {format_won(income)}")

        # alert banners
        for widget in self.alert_box.winfo_children():
            widget.destroy()
        for _, name, amount, _, _, paid_on, _, days in self.controller.get_upcoming_recurring():
            banner = ctk.CTkFrame(self.alert_box, corner_radius=RADIUS, fg_color=COLOR["card"],
                                  border_width=1, border_color=COLOR["border"])
            banner.pack(fill="x", pady=(10, 0))
            ctk.CTkLabel(banner, text=f"예정  {name} {format_won(amount)}이(가) {days}일 후({paid_on.month}/{paid_on.day}) 나가요",
                         font=font(13, "bold"), text_color=COLOR["text"]).pack(anchor="w", padx=16, pady=9)
        for name, budget, spent, ratio in self.controller.get_budget_status():
            state = level(ratio)
            if not state:
                continue
            target = "이번 달 전체 예산" if name == "전체" else f"{name} 예산"
            text = (f"{target}을 {ratio:.0%} 썼어요 ({format_won(spent)} / {format_won(budget)})"
                    if state == "warn" else
                    f"{target}을 {format_won(spent - budget)} 넘었어요 ({format_won(spent)} / {format_won(budget)})")
            banner = ctk.CTkFrame(self.alert_box, corner_radius=RADIUS, border_width=1,
                                  fg_color=COLOR["warn_soft"] if state == "warn" else COLOR["over_soft"],
                                  border_color=COLOR["warn_border"] if state == "warn" else COLOR["over_border"])
            banner.pack(fill="x", pady=(10, 0))
            ctk.CTkLabel(banner, text=("주의  " if state == "warn" else "초과  ") + text, font=font(13, "bold"),
                         text_color=COLOR["warn"] if state == "warn" else COLOR["expense"]).pack(
                anchor="w", padx=16, pady=8)
        # an empty CTkFrame keeps a default height of 200px, so hide the box when there is nothing to show
        if self.alert_box.winfo_children():
            self.alert_box.grid()
        else:
            self.alert_box.grid_remove()

        expenses = self.controller.get_expenses()  # (id, amount, category, date, description)
        this_month = date.today().strftime("%Y-%m")
        month_rows = [e for e in expenses if e[3].startswith(this_month)]

        for widget in self.category_box.winfo_children():
            widget.destroy()
        ctk.CTkLabel(self.category_box, text="카테고리별 지출", font=font(16, "bold"),
                     text_color=COLOR["text"]).pack(anchor="w", padx=20, pady=(16, 8))
        totals = {}
        for _, amount, category, _, _ in month_rows:
            totals[category] = totals.get(category, 0) + amount
        if not totals:
            ctk.CTkLabel(self.category_box, text="이번 달 지출이 아직 없어요.", font=font(13),
                         text_color=COLOR["muted"]).pack(anchor="w", padx=20)
        total = sum(totals.values()) or 1
        for category, amount in sorted(totals.items(), key=lambda kv: -kv[1])[:6]:
            row = ctk.CTkFrame(self.category_box, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(row, text=category, font=font(13), text_color=COLOR["text"],
                         width=70, anchor="w").pack(side="left")
            bar = ctk.CTkProgressBar(row, height=10, corner_radius=5, progress_color=COLOR["accent"],
                                     fg_color=COLOR["bg"])
            bar.set(amount / total)
            bar.pack(side="left", fill="x", expand=True, padx=8)
            ctk.CTkLabel(row, text=format_won(amount), font=font(13), text_color=COLOR["muted"],
                         width=90, anchor="e").pack(side="right")

        for widget in self.recent_list.winfo_children():
            widget.destroy()
        recent = list(reversed(expenses))[:6]
        if not recent:
            ctk.CTkLabel(self.recent_list, text="기록된 지출이 없어요.", font=font(13),
                         text_color=COLOR["muted"]).pack(anchor="w")
        for _, amount, category, day, description in recent:
            row = ctk.CTkFrame(self.recent_list, fg_color="transparent")
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=category, font=font(14, "bold"),
                         text_color=COLOR["text"]).pack(side="left")
            ctk.CTkLabel(row, text=f"  {description or ''}", font=font(13),
                         text_color=COLOR["muted"]).pack(side="left")
            ctk.CTkLabel(row, text=f"-{format_won(amount)}", font=font(14, "bold"),
                         text_color=COLOR["expense"]).pack(side="right")
            ctk.CTkLabel(row, text=day[5:].replace("-", "/") + "   ", font=font(12),
                         text_color=COLOR["muted"]).pack(side="right")

    # ================================================================ expenses
    def setup_expense_page(self, page):
        self.page_title(page, "지출", "지출을 기록하고, 검색하고, 고칠 수 있어요.")
        self.secondary_button(page, "은행·카드 내역 불러오기", self.import_statement, width=170).grid(
            row=0, column=0, sticky="e")

        # --- add form ---
        form = self.card(page, row=2, column=0)
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        self.amount_entry = self.entry(inner, "금액 (예: 8,500)", width=150)
        self.amount_entry.grid(row=0, column=0, padx=(0, 8))
        self.category_menu = self.option(inner, self.controller.get_categories() or [""])
        self.category_menu.grid(row=0, column=1, padx=8)
        self.date_entry = self.make_date_entry(inner)
        self.date_entry.grid(row=0, column=2, padx=8)
        self.description_entry = self.entry(inner, "메모 (선택)", width=160)
        self.description_entry.grid(row=0, column=3, padx=8)
        self.primary_button(inner, "지출 추가", self.add_expense).grid(row=0, column=4, padx=(8, 0))
        self.amount_entry.bind("<Return>", lambda e: self.add_expense())

        # --- filter bar ---
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=3, column=0, sticky="ew", pady=(18, 8))
        ctk.CTkLabel(bar, text="검색", font=font(16, "bold"), text_color=COLOR["text"]).pack(side="left", padx=(0, 12))
        self.filter_category = self.option(bar, ["전체"] + self.controller.get_categories(), width=120)
        self.filter_category.pack(side="left", padx=4)
        self.filter_period = self.option(bar, PERIODS, width=120)
        self.filter_period.pack(side="left", padx=4)
        self.min_amount_entry = self.entry(bar, "최소 금액", width=100)
        self.min_amount_entry.pack(side="left", padx=4)
        self.max_amount_entry = self.entry(bar, "최대 금액", width=100)
        self.max_amount_entry.pack(side="left", padx=4)
        self.primary_button(bar, "검색", self.filter_expenses, width=70).pack(side="left", padx=4)
        self.secondary_button(bar, "초기화", self.reset_filter, width=70).pack(side="left", padx=4)

        # --- table ---
        table_card = self.card(page, row=4, column=0)
        page.grid_rowconfigure(4, weight=1)
        holder, self.tree = self.make_table(table_card, ("날짜", "카테고리", "금액", "메모"),
                                            (120, 120, 130, 320))
        holder.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        self.tree.bind("<Double-1>", lambda e: self.edit_selected_expense())

        footer = ctk.CTkFrame(table_card, fg_color="transparent")
        footer.pack(fill="x", padx=12, pady=(0, 12))
        self.result_label = ctk.CTkLabel(footer, text="", font=font(13), text_color=COLOR["muted"])
        self.result_label.pack(side="left", padx=6)
        self.secondary_button(footer, "삭제", self.delete_selected_expense, width=70).pack(side="right", padx=4)
        self.secondary_button(footer, "수정", self.edit_selected_expense, width=70).pack(side="right", padx=4)

    def add_expense(self):
        try:
            amount = parse_amount(self.amount_entry.get())
            category = self.category_menu.get()
            day = self.date_entry.get_date().strftime("%Y-%m-%d")
            before = self.controller.get_budget_alerts()
            self.controller.add_expense(amount, category, day, self.description_entry.get().strip())
        except ValueError as e:
            messagebox.showerror("오류", str(e))
            return
        self.warn_if_budget_crossed(before)
        self.amount_entry.delete(0, tk.END)
        self.description_entry.delete(0, tk.END)
        self.root.focus()  # bring back the placeholders
        self.refresh_all()

    def current_filter(self):
        period = self.filter_period.get()
        start = end = ""
        if period == "이번 달":
            start, end = month_range(0)
        elif period == "지난달":
            start, end = month_range(-1)
        elif period == "최근 3개월":
            start, end = month_range(-2)[0], date.today()
        category = self.filter_category.get()
        return (("All" if category == "전체" else category),
                str(start) if start else "", str(end) if end else "",
                self.min_amount_entry.get().replace(",", "").strip(),
                self.max_amount_entry.get().replace(",", "").strip())

    def filter_expenses(self):
        try:
            for value in self.current_filter()[3:]:
                if value:
                    float(value)
        except ValueError:
            messagebox.showerror("오류", "금액 범위는 숫자로 입력하세요.")
            return
        self.load_expenses()

    def reset_filter(self):
        self.filter_category.set("전체")
        self.filter_period.set(PERIODS[0])
        self.min_amount_entry.delete(0, tk.END)
        self.max_amount_entry.delete(0, tk.END)
        self.root.focus()
        self.load_expenses()

    def load_expenses(self):
        try:
            rows = self.controller.filter_expenses(*self.current_filter())
        except ValueError:
            rows = self.controller.get_expenses()
        self.tree.delete(*self.tree.get_children())
        for expense_id, amount, category, day, description in reversed(rows):  # newest first
            self.tree.insert("", tk.END, iid=str(expense_id),
                             values=(day, category, format_won(amount), description))
        total = sum(row[1] for row in rows)
        self.result_label.configure(text=f"{len(rows)}건 · 합계 {format_won(total)}")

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
        _, amount, category, day, _ = self.controller.get_expense(expense_id)
        if messagebox.askyesno("삭제 확인", f"{day} {category} {format_won(amount)} 지출을 삭제할까요?"):
            self.controller.delete_expense(expense_id)
            self.refresh_all()

    def edit_selected_expense(self):
        expense_id = self._selected_expense_id()
        if expense_id is None:
            return
        _, amount, category, day, description = self.controller.get_expense(expense_id)

        dialog = ctk.CTkToplevel(self.root)
        dialog.title("지출 수정")
        dialog.configure(fg_color=COLOR["card"])
        dialog.transient(self.root)
        dialog.resizable(False, False)

        ctk.CTkLabel(dialog, text="지출 수정", font=font(18, "bold"),
                     text_color=COLOR["text"]).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(18, 10))
        fields = [("금액", None), ("카테고리", None), ("날짜", None), ("메모", None)]
        for row, (label, _) in enumerate(fields, start=1):
            ctk.CTkLabel(dialog, text=label, font=font(13), text_color=COLOR["muted"]).grid(
                row=row, column=0, sticky="w", padx=(20, 10), pady=6)

        amount_entry = self.entry(dialog, "금액", width=180)
        amount_entry.insert(0, f"{int(round(amount)):,}")
        amount_entry.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=6)
        categories = self.controller.get_categories()
        if category not in categories:
            categories.append(category)
        category_menu = self.option(dialog, categories, width=180)
        category_menu.set(category)
        category_menu.grid(row=2, column=1, sticky="w", padx=(0, 20), pady=6)
        date_entry = self.make_date_entry(dialog)
        date_entry.set_date(datetime.strptime(day, "%Y-%m-%d"))
        date_entry.grid(row=3, column=1, sticky="w", padx=(0, 20), pady=6)
        description_entry = self.entry(dialog, "메모", width=180)
        if description:
            description_entry.insert(0, description)
        description_entry.grid(row=4, column=1, sticky="w", padx=(0, 20), pady=6)

        def save():
            try:
                self.controller.update_expense(expense_id, parse_amount(amount_entry.get()),
                                               category_menu.get(),
                                               date_entry.get_date().strftime("%Y-%m-%d"),
                                               description_entry.get().strip())
            except ValueError as e:
                messagebox.showerror("오류", str(e), parent=dialog)
                return
            dialog.destroy()
            self.refresh_all()

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", padx=20, pady=(12, 18))
        self.secondary_button(buttons, "취소", dialog.destroy, width=80).pack(side="left", padx=4)
        self.primary_button(buttons, "저장", save, width=80).pack(side="left", padx=4)
        dialog.after(100, dialog.grab_set)  # block the main window until the dialog closes

    # ================================================================ statement import
    def import_statement(self):
        path = filedialog.askopenfilename(title="거래내역 파일 선택",
                                          filetypes=[("거래내역", "*.xlsx *.xls *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        password = None
        while True:
            try:
                items = self.controller.read_statement(path, password)
                break
            except PasswordRequired:
                # the password is used only to open the file on this computer; it is never saved
                password = simpledialog.askstring("비밀번호", "파일이 잠겨 있어요. 파일 비밀번호를 입력하세요.\n"
                                                  "(은행 파일은 보통 생년월일 6자리)", show="*", parent=self.root)
                if not password:
                    return
            except ValueError as e:
                if "비밀번호" in str(e):
                    messagebox.showerror("오류", str(e))
                    password = None
                    continue
                messagebox.showerror("오류", str(e))
                return
        if not items:
            messagebox.showinfo("안내", "불러올 거래가 없어요.")
            return
        self.show_import_preview(items)

    def show_import_preview(self, items):
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("거래내역 불러오기")
        dialog.geometry("860x560")
        dialog.configure(fg_color=COLOR["page"])
        dialog.transient(self.root)

        n_out = sum(1 for i in items if i["kind"] == "지출")
        ctk.CTkLabel(dialog, text=f"거래 {len(items)}건을 찾았어요 (지출 {n_out}건 · 수입 {len(items) - n_out}건)",
                     font=font(17, "bold"), text_color=COLOR["text"]).pack(anchor="w", padx=20, pady=(16, 2))
        ctk.CTkLabel(dialog, text="카테고리는 가게 이름으로 자동 분류했어요. '포함' 칸을 클릭하면 제외할 수 있어요. "
                                  "\n카테고리를 바꾸면 다음부터 그 가게는 그 카테고리로 분류돼요.",
                     font=font(12), text_color=COLOR["muted"]).pack(anchor="w", padx=20, pady=(0, 10))

        table = ctk.CTkFrame(dialog, fg_color=COLOR["card"], corner_radius=RADIUS + 4)
        table.pack(fill="both", expand=True, padx=20)
        holder, tree = self.make_table(table, ("포함", "날짜", "구분", "내용", "금액", "카테고리"),
                                       (50, 100, 60, 260, 110, 110))
        holder.pack(fill="both", expand=True, padx=8, pady=8)
        included = [True] * len(items)
        original = [item["category"] for item in items]

        def render(index):
            item = items[index]
            tree.item(str(index), values=("✓" if included[index] else "", item["date"], item["kind"],
                                          item["name"], format_won(item["amount"]), item["category"]))

        for index, item in enumerate(items):
            tree.insert("", tk.END, iid=str(index), values=())
            render(index)

        def toggle(event):
            row = tree.identify_row(event.y)
            if row and tree.identify_column(event.x) == "#1":  # click on the 포함 column
                included[int(row)] = not included[int(row)]
                render(int(row))
        tree.bind("<Button-1>", toggle, add="+")

        bottom = ctk.CTkFrame(dialog, fg_color="transparent")
        bottom.pack(fill="x", padx=20, pady=14)
        ctk.CTkLabel(bottom, text="선택한 행의 카테고리", font=font(13), text_color=COLOR["muted"]).pack(side="left")
        expense_categories = self.controller.get_categories()
        category_menu = self.option(bottom, expense_categories, width=120)
        category_menu.pack(side="left", padx=8)

        def change_category():
            for row in tree.selection():
                index = int(row)
                if items[index]["kind"] == "지출":
                    new = category_menu.get()
                    # same merchant elsewhere in this file gets the same category
                    for j, other in enumerate(items):
                        if other["kind"] == "지출" and other["name"] == items[index]["name"]:
                            other["category"] = new
                            render(j)
        self.secondary_button(bottom, "바꾸기", change_category, width=70).pack(side="left")

        def save():
            chosen = [item for item, keep in zip(items, included) if keep]
            changed = {(item["name"], item["category"]) for item, before in zip(items, original)
                       if item["kind"] == "지출" and item["category"] != before}
            before_alerts = self.controller.get_budget_alerts()
            saved, skipped = self.controller.save_statement(chosen, changed)
            dialog.destroy()
            self.update_categories()
            self.refresh_all()
            message = f"{saved}건을 기록했어요."
            if skipped:
                message += f"\n이미 기록된 {skipped}건은 건너뛰었어요."
            messagebox.showinfo("불러오기 완료", message)
            self.warn_if_budget_crossed(before_alerts)

        self.primary_button(bottom, "불러오기", save, width=100).pack(side="right")
        self.secondary_button(bottom, "취소", dialog.destroy, width=70).pack(side="right", padx=8)
        dialog.after(100, dialog.grab_set)

    # ================================================================ income
    INCOME_SOURCES = ["용돈", "아르바이트", "장학금", "기타"]

    def setup_income_page(self, page):
        self.page_title(page, "수입", "용돈, 아르바이트, 장학금 같은 수입을 기록해요.")

        form = self.card(page, row=2, column=0)
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        self.income_amount_entry = self.entry(inner, "금액 (예: 300,000)", width=150)
        self.income_amount_entry.grid(row=0, column=0, padx=(0, 8))
        # Combobox: pick a common source or type a new one
        self.income_source = ctk.CTkComboBox(inner, values=self.INCOME_SOURCES, width=130, height=36,
                                             corner_radius=RADIUS, font=font(14), dropdown_font=font(14),
                                             border_color=COLOR["border"], button_color=COLOR["border"])
        self.income_source.set(self.INCOME_SOURCES[0])
        self.income_source.grid(row=0, column=1, padx=8)
        self.income_date_entry = self.make_date_entry(inner)
        self.income_date_entry.grid(row=0, column=2, padx=8)
        self.income_desc_entry = self.entry(inner, "메모 (선택)", width=170)
        self.income_desc_entry.grid(row=0, column=3, padx=8)
        self.primary_button(inner, "수입 추가", self.add_income).grid(row=0, column=4, padx=(8, 0))

        table_card = self.card(page, row=3, column=0, pady=(18, 0))
        page.grid_rowconfigure(3, weight=1)
        holder, self.income_tree = self.make_table(table_card, ("날짜", "항목", "금액", "메모"),
                                                   (120, 120, 130, 320))
        holder.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        footer = ctk.CTkFrame(table_card, fg_color="transparent")
        footer.pack(fill="x", padx=12, pady=(0, 12))
        self.income_total_label = ctk.CTkLabel(footer, text="", font=font(13), text_color=COLOR["muted"])
        self.income_total_label.pack(side="left", padx=6)
        self.secondary_button(footer, "삭제", self.delete_selected_income, width=70).pack(side="right", padx=4)

    def load_incomes(self):
        rows = self.controller.get_incomes()
        self.income_tree.delete(*self.income_tree.get_children())
        for income_id, amount, source, day, description in reversed(rows):
            self.income_tree.insert("", tk.END, iid=str(income_id),
                                    values=(day, source, format_won(amount), description))
        income, _, _ = self.controller.get_month_summary()
        self.income_total_label.configure(text=f"{len(rows)}건 · 이번 달 수입 {format_won(income)}")

    def add_income(self):
        try:
            amount = parse_amount(self.income_amount_entry.get())
            source = self.income_source.get().strip()
            day = self.income_date_entry.get_date().strftime("%Y-%m-%d")
            self.controller.add_income(amount, source, day, self.income_desc_entry.get().strip())
        except ValueError as e:
            messagebox.showerror("오류", str(e))
            return
        self.income_amount_entry.delete(0, tk.END)
        self.income_desc_entry.delete(0, tk.END)
        self.root.focus()
        self.refresh_all()

    def delete_selected_income(self):
        selection = self.income_tree.selection()
        if not selection:
            messagebox.showwarning("안내", "목록에서 수입을 먼저 선택하세요.")
            return
        if messagebox.askyesno("삭제 확인", "선택한 수입을 삭제할까요?"):
            self.controller.delete_income(int(selection[0]))
            self.refresh_all()

    # ================================================================ budget
    @staticmethod
    def ratio_color(ratio):
        state = level(ratio)
        return COLOR["expense"] if state == "over" else COLOR["warn"] if state == "warn" else COLOR["accent"]

    def warn_if_budget_crossed(self, before):
        """Pop up a warning when this expense pushed a budget past 80% or 100%."""
        order = {None: 0, "warn": 1, "over": 2}
        after = self.controller.get_budget_alerts()
        for name, state in after.items():
            if order[state] > order[before.get(name)]:
                target = "이번 달 전체 예산" if name == "전체" else f"'{name}' 예산"
                if state == "over":
                    messagebox.showwarning("예산 초과", f"{target}을 넘었어요!")
                else:
                    messagebox.showwarning("예산 주의", f"{target}의 80%를 넘었어요.")

    def setup_budget_page(self, page):
        self.page_title(page, "예산", "한 달 예산을 정하면 하루에 쓸 수 있는 돈을 계산해 드려요.")

        form = self.card(page, row=2, column=0)
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        ctk.CTkLabel(inner, text="월 전체 예산", font=font(14, "bold"), text_color=COLOR["text"],
                     width=110, anchor="w").grid(row=0, column=0, sticky="w")
        self.total_budget_entry = self.entry(inner, "예: 600,000", width=160)
        self.total_budget_entry.grid(row=0, column=1, padx=8, sticky="w")
        self.primary_button(inner, "저장", lambda: self.save_budget(None), width=70).grid(row=0, column=2, sticky="w")

        ctk.CTkLabel(inner, text="카테고리 예산", font=font(14, "bold"), text_color=COLOR["text"],
                     width=110, anchor="w").grid(row=1, column=0, sticky="w", pady=(12, 0))
        self.budget_category_menu = self.option(inner, self.controller.get_categories() or [""])
        self.budget_category_menu.grid(row=1, column=1, padx=8, sticky="w", pady=(12, 0))
        self.category_budget_entry = self.entry(inner, "예: 200,000", width=160)
        self.category_budget_entry.grid(row=1, column=2, padx=(0, 8), sticky="w", pady=(12, 0))
        self.primary_button(inner, "저장", lambda: self.save_budget(self.budget_category_menu.get()),
                            width=70).grid(row=1, column=3, sticky="w", pady=(12, 0))

        status_card = self.card(page, row=3, column=0, pady=(18, 0))
        page.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(status_card, text="이번 달 예산 사용 현황", font=font(16, "bold"),
                     text_color=COLOR["text"]).pack(anchor="w", padx=20, pady=(16, 6))
        self.budget_list = ctk.CTkScrollableFrame(status_card, scrollbar_button_color="#D4D4D8", scrollbar_button_hover_color="#A1A1AA",
            fg_color="transparent")
        self.budget_list.pack(fill="both", expand=True, padx=8, pady=(0, 12))

    def save_budget(self, category):
        entry = self.total_budget_entry if category is None else self.category_budget_entry
        try:
            self.controller.set_budget(category, parse_amount(entry.get()))
        except ValueError as e:
            messagebox.showerror("오류", str(e))
            return
        entry.delete(0, tk.END)
        self.root.focus()
        self.refresh_all()

    def delete_budget(self, name):
        if messagebox.askyesno("삭제 확인", f"'{name}' 예산을 삭제할까요?"):
            self.controller.delete_budget(None if name == "전체" else name)
            self.refresh_all()

    def load_budgets(self):
        for widget in self.budget_list.winfo_children():
            widget.destroy()
        rows = self.controller.get_budget_status()
        if not rows:
            ctk.CTkLabel(self.budget_list, text="아직 정한 예산이 없어요. 위에서 월 예산부터 정해 보세요.",
                         font=font(13), text_color=COLOR["muted"]).pack(anchor="w", padx=12, pady=8)
        for name, budget, spent, ratio in rows:
            row = ctk.CTkFrame(self.budget_list, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=6)
            ctk.CTkLabel(row, text=name, font=font(14, "bold" if name == "전체" else "normal"),
                         text_color=COLOR["text"], width=80, anchor="w").pack(side="left")
            bar = ctk.CTkProgressBar(row, height=10, corner_radius=5, fg_color=COLOR["bg"],
                                     progress_color=self.ratio_color(ratio))
            bar.set(min(ratio, 1))
            bar.pack(side="left", fill="x", expand=True, padx=10)
            ctk.CTkButton(row, text="삭제", width=50, height=26, corner_radius=8, font=font(12),
                          fg_color="transparent", text_color=COLOR["muted"], hover_color=COLOR["bg"],
                          command=lambda n=name: self.delete_budget(n)).pack(side="right")
            ctk.CTkLabel(row, text=f"{format_won(spent)} / {format_won(budget)}  ({ratio:.0%})",
                         font=font(13), text_color=self.ratio_color(ratio) if level(ratio) else COLOR["muted"],
                         width=220, anchor="e").pack(side="right")

    # ================================================================ fixed costs
    def setup_recurring_page(self, page):
        self.page_title(page, "고정지출", "월세, 관리비, 통신비처럼 매달 나가는 돈을 한 번만 등록하면 자동으로 기록해요.")

        form = self.card(page, row=2, column=0)
        inner = ctk.CTkFrame(form, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        self.recurring_name_entry = self.entry(inner, "이름 (예: 월세)", width=150)
        self.recurring_name_entry.grid(row=0, column=0, padx=(0, 8))
        self.recurring_amount_entry = self.entry(inner, "금액", width=130)
        self.recurring_amount_entry.grid(row=0, column=1, padx=8)
        self.recurring_category_menu = self.option(inner, self.controller.get_categories() or [""], width=120)
        self.recurring_category_menu.grid(row=0, column=2, padx=8)
        self.recurring_day_menu = self.option(inner, [f"매월 {d}일" for d in range(1, 32)], width=110)
        self.recurring_day_menu.set(f"매월 {date.today().day}일")
        self.recurring_day_menu.grid(row=0, column=3, padx=8)
        self.primary_button(inner, "등록", self.add_recurring, width=70).grid(row=0, column=4, padx=(8, 0))
        self.record_now_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(inner, text="날짜가 지났으면 이번 달 것도 지금 기록하기", variable=self.record_now_var,
                        font=font(12), text_color=COLOR["muted"], checkbox_width=18, checkbox_height=18,
                        corner_radius=4, fg_color=COLOR["accent"],
                        border_color="#A1A1AA", hover_color=COLOR["accent_hover"], border_width=1).grid(row=1, column=0, columnspan=5,
                                                                         sticky="w", pady=(10, 0))

        list_card = self.card(page, row=3, column=0, pady=(18, 0))
        page.grid_rowconfigure(3, weight=1)
        header = ctk.CTkFrame(list_card, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 6))
        ctk.CTkLabel(header, text="등록된 고정지출", font=font(16, "bold"),
                     text_color=COLOR["text"]).pack(side="left")
        self.recurring_total_label = ctk.CTkLabel(header, text="", font=font(13), text_color=COLOR["muted"])
        self.recurring_total_label.pack(side="right")
        self.recurring_list = ctk.CTkScrollableFrame(list_card, scrollbar_button_color="#D4D4D8", scrollbar_button_hover_color="#A1A1AA",
            fg_color="transparent")
        self.recurring_list.pack(fill="both", expand=True, padx=8, pady=(0, 12))

    def add_recurring(self):
        try:
            day = int(self.recurring_day_menu.get().replace("매월", "").replace("일", "").strip())
            self.controller.add_recurring(self.recurring_name_entry.get().strip(),
                                          parse_amount(self.recurring_amount_entry.get()),
                                          self.recurring_category_menu.get(), day,
                                          self.record_now_var.get())
        except ValueError as e:
            messagebox.showerror("오류", str(e))
            return
        self.recurring_name_entry.delete(0, tk.END)
        self.recurring_amount_entry.delete(0, tk.END)
        self.record_now_var.set(False)
        self.root.focus()
        self.controller.apply_recurring()
        self.refresh_all()

    def delete_recurring(self, item_id, name):
        if messagebox.askyesno("삭제 확인", f"'{name}' 고정지출을 삭제할까요?\n이미 기록된 지출은 그대로 남아요."):
            self.controller.delete_recurring(item_id)
            self.refresh_all()

    def load_recurring(self):
        for widget in self.recurring_list.winfo_children():
            widget.destroy()
        rows = self.controller.get_recurring_status()
        self.recurring_total_label.configure(text=f"매달 {format_won(sum(r[2] for r in rows))}")
        if not rows:
            ctk.CTkLabel(self.recurring_list, text="등록된 고정지출이 없어요.", font=font(13),
                         text_color=COLOR["muted"]).pack(anchor="w", padx=12, pady=8)
        for item_id, name, amount, category, day, paid_on, recorded, days in rows:
            row = ctk.CTkFrame(self.recurring_list, fg_color=COLOR["card"], corner_radius=RADIUS,
                               border_width=1, border_color=COLOR["border"])
            row.pack(fill="x", padx=8, pady=4)
            ctk.CTkLabel(row, text=name, font=font(14, "bold"), text_color=COLOR["text"],
                         width=110, anchor="w").pack(side="left", padx=(14, 0), pady=10)
            ctk.CTkLabel(row, text=f"{category} · 매월 {day}일", font=font(13),
                         text_color=COLOR["muted"]).pack(side="left", padx=8)
            ctk.CTkButton(row, text="삭제", width=50, height=26, corner_radius=8, font=font(12),
                          fg_color="transparent", text_color=COLOR["muted"], hover_color=COLOR["border"],
                          command=lambda i=item_id, n=name: self.delete_recurring(i, n)).pack(side="right", padx=8)
            if recorded == "recorded":
                state, color = "이번 달 기록됨", COLOR["income"]
            elif recorded == "skipped":
                state, color = "다음 달부터", COLOR["muted"]
            else:
                state, color = f"D-{days} ({paid_on.month}/{paid_on.day})", COLOR["accent"] if days > 3 else COLOR["warn"]
            ctk.CTkLabel(row, text=state, font=font(13, "bold"), text_color=color,
                         width=120, anchor="e").pack(side="right", padx=8)
            ctk.CTkLabel(row, text=format_won(amount), font=font(14, "bold"), text_color=COLOR["text"],
                         width=110, anchor="e").pack(side="right")

    # ================================================================ report
    def setup_report_page(self, page):
        self.page_title(page, "리포트", "한 달 지출을 지난달과 비교하고, PDF 리포트로 저장할 수 있어요.")

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        months = self.controller.get_report_months()
        self.report_month = self.option(top, [self.month_label(m) for m in months], width=130)
        self.report_month.configure(command=lambda _: self.draw_chart())
        self.report_month.pack(side="left", padx=(0, 8))
        self.chart_switch = ctk.CTkSegmentedButton(top, values=["월간 요약", "카테고리별", "월별 추이"], font=font(14),
                                                   height=36, fg_color=COLOR["bg"], selected_color=COLOR["card"],
                                                   selected_hover_color=COLOR["card"],
                                                   unselected_color=COLOR["bg"],
                                                   unselected_hover_color=COLOR["border"],
                                                   text_color=COLOR["text"], corner_radius=RADIUS,
                                                   command=lambda _: self.draw_chart())
        self.chart_switch.set("월간 요약")
        self.chart_switch.pack(side="left")
        for text, command in [("DB로 내보내기", self.export_to_sqlite), ("CSV로 내보내기", self.export_to_csv)]:
            self.secondary_button(top, text, command, width=110).pack(side="right", padx=4)
        self.primary_button(top, "리포트 PDF 저장", self.export_to_pdf, width=130).pack(side="right", padx=4)

        chart_card = self.card(page, row=3, column=0)
        page.grid_rowconfigure(3, weight=1)
        self.insight_box = ctk.CTkFrame(chart_card, fg_color="transparent")
        self.insight_box.pack(fill="x", padx=20, pady=(14, 0))
        self.figure = Figure(figsize=(7, 3.8), dpi=100, facecolor=COLOR["card"])
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart_card)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=16, pady=(4, 16))

    @staticmethod
    def month_label(year_month):
        year, month = year_month.split("-")
        return f"{year}년 {int(month)}월"

    def selected_month(self):
        text = self.report_month.get()  # e.g. '2026년 12월'
        year, month = text.replace("월", "").split("년")
        return f"{int(year)}-{int(month):02d}"

    def draw_chart(self):
        # keep the month list up to date (new data may add a month)
        labels = [self.month_label(m) for m in self.controller.get_report_months()]
        self.report_month.configure(values=labels)
        if self.report_month.get() not in labels:
            self.report_month.set(labels[0])
        month = self.selected_month()
        mode = self.chart_switch.get()

        for widget in self.insight_box.winfo_children():
            widget.destroy()
        self.figure.clear()

        if mode == "월간 요약":
            r = self.controller.build_report(month)
            numbers = ctk.CTkFrame(self.insight_box, fg_color="transparent")
            numbers.pack(fill="x")
            for label, value, color in [("수입", r["income"], COLOR["income"]), ("지출", r["expense"], COLOR["expense"]),
                                        ("남은 돈", r["balance"], COLOR["expense"] if r["balance"] < 0 else COLOR["text"]),
                                        ("하루 평균", r["daily_average"], COLOR["text"])]:
                cell = ctk.CTkFrame(numbers, fg_color="transparent")
                cell.pack(side="left", padx=(0, 28))
                ctk.CTkLabel(cell, text=label, font=font(12), text_color=COLOR["muted"]).pack(anchor="w")
                ctk.CTkLabel(cell, text=format_won(value), font=font(18, "bold"), text_color=color).pack(anchor="w")
            for line in r["insights"] or ["이 달에는 지출 기록이 없어요."]:
                ctk.CTkLabel(self.insight_box, text="·  " + line, font=font(13), text_color=COLOR["text"],
                             anchor="w").pack(anchor="w", pady=1)
            draw_summary(self.figure, r)
        else:
            df = pd.DataFrame(self.controller.get_expenses(),
                              columns=["id", "amount", "category", "date", "description"])
            ax = self.figure.add_subplot(111)
            ax.set_facecolor(COLOR["card"])
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            if mode == "카테고리별":
                df = df[df["date"].str.startswith(month)]
            if df.empty:
                ax.text(0.5, 0.5, "지출 기록이 없어요", ha="center", va="center", color=COLOR["muted"])
                ax.axis("off")
            elif mode == "카테고리별":
                totals = df.groupby("category")["amount"].sum().sort_values()
                ax.barh(totals.index, totals.values, color=COLOR["accent"], height=0.6)
                ax.set_title(f"{self.month_label(month)} 카테고리별 지출", loc="left", fontsize=13, color=COLOR["text"])
                for y, value in enumerate(totals.values):
                    ax.text(value, y, f"  {format_won(value)}", va="center", fontsize=9, color=COLOR["muted"])
                ax.spines["left"].set_visible(False)
                ax.tick_params(axis="y", length=0)
                ax.xaxis.set_visible(False)
                ax.spines["bottom"].set_visible(False)
            else:
                df["month"] = df["date"].str[:7]
                totals = df.groupby("month")["amount"].sum()
                ax.bar(totals.index, totals.values, color=COLOR["accent"], width=0.6)
                ax.set_title("월별 지출 합계", loc="left", fontsize=13, color=COLOR["text"])
                ax.yaxis.set_major_formatter(lambda v, _: f"{int(v):,}")
                ax.grid(axis="y", color=COLOR["border"], linewidth=0.8)
                ax.set_axisbelow(True)
            self.figure.tight_layout()
        self.canvas.draw()

    def _export(self, kind, extension, label, export):
        file_path = filedialog.asksaveasfilename(defaultextension=extension,
                                                 filetypes=[(label, f"*{extension}")])
        if file_path:
            try:
                export(file_path)
                messagebox.showinfo("완료", f"{file_path}에 저장했습니다.")
            except Exception as e:
                messagebox.showerror("오류", f"{kind}로 내보내는 중 오류가 발생했습니다: {e}")

    def export_to_csv(self):
        self._export("CSV", ".csv", "CSV 파일", self.controller.export_to_csv)

    def export_to_pdf(self):
        # the monthly report replaces the original one-table PDF export
        month = self.selected_month()
        self._export("PDF", ".pdf", "PDF 파일", lambda path: self.controller.save_report_pdf(month, path))

    def export_to_sqlite(self):
        self._export("DB", ".db", "SQLite 파일", self.controller.export_to_sqlite)

    # ================================================================ settings
    def setup_settings_page(self, page):
        self.page_title(page, "설정", "지출 카테고리를 관리해요.")
        box = self.card(page, row=2, column=0)
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=16)

        add_row = ctk.CTkFrame(inner, fg_color="transparent")
        add_row.pack(fill="x")
        self.new_category_entry = self.entry(add_row, "새 카테고리 (예: 월세)", width=220)
        self.new_category_entry.pack(side="left")
        self.primary_button(add_row, "추가", self.add_new_category, width=70).pack(side="left", padx=8)
        self.new_category_entry.bind("<Return>", lambda e: self.add_new_category())

        self.category_list = ctk.CTkScrollableFrame(inner, scrollbar_button_color="#D4D4D8", scrollbar_button_hover_color="#A1A1AA",
            height=300, fg_color=COLOR["card"],
                                                    corner_radius=RADIUS)
        self.category_list.pack(fill="both", expand=True, pady=(14, 0))

    def load_categories(self):
        for widget in self.category_list.winfo_children():
            widget.destroy()
        for category in self.controller.get_categories():
            row = ctk.CTkFrame(self.category_list, fg_color=COLOR["card"], corner_radius=RADIUS,
                               border_width=1, border_color=COLOR["border"])
            row.pack(fill="x", pady=3, padx=4)
            ctk.CTkLabel(row, text=category, font=font(14), text_color=COLOR["text"]).pack(
                side="left", padx=14, pady=8)
            ctk.CTkButton(row, text="삭제", width=56, height=28, corner_radius=8, font=font(12),
                          fg_color="transparent", text_color=COLOR["expense"],
                          hover_color="#FDECEC",
                          command=lambda c=category: self.remove_category(c)).pack(side="right", padx=8)

    def add_new_category(self):
        category = self.new_category_entry.get().strip()
        if category:
            self.controller.add_category(category)
            self.preferences.add_category(category)  # warns if it already existed
            self.new_category_entry.delete(0, tk.END)
            self.update_categories()

    def remove_category(self, category):
        if messagebox.askyesno("삭제 확인", f"'{category}' 카테고리를 삭제할까요?\n이미 기록된 지출은 그대로 남아요."):
            self.controller.remove_category(category)
            self.preferences.remove_category(category)
            self.update_categories()

    def update_categories(self):
        categories = self.controller.get_categories()
        self.category_menu.configure(values=categories or [""])
        if self.category_menu.get() not in categories:
            self.category_menu.set(categories[0] if categories else "")
        self.filter_category.configure(values=["전체"] + categories)
        for menu in (self.budget_category_menu, self.recurring_category_menu):
            menu.configure(values=categories or [""])
            if menu.get() not in categories:
                menu.set(categories[0] if categories else "")
        self.load_categories()

    # ================================================================ refresh
    def refresh_all(self):
        """Redraw every page from the database after any change."""
        self.controller.apply_recurring()  # in case the app stayed open past a payment day
        self.refresh_home()
        self.load_expenses()
        self.load_incomes()
        self.load_budgets()
        self.load_recurring()
        self.load_categories()
        self.draw_chart()
