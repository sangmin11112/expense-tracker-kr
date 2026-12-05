"""Korean localization helpers: won formatting, category names, chart font."""
import matplotlib
from matplotlib import font_manager

# Original English sample categories -> Korean names (applied once to the database)
CATEGORY_KR = {
    "Groceries": "장보기",
    "Dining": "외식",
    "Utilities": "공과금",
    "Transport": "교통",
    "Entertainment": "여가",
    "Insurance": "보험",
    "Miscellaneous": "기타",
    "Education": "교육",
    "Shopping": "쇼핑",
    "Health": "의료",
}


def format_won(amount):
    """8500.0 -> '8,500원'"""
    return f"{int(round(float(amount))):,}원"


def parse_amount(text):
    """'8,500' or '8500원' -> 8500.0 (raises ValueError if not a number)"""
    cleaned = str(text).replace(",", "").replace("원", "").strip()
    if not cleaned:
        raise ValueError("금액을 입력하세요.")
    try:
        return float(cleaned)
    except ValueError:
        raise ValueError(f"금액은 숫자로 입력하세요: {text}")


def setup_korean_font():
    """Use the first Korean font installed (macOS, Windows, Linux) so charts show Hangul."""
    candidates = ["AppleGothic", "Apple SD Gothic Neo", "Malgun Gothic",
                  "NanumGothic", "Noto Sans CJK KR"]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            matplotlib.rcParams["font.family"] = name
            break
    matplotlib.rcParams["axes.unicode_minus"] = False  # keep minus signs readable
