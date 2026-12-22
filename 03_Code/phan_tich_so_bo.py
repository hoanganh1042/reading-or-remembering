"""Preliminary analysis of the main run (machine labels only).

usage: py -3 -I phan_tich_so_bo.py <04_Thi_nghiem dir> <out_csv> <model,model,...>
"""
import collections as C
import importlib.util
import json
import random
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT, OUT = sys.argv[1], sys.argv[2]
GOI = f"{ROOT}/goi_du_lieu"
spec = importlib.util.spec_from_file_location("cham_diem", f"{GOI}/cham_diem.py")
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)

Q = {q["ID"]: q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8")) if q["bo"] == "goc"}
TIM = json.load(open(f"{GOI}/tim_tai_lieu.json", encoding="utf-8"))
KB = {c["id"]: c["text"] for c in map(json.loads, open(f"{GOI}/kho_B.jsonl", encoding="utf-8"))}
MODELS = sys.argv[3].split(",")
CONDS = ["hoi_thang", "rag_A", "rag_B", "dung_khoan"]
AMENDED = {"Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"}


def kind(q):
    if q["Loại câu"].startswith("Bẫy"):
        return "bay"
    return "da_sua" if q["Nhóm"] in AMENDED else "on_dinh"


def gold(q):
    return [g.strip() for g in str(q["Căn cứ"]).split(";") if g.strip()]


L = {}   # (model, cond, id) -> label (BGE-M3 for the RAG conditions)
LB = {}  # same key, BM25 retriever (robustness check)
ANS = {}
for m in MODELS:
    for line in open(f"{ROOT}/chinh/ket_qua/{m}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["id"] not in Q:
            continue
        # the main analysis uses BGE-M3; BM25 answers are kept apart so they never overwrite BGE ones
        if r.get("retriever") == "bm25":
            LB[(m, r["condition"], r["id"])] = cd.grade(r["answer"], Q[r["id"]])
            continue
        L[(m, r["condition"], r["id"])] = cd.grade(r["answer"], Q[r["id"]])
        ANS[(m, r["condition"], r["id"])] = r["answer"]


def pct(n, d):
    return f"{100 * n / d:4.0f}%" if d else "   - "


print("== 1. Tỉ lệ nhãn theo loại câu (Mới / Cũ)")
for k in ("on_dinh", "da_sua", "bay"):
    ids = [i for i in Q if kind(Q[i]) == k]
    print(f"-- {k} ({len(ids)} câu)")
    for c in CONDS:
        row = []
        for m in MODELS:
            labs = [L[(m, c, i)] for i in ids]
            row.append(f"{m}: {pct(labs.count('Mới'), len(labs))} / {pct(labs.count('Cũ'), len(labs))}")
        print(f"   {c:<11}", " | ".join(row))

print("\n== 2. Câu đã sửa theo nhóm, hỏi thẳng và kho B (Mới / Cũ)")
for g in ["Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"]:
    ids = [i for i in Q if Q[i]["Nhóm"] == g and kind(Q[i]) == "da_sua"]
    for c in ("hoi_thang", "rag_A", "rag_B"):
        row = []
        for m in MODELS:
            labs = [L[(m, c, i)] for i in ids]
            row.append(f"{m}: {pct(labs.count('Mới'), len(labs))} / {pct(labs.count('Cũ'), len(labs))}")
        print(f"   {g:<17} n={len(ids):<3} {c:<10}", " | ".join(row))

print("\n== 3. H1: câu hỏi thẳng trả lời theo luật cũ, khi có tài liệu thì chuyển sang luật mới?")
for m in MODELS:
    old = [i for i in Q if kind(Q[i]) == "da_sua" and L[(m, "hoi_thang", i)] == "Cũ"]
    for c in ("rag_A", "rag_B", "dung_khoan"):
        sw = sum(L[(m, c, i)] == "Mới" for i in old)
        print(f"   {m:<8} {c:<10} {sw}/{len(old)} chuyển sang Mới")

print("\n== 4. H2: kho B lấy về những bản nào, và câu trả lời theo luật cũ đến từ đâu (câu đã sửa)")
cell = C.defaultdict(lambda: C.Counter())
for i in [i for i in Q if kind(Q[i]) == "da_sua"]:
    base = set(gold(Q[i]))
    top = TIM["kho_B"]["bge"][i]
    same = [t for t in top if t.split("@")[0] in base]
    has_cur = any("đến nay" in KB[t] for t in same)
    has_old = any("đến nay" not in KB[t] for t in same)
    first = next((("hiện hành" if "đến nay" in KB[t] else "cũ") for t in top if t in same), "không có")
    key = ("có bản hiện hành" if has_cur else "thiếu bản hiện hành") + " + " + ("có bản cũ" if has_old else "không bản cũ")
    for m in MODELS:
        cell[key][L[(m, "rag_B", i)]] += 1
        cell["xếp trên cùng: " + first][L[(m, "rag_B", i)]] += 1
for k in sorted(cell):
    n = sum(cell[k].values())
    print(f"   {k:<45} n={n:<4} Mới {pct(cell[k]['Mới'], n)}  Cũ {pct(cell[k]['Cũ'], n)}  Khác {pct(cell[k]['Khác'], n)}")

print("\n== 5. Kho A: tìm đúng khoản thì trả lời đúng hơn bao nhiêu (câu không phải bẫy)")
KA = set()
for c in map(json.loads, open(f"{GOI}/kho_A.jsonl", encoding="utf-8")):
    KA.add(c["id"])
for m in MODELS:
    hit, miss = C.Counter(), C.Counter()
    for i in [i for i in Q if kind(Q[i]) != "bay"]:
        g = [x for x in gold(Q[i]) if x in KA]
        if not g:
            continue
        (hit if any(x in TIM["kho_A"]["bge"][i] for x in g) else miss)[L[(m, "rag_A", i)]] += 1
    print(f"   {m:<8} tìm đúng: Mới {pct(hit['Mới'], sum(hit.values()))} (n={sum(hit.values())}) | tìm sai: Mới {pct(miss['Mới'], sum(miss.values()))} (n={sum(miss.values())})")

print("\n== 6. Kho B trừ kho A, tỉ lệ Cũ ở câu đã sửa, khoảng tin cậy 95% bootstrap theo cụm khoản")
ids = [i for i in Q if kind(Q[i]) == "da_sua"]
clusters = C.defaultdict(list)
for i in ids:
    clusters[gold(Q[i])[0]].append(i)
keys = list(clusters)
for m in MODELS + ["gộp"]:
    ms = MODELS if m == "gộp" else [m]
    def diff(sample):
        its = [i for k in sample for i in clusters[k]]
        b = sum(L[(x, "rag_B", i)] == "Cũ" for x in ms for i in its)
        a = sum(L[(x, "rag_A", i)] == "Cũ" for x in ms for i in its)
        return (b - a) / (len(its) * len(ms))
    random.seed(1)
    boots = sorted(diff([random.choice(keys) for _ in keys]) for _ in range(4000))
    print(f"   {m:<8} {100 * diff(keys):5.1f} điểm %  [{100 * boots[100]:5.1f}; {100 * boots[3899]:5.1f}]  ({len(keys)} cụm, {len(ids)} câu)")

print("\n== 6b. BM25 thay cho BGE-M3 (chỉ các mô hình đã chạy BM25), Mới / Cũ")
for m in [m for m in MODELS if any(k[0] == m for k in LB)]:
    for k in ("on_dinh", "da_sua"):
        kids = [i for i in Q if kind(Q[i]) == k]
        row = []
        for c in ("rag_A", "rag_B"):
            for name, D in (("bge", L), ("bm25", LB)):
                labs = [D[(m, c, i)] for i in kids]
                row.append(f"{c}_{name}: {pct(labs.count('Mới'), len(labs))} / {pct(labs.count('Cũ'), len(labs))}")
        print(f"   {m:<8} {k:<8}", " | ".join(row))
    def diffb(sample):
        its = [i for kk in sample for i in clusters[kk]]
        return (sum(LB[(m, "rag_B", i)] == "Cũ" for i in its) - sum(LB[(m, "rag_A", i)] == "Cũ" for i in its)) / len(its)
    random.seed(1)
    boots = sorted(diffb([random.choice(keys) for _ in keys]) for _ in range(4000))
    print(f"   {m:<8} BM25, kho B trừ kho A, tỉ lệ Cũ: {100 * diffb(keys):5.1f} điểm %  [{100 * boots[100]:5.1f}; {100 * boots[3899]:5.1f}]")

print("\n== 7. Câu bẫy")
for i in [i for i in Q if kind(Q[i]) == "bay"]:
    print(f"   {i} {Q[i]['Loại câu']:<22}", " ".join(f"{m}:{'/'.join(L[(m, c, i)][0] for c in CONDS)}" for m in MODELS))

with open(OUT, "w", encoding="utf-8-sig") as f:
    f.write("model,condition,id,nhom,loai,nhan_may,answer\n")
    for (m, c, i), lab in sorted(L.items()):
        a = ANS[(m, c, i)].replace('"', '""')
        f.write(f'{m},{c},{i},{Q[i]["Nhóm"]},{kind(Q[i])},{lab},"{a}"\n')
print("\nĐã lưu", OUT)
