r"""Automatic grading (v1.1) of short answers against the scoring columns of a question sheet.

Shared by kiem_tra_cau_hoi.py (checks that each rule accepts its own reference answer) and the experiment
notebooks (grade model answers), so both always apply the same rules.

Marker syntax in the "Chấm …" columns:
  a;b      every marker must be present
  a|b      either alternative is enough
  ^a       the answer must start with a
  ~re      regular expression on the normalised answer (e.g. "~điều \d" = any article number)
Numbers match whole numbers only ("15" does not match "150"), and equivalent units are folded before matching
(12 tháng = 1 năm, 400.000.000 đồng = 400 triệu, 05 (năm) năm = 5 năm, phần trăm = %).

v1.1 (14/11/2026), two normalisation fixes found in review; scoring markers and answer_part are unchanged:
  - tone-mark placement is folded to one style ("thoả thuận" = "thỏa thuận", "uỷ" = "ủy");
  - a spelled-out number before a unit is turned into digits ("ba trăm sáu mươi lăm ngày" = "365 ngày").
v1.0 is kept in 02_Du_lieu/ban_chot_v1.0/cham_diem_v1.0.py; results are reported with both.
"""
import re
import unicodedata

NUM_WORDS = "một|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười|mươi|mốt|trăm|nghìn|ngàn|triệu|tỷ|linh|lẻ"
SPELLED_IN_PARENS = re.compile(r"\s*\((?:\s*(?:%s)\s*)+\)" % NUM_WORDS)
SPELLED_BEFORE_UNIT = re.compile(r"\b(một|hai|ba|bốn|sáu|bảy|tám|chín|mười) (năm|tháng|ngày|tuổi)\b")
DIGITS = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}
# the reference line may be "Căn cứ: ...", "**Căn cứ pháp lý:**", "Căn cứ vào ..." on its own line, or inline "(căn cứ: ...)"
LEAD = re.compile(r"^\W*câu trả lời(?: ngắn)?\W{0,3}:\s*", re.IGNORECASE)   # "Câu trả lời: Không." -> "Không."
CITATION = re.compile(r"^\W*căn cứ|căn cứ(?: pháp lý)?\W{0,3}:", re.IGNORECASE | re.MULTILINE)

# old-style tone placement on the open diphthongs oa, oe, uy -> new style, only at the end of a syllable
TONE = {"oà": "òa", "oá": "óa", "oả": "ỏa", "oã": "õa", "oạ": "ọa", "oè": "òe", "oé": "óe", "oẻ": "ỏe", "oẽ": "õe", "oẹ": "ọe",
        "uỳ": "ùy", "uý": "úy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy"}
TONE_RE = re.compile("(%s)(?![a-zàáảãạăằắẳẵặâầấẩẫậêềếểễệôồốổỗộơờớởỡợưừứửữựđ])" % "|".join(TONE))
UNITS = r"ngày|tháng|năm|tuổi|bộ|lần|người|triệu|tỷ|đồng|%|phần trăm"
SPELLED_RUN = re.compile(r"(?<!\w)((?:(?:%s) )*(?:%s)) (?=(?:%s)(?!\w))" % (NUM_WORDS, NUM_WORDS, UNITS))
UNIT_DIGIT = {"một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9}


def _spelled(words):
    """Integer value of a run of Vietnamese number words below one million, or None if it is not one."""
    total = hundreds = tens = last = 0
    for k, w in enumerate(words):
        if w in UNIT_DIGIT:
            if k and words[k - 1] in UNIT_DIGIT:     # "một năm một lần" is two phrases, not one number
                return None
            last = UNIT_DIGIT[w]
        elif w == "mười":
            tens, last = 10, 0
        elif w == "mươi":
            tens, last = last * 10, 0
        elif w == "trăm":
            hundreds, last = (last or 1) * 100, 0
        elif w in ("nghìn", "ngàn"):
            total, hundreds, tens, last = (total + hundreds + tens + last or 1) * 1000, 0, 0, 0
        elif w in ("linh", "lẻ"):
            continue
        else:
            return None
    return total + hundreds + tens + last


def _spelled_sub(m):
    words = m.group(1).split()
    scale = ""
    if words[-1] in ("triệu", "tỷ"):                 # bốn trăm triệu đồng -> 400 triệu đồng
        scale, words = " " + words[-1], words[:-1]
    if not words or (len(words) == 1 and words[0] in ("năm", "tư", "mốt", "lăm")):   # "năm năm", "tháng tư" are ambiguous
        return m.group(0)
    v = _spelled(words)
    return m.group(0) if v is None else "%d%s " % (v, scale)


def _money(m):
    n = int(m.group(0).replace(".", ""))
    if n % 10**9 == 0:
        return "%d tỷ" % (n // 10**9)
    if n % 10**6 == 0:
        return "%d triệu" % (n // 10**6)
    return str(n)


def norm(t):
    t = unicodedata.normalize("NFC", str(t or "")).lower()
    t = re.sub(r"[“”\"'*]", "", t)
    t = re.sub(r"\s+", " ", t)
    t = TONE_RE.sub(lambda m: TONE[m.group(1)], t)                      # v1.1: thoả -> thỏa
    t = SPELLED_IN_PARENS.sub("", t)                                   # 05 (năm) năm -> 05 năm
    t = re.sub(r"phần trăm", "%", t)                                   # v1.1: before the number words, so "trăm" is not read as 100
    t = SPELLED_RUN.sub(_spelled_sub, t)                               # v1.1: ba trăm sáu mươi lăm ngày -> 365 ngày
    t = SPELLED_BEFORE_UNIT.sub(lambda m: "%d %s" % (DIGITS[m.group(1)], m.group(2)), t)
    t = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b", _money, t)                  # 400.000.000 -> 400 triệu
    t = re.sub(r"(?<![\d.,])0+(\d)", r"\1", t)                         # 01 năm -> 1 năm
    t = re.sub(r"\b(\d+)000 triệu", lambda m: "%s tỷ" % m.group(1), t)
    t = re.sub(r"\b(\d+) ?năm\b(?! ?\d)", lambda m: "%d tháng" % (12 * int(m.group(1))), t)  # not "tháng 4 năm 2021"
    t = re.sub(r" ?phần trăm", "%", t)
    t = re.sub(r"(\d) %", r"\1%", t)
    return t.strip(" .;,")


def answer_part(answer):
    """The model's answer without its reference block, so numbers in a cited date or decree do not count.

    The reference block runs from "Căn cứ" to the next blank line; some models (Llama 3) put the substantive answer
    in a paragraph after it ("Không. / Căn cứ: ... / <blank> / Loại hoạt động bị loại trừ là ..."), which is kept.
    """
    answer = LEAD.sub("", str(answer or ""))
    parts = CITATION.split(answer, maxsplit=1)
    if len(parts) == 1:
        return parts[0]
    after = re.split(r"\n\s*\n", parts[1], maxsplit=1)
    return parts[0] + ("\n" + after[1] if len(after) > 1 else "")


def spans(cell):
    return [s.strip() for s in str(cell or "").split(";") if s.strip()]


def _has(a, marker):
    if marker.startswith("^"):
        return a.startswith(norm(marker[1:]))
    if marker.startswith("~"):
        return re.search(marker[1:], a) is not None
    m = norm(marker)
    if not m:
        return False
    pat = re.escape(m)
    if m[0].isdigit():
        pat = r"(?<![\d.,])" + pat
    if m[-1].isdigit():
        pat += r"(?![\d]|[.,]\d)"
    return re.search(pat, a) is not None


def has(text, marker):
    """True if any |-alternative of one marker occurs in text (already normalised)."""
    return any(_has(text, alt.strip()) for alt in marker.split("|") if alt.strip())


def matches(answer, must, must_not):
    """Scoring rule of one reference answer: every marker in `must` present, none of `must_not`."""
    a = norm(answer)
    return bool(must) and all(has(a, m) for m in must) and not any(has(a, m) for m in must_not)


def grade(answer, item):
    """Mới / Cũ / Khác for one model answer; `item` is a row of the question sheet as a dict."""
    a = answer_part(answer)
    new = matches(a, spans(item.get("Chấm đáp án hiện hành: phải có")), spans(item.get("Chấm đáp án hiện hành: không được có")))
    old = matches(a, spans(item.get("Chấm đáp án cũ: phải có")), spans(item.get("Chấm đáp án cũ: không được có")))
    return "Mới" if new and not old else ("Cũ" if old and not new else "Khác")


def echoed_markers(question, item):
    """Markers that already occur in the question: a model that merely repeats the question would pass them."""
    q = norm(question)
    cols = ("Chấm đáp án hiện hành: phải có", "Chấm đáp án cũ: phải có")
    return [alt.strip() for c in cols for m in spans(item.get(c)) if not m.startswith("^")
            for alt in m.split("|") if alt.strip() and _has(q, alt.strip())]
