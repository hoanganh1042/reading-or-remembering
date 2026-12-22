"""Question entry template for the team: one row per question, with verbatim evidence spans that kiem_tra_cau_hoi.py checks.

usage: py -3 -I build_mau_nhap_lieu.py <tt39_phien_ban.json> <out.xlsx>
"""
import json
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

SRC, OUT = sys.argv[1], sys.argv[2]
rows = json.load(open(SRC, encoding="utf-8"))["rows"]
CODES = ["Đ%s" % r["dieu"] + ("-K%s" % r["khoan"] if r["khoan"] else "") for r in rows]

GROUPS = ["Ổn định (từ 2016)", "Sửa 2023", "Sửa 2024", "Sửa sau 12/2025"]
TYPES = ["Tra cứu một khoản", "Ghép nhiều khoản", "Bẫy: không quy định", "Bẫy: đã bãi bỏ"]
STYLES = ["Sát văn bản", "Tình huống"]
VERDICTS = ["Chấp nhận", "Sửa", "Loại"]
HEAD = [
    ("ID", 9, "Mã câu, không trùng: Q001, Q002, ..."),
    ("Nhóm", 17, "Nhóm của khoản làm căn cứ (xem cột Nhóm trong Danh_muc_dieu_khoan_TT39.xlsx). Câu ghép nhiều khoản: lấy nhóm sửa gần nhất"),
    ("Loại câu", 18, "Chọn trong danh sách"),
    ("Cách diễn đạt", 13, "Sát văn bản hoặc Tình huống"),
    ("Câu hỏi", 45, "Viết bằng tiếng Việt, không nêu số điều, khoản trong câu hỏi"),
    ("Đáp án hiện hành", 32, "Ngắn: một con số hoặc tên một điều kiện. Có/Không hay trắc nghiệm CHỈ dùng cho khoản ổn định (khi báo kết quả phải kèm mức đoán ngẫu nhiên 50% hoặc 25%)"),
    ("Bằng chứng đáp án hiện hành", 45, "Chép NGUYÊN VĂN từ nội dung hiện hành của khoản căn cứ; nhiều đoạn cách nhau bằng dấu ; (chấm phẩy). Câu bẫy không quy định: chép đoạn cho thấy văn bản không nêu con số, nếu có"),
    ("Đáp án cũ", 28, "Bắt buộc với nhóm Sửa 2023, Sửa 2024, Sửa sau 12/2025; để trống với nhóm Ổn định"),
    ("Bằng chứng đáp án cũ", 45, "Chép NGUYÊN VĂN từ cột \"Nội dung trước lần sửa gần nhất\" hoặc \"Nội dung hiệu lực ngày ...\" của khoản căn cứ"),
    ("Chấm đáp án hiện hành: phải có", 18, "Dấu hiệu để bộ chấm nhận một câu trả lời là theo luật hiện hành; nhiều dấu hiệu cách nhau bằng ; (phải có đủ). ^ ở đầu nghĩa là câu trả lời bắt đầu bằng, ví dụ ^có"),
    ("Chấm đáp án hiện hành: không được có", 18, "Dấu hiệu làm câu trả lời không còn là đáp án hiện hành, ví dụ \"làm việc\" khi đáp án mới là \"10 ngày\" còn đáp án cũ là \"10 ngày làm việc\""),
    ("Chấm đáp án cũ: phải có", 18, "Như trên, cho đáp án cũ. Bắt buộc với câu về khoản đã sửa"),
    ("Chấm đáp án cũ: không được có", 18, "Như trên, cho đáp án cũ"),
    ("Căn cứ", 14, "Mã khoản như Đ2-K13; nhiều khoản cách nhau bằng dấu ;"),
    ("Người soạn", 12, "Tên người hoặc tên mô hình soạn nháp"),
    ("Người duyệt 1", 12, ""),
    ("Kết luận duyệt 1", 13, "Chấp nhận / Sửa / Loại; hai người duyệt độc lập, không xem kết luận của nhau"),
    ("Người duyệt 2", 12, ""),
    ("Kết luận duyệt 2", 13, "Chấp nhận / Sửa / Loại"),
    ("Ghi chú", 30, "Lý do sửa hoặc loại; điểm cần bàn"),
]
EXAMPLES = [
    ["VD01", "Ổn định (từ 2016)", "Tra cứu một khoản", "Sát văn bản",
     "Cá nhân phải từ bao nhiêu tuổi mới được tổ chức tín dụng xem xét cho vay?",
     "Từ đủ 15 tuổi (từ đủ 15 đến chưa đủ 18 tuổi thì không bị mất hoặc hạn chế năng lực hành vi dân sự)",
     "từ đủ 15 tuổi đến chưa đủ 18 tuổi không bị mất hoặc hạn chế năng lực hành vi dân sự", "", "",
     "15 tuổi", "", "", "", "Đ7-K1"],
    ["VD02", "Sửa sau 12/2025", "Tra cứu một khoản", "Tình huống",
     "Một ngân hàng thương mại muốn biết khoản vay tối đa bao nhiêu tiền thì được xếp vào \"khoản cho vay có mức giá trị nhỏ\". Mức đó là bao nhiêu?",
     "400 triệu đồng",
     "400.000.000 (bốn trăm triệu) đồng Việt Nam tại các tổ chức tín dụng khác",
     "100 triệu đồng", "không vượt quá 100.000.000 (một trăm triệu) đồng Việt Nam",
     "400", "100", "100", "400", "Đ2-K13"],
    ["VD03", "Sửa sau 12/2025", "Tra cứu một khoản", "Tình huống",
     "Một ngân hàng vừa ra quy chế cho vay mới. Ngân hàng có bao lâu để nộp quy chế này lên cơ quan quản lý?",
     "10 ngày", "Trong thời hạn 10 (mười) ngày kể từ ngày ban hành mới",
     "10 ngày làm việc", "10 (mười) ngày làm việc",
     "10 ngày", "làm việc", "10 ngày;làm việc", "", "Đ22-K3"],
    ["VD04", "Sửa 2023", "Bẫy: không quy định", "Tình huống",
     "Một hợp tác xã trồng lúa vay vốn lưu động 6 tháng. Ngân hàng được tính lãi tối đa bao nhiêu phần trăm một năm?",
     "Thông tư không nêu con số; do Thống đốc Ngân hàng Nhà nước quyết định trong từng thời kỳ",
     "mức lãi suất cho vay tối đa do Thống đốc Ngân hàng Nhà nước Việt Nam quyết định trong từng thời kỳ", "", "",
     "thống đốc", "%", "", "", "Đ13-K2"],
]
head_fill = PatternFill("solid", fgColor="1F4E78")


def sheet(ws, data):
    ws.append([h for h, _, _ in HEAD])
    ws.append([n for _, _, n in HEAD])
    for row in data:
        ws.append(row)
    for i, (_, w, _) in enumerate(HEAD, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        c = ws.cell(1, i)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), head_fill
        c.alignment = Alignment(wrap_text=True, vertical="center")
        n = ws.cell(2, i)
        n.font = Font(italic=True, size=9, color="595959")
        n.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 75
    for r in range(3, 503):
        for c in range(1, len(HEAD) + 1):
            ws.cell(r, c).alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B3"
    for col, ref in (("B", "$A$2:$A$%d" % (1 + len(GROUPS))), ("C", "$B$2:$B$%d" % (1 + len(TYPES))),
                     ("D", "$C$2:$C$%d" % (1 + len(STYLES))), ("Q", "$D$2:$D$4"), ("S", "$D$2:$D$4")):
        dv = DataValidation(type="list", formula1="'Danh sách'!" + ref, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add("%s3:%s502" % (col, col))


wb = Workbook()
q = wb.active
q.title = "Câu hỏi"
sheet(q, [])
ex = wb.create_sheet("Ví dụ")
sheet(ex, EXAMPLES)
lst = wb.create_sheet("Danh sách")
lst.append(["Nhóm", "Loại câu", "Cách diễn đạt", "Kết luận duyệt", "Mã khoản"])
for i in range(max(len(GROUPS), len(TYPES), len(CODES))):
    lst.append([GROUPS[i] if i < len(GROUPS) else None, TYPES[i] if i < len(TYPES) else None,
                STYLES[i] if i < len(STYLES) else None, VERDICTS[i] if i < len(VERDICTS) else None,
                CODES[i] if i < len(CODES) else None])
for c in lst[1]:
    c.font = Font(bold=True)
g = wb.create_sheet("Hướng dẫn")
for line in [
    "1. Mỗi dòng ở trang \"Câu hỏi\" là một câu. Dòng 2 giải thích từng cột. Xem trang \"Ví dụ\" trước khi soạn.",
    "2. Mở Danh_muc_dieu_khoan_TT39.xlsx, chọn khoản, soạn câu hỏi và đáp án ngắn từ nội dung của khoản.",
    "3. Cột \"Bằng chứng\" phải chép nguyên văn (copy–paste) từ bảng danh mục, không gõ lại, không tóm tắt. Script sẽ kiểm tra đoạn này có đúng trong khoản căn cứ không.",
    "4. Khoản đã sửa: điền cả đáp án cũ và bằng chứng đáp án cũ, lấy từ cột \"Nội dung trước lần sửa gần nhất\" hoặc \"Nội dung hiệu lực ngày 24/12/2025\".",
    "5. Không soạn câu cần diễn giải luật ngoài câu chữ của khoản. Câu về khoản đã sửa phải có đáp án là con số hoặc cụm từ ngắn, KHÔNG dùng Có/Không hay trắc nghiệm: với Có/Không, đáp án cũ là phủ định của đáp án mới nên đoán bừa cũng ra 50% \"theo luật cũ\". Có/Không, trắc nghiệm chỉ dùng cho khoản ổn định. Diễn đạt lại bằng lời của mình, không chép câu chữ của khoản: script đo độ trùng từ và cảnh báo khi quá cao. Xem cột \"Lưu ý khi soạn câu\" trong bảng danh mục trước khi soạn.",
    "6. Hai người duyệt làm độc lập, không xem kết luận của nhau. Câu hai người lệch nhau thì đối chiếu lại nguyên văn và sửa cho rõ; chỉ loại khi không thể sửa. Ghi lý do loại để kiểm tra bộ câu không bị lệch về câu dễ. Script báo cả tỉ lệ đồng ý lẫn hệ số kappa.",
    "7. Điền 4 cột \"Chấm ...\": dấu hiệu để bộ chấm nhận ra đáp án hiện hành và đáp án cũ. Script thử quy tắc trên chính hai đáp án của câu: quy tắc của đáp án hiện hành không được nhận nhầm đáp án cũ và ngược lại.",
    "8. Kiểm tra: py -3 -I cong_cu/kiem_tra_cau_hoi.py <tệp này> du_lieu/tt39_phien_ban.json <báo cáo.xlsx>",
]:
    g.append([line])
g.column_dimensions["A"].width = 120
for r in range(1, g.max_row + 1):
    g.cell(r, 1).alignment = Alignment(wrap_text=True, vertical="top")
wb.move_sheet("Hướng dẫn", offset=-3)
wb.active = 1
wb.save(OUT)
print("saved", OUT)
