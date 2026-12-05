"""Import transactions from bank or card statements (new module, not in the original project).

Works with CSV and Excel files exported from Korean banks and card companies, for example
KB국민은행: 거래일시 | 적요 | 보낸분/받는분 | 출금액 | 입금액 | 잔액 | 송금메모 | 거래점

* The header row is found automatically (statements often start with a few title lines).
* Columns are matched by name, so different banks and card companies work as well.
* Withdrawals become expenses and deposits become incomes.
* Each merchant gets a category from keyword rules; categories the user picks by hand are
  remembered (merchant_rules table) and used first next time.
* Password-protected Excel files can be opened with the password (needs msoffcrypto-tool).
"""
import io
import os
import re
from datetime import datetime

import pandas as pd

# Column names used by different banks / card companies, in order of preference
DATE_COLUMNS = ["거래일시", "거래일자", "이용일시", "이용일자", "승인일시", "승인일자", "이용일", "거래일", "날짜", "일자"]
NAME_COLUMNS = ["보낸분/받는분", "이용가맹점", "가맹점명", "가맹점", "이용처", "사용처", "거래처", "내용", "적요"]
OUT_COLUMNS = ["출금액", "출금", "이용금액", "결제금액", "승인금액", "사용금액", "금액"]
IN_COLUMNS = ["입금액", "입금"]
NOTE_COLUMNS = ["적요", "송금메모", "메모"]

# Keyword rules: merchant name contains a keyword -> category
CATEGORY_RULES = {
    "외식": ["스타벅스", "이디야", "메가커피", "메가MGC", "컴포즈", "빽다방", "투썸", "카페", "커피",
             "배달의민족", "배민", "요기요", "쿠팡이츠", "맥도날드", "버거킹", "롯데리아", "맘스터치", "KFC",
             "치킨", "피자", "김밥", "분식", "식당", "국밥", "학식", "푸드", "베이커리", "파리바게뜨", "뚜레쥬르"],
    "장보기": ["GS25", "CU", "씨유", "세븐일레븐", "이마트24", "편의점", "이마트", "홈플러스", "롯데마트",
              "하나로", "마트", "컬리", "쿠팡", "식자재", "정육"],
    "교통": ["버스", "지하철", "택시", "카카오T", "티머니", "코레일", "KTX", "SRT", "고속버스", "주유", "주차"],
    "공과금": ["관리비", "한국전력", "한전", "도시가스", "수도", "SKT", "KT", "LG U+", "LGU+", "유플러스",
              "알뜰폰", "통신", "월세"],
    "여가": ["넷플릭스", "NETFLIX", "유튜브", "YOUTUBE", "디즈니", "티빙", "웨이브", "멜론", "스포티파이",
            "CGV", "메가박스", "롯데시네마", "PC방", "피씨방", "노래", "스팀", "STEAM", "닌텐도", "볼링"],
    "쇼핑": ["다이소", "올리브영", "무신사", "29CM", "지그재그", "에이블리", "11번가", "G마켓", "옥션",
            "네이버페이", "알리", "테무", "ABC마트"],
    "의료": ["약국", "병원", "의원", "치과", "한의원", "안과", "피부과"],
    "교육": ["교보문고", "영풍문고", "서점", "YES24", "예스24", "알라딘", "인프런", "학원", "토익", "등록금"],
    "보험": ["보험", "화재", "생명"],
}

INCOME_RULES = {
    "아르바이트": ["급여", "월급", "알바", "아르바이트", "임금"],
    "장학금": ["장학"],
    "용돈": ["용돈", "엄마", "아빠", "어머니", "아버지"],
}


class PasswordRequired(Exception):
    """The Excel file is locked with a password."""


def _clean(text):
    return re.sub(r"\s+", "", str(text))


def _read_raw(path, password=None):
    """Read the whole sheet without assuming where the header is."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        for encoding in ("utf-8-sig", "cp949", "euc-kr"):
            try:
                return pd.read_csv(path, header=None, dtype=str, encoding=encoding)
            except UnicodeDecodeError:
                continue
        raise ValueError("CSV 파일의 글자 인코딩을 알 수 없습니다.")

    with open(path, "rb") as f:
        data = f.read()
    try:
        import msoffcrypto
        office = msoffcrypto.OfficeFile(io.BytesIO(data))
        if office.is_encrypted():
            if not password:
                raise PasswordRequired()
            decrypted = io.BytesIO()
            try:
                office.load_key(password=password)
                office.decrypt(decrypted)
            except Exception:
                raise ValueError("비밀번호가 맞지 않습니다.")
            data = decrypted.getvalue()
    except ImportError:
        pass  # msoffcrypto not installed: only unlocked files can be read
    except PasswordRequired:
        raise
    except ValueError:
        raise
    except Exception:
        pass  # not an Office container msoffcrypto understands; let pandas try

    try:
        return pd.read_excel(io.BytesIO(data), header=None, dtype=str)
    except Exception as e:
        if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" and ext == ".xlsx":
            raise PasswordRequired()  # encrypted xlsx is stored in this container format
        raise ValueError(f"엑셀 파일을 읽을 수 없습니다: {e}")


def _find_column(header, names):
    cleaned = [_clean(h) for h in header]
    for name in names:
        if _clean(name) in cleaned:
            return cleaned.index(_clean(name))
    return None


def _parse_date(value):
    text = str(value).strip()
    digits = re.sub(r"[^0-9]", "", text)
    if len(digits) >= 8:
        try:
            return datetime.strptime(digits[:8], "%Y%m%d").strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _parse_amount(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return 0.0
    text = re.sub(r"[^0-9.\-]", "", str(value))
    try:
        return abs(float(text)) if text not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def guess_category(name, learned=None):
    """Category for a merchant: rules the user taught first, then keyword rules, else 기타."""
    key = _clean(name).upper()
    for merchant, category in (learned or {}).items():
        if _clean(merchant).upper() in key:
            return category
    for category, keywords in CATEGORY_RULES.items():
        if any(_clean(k).upper() in key for k in keywords):
            return category
    return "기타"


def guess_income_source(name):
    key = _clean(name)
    for source, keywords in INCOME_RULES.items():
        if any(k in key for k in keywords):
            return source
    return "기타"


def read_statement(path, password=None, learned=None):
    """Return a list of dicts: kind ('지출'/'수입'), date, name, amount, category, note."""
    raw = _read_raw(path, password)

    # the header is the first row that has both a date column and an amount column
    header_row = None
    for i in range(min(len(raw), 30)):
        row = [str(v) for v in raw.iloc[i].tolist()]
        if _find_column(row, DATE_COLUMNS) is not None and (
                _find_column(row, OUT_COLUMNS) is not None or _find_column(row, IN_COLUMNS) is not None):
            header_row = i
            break
    if header_row is None:
        raise ValueError("날짜와 금액 칸을 찾지 못했습니다. 거래내역 파일이 맞는지 확인하세요.")

    header = [str(v) for v in raw.iloc[header_row].tolist()]
    col_date = _find_column(header, DATE_COLUMNS)
    col_name = _find_column(header, NAME_COLUMNS)
    col_out = _find_column(header, OUT_COLUMNS)
    col_in = _find_column(header, IN_COLUMNS)
    note_cols = [c for c in (_find_column(header, [n]) for n in NOTE_COLUMNS) if c not in (None, col_name)]

    items = []
    for _, row in raw.iloc[header_row + 1:].iterrows():
        values = row.tolist()
        day = _parse_date(values[col_date])
        if not day:
            continue  # blank lines, totals, footers
        name = str(values[col_name]).strip() if col_name is not None else ""
        if name.lower() == "nan":
            name = ""
        note = " ".join(str(values[c]).strip() for c in note_cols
                        if str(values[c]).strip() and str(values[c]).lower() != "nan")
        out_amount = _parse_amount(values[col_out]) if col_out is not None else 0
        in_amount = _parse_amount(values[col_in]) if col_in is not None else 0
        label = name or note
        if out_amount:
            items.append({"kind": "지출", "date": day, "name": label, "amount": out_amount,
                          "category": guess_category(label, learned), "note": note})
        if in_amount:
            items.append({"kind": "수입", "date": day, "name": label, "amount": in_amount,
                          "category": guess_income_source(label), "note": note})
    items.sort(key=lambda item: item["date"])
    return items


class MerchantRules:
    """Remembers merchant -> category choices the user made in the import preview."""

    def __init__(self, conn):
        self.conn = conn
        self.cursor = conn.cursor()
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS merchant_rules (
                                merchant TEXT PRIMARY KEY,
                                category TEXT)''')
        self.conn.commit()

    def get(self):
        self.cursor.execute('SELECT merchant, category FROM merchant_rules')
        return dict(self.cursor.fetchall())

    def learn(self, merchant, category):
        if merchant:
            self.cursor.execute('INSERT OR REPLACE INTO merchant_rules (merchant, category) VALUES (?, ?)',
                                (merchant, category))
            self.conn.commit()
