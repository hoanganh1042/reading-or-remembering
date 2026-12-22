"""Split a consolidated SBV circular (VBHN) into clause-level rows with amendment history.

usage: py -3 -I parse_vbhn.py <vbhn.pdf> <out.json>
"""
import json
import re
import sys

import pymupdf

PDF, OUT = sys.argv[1], sys.argv[2]
lines = []
for page in pymupdf.open(PDF):
    lines.extend(page.get_text().split("\n"))

# ---- amending circulars and their issue dates, from the VBHN header
header = "\n".join(lines[:120])
ISSUED = {}
for m in re.finditer(r"Thông tư số\s*(\d+/\d{4}/TT\s*-\s*NHNN)\s*ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", header):
    ISSUED[re.sub(r"\s", "", m.group(1))] = "%02d/%02d/%s" % (int(m.group(2)), int(m.group(3)), m.group(4))

# ---- separate footnote areas from body text
body, fn_lines = [], []
in_fn = False
for ln in lines:
    if not in_fn and len(ln) > 20 and not ln.strip():
        in_fn = True            # long blank separator line opens the footnote area
        continue
    if in_fn:
        if re.fullmatch(r"\s*\d{1,3}\s*", ln):
            in_fn = False       # page number closes it
            continue
        fn_lines.append(ln)
    else:
        if re.fullmatch(r"\s*\d{1,3}\s*", ln):
            continue            # stray page number
        body.append(ln)

FOOT = {}
cur = None
for ln in fn_lines:
    m = re.match(r"\s*(\d{1,3})\s+(\S.*)", ln)
    if m and re.match(r"(Khoản|Điểm|Điều|Cụm từ|Chương|Mục|Tiết|Đoạn|Các|Bãi bỏ|Tên|Phụ lục|Thông tư|Nội dung|Quy định|Bổ sung|Sửa đổi)", m.group(2)):
        cur = int(m.group(1))
        FOOT[cur] = m.group(2)
    elif cur is not None:
        FOOT[cur] += " " + ln.strip()


def parse_note(txt):
    txt = re.sub(r"\s+", " ", txt)
    circ = re.findall(r"Thông tư số\s*(\d+/\d{4}/TT\s*-\s*NHNN)", txt)
    circ = [re.sub(r"\s", "", c) for c in circ if not c.startswith("39/2016")]
    head = txt.split("Thông tư số")[0]   # "Khoản này được sửa đổi theo quy định tại ..." — the kind is stated before the circular's own title
    kind = next((k for k in ("bãi bỏ", "ngưng hiệu lực", "sửa đổi, bổ sung", "bổ sung", "sửa đổi") if k in head), "khác")
    eff = re.search(r"hiệu lực (?:thi hành )?kể từ ngày\s*(\d{1,2}/\d{1,2}/\d{4})", txt)
    return {"circular": circ[0] if circ else "", "kind": kind, "effective": eff.group(1) if eff else "", "note": txt}


# ---- walk the body: articles, clauses, points
start = next(i for i, ln in enumerate(body) if re.match(r"\s*Điều 1\.", ln))
rows, art, art_title, art_fns, sec_fns, clause = [], None, "", [], [], None


def flush():
    if clause is not None:
        rows.append(clause)


def trailing_fns(title):
    """Split footnote markers glued to the end of a heading: 'Kiểm tra sử dụng tiền vay38' -> (title, [38])."""
    m = re.search(r"(\d{1,3}(?:,\d{1,3})*)$", title)
    if not m or not all(int(n) in FOOT for n in m.group(1).split(",")):
        return title, []
    return title[:m.start()].strip(), [int(n) for n in m.group(1).split(",")]


for ln in body[start:]:
    s = ln.strip()
    if not s:
        continue
    if re.match(r"(Số:\s*/?\s*VBHN|Nơi nhận)", s):
        break               # signature block of the consolidated document: the body has ended
    if clause is not None and s.endswith("./."):
        clause["text"] += " " + s
        break               # "./." closes the last article
    if re.match(r"(Chương\s+[IVXLC]+|Mục\s+\d+)\s*$", s):
        sec_fns = []        # a new chapter / section resets section-level footnotes
        continue
    if s.isupper() and len(s) > 3 and not re.match(r"[a-zđ]\)", s):
        # section titles carry footnotes such as "Mục này ... được bổ sung"; chapter III's notes only quote the amending circulars' own final provisions
        sec_fns += [f for f in trailing_fns(s)[1] if FOOT[f].startswith("Mục này")]
        continue
    m_art = re.match(r"Điều\s+(\d+[a-zđ]?)\.(\d{1,3})?\s*(.*)", s)
    m_cl = re.match(r"(\d{1,2})\.(\d{1,3})?\s+(\S.*)", s)
    m_pt = re.match(r"([a-zđ])\)(\d{1,3})?\s*(\S.*)", s)
    if not m_cl and re.match(r"\d{1,2}\.[^\W\d_]", s) and s.split(".", 1)[1][:1].isupper():
        m_cl = re.match(r"(\d{1,2})\.()(\S.*)", s)      # no space after the number: "4.Phí cam kết rút vốn ..." (Đ14)
    if m_art and len(s) < 220:
        flush()
        art = m_art.group(1)
        art_title, title_fns = trailing_fns(m_art.group(3).strip())
        art_fns = list(sec_fns) + ([int(m_art.group(2))] if m_art.group(2) else []) + title_fns
        clause = {"dieu": art, "ten_dieu": art_title, "khoan": "", "fns": list(art_fns), "text": ""}
        continue
    if art is None:
        continue
    m_glued = re.match(r"(\d{3,4})\.\s+(\S.*)", s)
    if m_glued and clause is not None and clause["dieu"] == art:
        # footnote marker printed before the dot: "547. Cho vay ..." is clause 5 with footnote 47
        nxt = str(int(clause["khoan"] or 0) + 1)
        num = m_glued.group(1)
        if num.startswith(nxt) and int(num[len(nxt):]) in FOOT:
            m_cl = re.match(r"(\d+)\.(\d+)?\s+(\S.*)", "%s.%s %s" % (nxt, num[len(nxt):], m_glued.group(2)))
    if m_cl and not re.match(r"\d{1,2}\.\d{3}", s):
        flush()
        fns = list(art_fns) + ([int(m_cl.group(2))] if m_cl.group(2) else [])
        clause = {"dieu": art, "ten_dieu": art_title, "khoan": m_cl.group(1), "fns": fns, "text": m_cl.group(3)}
        continue
    if m_pt and clause is not None:
        if m_pt.group(2):
            clause["fns"].append(int(m_pt.group(2)))
        clause["text"] += "\n%s) %s" % (m_pt.group(1), m_pt.group(3))
        continue
    if clause is not None:
        clause["text"] += " " + s
flush()

# drop the empty article-heading rows when the article has clauses
out = []
for i, r in enumerate(rows):
    has_clauses = any(x["dieu"] == r["dieu"] and x["khoan"] for x in rows)
    if not r["khoan"] and has_clauses and not r["text"].strip():
        continue
    notes = [parse_note(FOOT[f]) for f in sorted(set(r["fns"])) if f in FOOT]
    r["text"] = re.sub(r"[ \t]+", " ", r["text"]).strip()
    r["amendments"] = notes
    out.append(r)

json.dump({"issued": ISSUED, "rows": out, "n_footnotes": len(FOOT)}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("rows", len(out), "footnotes", len(FOOT), "issued", ISSUED)
