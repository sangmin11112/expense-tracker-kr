# src/main.py
import sys
import types


def guard_darkdetect():
    """customtkinter imports darkdetect, which on some Macs (e.g. Anaconda with a broken
    pyobjc) crashes with ImportError. The app always uses the light theme, so fall back
    to a small stand-in module instead of crashing."""
    try:
        import darkdetect  # noqa: F401
    except Exception:
        stub = types.ModuleType("darkdetect")
        stub.theme = lambda: "Light"
        stub.isDark = lambda: False
        stub.isLight = lambda: True
        sys.modules["darkdetect"] = stub


guard_darkdetect()

import customtkinter as ctk  # noqa: E402  (must come after the guard)
import data  # noqa: E402
from gui import ExpenseTrackerView  # noqa: E402
from controller import ExpenseTrackerController  # noqa: E402
from locale_kr import setup_korean_font  # noqa: E402


def main():
    # python main.py --sample : open the made-up sample data (for demos and presentations)
    sample = "--sample" in sys.argv
    if sample:
        data.use_sample_db()
    else:
        data.prepare_user_db()

    setup_korean_font()
    root = ctk.CTk()
    controller = ExpenseTrackerController()
    app = ExpenseTrackerView(root, controller)
    if sample:
        root.title("자취생 가계부 (샘플 데이터)")
    root.mainloop()


if __name__ == "__main__":
    main()
