"""Build docs/data.js for the demo page from the frozen questions, model answers and hand labels.

Usage: python 03_Code/build_demo.py   (from the project root)
A hand label is shown where one exists; every other answer carries the automatic grader's label.
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACK, OUT = ROOT / "04_Thi_nghiem/goi_du_lieu", ROOT / "04_Thi_nghiem/chinh"
sys.path.insert(0, str(PACK))
from cham_diem import grade  # noqa: E402

MODELS = ["llama3", "llama31", "qwen7b", "gemma12", "qwen32"]
CONDS = ["hoi_thang", "rag_A", "rag_B", "dung_khoan"]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def group(q):
    return "bay" if q["Loại câu"].startswith("Bẫy") else \
        "da_sua" if q["Đáp án cũ"] else "on_dinh"


Q = {q["ID"]: q for q in load(PACK / "cau_hoi.json") if q["bo"] == "goc"}
key = {r["ma"]: r for r in rows(OUT / "ket_qua/khoa_cham_tay.csv")}
hand = {}
for r in rows(OUT / "ket_qua/nhan_tay.csv"):
    k = key[r["ma"]]
    hand[k["model"], k["condition"], k["id"]] = r["nhan"]

answers = {i: {m: {} for m in MODELS} for i in Q}
for m in MODELS:
    for x in lines(OUT / f"ket_qua/{m}.jsonl"):
        if x["bo"] != "goc" or x["retriever"] == "bm25":
            continue
        label = hand.get((m, x["condition"], x["id"]))
        answers[x["id"]][m][x["condition"]] = [label or grade(x["answer"], Q[x["id"]]), int(label is not None),
                                               x["answer"].replace("**", "").strip()]
assert all(len(c) == 4 for a in answers.values() for c in a.values()), "missing answers"

top, oracle = load(PACK / "tim_tai_lieu.json"), load(PACK / "oracle.json")
used = {}
for kho in ("kho_A", "kho_B"):
    ids = {p for i in Q for p in top[kho]["bge"][i]}
    used[kho] = {x["id"]: x["text"] for x in lines(PACK / f"{kho}.jsonl") if x["id"] in ids}
    assert ids == set(used[kho]), "missing passages"

# corrected rates on the amended-clause questions, read from the analysis output reported in the paper
text = (OUT / "hieu_chinh_nhan_tay_15-11.txt").read_text(encoding="utf-8")
block = text.split("== goc_da_sua:")[1].split("==")[0]
rates = {"all": {c: [int(v) for v in re.search(rf"{c}\b.*?hiệu chỉnh\s+(\d+)/\s*(\d+)/\s*(\d+)", block).groups()] for c in CONDS}}
block = text.split("== goc_da_sua theo mô hình")[1].split("\n==")[0]
for m in MODELS:
    line = re.search(rf"^\s+{m}\s.*$", block, re.M).group(0)
    rates[m] = {}
    for c in CONDS:
        new, old = (int(v) for v in re.search(rf"{c}:\s*(\d+)/\s*(\d+)", line).groups())
        rates[m][c] = [new, old, 100 - new - old]

data = {
    "questions": [{"id": i, "nhom": group(q), "hoi": q["Câu hỏi"], "moi": q["Đáp án hiện hành"], "cu": q["Đáp án cũ"],
                   "A": top["kho_A"]["bge"][i], "B": top["kho_B"]["bge"][i], "O": oracle[i], "tl": answers[i]}
                  for i, q in Q.items()],
    "kho": {"A": used["kho_A"], "B": used["kho_B"]}, "rates": rates,
}
sizes = {g: sum(q["nhom"] == g for q in data["questions"]) for g in ("da_sua", "on_dinh", "bay")}
assert sizes == {"da_sua": 44, "on_dinh": 76, "bay": 8}, sizes
(ROOT / "docs/data.js").write_text("window.DEMO=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                   encoding="utf-8", newline="\n")
print(sizes, rates["all"])
