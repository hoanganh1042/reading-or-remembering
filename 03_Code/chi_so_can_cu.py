"""Automatic citation metric: does the answer's "Căn cứ:" line name the right document, article (Điều) and clause (khoản)?

usage: py -3 -I chi_so_can_cu.py <project root> [out_txt] [out_csv]

Parsing. The citation region is the first non-empty line after the last "Căn cứ:" (up to 400 characters); answers
with no such marker are scanned whole. Amendment and version notes ("sửa đổi bởi ...", "bản theo ...") are skipped. Each "Điều N" is tied to a document: the nearest document named before it in the same ";"-separated
piece, else the nearest one after it in that piece ("khoản 2 Điều 102 Luật ..."), else the last document named earlier.
Documents: TT39 (39/2016), TT35 (35/2025), TT37 (37/2024, the text TT35 replaced), LUAT (any Luật), KHAC (any other
circular or decree, including the amending circulars), CHUA_RO (an article with no document named).
A clause is read from "Điều N khoản K" or "khoản K Điều N".

Gold. "Đ2-K6" = TT39 Điều 2 khoản 6, "TT35:Đ23-K1" = TT35 Điều 23 khoản 1, "Đ8c" = TT39 Điều 8c (no clause);
several gold references are separated by ";" and matching any one is enough.

Per answer: co_can_cu (a document or an article is named), dung_van_ban (a gold document is named), dung_dieu (document and
article match a gold reference), dung_khoan (document, article and clause match; a gold reference without a clause
needs only the article). For TT35 questions, dan_TT37 flags a citation of the replaced 37/2024 text.
Validation: dung_dieu against the hand graders' column I ("Căn cứ AI nêu": Đúng = right document and article).
"""
import collections as C
import csv
import importlib.util
import json
import random
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else None
OUT_CSV = sys.argv[3] if len(sys.argv) > 3 else None
GOI = f"{ROOT}/04_Thi_nghiem/goi_du_lieu"
KQ = f"{ROOT}/04_Thi_nghiem/chinh/ket_qua"
MODELS = ["llama3", "qwen7b", "llama31", "gemma12", "qwen32"]
CONDS = ["hoi_thang", "rag_A", "rag_B", "dung_khoan"]
AMENDED = {"Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"}
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


spec = importlib.util.spec_from_file_location("cd10", f"{GOI}/cham_diem.py")
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
Q = {q["ID"]: q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8"))}

DOC_RE = re.compile(r"(39\s*/\s*2016|thông tư\s+(?:số\s+)?39\b)|(35\s*/\s*2025|thông tư\s+(?:số\s+)?35\b)|(37\s*/\s*2024|thông tư\s+(?:số\s+)?37\b)"
                    r"|(\bluật\b|/qh\d+)|(\b\d{1,3}\s*/\s*\d{4}\s*/\s*(?:tt|nđ|nd|qđ|qd)\b|thông tư\s+(?:số\s+)?\d+|nghị định\s+(?:số\s+)?\d+)")
DOC_NAMES = ("TT39", "TT35", "TT37", "LUAT", "KHAC")
ART_RE = re.compile(r"(?:khoản\s+(\d+[a-zđ]?)\s*,?\s*(?:của\s+)?)?điều\s+(\d+[a-zđ]?)\b(?:\s*,?\s*(?:tại\s+)?khoản\s+(\d+[a-zđ]?))?")


def region(answer):
    """The citation line: the first non-empty line after the last "Căn cứ:" (a bare "Căn cứ:" followed by the
    references on the next line is common). No such marker: the whole answer."""
    marks = list(re.finditer(r"căn cứ\s*(?:sau\s*)?:", answer.lower()))
    if not marks:
        return answer
    return answer[marks[-1].end():].lstrip(" \t\r\n").split("\n")[0][:400]


def parse(answer):
    text = region(answer).lower()
    out, last = [], None
    for piece in text.split(";"):
        docs = [(m.start(), DOC_NAMES[next(k for k in range(5) if m.group(k + 1))]) for m in DOC_RE.finditer(piece)]
        # an amendment or version note ("sửa đổi bởi 29/2026/TT-NHNN", "bản theo 06/2023/TT-NHNN") is not the cited document
        docs = [(p, d) for p, d in docs if not (d == "KHAC" and re.search(r"sửa đổi|bổ sung|bản theo|thay thế", piece[max(0, p - 30):p]))]
        for m in ART_RE.finditer(piece):
            before = [d for p, d in docs if p < m.start()]
            after = [d for p, d in docs if p > m.end()]
            doc = before[-1] if before else (after[0] if after else (last or "CHUA_RO"))
            out.append((doc, m.group(2), m.group(1) or m.group(3)))
        if docs:
            last = docs[-1][1]
    return out


def gold(q):
    refs = []
    for part in str(q["Căn cứ"]).split(";"):
        part = part.strip()
        doc = "TT39"
        if part.startswith("TT35:"):
            doc, part = "TT35", part[5:]
        m = re.match(r"Đ(\d+[a-zđ]?)(?:-K(\d+[a-zđ]?))?$", part)
        refs.append((doc, m[1].lower(), m[2]))
    return refs


def score(answer, q):
    cites, g = parse(answer), gold(q)
    gdocs = {d for d, _, _ in g}
    return {
        "co_can_cu": bool(cites) or bool(DOC_RE.search(region(answer).lower())),
        "dung_van_ban": any(d in gdocs for d, _, _ in cites),
        "dung_dieu": any((d, a) == (gd, ga) for d, a, _ in cites for gd, ga, _ in g),
        "dung_khoan": any((d, a) == (gd, ga) and (gk is None or k == gk) for d, a, k in cites for gd, ga, gk in g),
        "dan_TT37": any(d == "TT37" for d, _, _ in cites),
        "cites": cites,
    }


def kind(q):
    if q["Loại câu"].startswith("Bẫy"):
        return "bay"
    return "da_sua" if q["Nhóm"] in AMENDED else "on_dinh"


# self-test on the gold strings written out in words
for q in Q.values():
    words = "Căn cứ: " + "; ".join(("Thông tư 35/2025/TT-NHNN" if d == "TT35" else "Thông tư 39/2016/TT-NHNN") + f", Điều {a}" + (f" khoản {k}" if k else "")
                                   for d, a, k in gold(q))
    s = score(words, q)
    assert s["dung_khoan"], (q["ID"], words, s)

ROWS = []
for m in MODELS:
    for r in map(json.loads, open(f"{KQ}/{m}.jsonl", encoding="utf-8")):
        q = Q[r["id"]]
        if r["condition"] not in CONDS:
            continue
        s = score(r["answer"], q)
        ROWS.append({"model": m, "condition": r["condition"], "retriever": r.get("retriever") or "-", "bo": r["bo"], "id": r["id"],
                     "kind": kind(q), "tt35": str(q["Căn cứ"]).startswith("TT35"), "nhan": cd.grade(r["answer"], q), **s})


def rate(rows, key):
    return sum(r[key] for r in rows) / len(rows) if rows else float("nan")


def f(x):
    return f"{100 * x:4.0f}"


KEYS = ("co_can_cu", "dung_van_ban", "dung_dieu", "dung_khoan")
say("Chỉ số căn cứ tự động (văn bản / điều / khoản), câu gốc, BGE-M3 cho hai điều kiện RAG")
say("Cột: có nêu căn cứ / đúng văn bản / đúng điều / đúng khoản (%)")
base = [r for r in ROWS if r["bo"] == "goc" and r["retriever"] != "bm25"]
for k in ("da_sua", "on_dinh", "bay"):
    say(f"\n== {k} ({len({r['id'] for r in base if r['kind'] == k})} câu), gộp 5 mô hình")
    for c in CONDS:
        rs = [r for r in base if r["kind"] == k and r["condition"] == c]
        say(f"   {c:<10} " + " / ".join(f(rate(rs, x)) for x in KEYS) + f"   (n={len(rs)})")
say("\n== Đúng khoản theo mô hình, mọi câu gốc (128 câu)")
say("   " + " " * 8 + " ".join(f"{c:>11}" for c in CONDS))
for m in MODELS:
    say(f"   {m:<8}" + " ".join(f"{f(rate([r for r in base if r['model'] == m and r['condition'] == c], 'dung_khoan')):>11}" for c in CONDS))
say("\n== Câu TT35 đã sửa: tỉ lệ dẫn văn bản cũ 37/2024 (TT37) theo điều kiện, gộp 5 mô hình")
for c in CONDS:
    rs = [r for r in base if r["tt35"] and r["kind"] == "da_sua" and r["condition"] == c]
    say(f"   {c:<10} dẫn TT37 {f(rate(rs, 'dan_TT37'))}%  đúng khoản {f(rate(rs, 'dung_khoan'))}%   (n={len(rs)})")
say("\n== Câu đã sửa: nhãn đáp án × căn cứ đúng khoản (rag_A, rag_B), gộp 5 mô hình")
for c in ("rag_A", "rag_B"):
    rs = [r for r in base if r["kind"] == "da_sua" and r["condition"] == c]
    for lab in ("Mới", "Cũ", "Khác"):
        sub = [r for r in rs if r["nhan"] == lab]
        say(f"   {c:<6} nhãn {lab:<4} n={len(sub):3d}  đúng khoản {f(rate(sub, 'dung_khoan'))}%  đúng điều {f(rate(sub, 'dung_dieu'))}%")
    both = sum(r["nhan"] == "Mới" and r["dung_khoan"] for r in rs)
    say(f"   {c:<6} vừa đúng đáp án (Mới) vừa đúng khoản: {f(both / len(rs))}%")

# rag_B minus rag_A, correct clause, amended questions, cluster bootstrap
amend = [i for i in Q if Q[i]["bo"] == "goc" and kind(Q[i]) == "da_sua"]
cl = C.defaultdict(list)
for i in amend:
    cl[gold(Q[i])[0]].append(i)
keys = list(cl)
IDX = {(r["model"], r["condition"], r["id"]): r for r in base}
say("\n== Chênh rag_A − rag_B ở câu đã sửa (điểm %), 95% bootstrap theo cụm khoản, gộp 5 mô hình")
for key in ("dung_khoan", "dung_dieu"):
    def d(sample):
        its = [i for k in sample for i in cl[k]]
        a = sum(IDX[(m, "rag_A", i)][key] for m in MODELS for i in its)
        b = sum(IDX[(m, "rag_B", i)][key] for m in MODELS for i in its)
        return (a - b) / (len(its) * len(MODELS))
    random.seed(1)
    boots = sorted(d([random.choice(keys) for _ in keys]) for _ in range(4000))
    say(f"   {key:<10} {100 * d(keys):+5.1f} [{100 * boots[100]:+5.1f}; {100 * boots[3899]:+5.1f}]")

say("\n== BM25 (rag_A, rag_B), câu gốc, đúng khoản gộp 5 mô hình")
bm = [r for r in ROWS if r["bo"] == "goc" and r["retriever"] == "bm25"]
for c in ("rag_A", "rag_B"):
    for k in ("da_sua", "on_dinh"):
        rs = [r for r in bm if r["condition"] == c and r["kind"] == k]
        if rs:
            say(f"   {c:<6} {k:<8} đúng khoản {f(rate(rs, 'dung_khoan'))}%   (n={len(rs)}, mô hình: {sorted({r['model'] for r in rs})})")
say("\n== Câu viết lại (44 đã sửa + bẫy), đúng khoản gộp 5 mô hình, BGE-M3")
vl = [r for r in ROWS if r["bo"] == "viet_lai" and r["retriever"] != "bm25"]
for c in CONDS:
    rs = [r for r in vl if r["condition"] == c]
    say(f"   {c:<10} " + " / ".join(f(rate(rs, x)) for x in KEYS) + f"   (n={len(rs)})")

# validation against the hand graders' citation column (Đúng = right document and article)
KEY = {k["ma"]: k for k in csv.DictReader(open(f"{KQ}/khoa_cham_tay.csv", encoding="utf-8-sig"))}
hand = {r["ma"]: (r["can_cu"], r["nguoi_cham"]) for r in csv.DictReader(open(f"{KQ}/nhan_tay.csv", encoding="utf-8-sig")) if r["can_cu"]}
ALL = {(r["model"], r["condition"], r["id"]): r for r in ROWS if r["retriever"] != "bm25"}
say("\n== Đối chiếu với cột 'Căn cứ AI nêu' của người chấm (Đúng = đúng văn bản và điều)")
for who in ("A", "B", "cả hai"):
    pairs = []
    for ma, (h, g) in hand.items():
        if who != "cả hai" and g != who:
            continue
        k = KEY[ma]
        r = ALL[(k["model"], k["condition"], k["id"])]
        mlab = "Đúng" if r["dung_dieu"] else ("Không nêu" if not r["co_can_cu"] else "Sai")
        pairs.append((h, mlab))
    t = C.Counter(pairs)
    n = len(pairs)
    agree = sum(a == b for a, b in pairs)
    hd = sum(a == "Đúng" for a, _ in pairs)
    md = sum(b == "Đúng" for _, b in pairs)
    say(f"   {who:<6} n={n} khớp 3 mức {100 * agree / n:.1f}% | người Đúng {100 * hd / n:.0f}% / máy Đúng {100 * md / n:.0f}% | "
        + ", ".join(f"người {a}→máy {b}: {c}" for (a, b), c in sorted(t.items()) if a != b))

if OUT:
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
if OUT_CSV:
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "condition", "retriever", "bo", "id", "loai", "nhan_v1.0", *KEYS, "dan_TT37", "can_cu_doc_duoc"])
        for r in ROWS:
            w.writerow([r["model"], r["condition"], r["retriever"], r["bo"], r["id"], r["kind"], r["nhan"], *(int(r[k]) for k in KEYS), int(r["dan_TT37"]),
                        "; ".join(f"{d} Đ{a}" + (f"-K{k}" if k else "") for d, a, k in r["cites"])])
