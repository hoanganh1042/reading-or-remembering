"""Rebuild the version chain of every clause of Circular 39/2016 (lending), so each amended clause has both its old and its current wording.

usage: py -3 -I build_versions.py <vbhn86_cac_khoan.json> <vbpl_dir> <out.json>

Sources:
- the original 39/2016 and the amending circulars 06/2023 and 12/2024, as plain text from fetch_vbpl.py;
- the consolidated VBHN 86/2026 (parse_vbhn.py output), which gives the current wording and, through its footnotes,
  the later amendments 52/2025 and 29/2026 whose own texts are not needed: the wording they introduced is the current one.
The VBHN footnotes name only the latest change of a clause, so the history is rebuilt from the amending circulars themselves.
"""
import difflib
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
VBHN, VBPL, OUT = sys.argv[1], sys.argv[2], sys.argv[3]

# circular, vbpl ItemID, effective date (from the circular's own final provisions)
SOURCES = [("39/2016/TT-NHNN", "118230", "15/03/2017"),
           ("06/2023/TT-NHNN", "160901", "01/09/2023"),
           ("12/2024/TT-NHNN", "167991", "01/07/2024")]
ORDER = ["39/2016/TT-NHNN", "06/2023/TT-NHNN", "10/2023/TT-NHNN", "12/2024/TT-NHNN", "52/2025/TT-NHNN", "29/2026/TT-NHNN"]


def read_lines(item):
    return open(os.path.join(VBPL, item + ".txt"), encoding="utf-8").read().split("\n")


def split_clauses(lines, art=None):
    """Statute lines -> {(article, clause): text}. Article-level text goes to clause ''; points start new lines."""
    out, key = {}, None
    for s in lines:
        if re.match(r"(Nơi nhận|KT\. THỐNG ĐỐC|THỐNG ĐỐC$)", s):
            break           # signature block
        if re.match(r"(Chương\s+[IVXLC]+|Mục\s*\d+)\b", s) or (s.isupper() and len(s) > 3):
            continue        # chapter / section headings
        m_art = re.match(r"Điều\s+(\d+[a-zđ]?)\.\s*(.*)", s)
        m_cl = re.match(r"(\d{1,2})\.\s+(\S.*)", s)
        if not m_cl and re.match(r"\d{1,2}\.[^\W\d_]", s) and s.split(".", 1)[1][:1].isupper():
            m_cl = re.match(r"(\d{1,2})\.(\S.*)", s)       # no space after the number: "4.Phí cam kết rút vốn ..." (Đ14)
        m_pt = re.match(r"([a-zđ])\)\s*(\S.*)", s)
        if m_art:
            art, key = m_art.group(1), (m_art.group(1), "")
            out[key] = ""
        elif art is None:
            continue
        elif m_cl:
            key = (art, m_cl.group(1))
            out[key] = m_cl.group(2)
        elif m_pt and key:
            out[key] += "\n%s) %s" % (m_pt.group(1), m_pt.group(2))
        elif key:
            out[key] = (out[key] + " " + s).strip()
    return out


def closes(s):
    return re.search(r"[\"”]\s*[.;,]?\s*$", s) is not None


def parse_amending(lines, circ):
    """Article 1 of an amending circular -> list of changes {dieu, khoan, text, partial}."""
    start = next(i for i, s in enumerate(lines) if re.match(r"Điều\s+1\.", s))
    changes, parent, sub, in_q, buf = [], "", "", False, []

    def finish(block):
        block = [b for b in block if b]
        instr = sub or parent
        arts = re.findall(r"Điều\s+(\d+[a-zđ]?)", (sub + " " + parent).split("Thông tư")[0]) or re.findall(r"Điều\s+(\d+[a-zđ]?)", parent)
        art = arts[0] if arts else None
        first = block[0]
        if re.match(r"(Điều\s+\d+[a-zđ]?\.|Mục\s*\d+)", first):
            parsed = split_clauses(block)
        elif re.match(r"\d{1,2}\.\s", first):
            parsed = split_clauses(block, art)
        elif not re.match(r"([a-zđ])\)|\(\w+\)", first):
            # the new wording of a whole clause quoted without its number: "Sửa đổi, bổ sung khoản 1 như sau: "Cho vay từng lần: ...""
            k = re.search(r"khoản\s+(\d+)", instr)
            parsed = split_clauses(["%s. %s" % (k.group(1), first)] + block[1:], art)
        else:
            # a point "c) ..." or sub-point "(iii) ..." replacing part of a clause
            k = re.search(r"khoản\s+(\d+)", instr) or re.search(r"khoản\s+(\d+)", parent)
            pt = re.match(r"([a-zđ])\)", first)
            sp = re.match(r"\((\w+)\)", first)
            label = pt.group(1) if pt else (re.search(r"điểm\s+([a-zđ])\s*\(" + sp.group(1) + r"\)", instr).group(1) + "(" + sp.group(1) + ")")
            changes.append({"circular": circ, "dieu": art, "khoan": k.group(1), "text": "\n".join(block), "partial": label, "instruction": instr})
            return
        for (d, kh), text in parsed.items():
            if text or not any(x[0] == d and x[1] for x in parsed):
                changes.append({"circular": circ, "dieu": d, "khoan": kh, "text": text, "partial": "", "instruction": instr})

    for s in lines[start + 1:]:
        if in_q:
            buf.append(s)
            if closes(s):
                buf[-1] = re.sub(r"[\"”]\s*[.;,]?\s*$", "", s)
                finish(buf)
                in_q = False
            continue
        if re.match(r"Điều\s+2\.", s):
            break
        if re.match(r"\d+\.\s+(Sửa|Bổ sung|Bãi bỏ|Thay)", s):
            parent, sub = s, ""
        elif re.match(r"[a-zđ]\)\s+(Sửa|Bổ sung|Bãi bỏ|Thay)", s):
            sub = s
        elif s[:1] in "\"“":
            buf, in_q = [s[1:]], True
            if closes(s[1:]):
                buf = [re.sub(r"[\"”]\s*[.;,]?\s*$", "", s[1:])]
                finish(buf)
                in_q = False
    return changes


def apply_patch(prev, frag, label):
    """Replace point `label` ('c' or 'b(iii)') of a clause text by `frag`; None if the point cannot be located."""
    lines = prev.split("\n")
    m = re.match(r"([a-zđ])(?:\((\w+)\))?$", label)
    pt, sp = m.group(1), m.group(2)
    idx = next((i for i, ln in enumerate(lines) if ln.startswith(pt + ")")), None)
    frag1 = re.sub(r"\s*\n\s*", " ", frag).strip()
    if sp is None:
        if idx is None:
            return prev + "\n" + frag1     # a new point is added at the end
        lines[idx] = frag1
        return "\n".join(lines)
    if idx is None:
        return None
    ln = lines[idx]
    seg = re.search(r"\(" + sp + r"\).*?(?=\s\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s|$)", ln)
    lines[idx] = ln[:seg.start()] + frag1 + ln[seg.end():] if seg else ln + " " + frag1
    return "\n".join(lines)


def norm(t):
    t = re.sub(r"(?<=[^\d\s])\d{1,2}(?=[\s.,;:]|$)", "", t)    # footnote markers glued to words in the VBHN
    return re.sub(r"\s+", " ", t).strip()


vbhn = json.load(open(VBHN, encoding="utf-8"))
orig = split_clauses(read_lines(SOURCES[0][1]))
changes = []
for circ, item, _ in SOURCES[1:]:
    changes += parse_amending(read_lines(item), circ)
eff = {c: e for c, _, e in SOURCES}

rows, warnings = [], []
for r in vbhn["rows"]:
    k = (r["dieu"], r["khoan"])
    notes = [a for a in r["amendments"] if a["circular"]]
    for a in notes:
        eff.setdefault(a["circular"], a["effective"])
    chain = []
    if k in orig and (orig[k] or r["text"]):
        chain.append({"circular": "39/2016/TT-NHNN", "text": orig[k]})
    elif not k[1] and any(x[0] == k[0] for x in orig):      # whole article, e.g. a repealed one
        chain.append({"circular": "39/2016/TT-NHNN", "text": "\n".join("%s. %s" % (x[1], t) if x[1] else t for x, t in orig.items() if x[0] == k[0])})
    whole = [c for c in changes if not k[1] and not r["text"] and c["dieu"] == k[0] and c["khoan"] and k not in {(x["dieu"], x["khoan"]) for x in changes}]
    if whole:       # an article added with its clauses and later repealed as a whole, e.g. 32g
        circ = whole[0]["circular"]
        chain.append({"circular": circ, "text": "\n".join("%s. %s" % (c["khoan"], c["text"]) for c in whole if c["circular"] == circ)})
    for c in changes:
        if (c["dieu"], c["khoan"]) != k:
            continue
        if c["partial"]:
            base = chain[-1]["text"] if chain else None
            new = apply_patch(base, c["text"], c["partial"]) if base is not None else None
            if new is None:
                warnings.append("%s khoản %s: không ghép được điểm %s của %s" % (k[0], k[1], c["partial"], c["circular"]))
                new = "[chỉ có phần sửa] " + c["text"]
            chain.append({"circular": c["circular"], "text": new, "partial": c["partial"]})
        else:
            chain.append({"circular": c["circular"], "text": c["text"]})
    in_chain = {v["circular"] for v in chain}
    later = [a for a in notes if a["circular"] not in in_chain and a["kind"] not in ("ngưng hiệu lực",)]
    for a in later:
        if a["kind"] == "bãi bỏ":
            chain.append({"circular": a["circular"], "text": "", "repealed": True})
        elif a["circular"] in ("52/2025/TT-NHNN", "29/2026/TT-NHNN"):
            chain.append({"circular": a["circular"], "text": r["text"]})
        else:
            warnings.append("%s khoản %s: chú thích VBHN nêu %s nhưng không tìm thấy trong văn bản sửa đổi" % (k[0], k[1], a["circular"]))
    chain.sort(key=lambda v: ORDER.index(v["circular"]))
    for v in chain:
        v["effective"] = eff.get(v["circular"], "")
    # the last rebuilt version must match the consolidated text, unless the clause was repealed
    if chain and not chain[-1].get("repealed") and r["text"]:
        sim = difflib.SequenceMatcher(None, norm(chain[-1]["text"]), norm(r["text"])).ratio()
        if sim < 0.97:
            warnings.append("%s khoản %s: bản dựng lại khớp VBHN %.2f" % (k[0], k[1], sim))
    else:
        sim = None
    suspended = any(a["kind"] == "ngưng hiệu lực" for a in notes)
    history = sorted({v["circular"] for v in chain} | {a["circular"] for a in notes}, key=ORDER.index)
    rows.append(dict(r, versions=chain, history=history, suspended=suspended,
                     before_latest=chain[-2]["text"] if len(chain) >= 2 else "",
                     match_vbhn=None if sim is None else round(sim, 3)))

json.dump({"issued": vbhn["issued"], "effective": eff, "rows": rows, "warnings": warnings},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("rows", len(rows), "changes parsed", len(changes))
print("\n".join(warnings) or "no warnings")
