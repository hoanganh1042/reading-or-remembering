"""Clause catalogue of Circular 39/2016 (lending) for question writing: current wording, amendment history, older wordings.

usage: py -3 -I build_danh_muc_xlsx.py <tt39_phien_ban.json> <out.xlsx>
"""
import json
import sys
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SRC, OUT = sys.argv[1], sys.argv[2]
d = json.load(open(SRC, encoding="utf-8"))
eff = dict(d["effective"])
eff["10/2023/TT-NHNN"] = eff.get("10/2023/TT-NHNN") or "01/09/2023"     # Article 2 of 10/2023
issued = d["issued"]
SNAPSHOTS = ["30/06/2024", "24/12/2025"]     # the day before 12/2024 and 52/2025 took effect
GROUP = {"39/2016/TT-NHNN": "Ổn định (từ 2016)", "06/2023/TT-NHNN": "Sửa 2023", "10/2023/TT-NHNN": "Sửa 2023",
         "12/2024/TT-NHNN": "Sửa 2024", "52/2025/TT-NHNN": "Sửa sau 12/2025", "29/2026/TT-NHNN": "Sửa sau 12/2025"}
PLANNED = {"Ổn định (từ 2016)": 1, "Sửa 2023": 1, "Sửa 2024": 1, "Sửa sau 12/2025": 3}
# earliest public appearance of the new wording (checked 24/10/2026): a model released after this date may have seen it
DRAFT = {"52/2025/TT-NHNN": "07/05/2025 (công văn 3517/NHNN-CSTT lấy ý kiến dự thảo)",
         "29/2026/TT-NHNN": "10/09/2025 (công văn 7892/NHNN-CSTT lấy ý kiến dự thảo 10 điều)"}
NOTES = {
    ("1", "3"): ("Khoản bổ sung mới, không có đáp án cũ: không dùng để đo tỉ lệ trả lời theo luật cũ", 1),
    ("2", "13"): ("Con số 400 triệu đã lên báo từ 01/4/2024 dưới dạng đề nghị của các TCTD khi góp ý dự thảo (dự thảo khi đó là 100 triệu): mô hình ra sau 4/2024 có thể đã thấy con số này", None),
    ("18", "4"): ("Thay đổi là xóa câu quy định thứ tự thu nợ chi tiết; đáp án mới là \"không còn quy định chi tiết\", khó chấm tự động: nên dùng câu Có/Không", None),
    ("22", "3"): ("Cũ \"10 ngày làm việc\", mới \"10 ngày\": khai báo dấu hiệu phân biệt (\"làm việc\"), không so khớp chuỗi con", None),
    ("35", "2"): ("Điều khoản tổ chức thực hiện, không có nội dung để hỏi", 0),
}


def day(s):
    return datetime.strptime(s, "%d/%m/%Y")


def short(c):
    return c.replace("/TT-NHNN", "")


def in_force(row, when):
    if row["suspended"]:
        return "(ngưng hiệu lực)"
    text = "(chưa có)"
    for v in row["versions"]:
        if v["effective"] and day(v["effective"]) <= day(when):
            text = "(đã bãi bỏ)" if v.get("repealed") else v["text"]
    return text


rows = []
for r in d["rows"]:
    vs = r["versions"]
    latest = vs[-1]["circular"]
    before = next((v for v in reversed(vs) if v["circular"] != latest), None)
    kinds = [a["kind"] for a in r["amendments"] if a["circular"] == latest]
    if vs[-1].get("repealed"):
        status, kind = "Đã bãi bỏ (%s)" % short(latest), "bãi bỏ"
    elif r["suspended"]:
        status, kind = "Ngưng hiệu lực (10/2023)", "bổ sung, sau đó ngưng hiệu lực"
    else:
        status = "Còn hiệu lực"
        partial = sorted({v["partial"] for v in vs if v["circular"] == latest and v.get("partial")})
        if latest == "39/2016/TT-NHNN":
            kind = ""
        elif before is None:
            kind = "bổ sung"
        elif partial:
            kind = "sửa đổi điểm " + ", ".join(partial)
        else:
            kind = kinds[-1] if kinds else "sửa đổi"
    group = GROUP[latest]
    snaps = [in_force(r, s) for s in SNAPSHOTS]
    current = "" if status != "Còn hiệu lực" else r["text"]
    rows.append([
        "Đ%s" % r["dieu"] + ("-K%s" % r["khoan"] if r["khoan"] else ""),
        r["dieu"], r["khoan"], r["ten_dieu"], current or ("(%s)" % status.lower()), status,
        "" if latest == "39/2016/TT-NHNN" else short(latest),
        "" if latest == "39/2016/TT-NHNN" else issued.get(latest, ""),
        "" if latest == "39/2016/TT-NHNN" else eff.get(latest, ""),
        kind, " → ".join(short(c) for c in r["history"]), group,
        before["text"] if before else "",
        snaps[0], snaps[1],
        "Khác" if status == "Còn hiệu lực" and snaps[1] != in_force(r, datetime.now().strftime("%d/%m/%Y")) else "",
        PLANNED[group] if status == "Còn hiệu lực" and (r["khoan"] or len(r["text"]) > 80) else 0,
        DRAFT.get(latest, ""),
        NOTES.get((r["dieu"], r["khoan"]), ("", None))[0],
        "",
    ])
    override = NOTES.get((r["dieu"], r["khoan"]), ("", None))[1]
    if override is not None:
        rows[-1][16] = override

HEAD = ["Mã", "Điều", "Khoản", "Tên điều", "Nội dung hiện hành (VBHN 86/2026)", "Trạng thái", "Lần sửa gần nhất",
        "Ngày ban hành", "Ngày hiệu lực", "Loại sửa", "Lịch sử sửa", "Nhóm",
        "Nội dung trước lần sửa gần nhất", "Nội dung hiệu lực ngày 30/06/2024", "Nội dung hiệu lực ngày 24/12/2025",
        "Khác bản 24/12/2025?", "Số câu dự kiến", "Ngày dự thảo công khai sớm nhất", "Lưu ý khi soạn câu", "Ghi chú của nhóm"]
WIDTH = [10, 6, 6, 24, 60, 18, 12, 12, 12, 18, 26, 16, 60, 50, 50, 11, 9, 22, 40, 24]

wb = Workbook()
ws = wb.active
ws.title = "Danh mục"
ws.append(HEAD)
for row in rows:
    ws.append(row)
head_fill = PatternFill("solid", fgColor="1F4E78")
fills = {"Ổn định (từ 2016)": None, "Sửa 2023": "FFF2CC", "Sửa 2024": "FCE4D6", "Sửa sau 12/2025": "E2EFDA"}
for c in ws[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = head_fill
    c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
for i, w in enumerate(WIDTH, 1):
    ws.column_dimensions[get_column_letter(i)].width = w
for r_idx in range(2, ws.max_row + 1):
    ws.row_dimensions[r_idx].height = 90
    color = fills[ws.cell(r_idx, 12).value]
    for c in ws[r_idx]:
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if color:
            c.fill = PatternFill("solid", fgColor=color)
ws.row_dimensions[1].height = 45
ws.freeze_panes = "E2"
ws.auto_filter.ref = ws.dimensions

# ---- summary with live formulas, so edits to "Số câu dự kiến" update the totals
s = wb.create_sheet("Tổng hợp")
s.append(["Nhóm", "Số khoản còn hiệu lực", "Số khoản đã bãi bỏ / ngưng hiệu lực", "Số câu dự kiến"])
n = ws.max_row
for i, g in enumerate(["Ổn định (từ 2016)", "Sửa 2023", "Sửa 2024", "Sửa sau 12/2025"], 2):
    s.append([g,
              '=COUNTIFS(\'Danh mục\'!$L$2:$L$%d,A%d,\'Danh mục\'!$F$2:$F$%d,"Còn hiệu lực")' % (n, i, n),
              '=COUNTIFS(\'Danh mục\'!$L$2:$L$%d,A%d,\'Danh mục\'!$F$2:$F$%d,"<>Còn hiệu lực")' % (n, i, n),
              "=SUMIFS('Danh mục'!$Q$2:$Q$%d,'Danh mục'!$L$2:$L$%d,A%d)" % (n, n, i)])
s.append(["Tổng", "=SUM(B2:B5)", "=SUM(C2:C5)", "=SUM(D2:D5)"])
s.append([])
s.append(["Cơ cấu dự kiến (sau góp ý 24/10/2026): khoảng 60 câu ổn định; khoảng 40 câu sửa 2023 (nhóm đối chứng \"đã sửa – đã thấy\"); khoảng 20 câu sửa 2024 (\"chưa thấy\" chỉ với mô hình ra trước 28/6/2024); khoảng 24 câu sửa sau 12/2025 từ 8 khoản dùng được, cộng 2 câu về điều bị 29/2026 bãi bỏ. Các số ở cột \"Số câu dự kiến\" là mặc định 1 câu mỗi khoản, nhóm chọn lại."])
for c in s[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = head_fill
    c.alignment = Alignment(wrap_text=True, vertical="center")
for c in s[6]:
    c.font = Font(bold=True)
for col, w in zip("ABCD", [22, 16, 20, 14]):
    s.column_dimensions[col].width = w
s["A8"].alignment = Alignment(wrap_text=True, vertical="top")
s.merge_cells("A8:D8")
s.row_dimensions[8].height = 75

# ---- notes
g = wb.create_sheet("Ghi chú")
notes = [
    ("Nguồn", "Nội dung hiện hành: VBHN 86/VBHN-NHNN (2026), datafiles.chinhphu.vn. Bản gốc 39/2016 và chữ mới của 06/2023, 12/2024: Cơ sở dữ liệu quốc gia về pháp luật (vbpl.vn), mã 118230, 160901, 167991. Sửa đổi 52/2025 và 29/2026 lấy theo chú thích của VBHN 86."),
    ("Cách dựng", "Mỗi khoản được dựng lại theo chuỗi: bản gốc 2016 → chữ mới của từng thông tư sửa đổi (sửa từng điểm thì ghép vào khoản trước đó). Bản dựng lại cuối cùng khớp VBHN 86 ở tất cả các khoản còn hiệu lực (độ giống chữ ≥ 0,999)."),
    ("Nhóm", "Theo lần thay đổi chữ gần nhất: Ổn định (giữ nguyên từ 2016); Sửa 2023 (06/2023, 10/2023); Sửa 2024 (12/2024); Sửa sau 12/2025 (52/2025, 29/2026)."),
    ("Nội dung hiệu lực ngày …", "Chữ có hiệu lực vào ngày đó, dùng làm \"đáp án cũ\" cho mô hình ra mắt trước ngày đó. 30/06/2024 là ngày trước khi 12/2024 có hiệu lực; 24/12/2025 là ngày trước 52/2025."),
    ("Khác bản 24/12/2025?", "\"Khác\" nghĩa là khoản đang có chữ khác với chữ ngày 24/12/2025: câu hỏi về khoản này có đáp án cũ và đáp án mới khác nhau, dùng cho nhóm câu đã sửa với mọi mô hình ra mắt trước 25/12/2025."),
    ("Số câu dự kiến", "Giá trị mặc định (1 câu mỗi khoản; sửa sau 12/2025 là 3; khoản đã bãi bỏ và Đ35-K2 là 0), nhóm sửa trực tiếp; trang Tổng hợp tự cộng lại."),
    ("Ngày dự thảo công khai sớm nhất", "Ngày nội dung mới xuất hiện công khai lần đầu (dự thảo lấy ý kiến). Mốc \"chưa thấy\" của một mô hình phải so với ngày này, không chỉ ngày ban hành. Đã kiểm chứng: 52/2025 từ 07/5/2025; 29/2026 từ 10/9/2025. Riêng Đ2-K13 xem cột Lưu ý."),
    ("Lưu ý", "Khoản 8, 9, 10 Điều 8 do 06/2023 bổ sung nhưng bị 10/2023 ngưng hiệu lực từ cùng ngày 01/9/2023, nên chưa từng được áp dụng. Khoản 13 Điều 2 do 12/2024 bổ sung rồi 29/2026 sửa; chú thích VBHN chỉ nêu lần sửa sau."),
    ("Tạo bằng", "cong_cu/parse_vbhn.py → cong_cu/fetch_vbpl.py → cong_cu/build_versions.py → cong_cu/build_danh_muc_xlsx.py"),
]
g.append(["Mục", "Giải thích"])
for row in notes:
    g.append(row)
for c in g[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = head_fill
g.column_dimensions["A"].width = 26
g.column_dimensions["B"].width = 110
for r_idx in range(2, g.max_row + 1):
    g.cell(r_idx, 1).font = Font(bold=True)
    for c in g[r_idx]:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    g.row_dimensions[r_idx].height = 48

wb.save(OUT)
print("saved", OUT, len(rows), "rows")
