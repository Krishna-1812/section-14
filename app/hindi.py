"""Numbers and dates for Section 14 papers. Plain code, so an amount in words can never disagree with its figures."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

_ONES = (
    "शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पन्द्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
    "चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ "
    "साठ इकसठ बासठ तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी "
    "अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
assert len(_ONES) == 100


def parse_amount(text):
    """'Rs. 28,50,000/-' -> Decimal('2850000'). None if it isn't one clean amount."""
    s = re.sub(r"(?i)rs\.?|inr|₹|/-|/=|\s|,", "", str(text or ""))
    if not re.fullmatch(r"\d{1,13}(\.\d{1,2})?", s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def group_indian(n):
    n = Decimal(n)
    whole, paise = int(n), int((n - int(n)) * 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        s = ",".join(reversed([head[max(0, i - 2):i] for i in range(len(head), 0, -2)])) + "," + tail
    return f"{s}.{paise:02d}" if paise else s


def _int_words(n):
    if n < 100:
        return _ONES[n]
    out = []
    for size, name in ((10**7, "करोड़"), (10**5, "लाख"), (1000, "हजार"), (100, "सौ")):
        if n >= size:
            out.append(f"{_int_words(n // size)} {name}")
            n %= size
    if n:
        out.append(_ONES[n])
    return " ".join(out)


def amount_words(n):
    """The template adds 'रूपये' after these words, so paise are read digit by digit after दशमलव."""
    n = Decimal(n)
    words = _int_words(int(n))
    paise = int((n - int(n)) * 100)
    if paise:
        words += " दशमलव " + " ".join(_ONES[int(d)] for d in f"{paise:02d}")
    return words


def parse_date(text):
    """Dates are stored as YYYY-MM-DD. Indian day-first forms are understood too."""
    s = str(text or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if not m:
            return None
        d, mo, y = map(int, m.groups())
    try:
        out = date(y, mo, d)
    except ValueError:
        return None
    return out if 1950 <= y <= 2100 else None


def show_date(text):
    d = parse_date(text)
    return d.strftime("%d-%m-%Y") if d else str(text or "")
