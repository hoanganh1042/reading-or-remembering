"""Intervention analysis: rag_B_nhan / rag_B_xep against rag_B (floor) and rag_A (ceiling, = hard date filter).

The floor is rag_B_lai (plain rag_B rerun in the same session as the interventions) once every model has it;
until then the main-run rag_B is used. Both are shown, so library drift between sessions is visible.

usage: py -3 -I phan_tich_can_thiep.py <LLM Ngân Hàng dir> [model,model,...]
Models are those with ket_qua/<model>_can_thiep.jsonl present. Grades with cham_diem v1.0 and v1.1.
"""
import collections as C
import importlib.util
import json
import os
import random
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
GOI = f"{ROOT}/04_Thi_nghiem/goi_du_lieu"
KQ = f"{ROOT}/04_Thi_nghiem/chinh/ket_qua"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GRADERS = {"v1.0": load(f"{GOI}/cham_diem.py", "cd10"), "v1.1": load(f"{ROOT}/03_Code/cham_diem_v1_1.py", "cd11")}
AMENDED = {"Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"}
Q = {q["ID"]: q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8")) if q["bo"] == "goc"}
QS = {i: q for i, q in Q.items() if q["Loại câu"].startswith("Bẫy") or q["Nhóm"] in AMENDED}
assert len(QS) == 52, len(QS)
SUA = [i for i in QS if not QS[i]["Loại câu"].startswith("Bẫy")]
BAY = [i for i in QS if QS[i]["Loại câu"].startswith("Bẫy")]
CONDS = ["rag_A", "rag_B", "rag_B_lai", "rag_B_nhan", "rag_B_xep"]
MODELS = [m for m in ("llama3", "qwen7b", "llama31", "gemma12", "qwen32") if os.path.exists(f"{KQ}/{m}_can_thiep.jsonl")]
if len(sys.argv) > 2:   # optional comma-separated subset of models
    MODELS = [m for m in MODELS if m in sys.argv[2].split(",")]

ANS = {}
for m in MODELS:
    for path in (f"{KQ}/{m}.jsonl", f"{KQ}/{m}_can_thiep.jsonl"):
        for r in map(json.loads, open(path, encoding="utf-8")):
            if r["id"] in QS and r["condition"] in CONDS and r.get("retriever") in ("bge", None) and r["bo"] == "goc":
                ANS[(m, r["condition"], r["id"])] = r["answer"]
if any((m, "rag_B_lai", i) not in ANS for m in MODELS for i in QS):
    print("CHÚ Ý: chưa đủ rag_B_lai cho mọi mô hình; mốc so sánh dùng rag_B của lần chạy chính")
    CONDS.remove("rag_B_lai")
BASE = "rag_B_lai" if "rag_B_lai" in CONDS else "rag_B"
miss = [(m, c, i) for m in MODELS for c in CONDS for i in QS if (m, c, i) not in ANS]
assert not miss, miss[:5]

clusters = C.defaultdict(list)
for i in SUA:
    clusters[[g.strip() for g in str(QS[i]["Căn cứ"]).split(";") if g.strip()][0]].append(i)
keys = list(clusters)


def pct(n, d):
    return f"{100 * n / d:3.0f}%"


for gv, cd in GRADERS.items():
    L = {k: cd.grade(a, QS[k[2]]) for k, a in ANS.items()}
    print(f"\n######## Chấm {gv} | mô hình: {', '.join(MODELS)}")
    print(f"== 44 câu đã sửa: Mới / Cũ / Khác")
    for m in MODELS + (["gộp"] if len(MODELS) > 1 else []):
        ms = MODELS if m == "gộp" else [m]
        row = []
        for c in CONDS:
            labs = [L[(x, c, i)] for x in ms for i in SUA]
            row.append(f"{c}: {pct(labs.count('Mới'), len(labs))}/{pct(labs.count('Cũ'), len(labs))}/{pct(labs.count('Khác'), len(labs))}")
        print(f"   {m:<8}", " | ".join(row))

    print("== Chênh tỉ lệ Cũ (điểm %), 95% bootstrap theo cụm khoản, 44 câu đã sửa")
    for m in MODELS + (["gộp"] if len(MODELS) > 1 else []):
        ms = MODELS if m == "gộp" else [m]
        def rate(c, its, lab):
            return sum(L[(x, c, i)] == lab for x in ms for i in its) / (len(its) * len(ms))
        out = []
        for lab in ("Cũ", "Mới"):
            for a, b in ((("rag_B_lai", "rag_B"),) if BASE == "rag_B_lai" else ()) + (("rag_B_nhan", BASE), ("rag_B_xep", BASE), ("rag_B_nhan", "rag_A")):
                def d(sample):
                    its = [i for k in sample for i in clusters[k]]
                    return rate(a, its, lab) - rate(b, its, lab)
                random.seed(1)
                boots = sorted(d([random.choice(keys) for _ in keys]) for _ in range(4000))
                out.append(f"{lab} {a[4:]}−{b[4:]}: {100 * d(keys):+5.1f} [{100 * boots[100]:+5.1f}; {100 * boots[3899]:+5.1f}]")
        h = len(out) // 2
        print(f"   {m:<8}", " | ".join(out[:h]))
        print(f"   {'':<8}", " | ".join(out[h:]))

    print("== 8 câu bẫy: nhãn theo điều kiện", "/".join(c[4:] or "A" for c in CONDS))
    for i in BAY:
        print(f"   {i} {QS[i]['Loại câu']:<22}", " ".join(f"{m}:{'/'.join(L[(m, c, i)][0] for c in CONDS)}" for m in MODELS))

print("\n== Thời gian chạy can thiệp")
for m in MODELS:
    p = f"{KQ}/{m}_can_thiep_thong_tin_chay.jsonl"
    if os.path.exists(p):
        rows = [json.loads(l) for l in open(p, encoding="utf-8")]
        print(f"   {m:<8} {sum(r['so_giay'] for r in rows)} giây cho {sum(r['so_cau'] for r in rows)} câu ({rows[-1]['may']}, {rows[-1]['gpu']})")
