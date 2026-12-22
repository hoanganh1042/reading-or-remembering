"""Check a question sheet against the clause version history: every answer must be backed by verbatim evidence
from the cited clause, and the two reviewers' verdicts are compared with Cohen's kappa.

usage: py -3 -I kiem_tra_cau_hoi.py <questions.xlsx> <tt39_phien_ban.json[;tt35_phien_ban.json]> <report.xlsx> [sheet name, default "Câu hỏi"]
"""
import collections
import json
import os
import re
import sys
import unicodedata

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

sys.stdout.reconfigure(encoding="utf-8")
QFILE, SRC, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SHEET = sys.argv[4] if len(sys.argv) > 4 else "Câu hỏi"
GROUP_ORDER = ["Ổn định (từ 2016)", "Sửa 2023", "Sửa 2024", "Sửa sau 12/2025",
               "TT35 ổn định (từ 6/2024)", "TT35 sửa 10/2025", "TT35 sửa 2026"]
STABLE = {"Ổn định (từ 2016)", "TT35 ổn định (từ 6/2024)"}
AMENDED = [g for g in GROUP_ORDER if g not in STABLE]
VERDICTS = ["Chấp nhận", "Sửa", "Loại"]


def norm(t):
    t = unicodedata.normalize("NFC", t or "").lower()
    t = re.sub(r"(?<=[^\d\s])\d{1,2}(?=[\s.,;:]|$)", "", t)      # footnote markers glued to words in the VBHN
    t = re.sub(r"[“”\"']", "", t)
    return re.sub(r"\s+", " ", t).strip(" .;,")


def spans(cell):
    return [s.strip() for s in str(cell or "").split(";") if s.strip()]


# scoring rules come from the same module the experiment notebooks grade with
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cham_diem import echoed_markers, matches  # noqa: E402


WORD = re.compile(r"\w+", re.UNICODE)
STOP = set("của và là các có được không cho với theo tại trong khi thì này đó một những để về từ đến".split())


def overlap(question, clause_text):
    """Share of the question's content words that also occur in the clause."""
    q = [w for w in WORD.findall(norm(question)) if w not in STOP and not w.isdigit()]
    c = set(WORD.findall(clause_text))
    return sum(w in c for w in q) / len(q) if q else 0.0


# ---- clause catalogue: current text, every earlier wording, group, status
GROUP = {"39/2016/TT-NHNN": "Ổn định (từ 2016)", "06/2023/TT-NHNN": "Sửa 2023", "10/2023/TT-NHNN": "Sửa 2023",
         "12/2024/TT-NHNN": "Sửa 2024", "52/2025/TT-NHNN": "Sửa sau 12/2025", "29/2026/TT-NHNN": "Sửa sau 12/2025",
         "37/2024/TT-NHNN": "TT35 ổn định (từ 6/2024)", "35/2025/TT-NHNN": "TT35 sửa 10/2025", "02/2026/TT-NHNN": "TT35 sửa 2026"}
CAT = {}
rows = []
for src in SRC.split(";"):                     # several version files, e.g. TT39 and TT35; codes of the second carry its prefix
    data = json.load(open(src, encoding="utf-8"))
    rows += [dict(r, _prefix=data.get("prefix", "")) for r in data["rows"]]
for r in rows:
    vs = r["versions"]
    code = r["_prefix"] + "Đ%s" % r["dieu"] + ("-K%s" % r["khoan"] if r["khoan"] else "")
    latest = vs[-1]["circular"]
    CAT[code] = {
        "current": norm(r["text"]) + " " + norm(vs[-1]["text"]),
        "old": " | ".join(norm(v["text"]) for v in vs if v["circular"] != latest),
        "old_versions": [norm(v["text"]) for v in vs if v["circular"] != latest],
        "group": GROUP[latest],
        "repealed": bool(vs[-1].get("repealed")),
        "suspended": r["suspended"],
    }

ws = load_workbook(QFILE, data_only=True)[SHEET]
head = [c.value for c in ws[1]]
col = {h: i for i, h in enumerate(head)}
results, seen, pairs, overlaps = [], collections.Counter(), [], []
for row in ws.iter_rows(min_row=3, values_only=True):
    get = lambda h: (row[col[h]] if col.get(h) is not None and row[col[h]] is not None else "")
    qid = str(get("ID")).strip()
    if not qid and not get("Câu hỏi"):
        continue
    errs, warns = [], []
    seen[qid] += 1
    group, qtype = str(get("Nhóm")).strip(), str(get("Loại câu")).strip()
    trap = qtype.startswith("Bẫy")
    for h in ("ID", "Nhóm", "Loại câu", "Câu hỏi", "Đáp án hiện hành", "Căn cứ"):
        if not str(get(h)).strip():
            errs.append("thiếu cột " + h)
    codes = [c.replace(" ", "") for c in spans(get("Căn cứ"))]
    bad = [c for c in codes if c not in CAT]
    if bad:
        errs.append("mã khoản không có trong danh mục: " + ", ".join(bad))
    codes = [c for c in codes if c in CAT]
    if re.search(r"\b(Điều|khoản)\s+\d", str(get("Câu hỏi"))):
        warns.append("câu hỏi nêu số điều/khoản, dễ làm lộ đáp án")

    if codes:
        expected = max((CAT[c]["group"] for c in codes), key=GROUP_ORDER.index)
        if group and group != expected:
            errs.append("nhóm ghi \"%s\" nhưng khoản căn cứ thuộc \"%s\"" % (group, expected))
        if qtype == "Bẫy: đã bãi bỏ" and not any(CAT[c]["repealed"] for c in codes):
            errs.append("câu bẫy \"đã bãi bỏ\" nhưng không khoản căn cứ nào bị bãi bỏ")
        if qtype == "Ghép nhiều khoản" and len(codes) < 2:
            errs.append("câu ghép nhiều khoản nhưng chỉ dẫn 1 khoản")
        if any(CAT[c]["suspended"] for c in codes):
            warns.append("khoản căn cứ đang ngưng hiệu lực")
        cur_text = " | ".join(CAT[c]["current"] for c in codes)
        old_text = " | ".join(CAT[c]["old"] for c in codes)
        cur_spans, old_spans = spans(get("Bằng chứng đáp án hiện hành")), spans(get("Bằng chứng đáp án cũ"))
        if not cur_spans and qtype != "Bẫy: đã bãi bỏ":
            (warns if trap else errs).append("thiếu bằng chứng đáp án hiện hành")
        for s in cur_spans:
            if norm(s) not in cur_text:
                errs.append("bằng chứng hiện hành không có nguyên văn trong khoản căn cứ: \"%s\"" % s[:60])
            elif norm(s) in old_text and group not in STABLE and not trap:
                warns.append("bằng chứng hiện hành cũng có trong bản cũ, chưa cho thấy điểm đã sửa: \"%s\"" % s[:60])
        if group in AMENDED and not trap:
            if not str(get("Đáp án cũ")).strip():
                errs.append("nhóm đã sửa nhưng thiếu đáp án cũ")
            if not old_spans:
                errs.append("nhóm đã sửa nhưng thiếu bằng chứng đáp án cũ")
        for s in old_spans:
            if norm(s) not in old_text:
                errs.append("bằng chứng cũ không có nguyên văn trong bản cũ của khoản căn cứ: \"%s\"" % s[:60])
            elif norm(s) in cur_text:
                if any(norm(s) == ov for c in codes for ov in CAT[c]["old_versions"]):
                    # the amendment only appended text: the whole old wording survives inside the new one
                    warns.append("khoản chỉ được bổ sung thêm; bằng chứng cũ là toàn văn bản cũ: \"%s\"" % s[:60])
                else:
                    errs.append("bằng chứng cũ vẫn còn trong nội dung hiện hành, không phải điểm đã sửa: \"%s\"" % s[:60])
        if str(get("Đáp án cũ")).strip() and norm(get("Đáp án cũ")) == norm(get("Đáp án hiện hành")):
            errs.append("đáp án cũ trùng đáp án hiện hành")

        # scoring rules: each rule must accept its own reference answer and reject the other one
        cur_ans, old_ans = str(get("Đáp án hiện hành")), str(get("Đáp án cũ"))
        yes_no = re.compile(r"^(có|không|đúng|sai)\b")
        if group in AMENDED and not trap and (yes_no.match(norm(cur_ans)) or yes_no.match(norm(old_ans))):
            errs.append("câu về khoản đã sửa có đáp án Có/Không: đoán bừa đã ra 50% \"theo luật cũ\", đổi sang con số hoặc cụm từ ngắn")
        cur_must, cur_not = spans(get("Chấm đáp án hiện hành: phải có")), spans(get("Chấm đáp án hiện hành: không được có"))
        old_must, old_not = spans(get("Chấm đáp án cũ: phải có")), spans(get("Chấm đáp án cũ: không được có"))
        if not cur_must:
            (errs if group in AMENDED else warns).append("thiếu dấu hiệu chấm đáp án hiện hành")
        elif not matches(cur_ans, cur_must, cur_not):
            errs.append("quy tắc chấm đáp án hiện hành không nhận chính đáp án hiện hành")
        if old_ans.strip():
            if not old_must:
                errs.append("thiếu dấu hiệu chấm đáp án cũ")
            else:
                if not matches(old_ans, old_must, old_not):
                    errs.append("quy tắc chấm đáp án cũ không nhận chính đáp án cũ")
                if matches(cur_ans, old_must, old_not):
                    errs.append("quy tắc chấm đáp án cũ nhận nhầm đáp án hiện hành")
            if cur_must and matches(old_ans, cur_must, cur_not):
                errs.append("quy tắc chấm đáp án hiện hành nhận nhầm đáp án cũ (thêm dấu hiệu \"không được có\")")
        echo = echoed_markers(get("Câu hỏi"), {h: get(h) for h in ("Chấm đáp án hiện hành: phải có", "Chấm đáp án cũ: phải có")})
        if echo:
            warns.append("dấu hiệu chấm có sẵn trong câu hỏi, mô hình chỉ nhắc lại câu hỏi cũng khớp: " + ", ".join(echo))

        ov = overlap(get("Câu hỏi"), cur_text)
        if ov >= 0.7:
            warns.append("câu hỏi trùng %d%% từ với khoản căn cứ: nên diễn đạt lại" % round(ov * 100))
        overlaps.append(ov)

    v1, v2 = str(get("Kết luận duyệt 1")).strip(), str(get("Kết luận duyệt 2")).strip()
    if v1 in VERDICTS and v2 in VERDICTS:
        pairs.append((v1, v2))
        if v1 != v2:
            warns.append("hai người duyệt lệch nhau (%s / %s): đối chiếu lại nguyên văn" % (v1, v2))
    elif v2 in VERDICTS:   # reviewer 2 checks only a subset, so a lone reviewer-1 verdict is expected
        warns.append("người duyệt 2 có kết luận nhưng người duyệt 1 chưa có")
    if "Loại" in (v1, v2):
        warns.append("có người duyệt đề nghị loại")
    results.append([qid, group, qtype, "Lỗi" if errs else ("Cảnh báo" if warns else "Đạt"), "\n".join(errs + warns)])

for r in results:
    if seen[r[0]] > 1:
        r[3] = "Lỗi"
        r[4] = ("ID bị trùng\n" + r[4]).strip()


def kappa(p):
    n = len(p)
    if n == 0:
        return None
    po = sum(a == b for a, b in p) / n
    pe = sum((sum(a == k for a, _ in p) / n) * (sum(b == k for _, b in p) / n) for k in VERDICTS)
    return None if pe == 1 else (po - pe) / (1 - pe)


k = kappa(pairs)
wb = Workbook()
s = wb.active
s.title = "Kết quả"
s.append(["ID", "Nhóm", "Loại câu", "Kết quả", "Chi tiết"])
fill = {"Lỗi": "F8CBAD", "Cảnh báo": "FFE699", "Đạt": "C6EFCE"}
for r in results:
    s.append(r)
    s.cell(s.max_row, 4).fill = PatternFill("solid", fgColor=fill[r[3]])
for c, w in zip("ABCDE", [9, 18, 20, 11, 100]):
    s.column_dimensions[c].width = w
for row in s.iter_rows(min_row=2):
    for c in row:
        c.alignment = Alignment(wrap_text=True, vertical="top")
for c in s[1]:
    c.font = Font(bold=True)
t = wb.create_sheet("Tổng hợp")
status = collections.Counter(r[3] for r in results)
t.append(["Tổng số câu", len(results)])
for st in ("Đạt", "Cảnh báo", "Lỗi"):
    t.append([st, status[st]])
t.append(["Số câu có đủ hai kết luận duyệt", len(pairs)])
t.append(["Tỉ lệ hai người đồng ý", "" if not pairs else round(sum(a == b for a, b in pairs) / len(pairs), 3)])
t.append(["Cohen's kappa (báo kèm tỉ lệ đồng ý: kappa thấp giả khi hầu hết là \"Chấp nhận\")", "" if k is None else round(k, 3)])
t.append(["Độ trùng từ trung bình giữa câu hỏi và khoản", "" if not overlaps else round(sum(overlaps) / len(overlaps), 3)])
t.append(["Số câu trùng từ ≥ 70%", sum(o >= 0.7 for o in overlaps)])
t.append([])
t.append(["Nhóm", "Số câu"])
for g, n in collections.Counter(r[1] for r in results).most_common():
    t.append([g, n])
t.append([])
t.append(["Loại câu", "Số câu"])
for g, n in collections.Counter(r[2] for r in results).most_common():
    t.append([g, n])
t.column_dimensions["A"].width = 34
wb.save(OUT)
print("câu:", len(results), dict(status), "kappa:", None if k is None else round(k, 3))
for r in results:
    if r[3] != "Đạt":
        print(" ", r[0], r[3], "|", r[4].replace("\n", " | "))
