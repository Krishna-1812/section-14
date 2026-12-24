"""The facts of one matter: a flat dict of path -> fact, plus the checks and questions built from them.

fact = {"v": value, "state": "ok" | "check" | "missing", "note": str, "src": [{paper, page, quote}], "by": "agent" | "you"}
"ok" is yellow in the Word file (changed for this client). "check" and "missing" are green (please check).
"""
import re
import unicodedata
from datetime import date, timedelta

from . import devlys
from .hindi import amount_words, group_indian, parse_amount, parse_date, show_date

LENDER_ADDRESS = ("Cholamandalam Investment and Finance Company Limited, \"CHOLA CREST\" C-54 & 55, Super B-4, "
                  "Thiru Vi Ka Industrial Estate, Guindy, Chennai-600032")
TITLES = ["श्री", "श्रीमती", "सुश्री", "none"]
RELATIONS = ["पुत्र", "पत्नी", "पुत्री", "none"]
YES_NO = ["yes", "no"]
MAX_BORROWERS, MAX_PROPERTIES, MAX_OWNERS = 12, 8, 6

# path pattern -> (label, kind, choices, required)
FIELDS = {
    "loan.id": ("Loan ID", "text", None, True),
    "loan.date": ("Loan date", "date", None, True),
    "loan.amount": ("Loan amount", "money", None, True),
    "loan.npa_date": ("NPA date", "date", None, True),
    "dues.amount": ("Dues", "money", None, True),
    "dues.date": ("Dues counted up to", "date", None, True),
    "notice.date": ("13(2) notice date", "date", None, True),
    "notice.mode": ("How the notice was served", "choice", ["post", "newspaper", "hand"], False),
    "notice.served_date": ("Date the notice was served", "date", None, False),
    "notice.returned": ("Posted notice came back undelivered", "choice", YES_NO, False),
    "lender.name": ("Lender", "text", None, True),
    "lender.branch": ("Lender's branch", "text", None, False),
    "lender.registered_office": ("Registered office", "text", None, True),
    "lender.corporate_office": ("Corporate office", "text", None, True),
    "main.name_hi": ("Main borrower in Hindi", "hindi", None, True),
    "main.title": ("Main borrower's title", "choice", TITLES, True),
    "prayer.district_hi": ("District in the prayer (Hindi)", "hindi", None, True),
    "filing.year": ("Year of filing", "year", None, True),
    "borrowers.#.name": ("Name", "text", None, True),
    "borrowers.#.address": ("Address", "text", None, True),
    "borrowers.#.role": ("Role", "text", None, True),
    "properties.#.owners.#.name_hi": ("Owner in Hindi", "hindi", None, True),
    "properties.#.owners.#.title": ("Owner's title", "choice", TITLES, True),
    "properties.#.owners.#.relation": ("Owner is the", "choice", RELATIONS, True),
    "properties.#.owners.#.relative_hi": ("Father or husband in Hindi", "hindi", None, False),
    "properties.#.description": ("Patta, khasra, scheme, ward, town, district", "text", None, True),
    "properties.#.area": ("Area", "text", None, True),
    "properties.#.area_unit": ("Area unit", "text", None, True),
    "properties.#.north": ("North", "text", None, True),
    "properties.#.south": ("South", "text", None, True),
    "properties.#.east": ("East", "text", None, True),
    "properties.#.west": ("West", "text", None, True),
    "properties.#.has_building": ("There is a building on it", "choice", YES_NO, False),
    "properties.#.agricultural": ("It is agricultural land", "choice", YES_NO, False),
}
BORROWER_KEYS = ["name", "address", "role"]
OWNER_KEYS = ["name_hi", "title", "relation", "relative_hi"]
PROPERTY_KEYS = ["description", "area", "area_unit", "north", "south", "east", "west", "has_building", "agricultural"]

PAPER_KINDS = {
    "demand_notice": "Demand notice, 13(2)", "loan_agreement": "Loan agreement", "sanction_letter": "Sanction letter",
    "patta": "Patta or title paper", "site_plan": "Site plan", "newspaper_notice": "Newspaper notice",
    "postal_receipt": "Postal receipt", "tracking_report": "Tracking report or returned envelope",
    "borrower_reply": "Borrower's reply", "authorisation_letter": "Officer's authorisation letter",
    "gazette_or_rbi_list": "Gazette notification or RBI list", "identity_paper": "Identity paper", "email_text": "Email text",
    "other": "Other paper",
}
NEEDED_FOR_DRAFT = ["demand_notice", "loan_agreement", "patta"]
NEEDED_FOR_FILING = ["postal_receipt", "tracking_report", "authorisation_letter", "gazette_or_rbi_list"]


def pattern(path):
    return re.sub(r"\.\d+", ".#", path)


def field(path):
    return FIELDS.get(pattern(path))


def label(path):
    f = field(path)
    if not f:
        return path
    m = re.match(r"(borrowers|properties)\.(\d+)", path)
    if not m:
        return f[0]
    return f"{'Borrower' if m[1] == 'borrowers' else 'Property'} {int(m[2]) + 1}: {f[0].lower() if f[0] != 'NPA date' else f[0]}"


class BadValue(ValueError):
    """The message is shown to the person, so keep it plain."""


_HINDI = re.compile(r"[\u0900-\u097f\s.\-()/,:\u200c]+")
_HI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def clean(path, value):
    """Return the value as it is stored, or raise BadValue. Every value goes through here: Claude's and the person's."""
    f = field(path)
    if not f:
        raise BadValue("That isn't a fact this document uses.")
    name, kind, choices, _ = f
    s = unicodedata.normalize("NFC", str(value or ""))
    s = s.replace("₹", "Rs. ").replace("\u00a0", " ")
    s = "".join(c for c in s if c >= " " or c in "\n\t")
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    if len(s) > 900:
        raise BadValue(f"{name} is too long.")
    if re.search(r"\[[A-Z][^\]]*\]", s):
        raise BadValue(f"{name} can't contain a template label in square brackets.")
    if kind == "date":
        d = parse_date(s)
        if not d:
            raise BadValue(f"{name} must be a real date, such as 05-03-2026.")
        return d.isoformat()
    if kind == "money":
        n = parse_amount(s)
        if n is None or n <= 0:
            raise BadValue(f"{name} must be an amount, such as 28,50,000.")
        return str(n)
    if kind == "year":
        if not re.fullmatch(r"20\d\d", s):
            raise BadValue("The year must have four digits, such as 2027.")
        return s
    if kind == "choice":
        if s not in choices:
            raise BadValue(f"{name} must be one of: {', '.join(choices)}.")
        return s
    if kind == "hindi":
        s = s.translate(_HI_DIGITS).replace("ः", ":")
        if not re.search(r"[\u0905-\u0939]", s) or not _HINDI.fullmatch(s):
            raise BadValue(f"{name} must be written in Hindi letters.")
        try:
            back = devlys.d2u(devlys.u2d(s))
        except ValueError:
            back = None
        if back != devlys.nf(s.replace("\u200c", "")):
            raise BadValue(f"{name} has a letter that the DevLys font can't show. Try another spelling.")
        return s
    s = s.translate(_HI_DIGITS)
    for part in re.findall(r"[\u0900-\u097f]+", s):
        try:
            devlys.u2d(part)
        except ValueError:
            raise BadValue(f"{name} has a Hindi letter that the DevLys font can't show.")
    return s


def make(value="", state=None, note="", src=None, by="agent"):
    return {"v": value, "state": state or ("ok" if value else "missing"), "note": note, "src": src or [], "by": by}


def val(facts, path, default=""):
    f = facts.get(path)
    return f["v"] if f and f["v"] else default


def count(facts, kind, prefix=""):
    """count(facts, 'borrowers'), or count(facts, 'owners', 'properties.0.')"""
    ids = {int(m[1]) for k in facts if (m := re.match(re.escape(prefix + kind) + r"\.(\d+)\.", k))}
    return max(ids) + 1 if ids else 0


def complete(facts, today=None):
    """Add every missing path, so the document and the dashboard always see the full set."""
    f = dict(facts)
    nb, np_ = max(1, count(f, "borrowers")), max(1, count(f, "properties"))
    paths = [p for p in FIELDS if "#" not in p]
    paths += [f"borrowers.{i}.{k}" for i in range(nb) for k in BORROWER_KEYS]
    for i in range(np_):
        no = max(1, count(f, "owners", f"properties.{i}."))
        paths += [f"properties.{i}.owners.{j}.{k}" for j in range(no) for k in OWNER_KEYS]
        paths += [f"properties.{i}.{k}" for k in PROPERTY_KEYS]
    for p in paths:
        f.setdefault(p, make())
    if not f["filing.year"]["v"]:
        today = today or date.today()
        first = earliest_filing(f)
        when = max(today, first) if first else today
        f["filing.year"] = make(str(when.year), "check", "The year it is likely to be filed.")
    return {p: f[p] for p in paths}


def shape(facts, op, kind, index=None):
    """Add or remove a borrower or a property, keeping the numbering tight."""
    top = {"borrowers": MAX_BORROWERS, "properties": MAX_PROPERTIES}.get(kind)
    if not top or op not in ("add", "remove"):
        raise BadValue("Only borrowers and properties can be added or removed.")
    n = count(facts, kind)
    f = dict(facts)
    if op == "add":
        if n >= top:
            raise BadValue(f"This is the most {kind} one draft can hold ({top}).")
        key = f"{kind}.{n}." + ("name" if kind == "borrowers" else "description")
        f[key] = make()
        return complete(f)
    if n <= 1:
        raise BadValue(f"A draft needs at least one of the {kind}.")
    if index is None or not 0 <= index < n:
        raise BadValue("That one isn't there any more.")
    out = {}
    for k, v in f.items():
        m = re.match(rf"{kind}\.(\d+)\.(.+)", k)
        if not m:
            out[k] = v
        elif int(m[1]) != index:
            i = int(m[1])
            out[f"{kind}.{i - (i > index)}.{m[2]}"] = v
    return complete(out)


def same_text(a, b):
    n = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    return n(a) == n(b)


def lender_known(facts):
    return "cholamandalam" in val(facts, "lender.name").lower()


def office_differs(facts, path):
    """The template already prints Chola Crest. Return the new address only if the papers give another one."""
    v = val(facts, path)
    if not v or "cholacrest" in re.sub(r"[^a-z]", "", v.lower()):
        return ""
    return v


def served_on(facts):
    """The date the 60 days run from, and how sure that is."""
    d = parse_date(val(facts, "notice.served_date"))
    if d:
        return d, True
    d = parse_date(val(facts, "notice.date"))
    return d, False


def earliest_filing(facts):
    d, _ = served_on(facts)
    return d + timedelta(days=61) if d else None


def checks(facts, papers=(), today=None, others=()):
    """Every check in section 6 of the skill that code can do. level: pass | warn | fail"""
    today = today or date.today()
    out = []
    add = lambda level, title, detail="", path=None: out.append({"level": level, "title": title, "detail": detail, "path": path})
    D = {k: parse_date(val(facts, k)) for k in ("loan.date", "loan.npa_date", "notice.date", "dues.date")}

    if not val(facts, "lender.name"):
        add("fail", "The lender isn't named in the papers", "Please check the lender before using this draft.", "lender.name")
    elif not lender_known(facts):
        add("fail", "This is a different lender", "The template holds only Cholamandalam's approved details. No draft is made until this lender's details are added.", "lender.name")
    branch = val(facts, "lender.branch")
    if branch and "jaipur" not in branch.lower():
        add("warn", f"The papers name the {branch} branch", "The template uses the Jaipur branch address.", "lender.branch")

    order = [("loan.date", "loan"), ("loan.npa_date", "NPA"), ("notice.date", "13(2) notice")]
    known = [(D[k], n) for k, n in order if D[k]]
    if len(known) < 3:
        add("warn", "Can't check the order of dates yet", "One of the loan, NPA or notice dates is missing.")
    elif all(a[0] < b[0] for a, b in zip(known, known[1:])):
        add("pass", "Dates run in order", "Loan, then NPA, then 13(2) notice.")
    else:
        add("fail", "The dates are out of order", ", ".join(f"{n} {d:%d-%m-%Y}" for d, n in known) + ".", "loan.npa_date")
    for k, n in order + [("dues.date", "dues")]:
        if D[k] and D[k] > today:
            add("fail", f"The {n} date is in the future", f"{D[k]:%d-%m-%Y}", k)

    start, sure = served_on(facts)
    if not start:
        add("fail", "The 60 days can't be counted", "The notice date is missing.", "notice.date")
    else:
        first = earliest_filing(facts)
        how = "the date it was served" if sure else "the notice date, because no service date is known"
        if val(facts, "notice.mode") == "newspaper" and sure:
            how = "the newspaper publication. The lawyer must confirm this"
        level = "fail" if today < first else ("pass" if sure and val(facts, "notice.mode") != "newspaper" else "warn")
        title = f"Do not file before {first:%d-%m-%Y}" if today < first else "60 days have passed since the notice"
        add(level, title, f"Counted from {start:%d-%m-%Y}, {how}.", "notice.served_date")

    loan, dues = parse_amount(val(facts, "loan.amount")), parse_amount(val(facts, "dues.amount"))
    if loan and dues:
        add("pass", "Amounts in words match the figures", "The words are worked out from the figures.")
        if dues > loan * 5 or dues * 20 < loan:
            add("warn", "The dues look unusual next to the loan amount", f"Loan Rs. {group_indian(loan)}, dues Rs. {group_indian(dues)}.", "dues.amount")
    for i in range(count(facts, "borrowers")):
        p = f"borrowers.{i}.address"
        a = val(facts, p)
        if a and not re.search(r"(?<!\d)[1-9]\d{2}\s?\d{3}(?!\d)", a):
            add("warn", f"Borrower {i + 1}'s address has no 6-digit PIN code", "", p)
    if val(facts, "notice.returned") == "yes":
        add("fail", "The posted notice came back undelivered", "Affidavit paragraph 8 says it was served. The lawyer must look at this.", "notice.returned")
    if any(p["kind"] == "borrower_reply" for p in papers):
        add("fail", "There is a reply from the borrower in the papers", "Affidavit paragraph 9 says no objection was received. The lawyer must look at this.")
    for i in range(count(facts, "properties")):
        if val(facts, f"properties.{i}.agricultural") == "yes":
            add("fail", f"Property {i + 1} looks like agricultural land", "SARFAESI does not apply to agricultural land. Ask the lawyer.", f"properties.{i}.agricultural")
    if val(facts, "loan.id") and any(same_text(val(facts, "loan.id"), o) for o in others):
        add("warn", "Another matter here has the same Loan ID", "Check this isn't a second copy of the same case.", "loan.id")
    blank = [p for p, f in facts.items() if f["state"] == "missing" and field(p)[3]]
    if blank:
        add("warn", f"{len(blank)} fact{'s are' if len(blank) > 1 else ' is'} missing", ", ".join(label(p) for p in blank[:6]) + ("…" if len(blank) > 6 else ""))
    return out


LAWYER_LIST = [
    "Should the dues be stated as on the filing date? The draft uses the date in the demand notice.",
    "Is the mortgage registered with CERSAI?",
    "Does the loan meet the minimum size for a non-bank lender to use SARFAESI?",
    "Affidavit paragraphs 8 (notice served) and 9 (no objection received) are always green. Both must be true on the day it is sworn.",
]


def wording_changes(facts):
    """Wording that was changed to fit the case. Section 3, rule 4: mark it green and list it for the lawyer."""
    out = []
    if count(facts, "borrowers") == 1:
        out.append("The template speaks of several borrowers. It now speaks of one.")
    if count(facts, "properties") == 1:
        out.append("The template speaks of several properties. It now speaks of one.")
    if val(facts, "main.title") not in ("", "श्री"):
        out.append("The main borrower's title is not श्री.")
    for i in range(count(facts, "properties")):
        n = count(facts, "owners", f"properties.{i}.")
        t = [(val(facts, f"properties.{i}.owners.{j}.title"), val(facts, f"properties.{i}.owners.{j}.relation")) for j in range(n)]
        if n > 1 or any(x not in (("श्री", "पुत्र"), ("", "")) for x in t):
            out.append(f"Property {i + 1}: the owner wording differs from the template's “श्री … पुत्र श्री …”.")
        if val(facts, f"properties.{i}.has_building") == "no":
            out.append(f"Property {i + 1}: there is no building, but the property wording still says “भूमि, भवन एवं ढांचा”.")
    if office_differs(facts, "lender.registered_office") or office_differs(facts, "lender.corporate_office"):
        out.append("The lender's office address differs from the template's Chola Crest.")
    return out


def questions(facts, answers, extra=(), papers=()):
    """Numbered questions the papers can't answer, each with a suggested answer. `extra` are the ones Claude raised."""
    qs = []
    seen = set()

    def ask(qid, text, suggest="", path=None, choices=None, why=""):
        if qid in seen:
            return
        seen.add(qid)
        done = qid in answers or (path and facts.get(path, {}).get("by") == "you")
        qs.append({"id": qid, "text": text, "suggest": suggest, "path": path, "choices": choices, "why": why,
                   "kind": field(path)[1] if path else "text",
                   "answered": bool(done), "answer": val(facts, path) if path else answers.get(qid, "")})

    names = [p for p in ("main.name_hi", "prayer.district_hi") if val(facts, p)]
    names += [p for p, f in facts.items() if p.startswith("properties.") and p.endswith("_hi") and f["v"]]
    for p, f in facts.items():
        _, kind, choices, required = field(p)
        if p == "filing.year":
            ask("year", "Which year will this be filed in?", f["v"], p, why="The year is printed in 7 places.")
        elif p in names:
            continue
        elif f["state"] == "missing" and required:
            ask("missing:" + p, f"What is this? {label(p)}.", "", p, choices, "It isn't in the papers.")
        elif f["state"] == "check" and f["by"] == "agent":
            ask("check:" + p, f"Is this right? {label(p)}.", f["v"], p, choices, f["note"])
    done = {}
    for p in names:  # the same spelling is asked once
        done.setdefault(val(facts, p), []).append(p)
    for v, ps in done.items():
        p = next((x for x in ps if facts[x]["by"] != "you"), ps[0])
        ask("spell:" + ps[0], f"Is this Hindi spelling right? {label(ps[0])}.", v, p, why="It was spelled from the English name.")
    if any(p["kind"] == "borrower_reply" for p in papers):
        ask("reply", "A reply from the borrower is in the papers. Has the lawyer seen it?", "", choices=["yes", "no"], why="Affidavit paragraph 9 says no objection was received.")
    else:
        ask("reply", "Did the borrower reply or object to the 13(2) notice?", "no", choices=["no", "yes"], why="Affidavit paragraph 9 says no. Only the lender can confirm it.")
    for i, q in enumerate(extra):
        if q.get("path") and q["path"] in facts:
            if not any(x["path"] == q["path"] for x in qs):
                _, kind, choices, _ = field(q["path"])
                ask("x:" + q["path"], q["text"], q.get("suggest", ""), q["path"], choices)
        elif q.get("text"):
            ask("x:" + re.sub(r"\W+", "-", q["text"].lower())[:60], q["text"], q.get("suggest", ""))
    return qs


def display(path, value):
    f = field(path)
    if not value or not f:
        return value
    if f[1] == "date":
        return show_date(value)
    if f[1] == "money":
        return "Rs. " + group_indian(parse_amount(value))
    return value


def words_for(value):
    n = parse_amount(value)
    return amount_words(n) if n else ""


def missing_papers(papers):
    have = {p["kind"] for p in papers}
    out = [PAPER_KINDS[k] for k in NEEDED_FOR_DRAFT if k not in have]
    return out, [PAPER_KINDS[k] for k in NEEDED_FOR_FILING if k not in have]
