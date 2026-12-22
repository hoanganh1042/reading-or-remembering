"""Version history of the special-lending circular: 37/2024 -> 35/2025 (replacement) -> 02/2026 (amendment).

usage: py -3 -I build_versions_tt35.py <37_2024.txt> <35_2025.txt> <vbhn42_tt35_cac_khoan.json> <out.json> <out.xlsx>

37/2024 and 35/2025 are plain texts from vbpl.vn (fetch_vbpl.py, ItemID 169626 and 184068); the current text is the
VBHN 42/2026 consolidation (parse_vbhn.py). 35/2025 is a new circular, not an amendment, so each of its clauses is
matched to the most similar clause of 37/2024 by text; the 02/2026 changes are found by comparing 35/2025 as issued
with the consolidated text clause by clause.
"""
import difflib
import json
import re
import sys
import unicodedata

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

sys.stdout.reconfigure(encoding="utf-8")
OLD, ISSUED, VBHN, OUT_JSON, OUT_XLSX = sys.argv[1:6]

ART = re.compile(r"^Điều (\d+[a-zđ]?)\. ?(.*)$")
KHOAN = re.compile(r"^(\d+[a-z]?)\. (.*)$")
POINT = re.compile(r"^[a-zđ]\) ")
STOP = re.compile(r"^(Nơi nhận|KT\. THỐNG ĐỐC|THỐNG ĐỐC|PHỤ LỤC|Phụ lục)")


def parse_plain(path):
    """Clauses of a circular as issued: (article, clause) -> text; points a), b) stay inside their clause."""
    rows, cur, art, title = [], None, None, ""
    for ln in open(path, encoding="utf-8").read().split("\n"):
        ln = ln.strip()
        if STOP.match(ln):
            break
        m = ART.match(ln)
        if m:
            art, title = m.group(1), m.group(2)
            cur = {"dieu": art, "ten_dieu": title, "khoan": "", "text": ""}
            rows.append(cur)
            continue
        if art is None or re.match(r"^(Chương|Mục) ", ln) or (ln.isupper() and len(ln) < 120):
            continue
        k = KHOAN.match(ln)
        if k:
            cur = {"dieu": art, "ten_dieu": title, "khoan": k.group(1), "text": k.group(2)}
            rows.append(cur)
        elif cur is not None:
            cur["text"] = (cur["text"] + "\n" + ln).strip()
    return [r for r in rows if r["text"] or r["khoan"]]


def norm(t):
    t = unicodedata.normalize("NFC", t or "").lower()
    t = re.sub(r"(?<=[^\d\s])\d{1,2}(?=[\s.,;:]|$)", "", t)   # footnote markers glued to words in the VBHN
    return re.sub(r"\s+", " ", t).strip(" .;,")


def ratio(a, b):
    return difflib.SequenceMatcher(None, norm(a).split(), norm(b).split(), autojunk=False).ratio()


def numbers(t):
    return sorted(set(re.findall(r"\d+(?:[.,]\d+)?\s?(?:%|ngày làm việc|ngày|tháng|năm|bộ)", norm(t))))


def code(r):
    return "Đ%s-K%s" % (r["dieu"], r["khoan"]) if r["khoan"] else "Đ%s" % r["dieu"]


old = parse_plain(OLD)
issued = parse_plain(ISSUED)
cur, last = [], max(issued, key=lambda r: int(re.match(r"\d+", r["dieu"]).group())).get("dieu")
for r in json.load(open(VBHN, encoding="utf-8"))["rows"]:
    cur.append(r)
    if cur[-2:-1] and cur[-2]["dieu"] == last and r["dieu"] != last:
        cur.pop()            # the model contracts in the appendices restart at "Điều 1": stop after the last article
        break
cur_by = {code(r): r for r in cur}
iss_by = {code(r): r for r in issued}

# text similarity picks the wrong predecessor where 35/2025 rewrote a clause completely (checked by hand, 25/10/2026)
OVERRIDE = {"Đ13-K1": "Đ12-K1", "Đ23-K2": "Đ23-K2"}
old_by = {code(o): o for o in old}

out = []
for r in issued:
    c = code(r)
    if c in OVERRIDE:
        best = old_by[OVERRIDE[c]]
    else:
        best = max(old, key=lambda o: ratio(r["text"], o["text"])) if r["text"] else None
    s37 = ratio(r["text"], best["text"]) if best else 0.0
    now = cur_by.get(c)
    s26 = ratio(r["text"], now["text"]) if now else None
    out.append({
        "ma": c, "dieu": r["dieu"], "khoan": r["khoan"], "ten_dieu": r["ten_dieu"],
        "text_35_2025": r["text"],
        "ma_37_2024": code(best) if best else "", "text_37_2024": best["text"] if best else "", "giong_37_2024": round(s37, 3),
        "text_hien_hanh": now["text"] if now else None, "giong_hien_hanh": None if s26 is None else round(s26, 3),
        "so_lieu_37": numbers(best["text"]) if best else [], "so_lieu_35": numbers(r["text"]),
        "so_lieu_hien_hanh": numbers(now["text"]) if now else [],
    })
for r in cur:                      # clauses added by 02/2026 (e.g. Chương IIIa) are missing from 35/2025 as issued
    if code(r) not in iss_by:
        out.append({"ma": code(r), "dieu": r["dieu"], "khoan": r["khoan"], "ten_dieu": r["ten_dieu"], "text_35_2025": None,
                    "ma_37_2024": "", "text_37_2024": "", "giong_37_2024": 0.0, "text_hien_hanh": r["text"],
                    "giong_hien_hanh": 0.0, "so_lieu_37": [], "so_lieu_35": [], "so_lieu_hien_hanh": numbers(r["text"])})


def status(r):
    if r["text_35_2025"] is None:
        return "Bổ sung bởi 02/2026"
    if r["text_hien_hanh"] is None:
        return "Bãi bỏ bởi 02/2026 (hoặc lỗi tách)"
    if r["giong_hien_hanh"] < 0.97:
        return "Sửa bởi 02/2026"
    if r["giong_37_2024"] >= 0.97:
        return "Giữ từ 37/2024"
    if r["giong_37_2024"] >= 0.5:
        return "Sửa so với 37/2024"
    return "Mới ở 35/2025"


def versions(r):
    """Wordings in force over time, in the shape kiem_tra_cau_hoi.py reads (the last one is the current wording)."""
    vs = []
    changed_35 = r["giong_37_2024"] < 0.95 or r["so_lieu_37"] != r["so_lieu_35"]   # a changed figure counts even in a near-copy
    if r["text_37_2024"] and (r["giong_37_2024"] >= 0.3 or r["ma"] in OVERRIDE):
        vs.append({"circular": "37/2024/TT-NHNN", "text": r["text_37_2024"]})
    if r["text_35_2025"] is not None and changed_35:
        vs.append({"circular": "35/2025/TT-NHNN", "text": r["text_35_2025"]})
    if r["text_hien_hanh"] is not None and (r["giong_hien_hanh"] or 0) < 0.97:
        vs.append({"circular": "02/2026/TT-NHNN", "text": r["text_hien_hanh"]})
    if not vs or (not changed_35 and vs[-1]["circular"] == "37/2024/TT-NHNN"):
        vs = [{"circular": "37/2024/TT-NHNN", "text": r["text_hien_hanh"] or r["text_35_2025"]}]   # unchanged since 6/2024
    return vs


for r in out:
    r["trang_thai"] = status(r)
    r["doi_so_lieu_37_35"] = r["so_lieu_37"] != r["so_lieu_35"] and r["trang_thai"] == "Sửa so với 37/2024"
    r["versions"] = versions(r)
    r["text"] = r["text_hien_hanh"] if r["text_hien_hanh"] is not None else r["text_35_2025"]
    r["suspended"] = False

json.dump({"prefix": "TT35:",
           "versions": {"37/2024/TT-NHNN": "30/06/2024", "35/2025/TT-NHNN": "14/10/2025", "02/2026/TT-NHNN": "31/03/2026"},
           "draft_dates": {"35/2025/TT-NHNN": "03/10/2025 (công văn 8630/NHNN-CSTT, VNBA đăng 07/10/2025)"},
           "rows": [r for r in out if not r["ma"].startswith("Đ38")]},
          open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

wb = Workbook()
ws = wb.active
ws.title = "Đối chiếu"
H = ["Mã (35/2025)", "Tên điều", "Trạng thái", "Đổi số liệu 37→35", "Giống 37/2024", "Mã 37/2024", "Nội dung 37/2024",
     "Nội dung 35/2025 (ban hành)", "Giống hiện hành", "Nội dung hiện hành (VBHN 42/2026)", "Số liệu 37", "Số liệu 35", "Số liệu hiện hành"]
ws.append(H)
FILL = {"Sửa so với 37/2024": "FFF2CC", "Sửa bởi 02/2026": "FCE4D6", "Bổ sung bởi 02/2026": "F8CBAD", "Mới ở 35/2025": "DDEBF7"}
for r in out:
    ws.append([r["ma"], r["ten_dieu"], r["trang_thai"], "x" if r["doi_so_lieu_37_35"] else "", r["giong_37_2024"], r["ma_37_2024"],
               r["text_37_2024"], r["text_35_2025"], r["giong_hien_hanh"], r["text_hien_hanh"],
               "; ".join(r["so_lieu_37"]), "; ".join(r["so_lieu_35"]), "; ".join(r["so_lieu_hien_hanh"])])
    if r["trang_thai"] in FILL:
        ws.cell(ws.max_row, 3).fill = PatternFill("solid", fgColor=FILL[r["trang_thai"]])
for c, w in zip("ABCDEFGHIJKLM", [12, 28, 20, 8, 8, 12, 60, 60, 8, 60, 16, 16, 16]):
    ws.column_dimensions[c].width = w
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
for cell in ws[1]:
    cell.font = Font(bold=True)
ws.freeze_panes = "B2"
wb.save(OUT_XLSX)

count = {}
for r in out:
    count[r["trang_thai"]] = count.get(r["trang_thai"], 0) + 1
print("37/2024:", len(old), "khoản; 35/2025:", len(issued), "khoản; hiện hành:", len(cur), "khoản")
for k, v in sorted(count.items(), key=lambda kv: -kv[1]):
    print("  %-34s %d" % (k, v))
print("  sửa so với 37/2024 có đổi số liệu:", sum(r["doi_so_lieu_37_35"] for r in out))
