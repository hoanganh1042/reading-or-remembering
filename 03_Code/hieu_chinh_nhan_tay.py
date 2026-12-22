"""Correct the machine-label rates of the main run with the 450 hand labels (two-phase estimator).

usage: py -3 -I hieu_chinh_nhan_tay.py <project root> [out_txt]

Design. The hand sample (03_Code/build_phieu_cham_tay.py) is stratified by question group x condition, drawn without
looking at the machine label, with equal numbers per model. Inside each stratum we estimate P(human label | machine label)
from the hand-labelled answers (pooled over the five models) and apply it to the machine-label counts of every answer
in that stratum, per model and pooled. A machine label never seen in a stratum's hand sample falls back to the matrix of
the same condition over all groups, then to the overall matrix. The direct design estimate (plain mean of hand labels
in the stratum) is printed as a check.

Human labels (04_Thi_nghiem/chinh/ket_qua/nhan_tay.csv, graders coded A, B, C):
  chinh        = A + B after B's recheck of 51 flagged rows (best available truth; the 51 rows were picked where B
                 differed from the machine, so this version may lean slightly toward the machine);
  chi_A        = grader A's half only (independent grader, half the sample);
  B_truoc_soat = A + B's labels before the recheck.
Machine labels: cham_diem v1.0 (frozen) and v1.1.
CIs: 95% bootstrap (4,000 draws) that resamples question clusters (first gold clause) and, jointly, the hand-labelled
answers inside each stratum, so both sources of uncertainty are carried.
"""
import collections as C
import csv
import importlib.util
import json
import random
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else None
GOI = f"{ROOT}/04_Thi_nghiem/goi_du_lieu"
KQ = f"{ROOT}/04_Thi_nghiem/chinh/ket_qua"
MODELS = ["llama3", "qwen7b", "llama31", "gemma12", "qwen32"]
CONDS = ["hoi_thang", "rag_A", "rag_B", "dung_khoan"]
LAB = ("Mới", "Cũ", "Khác")
AMENDED = {"Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"}
NBOOT = 4000
lines = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GRADERS = {"v1.0": load(f"{GOI}/cham_diem.py", "cd10"), "v1.1": load(f"{ROOT}/03_Code/cham_diem_v1_1.py", "cd11")}
Q = {q["ID"]: q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8"))}


def group(q):
    if q["bo"] == "viet_lai":
        return None if q["Loại câu"].startswith("Bẫy") else "viet_lai_da_sua"
    if q["Loại câu"].startswith("Bẫy"):
        return "goc_bay"
    return "goc_da_sua" if q["Nhóm"] in AMENDED else "goc_on_dinh"


def cluster(q):
    return [g.strip() for g in str(q["Căn cứ"]).split(";") if g.strip()][0]


ANS = {}
for m in MODELS:
    for r in map(json.loads, open(f"{KQ}/{m}.jsonl", encoding="utf-8")):
        if r.get("retriever") != "bm25" and r["condition"] in CONDS and group(Q[r["id"]]):
            ANS[(m, r["condition"], r["id"])] = r["answer"]
GROUPS = {g: sorted(i for i in Q if group(Q[i]) == g) for g in ("goc_da_sua", "goc_on_dinh", "goc_bay", "viet_lai_da_sua")}
miss = [(m, c, i) for m in MODELS for c in CONDS for g in GROUPS.values() for i in g if (m, c, i) not in ANS]
assert not miss, miss[:5]

KEY = {k["ma"]: k for k in csv.DictReader(open(f"{KQ}/khoa_cham_tay.csv", encoding="utf-8-sig"))}


NT = list(csv.DictReader(open(f"{KQ}/nhan_tay.csv", encoding="utf-8-sig")))
assert len(NT) == 450 and all(r["nhan"] in LAB and r["nhan_truoc_soat"] in LAB for r in NT)
HUMAN = {"chinh": {r["ma"]: r["nhan"] for r in NT},
         "chi_A": {r["ma"]: r["nhan"] for r in NT if r["nguoi_cham"] == "A"},
         "B_truoc_soat": {r["ma"]: r["nhan_truoc_soat"] for r in NT}}
HAND = {m: (KEY[m]["model"], KEY[m]["condition"], KEY[m]["id"]) for m in KEY}
for k in HAND.values():
    assert k in ANS, k


def estimate(ML, H, items_by_stratum, pop_ids):
    """ML: machine labels for all answers. H: list of (stratum, machine, human) hand pairs.
    pop_ids: {group: [question ids]} (resampled in the bootstrap). Returns {(model|'gộp', cond, group): {lab: rate}}."""
    cnt = C.defaultdict(C.Counter)
    for s, mlab, hlab in H:
        cnt[(s, mlab)][hlab] += 1
        cnt[(("*", s[1]), mlab)][hlab] += 1
        cnt[(("*", "*"), mlab)][hlab] += 1

    def p(s, mlab):
        for key in ((s, mlab), (("*", s[1]), mlab), (("*", "*"), mlab)):
            n = sum(cnt[key].values())
            if n:
                return {h: cnt[key][h] / n for h in LAB}
        return {h: float(h == mlab) for h in LAB}

    out = {}
    for g, ids in pop_ids.items():
        for c in CONDS:
            s = (g, c)
            P = {mlab: p(s, mlab) for mlab in LAB}
            tot = C.Counter()
            for m in MODELS:
                mc = C.Counter(ML[(m, c, i)] for i in ids)
                n = sum(mc.values())
                out[(m, c, g)] = {h: sum(mc[x] * P[x][h] for x in LAB) / n for h in LAB}
                tot.update(mc)
            n = sum(tot.values())
            out[("gộp", c, g)] = {h: sum(tot[x] * P[x][h] for x in LAB) / n for h in LAB}
    return out


def machine_rates(ML, pop_ids):
    out = {}
    for g, ids in pop_ids.items():
        for c in CONDS:
            for m in MODELS + ["gộp"]:
                ms = MODELS if m == "gộp" else [m]
                labs = C.Counter(ML[(x, c, i)] for x in ms for i in ids)
                n = sum(labs.values())
                out[(m, c, g)] = {h: labs[h] / n for h in LAB}
    return out


def ci(vals):
    v = sorted(vals)
    return v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]


def f(x):
    return f"{100 * x:4.0f}"


CL = {g: C.defaultdict(list) for g in GROUPS}
for g, ids in GROUPS.items():
    for i in ids:
        CL[g][cluster(Q[i])].append(i)

say("Hiệu chỉnh tỉ lệ nhãn máy bằng 450 nhãn người (ước lượng hai pha, ma trận theo tầng nhóm câu × điều kiện, gộp 5 mô hình)")
say("Nhóm câu: goc_da_sua 44 câu, goc_on_dinh 76, goc_bay 8, viet_lai_da_sua 44. Chỉ chạy BGE-M3.")
for gv, cd in GRADERS.items():
    ML = {k: cd.grade(a, Q[k[2]]) for k, a in ANS.items()}
    for hv, HL in HUMAN.items():
        H = [((KEY[m]["nhom_mau"], KEY[m]["condition"]), ML[HAND[m]], HL[m]) for m in HL]
        by_s = C.defaultdict(list)
        for h in H:
            by_s[h[0]].append(h)
        est = estimate(ML, H, by_s, GROUPS)
        mach = machine_rates(ML, GROUPS)
        say(f"\n######## máy {gv} | người: {hv} (n = {len(H)})")
        agree = sum(a == b for _, a, b in H)
        say(f"Khớp máy–người trên mẫu: {agree}/{len(H)} = {100 * agree / len(H):.1f}%")
        for g in ("goc_da_sua", "goc_on_dinh", "viet_lai_da_sua"):
            say(f"== {g}: Mới / Cũ / Khác (%), máy -> hiệu chỉnh, gộp 5 mô hình; [trực tiếp từ mẫu]")
            for c in CONDS:
                a, b = mach[("gộp", c, g)], est[("gộp", c, g)]
                hs = [h for _, _, h in by_s[(g, c)]]
                d = "/".join(f(hs.count(x) / len(hs)) for x in LAB) if hs else "-"
                say(f"   {c:<10} máy {f(a['Mới'])}/{f(a['Cũ'])}/{f(a['Khác'])}  ->  hiệu chỉnh {f(b['Mới'])}/{f(b['Cũ'])}/{f(b['Khác'])}   [trực tiếp n={len(hs)}: {d}]")
        if hv != "chinh":
            g = "goc_da_sua"
            say(f"   chênh Cũ rag_B−rag_A ({g}): máy {100 * (mach[('gộp','rag_B',g)]['Cũ'] - mach[('gộp','rag_A',g)]['Cũ']):+.1f}, "
                f"hiệu chỉnh {100 * (est[('gộp','rag_B',g)]['Cũ'] - est[('gộp','rag_A',g)]['Cũ']):+.1f}")
            continue
        say("== goc_da_sua theo mô hình, Mới/Cũ hiệu chỉnh (máy trong ngoặc)")
        for m in MODELS:
            say(f"   {m:<8} " + " | ".join(f"{c}: {f(est[(m,c,'goc_da_sua')]['Mới'])}/{f(est[(m,c,'goc_da_sua')]['Cũ'])} "
                                         f"({f(mach[(m,c,'goc_da_sua')]['Mới'])}/{f(mach[(m,c,'goc_da_sua')]['Cũ'])})" for c in CONDS))
        # bootstrap: clusters (population) + hand items within stratum
        rng = random.Random(1)
        stats = C.defaultdict(list)
        TARGETS = [("Cũ", "rag_B", "goc_da_sua"), ("Cũ", "rag_A", "goc_da_sua"), ("Mới", "rag_B", "goc_da_sua"), ("Mới", "rag_A", "goc_da_sua"),
                   ("Mới", "hoi_thang", "goc_da_sua"), ("Cũ", "hoi_thang", "goc_da_sua"), ("Mới", "dung_khoan", "goc_da_sua"),
                   ("Mới", "hoi_thang", "goc_on_dinh"), ("Mới", "rag_A", "goc_on_dinh"), ("Mới", "rag_B", "goc_on_dinh"), ("Mới", "dung_khoan", "goc_on_dinh"),
                   ("Cũ", "rag_B", "viet_lai_da_sua"), ("Cũ", "rag_A", "viet_lai_da_sua")]
        for _ in range(NBOOT):
            pop = {}
            for g in GROUPS:
                keys = list(CL[g])
                pop[g] = [i for k in (rng.choice(keys) for _ in keys) for i in CL[g][k]]
            Hb = [h for s, items in by_s.items() for h in (rng.choice(items) for _ in items)]
            e = estimate(ML, Hb, None, pop)
            mb = machine_rates(ML, pop)
            for lab, c, g in TARGETS:
                stats[("e", lab, c, g)].append(e[("gộp", c, g)][lab])
            for g in ("goc_da_sua", "viet_lai_da_sua"):
                stats[("gap_e", g)].append(e[("gộp", "rag_B", g)]["Cũ"] - e[("gộp", "rag_A", g)]["Cũ"])
                stats[("gap_m", g)].append(mb[("gộp", "rag_B", g)]["Cũ"] - mb[("gộp", "rag_A", g)]["Cũ"])
            stats[("gapnew_e",)].append(e[("gộp", "rag_A", "goc_da_sua")]["Mới"] - e[("gộp", "rag_B", "goc_da_sua")]["Mới"])
        say("== Khoảng tin cậy 95% (bootstrap cụm khoản + mẫu người trong tầng), gộp 5 mô hình, hiệu chỉnh")
        for lab, c, g in TARGETS:
            lo, hi = ci(stats[("e", lab, c, g)])
            say(f"   {g:<16} {c:<10} {lab:<4} {100 * est[('gộp', c, g)][lab]:5.1f} [{100 * lo:5.1f}; {100 * hi:5.1f}]")
        for g in ("goc_da_sua", "viet_lai_da_sua"):
            pe = est[("gộp", "rag_B", g)]["Cũ"] - est[("gộp", "rag_A", g)]["Cũ"]
            pm = mach[("gộp", "rag_B", g)]["Cũ"] - mach[("gộp", "rag_A", g)]["Cũ"]
            lo, hi = ci(stats[("gap_e", g)])
            lo2, hi2 = ci(stats[("gap_m", g)])
            say(f"   CHÊNH Cũ rag_B−rag_A {g}: hiệu chỉnh {100 * pe:+.1f} [{100 * lo:+.1f}; {100 * hi:+.1f}] | máy {100 * pm:+.1f} [{100 * lo2:+.1f}; {100 * hi2:+.1f}]")
        pe = est[("gộp", "rag_A", "goc_da_sua")]["Mới"] - est[("gộp", "rag_B", "goc_da_sua")]["Mới"]
        lo, hi = ci(stats[("gapnew_e",)])
        say(f"   CHÊNH Mới rag_A−rag_B goc_da_sua: hiệu chỉnh {100 * pe:+.1f} [{100 * lo:+.1f}; {100 * hi:+.1f}]")

if OUT:
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
