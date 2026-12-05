"""Fixed monthly costs such as rent, utilities, phone bills and subscriptions
(new module, not in the original project).

Each item is registered once with the day of the month it is paid. When the app starts
(and whenever the screens refresh), every item whose payment day has arrived this month
is written into the expenses table automatically, exactly once per month.
"""
import calendar
from datetime import date


def due_date(day, today):
    """The payment date this month; day 31 becomes the 30th in a 30-day month, etc."""
    last_day = calendar.monthrange(today.year, today.month)[1]
    return date(today.year, today.month, min(day, last_day))


class RecurringManager:
    def __init__(self, conn):
        self.conn = conn
        self.cursor = conn.cursor()
        # last_month = 'YYYY-MM' of the last month it was recorded, so it is never recorded twice
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS recurring (
                                id INTEGER PRIMARY KEY,
                                name TEXT,
                                amount REAL,
                                category TEXT,
                                day INTEGER,
                                last_month TEXT)''')
        self.conn.commit()

    def add(self, name, amount, category, day, record_this_month=False, today=None):
        """If this month's payment day has already passed and record_this_month is False,
        start from next month (the user has probably recorded it by hand already)."""
        today = today or date.today()
        month = today.strftime("%Y-%m")
        skip = today >= due_date(day, today) and not record_this_month
        # 'skip:YYYY-MM' marks a month that was deliberately not recorded
        self.cursor.execute('INSERT INTO recurring (name, amount, category, day, last_month) VALUES (?, ?, ?, ?, ?)',
                            (name, amount, category, day, f"skip:{month}" if skip else None))
        self.conn.commit()

    def delete(self, item_id):
        self.cursor.execute('DELETE FROM recurring WHERE id=?', (item_id,))
        self.conn.commit()

    def get_all(self):
        self.cursor.execute('SELECT id, name, amount, category, day, last_month FROM recurring ORDER BY day, id')
        return self.cursor.fetchall()

    def apply(self, today=None):
        """Record every item whose payment day has come this month. Returns the recorded items."""
        today = today or date.today()
        month = today.strftime("%Y-%m")
        recorded = []
        for item_id, name, amount, category, day, last_month in self.get_all():
            paid_on = due_date(day, today)
            if last_month not in (month, f"skip:{month}") and today >= paid_on:
                self.cursor.execute('INSERT INTO expenses (amount, category, date, description) VALUES (?, ?, ?, ?)',
                                    (amount, category, paid_on.isoformat(), f"[고정] {name}"))
                self.cursor.execute('UPDATE recurring SET last_month=? WHERE id=?', (month, item_id))
                recorded.append((name, amount, paid_on))
        self.conn.commit()
        return recorded

    def status(self, today=None):
        """[(id, name, amount, category, day, due date this month, state, days until due)]
        state: 'recorded' (paid this month), 'skipped' (starts next month) or None (not yet)"""
        today = today or date.today()
        month = today.strftime("%Y-%m")
        rows = []
        for item_id, name, amount, category, day, last_month in self.get_all():
            paid_on = due_date(day, today)
            state = "recorded" if last_month == month else "skipped" if last_month == f"skip:{month}" else None
            rows.append((item_id, name, amount, category, day, paid_on, state, (paid_on - today).days))
        return rows

    def pending(self, today=None):
        """Items not yet paid this month."""
        return [row for row in self.status(today) if not row[6]]

    def reserved_amount(self, today=None):
        """Money that will still leave the account this month for fixed costs."""
        return sum(row[2] for row in self.pending(today))

    def upcoming(self, today=None, within=3):
        """Unpaid items due in the next `within` days."""
        return [row for row in self.pending(today) if 0 <= row[7] <= within]
