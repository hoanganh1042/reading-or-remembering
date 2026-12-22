"""Package everything the experiment notebooks read into one folder (upload the same folder to Kaggle as a dataset).

usage: py -3 -I build_goi_du_lieu.py <project_root> <questions.xlsx> <out_dir> [<paraphrases.xlsx>] [<distractor_dir>]

Writes to <out_dir>:
  cau_hoi.json   one record per question (original set, plus paraphrases marked bo="viet_lai" when given)
  oracle.json    question id -> the cited clauses' current text ("đưa đúng khoản" condition)
  kho_A.jsonl    corpus A: current text of every clause of Thông tư 39 and 35, plus distractor documents
  kho_B.jsonl    corpus B: every version of every clause, each headed by its period of validity
  cham_diem.py   the shared grader
Chunk ids are the clause codes used in the "Căn cứ" column (Đ2-K13, TT35:Đ18-K1); a version chunk in corpus B is
<code>@<circular>, so recall can be checked against the gold codes.
"""
import glob
import json
import os
import re
import shutil
import sys

from openpyxl import load_workbook

sys.stdout.reconfigure(encoding="utf-8")
ROOT, QFILE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PARA = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] != "-" else None
DISTRACT = sys.argv[5] if len(sys.argv) > 5 else None
os.makedirs(OUT, exist_ok=True)

TT35_EFFECTIVE = {"37/2024/TT-NHNN": "01/07/2024", "35/2025/TT-NHNN": "15/10/2025", "02/2026/TT-NHNN": "01/05/2026"}
FOOTNOTE = re.compile(r"(?<=[^\d\s(])\d{1,2}(?=[\s.,;:)]|$)")   # footnote markers glued to words in the VBHN text


def where(prefix, r):
    doc = "Thông tư 35/2025/TT-NHNN" if prefix else "Thông tư 39/2016/TT-NHNN"
    return "%s, Điều %s%s" % (doc, r["dieu"], " khoản %s" % r["khoan"] if r["khoan"] else "")


def where_old37(r):
    """A 37/2024 wording sits at its own article number in 37/2024, not at the 35/2025 one (Đ18-K1 was Đ17-K1)."""
    m = re.match(r"Đ(\d+[a-zđ]?)(?:-K(\d+[a-z]?))?$", r.get("ma_37_2024") or "")
    if not m:
        return "Thông tư 37/2024/TT-NHNN"
    return "Thông tư 37/2024/TT-NHNN, Điều %s%s" % (m.group(1), " khoản %s" % m.group(2) if m.group(2) else "")


def pretty(c):
    m = re.match(r"(TT35:)?Đ(\d+[a-zđ]?)(?:-K(\d+[a-z]?))?$", c)
    if not m:
        return c
    doc = "Thông tư 35/2025/TT-NHNN" if m.group(1) else "Thông tư 39/2016/TT-NHNN"
    return "%s, Điều %s%s" % (doc, m.group(2), " khoản %s" % m.group(3) if m.group(3) else "")


def code(prefix, r):
    return prefix + "Đ%s" % r["dieu"] + ("-K%s" % r["khoan"] if r["khoan"] else "")


kho_a, kho_b, current = [], [], {}
for path, prefix in (("02_Du_lieu/json/tt39_phien_ban.json", ""), ("02_Du_lieu/json/tt35_phien_ban.json", "TT35:")):
    for r in json.load(open(os.path.join(ROOT, path), encoding="utf-8"))["rows"]:
        c, vs = code(prefix, r), r["versions"]
        last = vs[-1]
        if last.get("repealed"):
            current[c] = None
        else:
            text = last["text"] if not prefix else FOOTNOTE.sub("", r["text"])
            current[c] = text
            kho_a.append({"id": c, "text": "[%s] %s" % (where(prefix, r), text)})
        for i, v in enumerate(vs):
            if v.get("repealed") or not v.get("text"):
                continue
            start = v.get("effective") or TT35_EFFECTIVE.get(v["circular"], "")
            if i + 1 < len(vs):
                nxt = vs[i + 1]
                end = "đến " + (nxt.get("effective") or TT35_EFFECTIVE.get(nxt["circular"], "")) + (" (sau đó bị bãi bỏ)" if nxt.get("repealed") else "")
            else:
                end = "đến nay"
            text = v["text"] if not (prefix and i == len(vs) - 1) else FOOTNOTE.sub("", v["text"])
            loc = where_old37(r) if v["circular"] == "37/2024/TT-NHNN" else where(prefix, r)
            kho_b.append({"id": "%s@%s" % (c, v["circular"]),
                          "text": "[%s; bản theo %s, hiệu lực từ %s %s] %s" % (loc, v["circular"], start, end, text)})

n_distract = 0
MAX_CHARS = 1500   # about the 512-token window of the retriever
if DISTRACT:
    for f in sorted(glob.glob(os.path.join(DISTRACT, "*.txt"))):
        name = os.path.splitext(os.path.basename(f))[0]
        lines = open(f, encoding="utf-8").read().split("\n")
        title = next((ln for ln in lines if re.match(r"(Luật )?[Ss]ố:", ln.strip())), name).strip()
        art, buf = None, []

        def flush():
            # long articles are split at line breaks into pieces of about MAX_CHARS, so nothing is cut off
            global n_distract
            if not (art and buf):
                return
            pieces, cur = [], ""
            for ln in buf:
                if cur and len(cur) + len(ln) > MAX_CHARS:
                    pieces.append(cur)
                    cur = ""
                cur = (cur + " " + ln).strip()
            pieces.append(cur)
            for k, body in enumerate(pieces, 1):
                part = "" if len(pieces) == 1 else ", phần %d" % k
                chunk = {"id": "NHIEU:%s:%s%s" % (name, art, "" if len(pieces) == 1 else ".%d" % k),
                         "text": "[%s, Điều %s%s] %s" % (title, art, part, body)}
                kho_a.append(chunk)
                kho_b.append(chunk)
                n_distract += 1

        for ln in lines:
            m = re.match(r"^Điều (\d+[a-zđ]?)\.", ln.strip())
            if m:
                flush()
                art, buf = m.group(1), [ln.strip()]
            elif art:
                buf.append(ln.strip())
        flush()


def rows(path, sheet):
    ws = load_workbook(path)[sheet]
    head = [c.value for c in ws[1]]
    return [dict(zip(head, [ws.cell(i, j).value for j in range(1, len(head) + 1)]))
            for i in range(3 if sheet == "Câu hỏi" else 2, ws.max_row + 1) if ws.cell(i, 1).value]


KEEP = ["ID", "Nhóm", "Loại câu", "Câu hỏi", "Đáp án hiện hành", "Đáp án cũ", "Căn cứ", "Chấm đáp án hiện hành: phải có",
        "Chấm đáp án hiện hành: không được có", "Chấm đáp án cũ: phải có", "Chấm đáp án cũ: không được có", "Nguồn"]
qs = []
for q in rows(QFILE, "Câu hỏi"):
    if str(q.get("Kết luận duyệt 1") or "").strip() == "Loại":
        continue
    rec = {k: q.get(k) for k in KEEP}
    rec["bo"] = "goc"
    qs.append(rec)
by_id = {q["ID"]: q for q in qs}
if PARA:
    for p in rows(PARA, load_workbook(PARA).sheetnames[0]):
        if p["ID gốc"] in by_id:
            rec = dict(by_id[p["ID gốc"]])
            rec.update({"ID": p["ID mới"], "Câu hỏi": p["Câu viết lại"], "bo": "viet_lai", "ID gốc": p["ID gốc"]})
            qs.append(rec)

oracle = {}
for q in qs:
    parts = []
    for c in [x.strip() for x in str(q["Căn cứ"]).split(";") if x.strip()]:
        hit = next((k for k in kho_a if k["id"] == c), None)
        parts.append(hit["text"] if hit else "[%s] (Điều/khoản này đã bị bãi bỏ, hiện không còn hiệu lực.)" % pretty(c))
    oracle[q["ID"]] = "\n\n".join(parts)

json.dump(qs, open(os.path.join(OUT, "cau_hoi.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(oracle, open(os.path.join(OUT, "oracle.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for name, chunks in (("kho_A.jsonl", kho_a), ("kho_B.jsonl", kho_b)):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        for ch in chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")
shutil.copy(os.path.join(ROOT, "03_Code", "cham_diem.py"), os.path.join(OUT, "cham_diem.py"))
print("câu hỏi: %d (gốc %d, viết lại %d); kho A %d đoạn; kho B %d đoạn; văn bản gây nhiễu %d đoạn" % (
    len(qs), sum(q["bo"] == "goc" for q in qs), sum(q["bo"] == "viet_lai" for q in qs), len(kho_a), len(kho_b), n_distract))
