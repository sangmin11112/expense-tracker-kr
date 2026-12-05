"""Monthly budgets and the daily spending allowance (new module, not in the original project).

A budget is stored per category, plus one row named TOTAL for the whole month.
All amounts are compared with the expenses recorded in the current month.
"""
import calendar
from datetime import date

TOTAL = "__total__"   # key used for the whole-month budget
WARN_RATIO = 0.8      # warn at 80% of a budget, alert again at 100%


def level(ratio):
    """'over' at 100% or more, 'warn' from 80%, otherwise None."""
    if ratio >= 1:
        return "over"
    if ratio >= WARN_RATIO:
        return "warn"
    return None


class BudgetManager:
    def __init__(self, conn):
        self.conn = conn
        self.cursor = conn.cursor()
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS budgets (
                                category TEXT PRIMARY KEY,
                                amount REAL)''')
        self.conn.commit()

    # ---------- storing budgets ----------
    def set_budget(self, category, amount):
        self.cursor.execute('INSERT OR REPLACE INTO budgets (category, amount) VALUES (?, ?)',
                            (category, amount))
        self.conn.commit()

    def delete_budget(self, category):
        self.cursor.execute('DELETE FROM budgets WHERE category=?', (category,))
        self.conn.commit()

    def get_budgets(self):
        self.cursor.execute('SELECT category, amount FROM budgets')
        return dict(self.cursor.fetchall())

    # ---------- comparing with spending ----------
    def _spent(self, today, category=None, before_today=False, only_today=False):
        sql = 'SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE date LIKE ?'
        params = [today.strftime("%Y-%m") + "-%"]
        if category:
            sql += ' AND category=?'
            params.append(category)
        if before_today:
            sql += ' AND date < ?'
            params.append(today.isoformat())
        if only_today:
            sql += ' AND date = ?'
            params.append(today.isoformat())
        self.cursor.execute(sql, params)
        return self.cursor.fetchone()[0]

    def status(self, today=None):
        """[(name, budget, spent, ratio)] for the total budget first, then each category."""
        today = today or date.today()
        rows = []
        budgets = self.get_budgets()
        if TOTAL in budgets:
            spent = self._spent(today)
            rows.append(("전체", budgets[TOTAL], spent, spent / budgets[TOTAL] if budgets[TOTAL] else 0))
        for category, amount in sorted(budgets.items()):
            if category == TOTAL:
                continue
            spent = self._spent(today, category)
            rows.append((category, amount, spent, spent / amount if amount else 0))
        return rows

    def alerts(self, today=None):
        """{name: 'warn' | 'over'} for every budget at 80% or more."""
        return {name: level(ratio) for name, _, _, ratio in self.status(today) if level(ratio)}

    def daily_allowance(self, today=None, reserved=0):
        """How much can still be spent today so the monthly budget lasts.

        per_day = (monthly budget - spent before today - reserved) / days left (including today)
        `reserved` is money set aside for fixed costs that have not been paid yet this month.
        Returns None when no monthly budget is set.
        """
        today = today or date.today()
        budget = self.get_budgets().get(TOTAL)
        if not budget:
            return None
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        days_left = days_in_month - today.day + 1
        spent_before = self._spent(today, before_today=True)
        spent_today = self._spent(today, only_today=True)
        per_day = max(budget - spent_before - reserved, 0) / days_left
        return {
            "budget": budget,
            "per_day": per_day,
            "spent_today": spent_today,
            "left_today": per_day - spent_today,
            "days_left": days_left,
            "remaining": budget - spent_before - spent_today,
        }
