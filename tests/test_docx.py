import itertools
import pytest
from app import devlys, docx_check, docx_fill, facts as F
from app.hindi import amount_words, group_indian, parse_amount

def case(nb=2, np_=2, **over):
    f = {}
    put = lambda p, v, s="ok": f.__setitem__(p, F.make(F.clean(p, v), s))
    put("loan.id", "X0HETEST0001"); put("loan.date", "12-01-2023"); put("loan.amount", "28,50,000"); put("loan.npa_date", "05-03-2026")
    put("dues.amount", "31,24,560.75"); put("dues.date", "10-04-2026"); put("notice.date", "10-04-2026")
    put("lender.name", "Cholamandalam Investment and Finance Company Limited"); put("lender.registered_office", F.LENDER_ADDRESS); put("lender.corporate_office", F.LENDER_ADDRESS)
    put("main.name_hi", "राजेन्द्र सिंह", "check"); put("main.title", "श्री"); put("prayer.district_hi", "झुंझुनूं", "check")
    for i in range(nb):
        put(f"borrowers.{i}.name", f"Test Person {i}"); put(f"borrowers.{i}.address", f"House {i}, Ward No. 5, Testpur-302001"); put(f"borrowers.{i}.role", "Applicant/ Mortgagor" if i == 0 else "Co-Applicant")
    for i in range(np_):
        o = f"properties.{i}.owners.0."
        put(o + "name_hi", "राजेन्द्र सिंह", "check"); put(o + "title", "श्री"); put(o + "relation", "पुत्र"); put(o + "relative_hi", "कृष्ण लाल", "check")
        put(f"properties.{i}.description", f"Patta No. {i}7, Khasra No. 11{i}, Ward No. 5, NP Testpur, Distt. Jhunjhunu-333001")
        put(f"properties.{i}.area", f"1{i}2.50"); put(f"properties.{i}.area_unit", "Sq. Yds."); put(f"properties.{i}.has_building", "yes")
        for s in ("north", "south", "east", "west"):
            put(f"properties.{i}.{s}", f"{s} plot {i} of a neighbour & road")
    for k, v in over.items():
        put(k.replace("__", "."), *(v if isinstance(v, tuple) else (v,)))
    return F.complete(f)

def build(f):
    data, reading = docx_fill.fill(f)
    return docx_check.verify(data, reading, f), data, reading

@pytest.mark.parametrize("nb,np_", list(itertools.product([1, 2, 3, 5], [1, 2, 3, 4])))
def test_every_shape(nb, np_):
    problems, _, _ = build(case(nb, np_))
    assert problems == []

def plain(reading):
    out = []
    def walk(ps):
        for p in ps: out.append("".join(s["t"] for s in p["s"]))
    for s in reading:
        for b in s["blocks"]:
            walk([b]) if b["k"] == "p" else [walk(c["ps"]) for r in b["rows"] for c in r]
    return "\n".join(out)

def test_one_borrower_wording():
    _, _, r = build(case(1, 1)); t = plain(r)
    assert "अप्रार्थीगण" not in t and "व अन्य" not in t and "(Property No." not in t and "ऐसी सम्पत्ति पर" in t

def test_woman_joint_owner_and_offices():
    f = case(2, 1, **{"properties.0.owners.0.title": "श्रीमती", "properties.0.owners.0.relation": "पत्नी", "properties.0.owners.1.name_hi": "मोहन लाल",
        "properties.0.owners.1.title": "श्री", "properties.0.owners.1.relation": "पुत्र", "main.title": "श्रीमती", "properties.0.has_building": "no",
        "properties.0.area_unit": "Sq. Mtr.", "lender.registered_office": "Dare House, No. 2, N.S.C. Bose Road, Parrys, Chennai-600001",
        "lender.corporate_office": "Dare House, No. 2, N.S.C. Bose Road, Parrys, Chennai-600001", "borrowers.1.role": "Guarantor"})
    p, _, r = build(f); t = plain(r)
    assert p == []
    assert "श्रीमती राजेन्द्र सिंह पत्नी श्री कृष्ण लाल एवं श्री मोहन लाल पुत्र श्री" in t
    assert t.count("Dare House") == 4 and "Chola Crest" not in t and "चोला क्रेस्ट" not in t and "(Guarantor)" in t and "Sq. Mtr." in t

def test_all_missing_is_green_blanks():
    f = F.complete({})
    p, _, r = build(f)
    assert p == []

def test_values_cannot_break_the_file():
    f = case(2, 2, **{"borrowers.0.name": "A <b>&amp; \x01 ]]> \"Q\"", "properties.0.north": "प्लॉट संख्या 5, House of Shri 'X' (east)"})
    assert build(f)[0] == []

def test_verify_catches_damage():
    f = case(); data, reading = docx_fill.fill(f)
    import io, zipfile
    z = zipfile.ZipFile(io.BytesIO(data)); o = io.BytesIO()
    with zipfile.ZipFile(o, "w") as w:
        for n in z.namelist():
            b = z.read(n)
            if n == "word/document.xml": b = b.replace(b"X0HETEST0001", b"[LOAN ID]", 1).replace(devlys.u2d("वैशाली").encode(), devlys.u2d("कैशाली").encode(), 1)
            w.writestr(n, b)
    bad = " ".join(docx_check.verify(o.getvalue(), reading, f))
    assert "label is left" in bad and "differs from the template" in bad

def test_numbers():
    assert group_indian(parse_amount("Rs. 28,50,000/-")) == "28,50,000" and group_indian(12345678) == "1,23,45,678" and group_indian(999) == "999"
    assert amount_words(2850000) == "अट्ठाईस लाख पचास हजार" and amount_words(10000000) == "एक करोड़" and amount_words(105) == "एक सौ पांच"
    from decimal import Decimal
    assert amount_words(Decimal("100.05")) == "एक सौ दशमलव शून्य पांच"
    for n in list(range(0, 1000)) + [99999, 9999999, 123456789]:
        w = amount_words(n); assert devlys.d2u(devlys.u2d(w)) == devlys.nf(w), w

@pytest.mark.parametrize("path,bad", [("loan.date", "31-02-2026"), ("loan.amount", "two lakh"), ("main.name_hi", "Rajendra"), ("filing.year", "27"), ("main.title", "Mr"), ("loan.id", "[LOAN ID]"), ("nope", "x")])
def test_bad_values(path, bad):
    with pytest.raises(F.BadValue): F.clean(path, bad)

def test_shape():
    f = F.shape(case(3, 2), "remove", "borrowers", 0)
    assert F.count(f, "borrowers") == 2 and f["borrowers.0.name"]["v"] == "Test Person 1"
    assert F.count(F.shape(f, "add", "properties"), "properties") == 3

def test_checks():
    from datetime import date
    f = case()
    lv = {c["title"]: c["level"] for c in F.checks(f, today=date(2026, 5, 1))}
    assert lv["Do not file before 10-06-2026"] == "fail" and lv["Dates run in order"] == "pass"
    f2 = case(**{"loan.npa_date": "01-01-2020"})
    assert any("out of order" in c["title"] for c in F.checks(f2, today=date(2026, 12, 1)))
