"""Write the notebooks of the small intervention experiment on corpus B (one per model).

usage: py -3 -I build_notebook_can_thiep.py <out_dir>

Same 5 passages that BGE-M3 found in corpus B for each question (goi_du_lieu/tim_tai_lieu.json), same prompt, model
snapshot, 4-bit settings and greedy decoding as the main run; only the way the passages are shown changes:
  rag_B_lai   control: plain rag_B again (same passages, same order, no tag), rerun in the same session so the
              baseline shares the library versions of the two interventions (Colab/Kaggle images drift)
  rag_B_nhan  every version of a TT39/TT35 clause gets an explicit status line: in force on the reference date, or
              no longer in force (with the last day it applied); distractor passages are left as they are
  rag_B_xep   the passages are reordered so the version in force comes first; nothing else changes
Questions: the 44 amended original questions and the 8 trap questions (52), so 156 answers per model.
Output: 04_Thi_nghiem/chinh/ket_qua/<model>_can_thiep.jsonl (the main result files are not touched).
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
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

LOAD_MODEL = r'''
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
REPO = MODELS[MODEL]
# Gemma 3 overflows in float16 and then emits only padding (empty answers), so it computes in bfloat16
DTYPE = torch.bfloat16 if MODEL == "gemma12" else torch.float16
bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=DTYPE, bnb_4bit_use_double_quant=True)
tok = AutoTokenizer.from_pretrained(REPO, revision=REV_PIN, token=HF_TOKEN)
tok.padding_side = "left"
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
dtype_key = "dtype" if (major, minor) >= (4, 56) else "torch_dtype"   # the argument was renamed in 4.56
kw = {"quantization_config": bnb, "device_map": "auto", dtype_key: DTYPE, "token": HF_TOKEN, "low_cpu_mem_usage": True}
try:
    model = AutoModelForCausalLM.from_pretrained(REPO, revision=REV_PIN, **kw)
except (ValueError, KeyError):
    from transformers import AutoModelForImageTextToText   # Gemma 3 12B ships as an image-text model
    model = AutoModelForImageTextToText.from_pretrained(REPO, revision=REV_PIN, **kw)
model.eval()
REV = REV_PIN   # the same snapshot as the main run
print("Đã nạp", REPO, "| bản", REV)
'''

GENERATE = r'''
def generate(batch):
    texts = [tok.apply_chat_template([{"role": "user", "content": prompt(q, c)}], tokenize=False, add_generation_prompt=True) for c, q in batch]
    enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=MAX_NEW_TOKENS, do_sample=False, pad_token_id=tok.pad_token_id)
    return out[:, enc["input_ids"].shape[1]:]

'''
cells = [
    md("""
# Bước 3. Thí nghiệm can thiệp nhỏ: AI __MODEL__

Dùng lại **đúng 5 đoạn** mà BGE-M3 đã tìm trong kho B (kho có mọi phiên bản), cùng câu lệnh, cùng bản AI như lần chạy chính.
Chỉ đổi **cách đưa tài liệu**:
- `rag_B_lai`: chạy lại đúng `rag_B` như lần chính (để đối chứng trong cùng phiên, cùng phiên bản thư viện);
- `rag_B_nhan`: mỗi phiên bản của Thông tư 39/35 có thêm một dòng ghi rõ **đang có hiệu lực** hay **đã hết hiệu lực**;
- `rag_B_xep`: giữ nguyên 5 đoạn, chỉ **xếp bản đang có hiệu lực lên đầu**.

52 câu (44 câu đã sửa và 8 câu bẫy) × 3 cách = **156 câu trả lời**. Kết quả lưu riêng vào `ket_qua/__MODEL___can_thiep.jsonl`.

**Colab** (llama3, qwen7b, llama31): Runtime → Change runtime type → **T4 GPU**; Secrets có `HF_TOKEN`; Run all.
**Kaggle** (gemma12, qwen32): GPU **T4 x2**, Internet **On**, Secrets bật `HF_TOKEN`, **Add Input** dataset gói dữ liệu như lần trước; Run all (hoặc Save Version).
Chạy xong trên Kaggle: tải 2 file `__MODEL___can_thiep*.jsonl` trong Output về và chép vào `04_Thi_nghiem/chinh/ket_qua` trên Drive (file mới, không ghép vào file cũ).

Bị ngắt giữa chừng thì chạy lại, các câu đã có được giữ nguyên.
"""),
    code(r'''
# ===== CÀI ĐẶT (không cần sửa) =====
MODEL = "__MODEL__"
REV_PIN = "__REV__"            # đúng bản AI đã dùng ở lần chạy chính
NGAY_QUY_DINH = "01/11/2026"
MAX_NEW_TOKENS = 200
DIEU_KIEN = ["rag_B_lai", "rag_B_nhan", "rag_B_xep"]
MODELS = {
    "qwen7b": "Qwen/Qwen2.5-7B-Instruct",
    "llama31": "meta-llama/Llama-3.1-8B-Instruct",
    "gemma12": "google/gemma-3-12b-it",
    "llama3": "meta-llama/Meta-Llama-3-8B-Instruct",
    "qwen32": "Qwen/Qwen2.5-32B-Instruct",
}
BATCH = {"qwen32": 2, "gemma12": 2}.get(MODEL, 4)
import os
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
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
import re, datetime
AMENDED = {"Sửa 2023", "Sửa 2024", "Sửa sau 12/2025", "TT35 sửa 10/2025", "TT35 sửa 2026"}
ALL = json.load(open(f"{GOI}/cau_hoi.json", encoding="utf-8"))
QS = [q for q in ALL if q["bo"] == "goc" and (q["Loại câu"].startswith("Bẫy") or q["Nhóm"] in AMENDED)]
assert len(QS) == 52, len(QS)
TEXT = {c["id"]: c["text"] for c in map(json.loads, open(f"{GOI}/kho_B.jsonl", encoding="utf-8"))}
TIM = json.load(open(f"{GOI}/tim_tai_lieu.json", encoding="utf-8"))["kho_B"]["bge"]
MOC = datetime.date(2026, 11, 1)
WINDOW = re.compile(r"hiệu lực từ (\d\d)/(\d\d)/(\d{4}) đến (nay|(\d\d)/(\d\d)/(\d{4}))")

def status(cid):
    """('hien_hanh' | 'het' | None, last day) read from the passage's own header; None for a distractor passage."""
    if cid.startswith("NHIEU"):
        return None, None
    m = WINDOW.search(TEXT[cid].split("]", 1)[0])
    start = datetime.date(int(m[3]), int(m[2]), int(m[1]))
    end = None if m[4] == "nay" else datetime.date(int(m[7]), int(m[6]), int(m[5]))
    if start <= MOC and (end is None or end >= MOC):
        return "hien_hanh", None
    return "het", m[4]

def passages(q, cond):
    ids = list(TIM[q["ID"]])
    if cond == "rag_B_xep":   # stable sort: versions in force first, the rest keep their order
        ids = sorted(ids, key=lambda c: status(c)[0] != "hien_hanh")
    out = []
    for i, c in enumerate(ids):
        st, last = status(c)
        tag = ""
        if cond == "rag_B_nhan" and st == "hien_hanh":
            tag = f"(TÌNH TRẠNG: đang có hiệu lực tại ngày {NGAY_QUY_DINH}) "
        elif cond == "rag_B_nhan" and st == "het":
            tag = f"(TÌNH TRẠNG: ĐÃ HẾT HIỆU LỰC, chỉ áp dụng đến ngày {last}; không áp dụng tại ngày {NGAY_QUY_DINH}) "
        out.append(f"[{i + 1}] {tag}{TEXT[c]}")
    return out

HEAD = ("Trả lời câu hỏi về quy định của Việt Nam về cho vay của tổ chức tín dụng, kể cả cho vay đặc biệt. "
        f"Trả lời theo quy định đang có hiệu lực tại ngày {NGAY_QUY_DINH}.\n"
        "Yêu cầu: (1) đáp án ngắn trong một câu; (2) dòng tiếp theo bắt đầu bằng \"Căn cứ:\" và nêu văn bản, điều, khoản.\n")

def prompt(q, cond):
    return HEAD + "\nTài liệu tham khảo:\n" + "\n".join(passages(q, cond)) + "\n" + "\nCâu hỏi: " + q["Câu hỏi"]

st = [status(c)[0] for q in QS for c in TIM[q["ID"]]]
print(len(QS), "câu; trong 5 đoạn của mỗi câu: hiện hành", st.count("hien_hanh"), "| hết hiệu lực", st.count("het"), "| văn bản khác", st.count(None))
print(prompt(QS[0], "rag_B_nhan")[:1800])
'''),
    code(LOAD_MODEL),
    code(r'''
import time, hashlib, platform
if "model" not in globals():
    raise RuntimeError("Chưa nạp mô hình. Bấm Runtime → Run all và đợi dòng \"Đã nạp ...\".")
OUT_FILE = f"{OUT_DIR}/{MODEL}_can_thiep.jsonl"
done = set()
if os.path.exists(OUT_FILE):
    done = {(r["condition"], r["id"]) for r in map(json.loads, open(OUT_FILE, encoding="utf-8"))}
todo = [(c, q) for c in DIEU_KIEN for q in QS if (c, q["ID"]) not in done]
print("Đã có", len(done), "| cần chạy", len(todo))
''' + GENERATE + r'''
def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]
t0, n = time.time(), 0
start = datetime.datetime.now().isoformat(timespec="seconds")
with open(OUT_FILE, "a", encoding="utf-8") as f:
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            gen = list(generate(batch))
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            gen = [generate([item])[0] for item in batch]
        empty = 0
        for (c, q), g in zip(batch, gen):
            ans = tok.decode(g, skip_special_tokens=True).strip()
            if not ans:
                empty += 1
                continue
            f.write(json.dumps({"model": MODEL, "repo": REPO, "revision": REV, "condition": c, "retriever": "bge", "id": q["ID"], "bo": q["bo"],
                                "answer": ans, "n_tokens": int((g != tok.pad_token_id).sum()), "ngay_quy_dinh": NGAY_QUY_DINH,
                                "ngay_chay": datetime.date.today().isoformat()}, ensure_ascii=False) + "\n")
        f.flush()
        assert empty < len(batch), "Mô hình trả lời toàn chuỗi rỗng: dừng lại, chụp màn hình gửi người viết notebook"
        n += len(batch)
        per = (time.time() - t0) / n
        print(f"{n}/{len(todo)} câu, {per:.1f} giây/câu, còn khoảng {per * (len(todo) - n) / 60:.0f} phút", end="\n" if n % 40 < BATCH else "\r", flush=True)
# one line per session, with the wall time, so the GPU cost can be reported
if todo:
    info = {"model": MODEL, "repo": REPO, "revision": REV, "bat_dau": start, "ket_thuc": datetime.datetime.now().isoformat(timespec="seconds"),
            "so_giay": round(time.time() - t0), "so_cau": n, "may": "kaggle" if IN_KAGGLE else "colab",
            "gpu": [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())], "python": platform.python_version(),
            "torch": torch.__version__, "transformers": transformers.__version__, "bitsandbytes": bitsandbytes.__version__, "dtype": str(DTYPE),
            "quant": "nf4, double quant", "batch": BATCH, "max_new_tokens": MAX_NEW_TOKENS, "greedy": True, "dieu_kien": DIEU_KIEN,
            "sha256": {x: sha(f"{GOI}/{x}") for x in ("cau_hoi.json", "tim_tai_lieu.json", "kho_B.jsonl")}}
    with open(f"{OUT_DIR}/{MODEL}_can_thiep_thong_tin_chay.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(info, ensure_ascii=False) + "\n")
print("\nXong.", n, "câu trong", round((time.time() - t0) / 60), "phút")
'''),
    code(r'''
import pandas as pd
sys.path.insert(0, GOI)
from cham_diem import grade
by_id = {q["ID"]: q for q in QS}
res = pd.DataFrame([json.loads(l) for l in open(OUT_FILE, encoding="utf-8")])
res["nhan_may"] = [grade(a, by_id[i]) for a, i in zip(res["answer"], res["id"])]
res["loai"] = res["id"].map(lambda i: "bẫy" if by_id[i]["Loại câu"].startswith("Bẫy") else "đã sửa")
display(pd.crosstab([res["loai"], res["condition"]], res["nhan_may"]))
print("Đủ:", len(res), "/ 156")
'''),
]
REV = {"llama3": "8afb486c1db24fe5011ec46dfbe5b5dccdb575c2", "qwen7b": "a09a35458c702b33eeacc393d103063234e8bc28",
       "llama31": "0e9e39f249a16976918f6564b8830bc894c89659", "qwen32": "5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd",
       "gemma12": "96b6f1eccf38110c56df3a15bffe176da04bfd80"}   # from <model>_thong_tin_chay.jsonl of the main run
for name, rev in REV.items():
    c = json.loads(json.dumps(cells).replace("__MODEL__", name).replace("__REV__", rev))
    notebook(c, os.path.join(OUT, "buoc3_can_thiep_%s.ipynb" % name))
