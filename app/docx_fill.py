"""Fill the Section 14 template. Claude never touches this file: it only supplies facts, and code puts them in place.

Hindi is written in DevLys 010 and English in Times New Roman, in separate runs. Yellow = changed for this client,
green = please check. Paragraph and table positions below are those of assets/template.docx, and are checked on load.
"""
import copy
import io
import re
import zipfile
from pathlib import Path

from lxml import etree

from . import devlys
from .facts import count, display, office_differs, val, words_for

TEMPLATE = Path(__file__).parent / "assets" / "template.docx"
NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % NS
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
PATH = "s14path"  # kept in memory only, so the dashboard can link a fact to its places. Removed before saving.
BLANK = "...................."


class FillError(RuntimeError):
    pass


# ---------- runs ----------
def is_hindi(run):
    f = run.find(f"{W}rPr/{W}rFonts")
    return f is not None and "DevLys" in (f.get(W + "ascii") or "")


def raw(run):
    return "".join((e.text or "") if e.tag == W + "t" else "\t" if e.tag == W + "tab" else "\n" if e.tag == W + "br" else ""
                   for e in run)


def text(run):
    return devlys.d2u(raw(run)) if is_hindi(run) else raw(run)


def runs(p):
    return p.findall(W + "r")


def highlight(run):
    h = run.find(f"{W}rPr/{W}highlight")
    return h.get(W + "val") if h is not None else None


_AFTER_HIGHLIGHT = {W + t for t in ("u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")}


def set_highlight(run, colour):
    rpr = run.find(W + "rPr")
    for h in rpr.findall(W + "highlight"):
        rpr.remove(h)
    if colour:
        h = etree.Element(W + "highlight")
        h.set(W + "val", colour)
        at = next((i for i, e in enumerate(rpr) if e.tag in _AFTER_HIGHLIGHT), len(rpr))
        rpr.insert(at, h)


def new_run(like, txt, lang, colour, path=None):
    """A run shaped like `like`, in the right font and size for its language. txt is normal Unicode text."""
    r = etree.Element(W + "r")
    rpr = copy.deepcopy(like.find(W + "rPr"))
    r.append(rpr)
    big = {"36", "28"} if is_hindi(like) else {"28"}
    size = rpr.find(W + "sz").get(W + "val")
    heading = size == ("36" if is_hindi(like) else "28") and size in big
    font, val_ = ("DevLys 010", "36" if heading else "28") if lang == "H" else ("Times New Roman", "28" if heading else "22")
    f = rpr.find(W + "rFonts")
    f.attrib.clear()
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        f.set(W + a, font)
    for s in ("sz", "szCs"):
        rpr.find(W + s).set(W + "val", val_)
    for e in rpr.findall(W + "noProof"):
        rpr.remove(e)
    if lang == "H":
        before = {W + x for x in "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint".split()}
        at = max([i for i, e in enumerate(rpr) if e.tag in before], default=-1)
        rpr.insert(at + 1, etree.Element(W + "noProof"))
    set_highlight(r, colour)
    t = etree.SubElement(r, W + "t")
    t.text = devlys.u2d(txt) if lang == "H" else txt
    t.set(XML_SPACE, "preserve")
    if path:
        r.set(PATH, path)
    return r


def split_langs(txt):
    """'Ward No. 5, जयपुर' -> [('Ward No. 5, ', 'L'), ('जयपुर', 'H')]"""
    out = []
    for ch, c in zip(txt, devlys.classes(txt)):
        c = "H" if c == "H" else "L"
        if out and out[-1][1] == c:
            out[-1][0] += ch
        else:
            out.append([ch, c])
    return [(a, b) for a, b in out]


def fact_runs(like, facts, path, shown=None):
    """The runs for one fact: yellow when sure, green when it needs a check, a green blank when unknown."""
    f = facts[path]
    v = shown if shown is not None else display(path, f["v"])
    if not f["v"] or not v:
        return [new_run(like, BLANK, "L", "green", path)]
    colour = "yellow" if f["state"] == "ok" else "green"
    return [new_run(like, t, lang, colour, path) for t, lang in split_langs(v)]


def swap(run, new):
    parent = run.getparent()
    at = parent.index(run)
    parent.remove(run)
    for i, r in enumerate(new):
        parent.insert(at + i, r)


def replace_text(p, old, new, colour="green", path=None, times=None):
    """Replace Hindi wording inside a paragraph's Hindi runs. `new` is a list of (text, lang) or a string."""
    code = devlys.u2d(old)
    done = 0
    for run in list(runs(p)):
        if not is_hindi(run):
            continue
        s = raw(run)
        if code not in s or run.find(W + "tab") is not None or run.find(W + "br") is not None:
            continue
        pieces = s.split(code)
        out = []
        for i, piece in enumerate(pieces):
            if piece:
                k = copy.deepcopy(run)
                k.find(W + "t").text = piece
                k.find(W + "t").set(XML_SPACE, "preserve")
                out.append(k)
            if i < len(pieces) - 1:
                done += 1
                segs = [(new, "H")] if isinstance(new, str) else new
                out += [new_run(run, t, lang, colour, path) for t, lang in segs if t]
        swap(run, out)
    if times is not None and done != times:
        raise FillError(f"expected {times} × {old}, found {done}")
    return done


# ---------- the document ----------
class Doc:
    def __init__(self, facts):
        self.f = facts
        with zipfile.ZipFile(TEMPLATE) as z:
            self.files = [(i, z.read(i)) for i in z.namelist()]
        self.root = etree.fromstring(dict(self.files)["word/document.xml"])
        self.body = self.root.find(W + "body")
        self.tables = self.body.findall(W + "tbl")
        if len(self.tables) != 7:
            raise FillError("The template has changed: it should have 7 tables.")

    # labels that hold one plain fact
    def simple(self):
        f = self.f
        one = {
            "[LOAN ID]": "loan.id", "[LOAN DATE]": "loan.date", "[LOAN AMOUNT]": "loan.amount", "[NPA DATE]": "loan.npa_date",
            "[DUES]": "dues.amount", "[DUES UP TO DATE]": "dues.date", "[NOTICE DATE]": "notice.date",
            "[DISTRICT IN HINDI]": "prayer.district_hi", "[BORROWER 1 NAME IN HINDI]": "main.name_hi", "[YEAR]": "filing.year",
        }
        words = {"[LOAN AMOUNT IN HINDI WORDS]": "loan.amount", "[DUES IN HINDI WORDS]": "dues.amount"}
        for r in list(self.root.iter(W + "r")):
            if is_hindi(r):
                continue
            t = raw(r)
            if t in one:
                swap(r, fact_runs(r, f, one[t]))
            elif t in words:
                p = words[t]
                swap(r, fact_runs(r, f, p, words_for(f[p]["v"])))

    def label_in(self, scope, name):
        hit = [r for r in scope.iter(W + "r") if not is_hindi(r) and raw(r) == name]
        if len(hit) != 1:
            raise FillError(f"expected one {name}, found {len(hit)}")
        return hit[0]

    def static_in(self, scope, txt, new, colour="green", path=None):
        """Change a piece of the template's plain English text, such as a role, only when it differs."""
        for r in scope.iter(W + "r"):
            if not is_hindi(r) and raw(r) == txt:
                if new != txt:
                    swap(r, [new_run(r, new, "L", colour, path)])
                return
        raise FillError(f"{txt} isn't where the template had it")

    # borrowers: table 1 (parties page) and table 3 (account details)
    def borrowers(self):
        n = count(self.f, "borrowers")
        for tbl, first, numbered in ((self.tables[1], 0, 0), (self.tables[3], 1, 3)):
            rows = tbl.findall(W + "tr")
            a, b = rows[first], rows[first + 1]
            at = tbl.index(b)
            blank = copy.deepcopy(b)
            tbl.remove(b)
            made = [a] + [copy.deepcopy(blank) for _ in range(n - 1)]
            for i, row in enumerate(made[1:]):
                tbl.insert(at + i, row)
            for i, row in enumerate(made):
                k = 1 if i == 0 else 2
                nm = f"borrowers.{i}."
                num = row.findall(W + "tc")[numbered]
                cell_run = num.find(f".//{W}r")
                cell_run.find(W + "t").text = f"{i + 1}." if tbl is self.tables[1] else str(i + 1)
                for lab, key in ((f"[BORROWER {k} NAME]", "name"), (f"[BORROWER {k} ADDRESS]", "address")):
                    r = self.label_in(row, lab)
                    swap(r, fact_runs(r, self.f, nm + key))
                role = self.f[nm + "role"]
                default = "(Applicant/ Mortgagor)" if k == 1 else "(Co-Applicant)"
                v = role["v"].strip("() ")
                shown = f"({v})" if v else default
                same = re.sub(r"\W", "", shown.lower()) == re.sub(r"\W", "", default.lower())
                colour = "yellow" if role["state"] == "ok" else "green"
                if same and role["state"] == "ok":
                    continue
                r = next(x for x in row.iter(W + "r") if raw(x) == default)
                swap(r, [new_run(r, default if same else shown, "L", colour, nm + "role")])

    # one property's opening runs: "(Property No. 1) श्री X पुत्र श्री Y की एक सम्पत्ति ..."
    def owner_runs(self, i, title_run, name_run, spaced):
        pre = f"properties.{i}."
        out = []
        n = count(self.f, "owners", pre)
        for j in range(n):
            o = f"{pre}owners.{j}."
            title, rel = val(self.f, o + "title"), val(self.f, o + "relation")
            unsure = self.f[o + "title"]["state"] != "ok"
            changed = (title or "श्री") != "श्री"
            if j:
                out.append(new_run(title_run, " एवं ", "H", "green"))
            t = "" if title == "none" else (title or "श्री")
            lead = " " if spaced and not j else ""
            if t or lead:
                colour = "green" if (changed or unsure or j) and t else None
                if colour and lead:
                    out.append(new_run(title_run, lead, "H", None))
                    lead = ""
                out.append(new_run(title_run, f"{lead}{t}{' ' if t else ''}", "H", colour, (o + "title") if colour else None))
            out += fact_runs(name_run, self.f, o + "name_hi")
            relative = self.f[o + "relative_hi"]
            if rel == "none" or (not relative["v"] and title == "none"):
                continue
            rel_changed = (rel or "पुत्र") != "पुत्र" or self.f[o + "relation"]["state"] != "ok" or j
            if rel_changed:
                out.append(new_run(title_run, " ", "H", None))
                out.append(new_run(title_run, f"{rel or 'पुत्र'} श्री ", "H", "green", o + "relation"))
            else:
                out.append(new_run(title_run, " पुत्र श्री ", "H", None))
            out += fact_runs(name_run, self.f, o + "relative_hi")
        return out

    def property_runs(self, src, i, n):
        """src = the template's runs for one property. Returns new runs for property i of n."""
        like = [copy.deepcopy(r) for r in src]
        out = []
        k = re.search(r"\d+", raw(like[0]))[0]
        a = 0
        pre = f"properties.{i}."
        while a < len(like):
            r = like[a]
            t = raw(r)
            if t.startswith("(Property No."):
                if n > 1:
                    out.append(new_run(r, f"(Property No. {i + 1})", "L", None if i < 2 else "yellow"))
                out += self.owner_runs(i, like[a + 1], like[a + 2], n > 1)
                a += 5
                continue
            if t == f"[PROPERTY {k} PATTA, KHASRA, SCHEME, WARD, TOWN, DISTRICT, PIN]":
                out += fact_runs(r, self.f, pre + "description")
            elif t == f"[AREA {k}]":
                out += fact_runs(r, self.f, pre + "area")
            elif t == " Sq. Yds.":
                u = self.f[pre + "area_unit"]
                if u["v"] and re.sub(r"\W", "", u["v"].lower()) != "sqyds":
                    out += [new_run(r, " ", "L", None)] + fact_runs(r, self.f, pre + "area_unit")
                else:
                    out.append(r)
            elif m := re.fullmatch(r"\[(NORTH|SOUTH|EAST|WEST) \d\]", t):
                out += fact_runs(r, self.f, pre + m[1].lower())
            elif val(self.f, pre + "has_building") == "no" and is_hindi(r) and devlys.u2d("भूमि, भवन एवं ढांचा") in t:
                box = etree.Element(W + "p")
                box.append(r)
                replace_text(box, "भूमि, भवन एवं ढांचा", "भूमि, भवन एवं ढांचा", "green", pre + "has_building", 1)
                out += runs(box)
            else:
                out.append(r)
            a += 1
        return out

    # the three property boxes: tables 2, 4 and 5
    def boxes(self):
        n = count(self.f, "properties")
        for tbl in (self.tables[2], self.tables[4], self.tables[5]):
            cell = next(tc for tc in tbl.iter(W + "tc") if any(raw(r) == "[NORTH 1]" for r in tc.iter(W + "r")))
            ps = cell.findall(W + "p")
            if len(ps) != 12:
                raise FillError("A property box in the template should have 12 lines.")
            one, last = ps[:6], ps[6:]
            for p in ps:
                cell.remove(p)
            for i in range(n):
                for a, src in enumerate(one):
                    p = copy.deepcopy(src)
                    if i == n - 1:  # the last property has its own spacing after the final line
                        p.replace(p.find(W + "pPr"), copy.deepcopy(last[a].find(W + "pPr")))
                    if a == 0:
                        old = runs(p)
                        new = self.property_runs(old, i, n)
                        for r in old:
                            p.remove(r)
                        p.extend(new)
                    elif a > 1:
                        r = next(x for x in runs(p) if raw(x).startswith("["))
                        side = re.match(r"\[(\w+)", raw(r))[1].lower()
                        swap(r, fact_runs(r, self.f, f"properties.{i}.{side}"))
                    cell.append(p)

    # affidavit paragraph 3: the same facts in one running paragraph
    def running(self):
        n = count(self.f, "properties")
        p = next(p for p in self.body.findall(W + "p") if any(raw(r) == "(Property No. 2)" for r in runs(p)))
        rs = runs(p)
        a = next(i for i, r in enumerate(rs) if raw(r) == "(Property No. 1)")
        b = next(i for i, r in enumerate(rs) if raw(r) == "(Property No. 2)")
        gap, group = rs[b - 1], rs[a:b - 1]
        if raw(gap) != " ":
            raise FillError("Affidavit paragraph 3 isn't laid out as expected.")
        out = []
        for i in range(n):
            if i:
                out.append(copy.deepcopy(gap))
            out += self.property_runs(group, i, n)
        for r in rs[a:]:
            p.remove(r)
        p.extend(out)
        return p

    def all_paragraphs(self):
        return list(self.root.iter(W + "p"))

    def fit_wording(self, para3):
        f = self.f
        nb, np_ = count(f, "borrowers"), count(f, "properties")
        title = val(f, "main.title") or "श्री"
        for p in self.body.findall(W + "p"):
            rs = runs(p)
            if any(r.get(PATH) == "main.name_hi" for r in rs):
                shree = next(r for r in rs if text(r) == "श्री ")
                if title != "श्री" or f["main.title"]["state"] != "ok":
                    if title == "none":
                        p.remove(shree)
                    else:
                        swap(shree, [new_run(shree, title + " ", "H", "green", "main.title")])
                if nb == 1:
                    p.remove(next(r for r in runs(p) if text(r) == " व अन्य"))
        if nb == 1:
            for p in self.all_paragraphs():
                replace_text(p, "अप्रार्थीगण", "अप्रार्थी")
        if np_ == 1:
            replace_text(para3, "विभिन्न सम्पत्तियों", "सम्पत्ति", times=1)
            p4 = next(p for p in self.body.findall(W + "p") if any("ऐसी सम्पत्तियों" in text(r) for r in runs(p)))
            replace_text(p4, "ऐसी सम्पत्तियों", "ऐसी सम्पत्ति", times=1)
        if all(val(f, f"properties.{i}.has_building") == "no" for i in range(np_)):
            p2 = next(p for p in self.body.findall(W + "p") if any("निर्मित मकान" in text(r) for r in runs(p)))
            replace_text(p2, "उस पर निर्मित मकान", "उस पर निर्मित मकान", times=1)

    def offices(self):
        reg, corp = "lender.registered_office", "lender.corporate_office"
        t = self.tables[0].findall(W + "tr")
        for path, row in ((reg, t[1]), (corp, t[2])):
            new = office_differs(self.f, path)
            if new:
                p = row.findall(W + "tc")[1].find(W + "p")
                rs = runs(p)
                put = fact_runs(rs[-1], self.f, path)
                for r in rs:
                    p.remove(r)
                p.extend(put)
        p1 = next(p for p in self.body.findall(W + "p") if any("“Chola Crest”" in raw(r) for r in runs(p)))
        if office_differs(self.f, reg):
            r = next(r for r in runs(p1) if "“Chola Crest”" in raw(r))
            swap(r, fact_runs(r, self.f, reg))
        if office_differs(self.f, corp):
            rs = runs(p1)
            a = next(i for i, r in enumerate(rs) if "“चोला क्रेस्ट" in text(r))
            b = next(i for i, r in enumerate(rs) if "चैन्नई-600032" in text(r))
            head, mid = text(rs[a]).split("“चोला क्रेस्ट")[0], text(rs[b]).split("चैन्नई-600032")[1]
            new = [new_run(rs[a], head, "H", None)] + fact_runs(rs[a], self.f, corp) + [new_run(rs[b], mid, "H", None)]
            for r in rs[a + 1:b + 1]:
                p1.remove(r)
            swap(rs[a], new)

    def build(self):
        self.borrowers()
        self.boxes()
        para3 = self.running()
        self.simple()
        self.fit_wording(para3)
        self.offices()
        return self

    def save(self):
        root = copy.deepcopy(self.root)
        for r in root.iter(W + "r"):
            r.attrib.pop(PATH, None)
        xml = etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in self.files:
                z.writestr(name, xml if name == "word/document.xml" else data)
        return out.getvalue()

    # ---------- the reading copy for the dashboard ----------
    def reading(self):
        """The same document in normal Hindi, so it can be read in a browser without the DevLys font."""
        sections = [("index", "Index"), ("parties", "Parties"), ("application", "Application"), ("account", "Account details"),
                    ("property", "Property"), ("affidavit", "Affidavit"), ("vakalatnama", "Vakalatnama")]
        out, cur, no = [], None, 0

        def para(p):
            nonlocal no
            ppr = p.find(W + "pPr")
            jc = ppr.find(W + "jc") if ppr is not None else None
            num = ppr is not None and ppr.find(W + "numPr") is not None
            segs = []
            for r in runs(p):
                t = text(r)
                if not t:
                    continue
                rp = r.find(W + "rPr")
                s = {"t": t}
                if rp.find(W + "b") is not None:
                    s["b"] = 1
                if highlight(r):
                    s["h"] = highlight(r)
                if r.get(PATH):
                    s["p"] = r.get(PATH)
                big = rp.find(W + "sz").get(W + "val") == ("36" if is_hindi(r) else "28")
                if big:
                    s["big"] = 1
                if segs and {k: v for k, v in segs[-1].items() if k != "t"} == {k: v for k, v in s.items() if k != "t"}:
                    segs[-1]["t"] += t
                else:
                    segs.append(s)
            if num:
                no += 1
            return {"k": "p", "a": jc.get(W + "val") if jc is not None else "left", "n": no if num else 0, "s": segs}

        def start(i):
            nonlocal cur, no
            no = 0
            cur = {"id": sections[i][0], "title": sections[i][1], "blocks": []}
            out.append(cur)

        def table(t):
            rows = []
            for tr in t.findall(W + "tr"):
                cells = []
                for tc in tr.findall(W + "tc"):
                    span = tc.find(f"{W}tcPr/{W}gridSpan")
                    cells.append({"span": int(span.get(W + "val")) if span is not None else 1, "ps": [para(p) for p in tc.findall(W + "p")]})
                rows.append(cells)
            grid = [int(g.get(W + "w")) for g in t.findall(f"{W}tblGrid/{W}gridCol")]
            bordered = t is self.tables[2] or t is self.tables[5]
            return {"k": "t", "grid": grid, "rows": rows, "box": bordered}

        start(0)
        idx = 0
        for e in self.body:
            if e.tag == W + "p":
                brk = e.find(f"{W}pPr/{W}pageBreakBefore")
                full = "".join(text(r) for r in runs(e))
                if idx == 0 and out[0]["blocks"] and full.startswith("न्यायालय"):
                    if any(b["s"] for b in cur["blocks"] if b["k"] == "p" and "इन्डेक्स" in "".join(s["t"] for s in b["s"])):
                        idx = 1
                        start(1)
                elif idx == 1 and full.startswith("प्रार्थना-पत्र अन्तर्गत"):
                    idx = 2
                    start(2)
                elif idx in (2, 3, 4) and full.startswith("न्यायालय") and brk is not None:
                    idx += 1
                    start(idx)
                elif idx == 5 and full.startswith("वकालत"):
                    idx = 6
                    start(6)
                cur["blocks"].append(para(e))
            elif e.tag == W + "tbl":
                cur["blocks"].append(table(e))
        for s in out:  # drop runs of empty lines: they are page layout, not content
            b, keep = s["blocks"], []
            for x in b:
                empty = x["k"] == "p" and not "".join(q["t"] for q in x["s"]).strip()
                if empty and (not keep or keep[-1].get("gap")):
                    continue
                keep.append({"k": "p", "gap": 1, "a": "left", "n": 0, "s": []} if empty else x)
            s["blocks"] = keep
        return out


def fill(facts):
    """Returns (docx bytes, reading copy)."""
    d = Doc(facts).build()
    return d.save(), d.reading()
