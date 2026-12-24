"""Demo mode: made-up people and papers, so the dashboard can be tried without Google or Claude.

Only the mailbox and Claude's reading are stand-ins. Everything else is the real thing: facts, checks, questions, Word file.
"""
import io
import json
import shutil
import time
from datetime import date, timedelta

from PIL import Image, ImageDraw, ImageFont

from . import config, db
from .claude import CannotRead
from .facts import LENDER_ADDRESS

LENDER = "Cholamandalam Investment and Finance Company Limited"
T = date.today()
d = lambda days: (T - timedelta(days=days)).strftime("%d-%m-%Y")


def v(value, sure=True, note="", *nos):
    return {"value": value, "sure": sure, "note": note, "from_notes": list(nos)}


def _case(key, loan, borrowers, props, dates, amounts, main_hi, title, district, **kw):
    """Build one made-up matter: its papers (lines of text) and what a careful reader would note from them."""
    loan_d, npa, notice, paper_d = dates
    lender = kw.get("lender", LENDER)
    files = {
        "Demand Notice 13(2).pdf": ("demand_notice", [
            [lender, "DEMAND NOTICE UNDER SECTION 13(2) OF THE SARFAESI ACT, 2002", f"Date: {notice}", *[f"To: {b[0]} ({b[2]}), {b[1]}" for b in borrowers],
             f"Loan Account No. {loan}", f"Loan sanctioned: Rs. {amounts[0]}/- on {loan_d}", f"Account classified NPA on {npa}", f"Outstanding: Rs. {amounts[1]}/- as on {notice}"],
            ["SCHEDULE OF PROPERTY", *[x for i, p in enumerate(props) for x in (f"Property {i + 1}: {p['desc']}", f"Area {p.get('notice_area', p['area'])} Sq. Yds.", f"North: {p['n'][0]}  South: {p['n'][1]}", f"East: {p['n'][2]}  West: {p['n'][3]}")]]]),
        "Loan Agreement and Sanction Letter.pdf": ("loan_agreement", [[lender, f"LOAN AGREEMENT No. {loan}", f"Dated {loan_d}", f"Amount financed: Rs. {amounts[0]}/-", f"Registered office: {LENDER_ADDRESS.split(', ', 1)[1]}", *[f"{b[2]}: {b[0]}" for b in borrowers]]]),
        "Patta and Site Plan.pdf": ("patta", [["PATTA / TITLE DEED", f"Owner: {p['owner_en']}", p["desc"], f"Area: {p['area']} Sq. Yds.", f"N: {p['n'][0]} | S: {p['n'][1]}", f"E: {p['n'][2]} | W: {p['n'][3]}"] for p in props]),
    }
    if paper_d:
        files["Newspaper Notice.pdf"] = ("newspaper_notice", [["PUBLIC NOTICE", f"Published on {paper_d}", "The demand notice sent by registered post was returned undelivered.", f"Loan Account No. {loan}"]])
    notes = {}
    dn, la, pt, nw = list(files) + ([] if paper_d else [None])
    add = lambda f, item, value, page, words: notes.setdefault(f, []).append({"item": item, "about": "", "value": value, "page": page, "exact_words": words, "certain": True})
    for b in borrowers:
        add(dn, "borrower_name", b[0], 1, f"To: {b[0]}")
    add(dn, "loan_id", loan, 1, f"Loan Account No. {loan}")
    add(dn, "loan_amount", amounts[0], 1, f"Loan sanctioned: Rs. {amounts[0]}/-")
    add(dn, "npa_date", npa, 1, f"Account classified NPA on {npa}")
    add(dn, "dues_amount", amounts[1], 1, f"Outstanding: Rs. {amounts[1]}/- as on {notice}")
    add(dn, "notice_date", notice, 1, f"Date: {notice}")
    add(la, "loan_date", loan_d, 1, f"Dated {loan_d}")
    add(la, "lender_registered_office", LENDER_ADDRESS, 1, "Registered office: \"CHOLA CREST\" C-54 & 55")
    for i, p in enumerate(props):
        add(pt, "property_description", p["desc"], i + 1, p["desc"])
        add(pt, "property_area", p["area"], i + 1, f"Area: {p['area']} Sq. Yds.")
        add(dn, "property_area", p.get("notice_area", p["area"]), 2, f"Area {p.get('notice_area', p['area'])} Sq. Yds.")
    if paper_d:
        add(nw, "newspaper_date", paper_d, 1, f"Published on {paper_d}")
        add(nw, "notice_returned", "yes", 1, "The demand notice sent by registered post was returned undelivered.")

    def settle(all_notes):
        no = lambda item, which=0: ([n["no"] for n in all_notes if n["item"] == item] + [1])[which:which + 1]
        s = {
            "is_section14": True, "several_loans": False, "summary": kw["summary"], "loan_id": v(loan, True, "", *no("loan_id")), "loan_date": v(loan_d, True, "", *no("loan_date")),
            "loan_amount": v(amounts[0], True, "", *no("loan_amount")), "npa_date": v(npa, True, "", *no("npa_date")), "dues_amount": v(amounts[1], True, "", *no("dues_amount")),
            "dues_date": v(notice, True, "", *no("dues_amount")), "notice_date": v(notice, True, "", *no("notice_date")),
            "notice_mode": v("newspaper" if paper_d else "post"), "notice_served_date": v(paper_d or kw.get("served", ""), True, "", *no("newspaper_date" if paper_d else "notice_date")),
            "notice_returned": v("yes" if paper_d else "", True, "", *no("notice_returned")), "lender_name": v(lender, True, "", 1), "lender_branch": v("Jaipur", True, "", 1),
            "lender_registered_office": v(LENDER_ADDRESS, True, "", *no("lender_registered_office")), "lender_corporate_office": v(LENDER_ADDRESS, True, "", *no("lender_registered_office")),
            "main_borrower_hi": v(main_hi, False, "", 1), "main_borrower_title": v(title), "prayer_district_hi": v(district, False),
            "borrowers": [{"name": v(b[0], True, "", *no("borrower_name", i)), "address": v(b[1], True, "", *no("borrower_name", i)), "role": v(b[2], True, "", *no("borrower_name", i))} for i, b in enumerate(borrowers)],
            "properties": [], "questions": kw.get("questions", [])}
        for i, p in enumerate(props):
            src = no("property_description", i)
            differs = "notice_area" in p
            o = p["owner"]
            s["properties"].append({
                "owners": [{"name_hi": v(o[0], False, "", *src), "title": v(o[1]), "relation": v(o[2]), "relative_hi": v(o[3], False, "", *src)}],
                "description": v(p["desc"], True, "", *src),
                "area": v(p["area"], not differs, f"The patta says {p['area']} but the demand notice says {p['notice_area']}. The patta is used." if differs else "", *[n["no"] for x in (p["area"], p.get("notice_area")) for n in all_notes if n["item"] == "property_area" and n["value"] == x][:3]),
                "area_unit": v("Sq. Yds.", True, "", *src), "north": v(p["n"][0], True, "", *src), "south": v(p["n"][1], True, "", *src), "east": v(p["n"][2], True, "", *src), "west": v(p["n"][3], True, "", *src),
                "has_building": v(p.get("building", "yes")), "agricultural": v("no")})
        return s

    return {"key": key, "loan": loan, "files": files, "notes": notes, "settle": settle, "mail": kw.get("mail", ("papers@example.com", "Papers for Section 14"))}


CASES = [
    _case("a", "DEMO0HE1140027", [("Devendra Namuna", "House No. 14, Ward No. 6, Udaharan Colony, Navalgarh, Distt. Jhunjhunu, Rajasthan-333042", "Applicant/ Mortgagor"), ("Kavita Namuna", "House No. 14, Ward No. 6, Udaharan Colony, Navalgarh, Distt. Jhunjhunu, Rajasthan-333042", "Co-Applicant")],
          [{"desc": "Patta No. 57, Khasra No. 1120/3, Udaharan Colony, Ward No. 6, NP Navalgarh, Distt. Jhunjhunu-333042", "area": "183.33", "notice_area": "188.33", "owner_en": "Devendra Namuna S/o Harish Namuna", "owner": ("देवेन्द्र नमूना", "श्री", "पुत्र", "हरीश नमूना"), "n": ("Plot of Mohan Example", "Rasta 20 ft.", "Plot No. 56", "House of Sita Example")},
           {"desc": "Patta No. 91, Khasra No. 884, Station Road Scheme, Ward No. 11, NP Navalgarh, Distt. Jhunjhunu-333042", "area": "96.00", "owner_en": "Devendra Namuna S/o Harish Namuna", "owner": ("देवेन्द्र नमूना", "श्री", "पुत्र", "हरीश नमूना"), "n": ("Shop of Example Traders", "Plot No. 92", "Aam Rasta 30 ft.", "Nala")}],
          (d(1090), d(196), d(121), d(74)), ("28,50,000", "31,24,560"), "देवेन्द्र नमूना", "श्री", "झुंझुनूं",
          summary="A home equity loan to Devendra Namuna and Kavita Namuna, secured on two properties in Navalgarh. The posted notice came back, so it was published in a newspaper.",
          questions=[{"text": "The newspaper page names two papers. Which one should go in the index?", "suggested_answer": "The Hindi one"}], mail=("recovery@client.example", "Section 14 papers - Namuna")),
    _case("b", "DEMO0LAP220913", [("Meena Udaharan", "Plot No. 8, Gandhi Path, Sikar, Rajasthan-332001", "Applicant/ Mortgagor")],
          [{"desc": "Patta No. 212, Khasra No. 47, Gandhi Path Scheme, Ward No. 23, NP Sikar, Distt. Sikar-332001", "area": "140.00", "owner_en": "Meena Udaharan W/o Suresh Udaharan", "owner": ("मीना उदाहरण", "श्रीमती", "पत्नी", "सुरेश उदाहरण"), "n": ("Plot No. 7", "Plot No. 9", "Road 40 ft.", "Park")}],
          (d(1500), d(260), d(150), None), ("16,75,000", "18,02,344"), "मीना उदाहरण", "श्रीमती", "सीकर", served=d(144),
          summary="A loan against property to Meena Udaharan, secured on one house in Sikar. The notice was served by post.", mail=("recovery@client.example", "Udaharan file, all papers")),
    _case("c", "OTHER-77120", [("Prakash Example", "Shop No. 3, Main Market, Alwar, Rajasthan-301001", "Applicant/ Mortgagor")],
          [{"desc": "Patta No. 5, Khasra No. 19, Main Market, Ward No. 2, Alwar, Distt. Alwar-301001", "area": "55.00", "owner_en": "Prakash Example S/o Om Example", "owner": ("प्रकाश नमूना", "श्री", "पुत्र", "ओम नमूना"), "n": ("Shop No. 2", "Shop No. 4", "Road", "Gali")}],
          (d(900), d(200), d(100), None), ("9,00,000", "9,71,200"), "प्रकाश नमूना", "श्री", "अलवर", lender="Example Housing Finance Limited",
          summary="A shop loan from a different lender, Example Housing Finance Limited.", mail=("legal@client.example", "Fwd: Alwar matter")),
    _case("d", "DEMO0HE1158841", [("Gopal Misaal", "House No. 201, Shastri Nagar, Churu, Rajasthan-331001", "Applicant/ Mortgagor"), ("Radha Misaal", "House No. 201, Shastri Nagar, Churu, Rajasthan-331001", "Co-Applicant")],
          [{"desc": "Patta No. 340, Khasra No. 66/2, Shastri Nagar, Ward No. 14, NP Churu, Distt. Churu-331001", "area": "210.50", "owner_en": "Gopal Misaal S/o Kishan Misaal", "owner": ("गोपाल मिसाल", "श्री", "पुत्र", "किशन मिसाल"), "n": ("Plot No. 339", "Rasta 15 ft.", "House of Example Lal", "Plot No. 341")}],
          (d(800), d(95), d(33), None), ("22,00,000", "23,18,905"), "गोपाल मिसाल", "श्री", "चूरू", served=d(29),
          summary="A home equity loan to Gopal Misaal and Radha Misaal, secured on one house in Churu. The 60 days are still running.", mail=("recovery@client.example", "New Section 14 case - Misaal, Churu")),
]
BY_LOAN = {c["loan"]: c for c in CASES}


def pdf(pages, tag):
    out = []
    try:
        big, small = ImageFont.load_default(30), ImageFont.load_default(24)
    except TypeError:
        big = small = ImageFont.load_default()
    for lines in pages:
        im = Image.new("RGB", (1240, 1754), "#fdfcf7")
        g = ImageDraw.Draw(im)
        g.rectangle((60, 60, 1180, 120), fill="#e9edf5")
        g.text((80, 74), "SPECIMEN - made-up data for the demo", fill="#8a1f1f", font=small)
        y = 180
        for i, line in enumerate(lines):
            words, row = line.split(" "), ""
            for w in words:
                if len(row) + len(w) > 78:
                    g.text((90, y), row, fill="#1c2333", font=big if i < 2 else small)
                    y, row = y + 40, ""
                row += w + " "
            g.text((90, y), row, fill="#1c2333", font=big if i < 2 else small)
            y += 62
        out.append(im)
    b = io.BytesIO()
    out[0].save(b, "PDF", save_all=True, append_images=out[1:], resolution=150)
    return b.getvalue() + b"\n%demo:" + tag.encode()


# ---------- stand-ins for Claude ----------
def _which(data):
    tag = data.rsplit(b"%demo:", 1)[-1].decode("latin1") if b"%demo:" in data[-200:] else ""
    return next(((c, name) for c in CASES for name in c["files"] if tag == f"{c['key']}|{name}"), (None, None))


def read(data, mime, name):
    c, f = _which(data)
    if not c:
        raise CannotRead("The demo can only read its own made-up papers. On your real site, the agent reads any paper.")
    time.sleep(DELAY)
    kind, pages = c["files"][f]
    return json.loads(json.dumps({"parts": [{"kind": kind, "title": f, "first_page": 1, "last_page": len(pages), "legibility": "clear"}], "notes": c["notes"].get(f, []), "unreadable_pages": []}))


def reconcile(notes, papers, email_text, confirmed):
    time.sleep(DELAY)
    loan = next(n["value"] for n in notes if n["item"] == "loan_id")
    return BY_LOAN[loan]["settle"](notes)


def instruct(message, facts, notes):
    return {"reply": "This is the demo, so I can't understand free text here. Click any fact to change it. On your real site, I make the change you type.", "changes": []}


DELAY = 0


class DemoGmail:
    """A made-up mailbox. Pressing "Check now" the first time finds the fourth case and an email from a stranger."""

    def __init__(self, user_id):
        self.email = "you@example.com"

    def search(self, query, limit=200):
        return [{"id": "m-d"}] if "from:(" in query else [{"id": "m-x"}]

    def message(self, mid):
        c = next(c for c in CASES if c["key"] == ("d" if mid == "m-d" else "a"))
        who, subject = c["mail"] if mid == "m-d" else ("someone.new@example.net", "Demand notice and patta for your review")
        names = list(c["files"]) if mid == "m-d" else list(c["files"])[:2]
        return {"id": mid, "thread": "t-" + mid, "at": time.time() - 900, "from": who, "from_name": "", "subject": subject, "message_id": "", "text": "Please find the papers attached.",
                "forged": False, "files": [{"name": n, "mime": "application/pdf", "size": 90000, "id": n, "data": None, "inline": False} for n in names]}

    def attachment(self, mid, name):
        c = next(c for c in CASES if c["key"] == ("d" if mid == "m-d" else "a"))
        return pdf(c["files"][name][1], f"{c['key']}|{name}")

    def save_draft(self, msg, thread=None, draft_id=None):
        return draft_id or "demo-draft"


def seed():
    """Start the demo fresh each time, in its own folder, so it can never touch real data."""
    global DELAY
    if db.one("SELECT 1 FROM users WHERE email<>'you@example.com'"):
        raise SystemExit("This folder holds real data, so demo mode won't start in it. Set DATA_DIR to an empty folder.")
    from . import agent
    for t in ("users", "matters", "papers", "versions", "messages", "events", "jobs"):
        db.run(f"DELETE FROM {t}")
    shutil.rmtree(config.DATA_DIR / "files", ignore_errors=True)
    (config.DATA_DIR / "files").mkdir()
    uid = db.new_id()
    now = time.time()
    st = {**db.DEFAULT_SETTINGS, "senders": ["recovery@client.example", "legal@client.example"], "watching": True, "consent": True}
    db.run("INSERT INTO users(id, email, name, token, gmail, settings, last_scan, last_ok, next_scan, created) VALUES(?,?,?,?,?,?,?,?,?,?)",
           uid, "you@example.com", "Demo", db.seal({"demo": True}), "on", json.dumps(st), now - 1260, now - 1260, now + 2340, now - 9e5)
    for h in range(20, 0, -1):
        db.run("INSERT INTO events(user, kind, text, at) VALUES(?,?,?,?)", uid, "scan", "Checked Gmail. Nothing new.", now - 1260 - h * 3600)
    for i, key in enumerate("cba"):
        c = next(c for c in CASES if c["key"] == key)
        mid = agent.new_matter(uid, c["mail"][1], "t-" + key, c["mail"][0], c["mail"][1], "Please find the papers attached.")
        agent.add_papers(mid, [(n, pdf(p[1], f"{key}|{n}")) for n, p in c["files"].items()])
        db.event(uid, "paper", f"{len(c['files'])} papers from {c['mail'][0]}.", mid)
        agent.draft(uid, mid, "Papers read")
        case = db.load_case(mid)
        if key == "b":  # this one shows what a finished matter looks like
            case["facts"] = {p: ({**f, "state": "ok", "by": "you"} if f["v"] else f) for p, f in case["facts"].items()}
            case["answers"]["reply"] = "no"
            agent.rebuild(uid, mid, case, "Questions answered")
        t = now - 1260 - (2 - i) * 9000
        db.run("UPDATE matters SET created=?, updated=? WHERE id=?", t, t + 240, mid)
        db.run("UPDATE events SET at=? WHERE matter=?", t, mid)
    db.event(uid, "scan", "Checked Gmail. 1 new email from your clients.")
    db.run("UPDATE events SET at=? WHERE id=(SELECT MAX(id) FROM events)", now - 1260)
    DELAY = 1.6
