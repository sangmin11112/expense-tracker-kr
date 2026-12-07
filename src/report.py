"""Monthly report (new module, not in the original project).

build_report() compares one month with the month before it and writes short sentences
about what changed. The same numbers are drawn in the app (draw_summary) and saved as an
A4 PDF (save_pdf).
"""
import calendar
from datetime import date

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.backends.backend_pdf import PdfPages

# shadcn/ui zinc palette (primary, muted, destructive, foreground)
ACCENT, GREY, RED, TEXT = "#18181B", "#D4D4D8", "#DC2626", "#09090B"


def won(value):
    return f"{int(round(value)):,}원"


def ieyo(word):
    """Korean ending after a noun: '외식이에요' but '장보기예요' (depends on the final consonant)."""
    last = word[-1] if word else ""
    has_final = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 != 0
    return f"{word}{'이에요' if has_final else '예요'}"


def previous_month(year_month):
    year, month = map(int, year_month.split("-"))
    return f"{year - 1}-12" if month == 1 else f"{year}-{month - 1:02d}"


class MonthlyReport:
    def __init__(self, conn):
        self.conn = conn

    def _frame(self, table, columns):
        return pd.read_sql_query(f"SELECT {', '.join(columns)} FROM {table}", self.conn)

    def months(self):
        """Months that have any expense, newest first, e.g. ['2026-12', '2026-11']."""
        df = self._frame("expenses", ["date"])
        return sorted({d[:7] for d in df["date"]}, reverse=True)

    def build(self, year_month):
        expenses = self._frame("expenses", ["amount", "category", "date", "description"])
        incomes = self._frame("incomes", ["amount", "date"])
        prev = previous_month(year_month)
        this = expenses[expenses["date"].str.startswith(year_month)]
        last = expenses[expenses["date"].str.startswith(prev)]

        by_cat = pd.DataFrame({
            "this": this.groupby("category")["amount"].sum(),
            "last": last.groupby("category")["amount"].sum(),
        }).fillna(0)
        by_cat["diff"] = by_cat["this"] - by_cat["last"]
        by_cat = by_cat.sort_values("this", ascending=False)

        year, month = map(int, year_month.split("-"))
        days_in_month = calendar.monthrange(year, month)[1]
        today = date.today()
        days_counted = today.day if (today.year, today.month) == (year, month) else days_in_month

        daily = this.groupby("date")["amount"].sum()
        cumulative = [daily[daily.index <= f"{year_month}-{d:02d}"].sum() for d in range(1, days_counted + 1)]

        is_fixed = this["description"].fillna("").str.startswith("[고정]")
        cur = self.conn.cursor()
        cur.execute("SELECT amount FROM budgets WHERE category='__total__'")
        row = cur.fetchone()

        report = {
            "month": year_month,
            "prev": prev,
            "expense": this["amount"].sum(),
            "prev_expense": last["amount"].sum(),
            "income": incomes[incomes["date"].str.startswith(year_month)]["amount"].sum(),
            "fixed": this[is_fixed]["amount"].sum(),
            "variable": this[~is_fixed]["amount"].sum(),
            "count": len(this),
            "daily_average": this["amount"].sum() / days_counted,
            "by_category": by_cat,
            "top": this.sort_values("amount", ascending=False).head(5),
            "cumulative": cumulative,
            "days_in_month": days_in_month,
            "budget": row[0] if row else None,
        }
        report["balance"] = report["income"] - report["expense"]
        report["insights"] = self._insights(report)
        return report

    def _insights(self, r):
        lines = []
        month = int(r["month"][5:])
        if r["prev_expense"]:
            diff = r["expense"] - r["prev_expense"]
            pct = diff / r["prev_expense"]
            lines.append(f"{month}월 지출은 지난달보다 {won(abs(diff))}({abs(pct):.0%}) "
                         f"{'늘었어요' if diff > 0 else '줄었어요'}.")
        changed = r["by_category"][r["by_category"]["last"] > 0]
        if not changed.empty:
            up = changed["diff"].idxmax()
            if changed.loc[up, "diff"] > 0:
                lines.append(f"가장 많이 늘어난 건 {ieyo(up)} (+{won(changed.loc[up, 'diff'])}).")
            down = changed["diff"].idxmin()
            if changed.loc[down, "diff"] < 0:
                lines.append(f"가장 많이 줄인 건 {ieyo(down)} (-{won(-changed.loc[down, 'diff'])}).")
        if not r["by_category"].empty and r["expense"]:
            top = r["by_category"].index[0]
            lines.append(f"지출의 {r['by_category'].loc[top, 'this'] / r['expense']:.0%}가 {top}에 쓰였어요.")
        if r["expense"]:
            lines.append(f"고정지출 {won(r['fixed'])} · 변동지출 {won(r['variable'])} "
                         f"(고정 비율 {r['fixed'] / r['expense']:.0%})")
        if r["budget"]:
            used = r["expense"] / r["budget"]
            lines.append(f"월 예산 {won(r['budget'])}의 {used:.0%}를 썼어요."
                         + (" 예산을 넘었어요!" if used > 1 else ""))
        return lines


def draw_summary(fig, r):
    """Two charts: spending by category (this vs last month) and the month's running total."""
    left = fig.add_subplot(1, 2, 1)
    right = fig.add_subplot(1, 2, 2)
    _summary_axes(left, right, r)
    fig.tight_layout()


def save_pdf(r, path):
    """One A4 page: key numbers, sentences, the two charts and two tables."""
    fig = Figure(figsize=(8.27, 11.69))
    year, month = r["month"].split("-")
    fig.text(0.07, 0.955, f"{year}년 {int(month)}월 가계부 리포트", fontsize=20, weight="bold", color=TEXT)
    fig.text(0.07, 0.935, f"작성일 {date.today().isoformat()} · 자취생 가계부", fontsize=9, color="#6B7280")

    cards = [("수입", r["income"]), ("지출", r["expense"]), ("남은 돈", r["balance"]), ("하루 평균 지출", r["daily_average"])]
    for i, (label, value) in enumerate(cards):
        x = 0.07 + i * 0.225
        fig.text(x, 0.895, label, fontsize=9, color="#6B7280")
        fig.text(x, 0.87, won(value), fontsize=15, weight="bold",
                 color=RED if (label == "남은 돈" and value < 0) or label == "지출" else TEXT)

    for i, line in enumerate(r["insights"]):
        fig.text(0.07, 0.825 - i * 0.022, f"·  {line}", fontsize=10, color=TEXT)

    charts = fig.add_gridspec(1, 2, left=0.07, right=0.95, top=0.66, bottom=0.44, wspace=0.35)
    left, right = fig.add_subplot(charts[0, 0]), fig.add_subplot(charts[0, 1])
    _summary_axes(left, right, r)

    table_ax = fig.add_axes([0.07, 0.08, 0.86, 0.3])
    table_ax.axis("off")
    rows = [[cat, won(v["this"]), won(v["last"]), ("+" if v["diff"] > 0 else "") + won(v["diff"])]
            for cat, v in r["by_category"].iterrows()][:10]
    if rows:
        table = table_ax.table(cellText=rows, colLabels=["카테고리", f"{int(month)}월", "지난달", "증감"],
                               loc="upper left", cellLoc="right", colLoc="center", bbox=[0, 0.45, 0.58, 0.55])
        table.auto_set_font_size(False)
        table.set_fontsize(9)
    top = [[d[5:].replace("-", "/"), desc or cat, won(a)] for a, cat, d, desc in
           r["top"][["amount", "category", "date", "description"]].itertuples(index=False)]
    if top:
        table_ax.text(0.62, 1.03, "가장 큰 지출 5건", fontsize=10, weight="bold", transform=table_ax.transAxes)
        table2 = table_ax.table(cellText=top, colLabels=["날짜", "내용", "금액"], loc="upper right",
                                cellLoc="left", colLoc="center", bbox=[0.62, 0.55, 0.38, 0.45])
        table2.auto_set_font_size(False)
        table2.set_fontsize(9)
    table_ax.text(0, 1.03, "카테고리별 비교", fontsize=10, weight="bold", transform=table_ax.transAxes)

    with PdfPages(path) as pdf:
        pdf.savefig(fig)


def _summary_axes(left, right, r):
    """Draw both charts on two existing axes (shared by the app screen and the PDF)."""
    for ax in (left, right):
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(labelsize=8)
    cats = r["by_category"].head(7).iloc[::-1]
    if cats.empty:
        left.text(0.5, 0.5, "지출 기록이 없어요", ha="center", va="center", color=GREY,
                  transform=left.transAxes)
    else:
        y = range(len(cats))
        left.barh([i + 0.2 for i in y], cats["this"], height=0.38, color=ACCENT, label=f"{int(r['month'][5:])}월")
        left.barh([i - 0.2 for i in y], cats["last"], height=0.38, color=GREY, label=f"{int(r['prev'][5:])}월")
        left.set_yticks(list(y))
        left.set_yticklabels(cats.index)
        left.xaxis.set_major_formatter(lambda v, _: f"{int(v / 10000)}만" if v else "0")
        left.legend(frameon=False, fontsize=8, loc="lower right")
        left.tick_params(axis="y", length=0)
    left.set_title("카테고리별 지출 (지난달 비교)", loc="left", fontsize=10, color=TEXT)
    days = list(range(1, len(r["cumulative"]) + 1))
    right.plot(days, r["cumulative"], color=ACCENT, linewidth=2, label="누적 지출")
    if r["budget"]:
        right.plot([0, r["days_in_month"]], [0, r["budget"]], color=GREY, linestyle="--", linewidth=1.2,
                   label="예산 페이스")
    right.set_xlim(0, r["days_in_month"])
    right.yaxis.set_major_formatter(lambda v, _: f"{int(v / 10000)}만" if v else "0")
    right.grid(axis="y", color="#E4E4E7", linewidth=0.8)
    right.set_axisbelow(True)
    right.legend(frameon=False, fontsize=8, loc="upper left")
    right.set_title("누적 지출", loc="left", fontsize=10, color=TEXT)
