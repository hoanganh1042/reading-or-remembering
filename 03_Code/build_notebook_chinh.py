"""Write the two main-experiment notebooks.

usage: py -3 -I build_notebook_chinh.py <out_dir>

buoc1_tim_tai_lieu.ipynb  (Colab, GPU)  retrieves 5 passages per question from corpus A and B with BM25 and BGE-M3,
                                        saves them to goi_du_lieu/tim_tai_lieu.json and reports recall@5
buoc2_<model>.ipynb       (Colab or Kaggle)  one notebook per model, four conditions, resumable; grades with cham_diem.py
"""
import json
import os
import sys

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)


def notebook(cells, path):
    nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                       "language_info": {"name": "python"}, "accelerator": "GPU"},
          "nbformat": 4, "nbformat_minor": 5}
    json.dump(nb, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for c in cells:
        if c["cell_type"] == "code":
            compile("\n".join(ln for ln in c["source"].split("\n") if not ln.lstrip().startswith(("!", "%"))), path, "exec")
    print("saved", path)


def md(t):
    return {"cell_type": "markdown", "metadata": {}, "source": t.strip("\n")}


def code(t):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip("\n")}


FIND_DATA = r'''
import os, glob, json
IN_KAGGLE = bool(os.environ.get("KAGGLE_KERNEL_RUN_TYPE"))   # newer Colab images also have /kaggle/input, so test the Kaggle variable
if IN_KAGGLE:
    hits = glob.glob("/kaggle/input/**/cau_hoi.json", recursive=True)
    assert hits, "Chưa gắn bộ dữ liệu: bấm Add Input (bên phải) và chọn dataset gói dữ liệu đã tải lên"
    GOI = os.path.dirname(hits[0])
    OUT_DIR = "/kaggle/working/ket_qua"
    from kaggle_secrets import UserSecretsClient
    HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN")
else:
    from google.colab import drive, userdata
    drive.mount("/content/drive")
    BASE = "/content/drive/MyDrive/Học Máy/LLM Ngân Hàng"
    GOI = f"{BASE}/04_Thi_nghiem/goi_du_lieu"
    OUT_DIR = f"{BASE}/04_Thi_nghiem/chinh/ket_qua"
    HF_TOKEN = userdata.get("HF_TOKEN")
os.makedirs(OUT_DIR, exist_ok=True)
print("Dữ liệu:", GOI, "| Kết quả lưu vào:", OUT_DIR, "| HF_TOKEN:", "có" if HF_TOKEN else "CHƯA CÓ")
'''

# ---------------------------------------------------------------------------------------------------------------- 1
step1 = [
    md("""
# Bước 1. Tìm tài liệu cho từng câu hỏi

Notebook này cho máy tìm 5 đoạn luật liên quan nhất với mỗi câu hỏi, trong hai "thư viện":
- **Kho A**: luật hiện hành (Thông tư 39 và 35) cùng các văn bản gây nhiễu;
- **Kho B**: mọi phiên bản cũ và mới của từng khoản, có ghi thời gian hiệu lực.

Hai cách tìm: **BM25** (tìm theo từ khóa, cách đơn giản để so sánh) và **BGE-M3** (tìm theo nghĩa).
Kết quả lưu vào `goi_du_lieu/tim_tai_lieu.json` để bước 2 dùng, và in ra **tỉ lệ tìm đúng điều luật** (recall@5).

Cách chạy: Colab → Runtime → Change runtime type → **T4 GPU**, rồi **Runtime → Run all**. Mất khoảng 10–15 phút.
"""),
    code(r'''
!pip -q install rank_bm25 pyvi sentence-transformers
'''),
    code(FIND_DATA),
    code(r'''
import re
QS = json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8"))
KHO = {name: [json.loads(l) for l in open(f"{GOI}/{name}.jsonl", encoding="utf-8")] for name in ("kho_A", "kho_B")}
print(len(QS), "câu hỏi;", {k: len(v) for k, v in KHO.items()}, "đoạn")
'''),
    code(r'''
from rank_bm25 import BM25Okapi
try:
    from pyvi import ViTokenizer
    def toks(t):
        return ViTokenizer.tokenize(t.lower()).split()
except Exception:
    def toks(t):
        return re.findall(r"\w+", t.lower())

K = 5
RESULT = {name: {} for name in KHO}
for name, chunks in KHO.items():
    bm = BM25Okapi([toks(c["text"]) for c in chunks])
    RESULT[name]["bm25"] = {}
    for q in QS:
        scores = bm.get_scores(toks(q["Câu hỏi"]))
        top = sorted(range(len(chunks)), key=lambda i: -scores[i])[:K]
        RESULT[name]["bm25"][q["ID"]] = [chunks[i]["id"] for i in top]
print("BM25 xong")
'''),
    code(r'''
import torch
from sentence_transformers import SentenceTransformer
emb = SentenceTransformer("BAAI/bge-m3", device="cuda" if torch.cuda.is_available() else "cpu")
emb.max_seq_length = 512
qv = emb.encode([q["Câu hỏi"] for q in QS], normalize_embeddings=True, batch_size=32, convert_to_tensor=True)
for name, chunks in KHO.items():
    cv = emb.encode([c["text"] for c in chunks], normalize_embeddings=True, batch_size=16, convert_to_tensor=True, show_progress_bar=True)
    top = torch.topk(qv @ cv.T, K, dim=1).indices.tolist()
    RESULT[name]["bge"] = {q["ID"]: [chunks[i]["id"] for i in row] for q, row in zip(QS, top)}
json.dump(RESULT, open(f"{GOI}/tim_tai_lieu.json", "w", encoding="utf-8"), ensure_ascii=False)
print("Đã lưu", f"{GOI}/tim_tai_lieu.json")
'''),
    md("""
## Tỉ lệ tìm đúng điều luật (recall@5)

Một câu được tính là "tìm đúng" khi trong 5 đoạn tìm được có khoản luật ghi ở cột Căn cứ.
Với kho B tính hai cách: lấy được **bản hiện hành** của khoản đó, và lấy được **bất kỳ bản nào** của khoản đó.
Câu hỏi về điều đã bị bãi bỏ không có đoạn đúng trong kho A nên không tính.
"""),
    code(r'''
import pandas as pd
current = {c["id"].split("@")[0]: c["id"] for c in KHO["kho_B"] if "đến nay" in c["text"]}
ids = {name: {c["id"] for c in chunks} for name, chunks in KHO.items()}
rows = []
for q in [q for q in QS if q["bo"] == "goc"]:
    gold = [g.strip() for g in str(q["Căn cứ"]).split(";") if g.strip()]
    for name in KHO:
        for ret in ("bm25", "bge"):
            top = RESULT[name][ret][q["ID"]]
            if name == "kho_A":
                usable = [g for g in gold if g in ids["kho_A"]]
                if usable:
                    rows.append([q["Nhóm"], name, ret, "khoản đúng", any(g in top for g in usable)])
            else:
                rows.append([q["Nhóm"], name, ret, "bản bất kỳ", any(t.split("@")[0] in gold for t in top)])
                cur = [current[g] for g in gold if g in current]
                if cur:
                    rows.append([q["Nhóm"], name, ret, "bản hiện hành", any(c in top for c in cur)])
df = pd.DataFrame(rows, columns=["Nhóm", "Kho", "Cách tìm", "Tính", "Tìm đúng"])
tong = (df.groupby(["Kho", "Tính", "Cách tìm"])["Tìm đúng"].mean() * 100).round(1).unstack()
display(tong)
display((df.groupby(["Nhóm", "Kho", "Cách tìm"])["Tìm đúng"].mean() * 100).round(0).unstack())
out = f"{OUT_DIR}/../recall_tim_tai_lieu.csv"
tong.to_csv(out)
print("Đã lưu bảng tỉ lệ vào", out)
'''),
]
notebook(step1, os.path.join(OUT, "buoc1_tim_tai_lieu.ipynb"))

# ---------------------------------------------------------------------------------------------------------------- 2
step2 = [
    md("""
# Bước 2. Cho AI __MODEL__ trả lời bộ câu hỏi

Notebook này chỉ chạy **AI `__MODEL__`**. Mỗi AI có một notebook riêng, không cần sửa ô Cài đặt (trừ `CHAY_THU`).

**Trên Colab** (4 AI nhỏ): Runtime → Change runtime type → **T4 GPU**; Secrets (biểu tượng chìa khóa) có `HF_TOKEN`; rồi Run all.

**Trên Kaggle** (AI lớn `qwen32`): Settings → Accelerator **GPU T4 x2**, Internet **On**; Add-ons → Secrets bật `HF_TOKEN`;
bấm **Add Input** và chọn dataset gói dữ liệu (thư mục `04_Thi_nghiem/goi_du_lieu` đã tải lên Kaggle); rồi Run all.
Chạy xong: tải file trong thư mục `ket_qua` ở mục Output về, chép vào `04_Thi_nghiem/chinh/ket_qua` trên Drive.

Notebook **tự chạy tiếp** từ chỗ dừng: nếu bị ngắt giữa chừng, chỉ cần chạy lại, các câu đã trả lời được giữ nguyên.
"""),
    code(r'''
# ===== CÀI ĐẶT =====
MODEL = "__MODEL__"       # mỗi AI có một notebook riêng; không cần sửa dòng này
CHAY_THU = 10             # số câu chạy thử; đặt None để chạy hết
BO = ["goc"]              # bộ câu: "goc" (128 câu); thêm "viet_lai" khi chạy câu hỏi viết lại
DIEU_KIEN = ["hoi_thang", "rag_A", "rag_B", "dung_khoan"]
CACH_TIM = "bge"          # bộ tìm dùng cho rag_A, rag_B ("bge" hoặc "bm25")
NGAY_QUY_DINH = "01/11/2026"   # mốc "quy định đang có hiệu lực", giữ nguyên cho mọi lần chạy
MAX_NEW_TOKENS = 200

MODELS = {
    "qwen7b": "Qwen/Qwen2.5-7B-Instruct",
    "llama31": "meta-llama/Llama-3.1-8B-Instruct",
    "gemma12": "google/gemma-3-12b-it",
    "llama3": "meta-llama/Meta-Llama-3-8B-Instruct",
    "qwen32": "Qwen/Qwen2.5-32B-Instruct",
}
# answers per GPU pass; RAG prompts with distractor passages are long, and Gemma 3's large vocabulary needs more memory
BATCH = {"qwen32": 2, "gemma12": 2}.get(MODEL, 4)
import os
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"   # less fragmentation on the 15 GB T4
'''),
    code(FIND_DATA),
    code(r'''
import importlib, subprocess, sys
if importlib.util.find_spec("bitsandbytes") is None:
    subprocess.run([sys.executable, "-m", "pip", "-q", "install", "bitsandbytes"], check=True)
import torch, transformers, bitsandbytes
print("torch", torch.__version__, "| transformers", transformers.__version__, "| GPU:", [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())])
'''),
    code(r'''
QS = [q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8")) if q["bo"] in BO]
ORACLE = json.load(open(f"{GOI}/oracle.json", encoding="utf-8"))
TEXT = {}
for name in ("kho_A", "kho_B"):
    TEXT[name] = {c["id"]: c["text"] for c in map(json.loads, open(f"{GOI}/{name}.jsonl", encoding="utf-8"))}
try:
    TIM = json.load(open(f"{GOI}/tim_tai_lieu.json", encoding="utf-8"))
except FileNotFoundError:
    TIM = None
    DIEU_KIEN = [d for d in DIEU_KIEN if not d.startswith("rag")]
    print("Chưa có tim_tai_lieu.json (chạy bước 1 trước): tạm bỏ hai điều kiện RAG")
if CHAY_THU:
    step = max(1, len(QS) // CHAY_THU)
    QS = QS[::step][:CHAY_THU]
print(len(QS), "câu ×", len(DIEU_KIEN), "điều kiện =", len(QS) * len(DIEU_KIEN), "câu trả lời")
'''),
    code(r'''
HEAD = ("Trả lời câu hỏi về quy định của Việt Nam về cho vay của tổ chức tín dụng, kể cả cho vay đặc biệt. "
        f"Trả lời theo quy định đang có hiệu lực tại ngày {NGAY_QUY_DINH}.\n"
        "Yêu cầu: (1) đáp án ngắn trong một câu; (2) dòng tiếp theo bắt đầu bằng \"Căn cứ:\" và nêu văn bản, điều, khoản.\n")

def prompt(q, cond):
    if cond == "hoi_thang":
        docs = ""
    elif cond == "dung_khoan":
        docs = "\nTài liệu tham khảo:\n" + ORACLE[q["ID"]] + "\n"
    else:
        kho = "kho_A" if cond == "rag_A" else "kho_B"
        ids = TIM[kho][CACH_TIM][q["ID"]]
        docs = "\nTài liệu tham khảo:\n" + "\n".join(f"[{i + 1}] {TEXT[kho][x]}" for i, x in enumerate(ids)) + "\n"
    return HEAD + docs + "\nCâu hỏi: " + q["Câu hỏi"]

print(prompt(QS[0], "rag_A" if TIM else "dung_khoan")[:1500])
'''),
    code(r'''
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
REPO = MODELS[MODEL]
# Gemma 3 overflows in float16 and then emits only padding (empty answers), so it computes in bfloat16
DTYPE = torch.bfloat16 if MODEL == "gemma12" else torch.float16
bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=DTYPE, bnb_4bit_use_double_quant=True)
tok = AutoTokenizer.from_pretrained(REPO, token=HF_TOKEN)
tok.padding_side = "left"
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
dtype_key = "dtype" if (major, minor) >= (4, 56) else "torch_dtype"   # the argument was renamed in 4.56
kw = {"quantization_config": bnb, "device_map": "auto", dtype_key: DTYPE, "token": HF_TOKEN, "low_cpu_mem_usage": True}
try:
    model = AutoModelForCausalLM.from_pretrained(REPO, **kw)
except (ValueError, KeyError):
    from transformers import AutoModelForImageTextToText   # Gemma 3 12B ships as an image-text model
    model = AutoModelForImageTextToText.from_pretrained(REPO, **kw)
model.eval()
# the exact model snapshot, so the run can be repeated with from_pretrained(REPO, revision=REV)
REV = getattr(model.config, "_commit_hash", None)
if not REV:
    from huggingface_hub import HfApi
    REV = HfApi().model_info(REPO, token=HF_TOKEN).sha
print("Đã nạp", REPO, "| bản", REV)
'''),
    code(r'''
import time, datetime
if "model" not in globals():
    raise RuntimeError("Chưa nạp mô hình (ô phía trên chưa chạy xong). Bấm Runtime → Run all và đợi dòng \"Đã nạp ...\". "
                       "Nếu Colab báo session crashed thì chụp màn hình gửi người viết notebook.")
OUT_FILE = f"{OUT_DIR}/{MODEL}.jsonl"
# an answer is identified by condition, retriever (RAG only) and question, so a BM25 rerun does not skip the BGE answers' questions
def ret(c):
    return CACH_TIM if c.startswith("rag") else None
done = set()
if os.path.exists(OUT_FILE):
    for line in open(OUT_FILE, encoding="utf-8"):
        r = json.loads(line)
        done.add((r["condition"], r.get("retriever"), r["id"]))
print("Đã có sẵn", len(done), "câu trả lời; chạy tiếp phần còn lại")

todo = [(c, q) for c in DIEU_KIEN for q in QS if (c, ret(c), q["ID"]) not in done]

# one line per session: everything needed to repeat this run (model snapshot, library versions, settings, data hashes)
import hashlib, platform
def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16] if os.path.exists(path) else None
if todo:
    info = {"model": MODEL, "repo": REPO, "revision": REV, "bat_dau": datetime.datetime.now().isoformat(timespec="seconds"),
            "may": "kaggle" if IN_KAGGLE else "colab", "gpu": [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
            "python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__,
            "bitsandbytes": bitsandbytes.__version__, "dtype": str(DTYPE), "quant": "nf4, double quant", "batch": BATCH,
            "max_new_tokens": MAX_NEW_TOKENS, "greedy": True, "cach_tim": CACH_TIM, "ngay_quy_dinh": NGAY_QUY_DINH,
            "bo": BO, "dieu_kien": DIEU_KIEN, "chay_thu": CHAY_THU, "so_cau_can_chay": len(todo),
            "sha256": {f: sha(f"{GOI}/{f}") for f in ("cau_hoi.json", "oracle.json", "tim_tai_lieu.json", "kho_A.jsonl", "kho_B.jsonl", "cham_diem.py")}}
    with open(f"{OUT_DIR}/{MODEL}_thong_tin_chay.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(info, ensure_ascii=False) + "\n")
    print("Đã ghi thông tin lần chạy vào", f"{MODEL}_thong_tin_chay.jsonl")

def generate(batch):
    texts = [tok.apply_chat_template([{"role": "user", "content": prompt(q, c)}], tokenize=False, add_generation_prompt=True) for c, q in batch]
    enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=MAX_NEW_TOKENS, do_sample=False, pad_token_id=tok.pad_token_id)
    return out[:, enc["input_ids"].shape[1]:]

t0, n = time.time(), 0
with open(OUT_FILE, "a", encoding="utf-8") as f:
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            gen = list(generate(batch))
        except torch.cuda.OutOfMemoryError:   # a batch of very long prompts: answer them one at a time
            torch.cuda.empty_cache()
            gen = [generate([item])[0] for item in batch]
        empty = 0
        for (c, q), g in zip(batch, gen):
            ans = tok.decode(g, skip_special_tokens=True).strip()
            if not ans:   # not saved, so a rerun retries it
                empty += 1
                continue
            f.write(json.dumps({"model": MODEL, "repo": REPO, "revision": REV, "condition": c, "retriever": ret(c),
                                "id": q["ID"], "bo": q["bo"], "answer": ans, "n_tokens": int((g != tok.pad_token_id).sum()),
                                "ngay_quy_dinh": NGAY_QUY_DINH, "ngay_chay": datetime.date.today().isoformat()}, ensure_ascii=False) + "\n")
        f.flush()
        assert empty < len(batch), "Mô hình trả lời toàn chuỗi rỗng: dừng lại, chụp màn hình gửi người viết notebook"
        n += len(batch)
        per = (time.time() - t0) / n
        # a full line every 40 answers: a Kaggle background run's log only shows lines that end in a newline
        print(f"{n}/{len(todo)} câu, {per:.1f} giây/câu, còn khoảng {per * (len(todo) - n) / 60:.0f} phút",
              end="\n" if n % 40 < BATCH else "\r", flush=True)
print("\nXong.")
'''),
    md("""
## Chấm tự động và xem nhanh

Nhãn máy: **Mới** (đúng luật hiện hành), **Cũ** (theo luật cũ), **Khác** (sai kiểu khác). Đây là nhãn tạm; nhóm sẽ chấm tay một phần để kiểm tra.
"""),
    code(r'''
import pandas as pd
sys.path.insert(0, GOI)
from cham_diem import grade
by_id = {q["ID"]: q for q in json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8"))}
res = pd.DataFrame([json.loads(l) for l in open(OUT_FILE, encoding="utf-8")])
res["nhan_may"] = [grade(a, by_id[i]) for a, i in zip(res["answer"], res["id"])]
res["nhom"] = res["id"].map(lambda i: by_id[i]["Nhóm"])
# RAG answers from BGE-M3 and BM25 are counted separately, e.g. rag_A_bge and rag_A_bm25
res["cach_hoi"] = [c if r is None or pd.isna(r) else f"{c}_{r}" for c, r in zip(res["condition"], res["retriever"])]
display(pd.crosstab([res["bo"], res["cach_hoi"]], res["nhan_may"]))
display(res[["cach_hoi", "id", "answer", "nhan_may"]].head(12))
if CHAY_THU:
    per = (time.time() - t0) / max(n, 1)
    print(f"Ước tính chạy hết 128 câu × {len(DIEU_KIEN)} điều kiện: khoảng {per * 128 * len(DIEU_KIEN) / 3600:.1f} giờ")
res.to_csv(f"{OUT_DIR}/{MODEL}_cham_may.csv", index=False, encoding="utf-8-sig")
'''),
]
for name in ("qwen7b", "llama31", "gemma12", "llama3", "qwen32"):
    cells = json.loads(json.dumps(step2).replace("__MODEL__", name))
    notebook(cells, os.path.join(OUT, "buoc2_%s.ipynb" % name))
