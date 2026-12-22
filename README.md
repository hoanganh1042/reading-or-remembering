# Reading or Remembering? Amended Vietnamese lending regulation QA benchmark

Clause-level question answering benchmark on two Vietnamese lending regulations, Circular 39/2016/TT-NHNN (lending by
credit institutions) and Circular 35/2025/TT-NHNN (special lending), built to separate answers that come from **reading**
the supplied text from answers that come from **remembering** an outdated version of the rule. Every question about an
amended clause carries both the current answer and the answer under the superseded wording, so an outdated answer can be
detected directly.

This package holds the frozen question set, both retrieval corpora, the precomputed retrieval results, all model answers,
the hand labels and the code that produces every number in the paper.

> Status: course project release (Group 6). The paper has not been published yet; see `CITATION.cff` to cite this repository.

## Contents at a glance

- **128 original questions** plus **50 paraphrases** of the amended-clause and trap questions (field `bo`: `goc` / `viet_lai`).
- **Corpus A** (778 passages): only the wording in force, plus distractor laws and circulars.
- **Corpus B** (942 passages): every version of every clause, each passage headed by its validity period.
- **Five open-weight models**, four main conditions, answers for all questions; a small intervention experiment on corpus B.
- **450 hand-labelled answers** (stratified sample) with a 120-answer recheck.

Reference date for "law in force": **01/11/2026**.

## Layout

The folders keep the project layout, so scripts take this folder as `<project root>`. Folder names are Vietnamese.

| Path | What it is |
|---|---|
| `02_Du_lieu/ban_chot_v1.0/cau_hoi_v1.0.json` | Question set v1.0 as frozen on 31/10/2026 (SHA-256 prefix `5a3d46c1a8ef0c1f`) |
| `02_Du_lieu/ban_chot_v1.0/cham_diem_v1.0.py` | Automatic grader v1.0, frozen with the questions |
| `02_Du_lieu/json/` | Clause-level version histories rebuilt from the official consolidated texts (`*_phien_ban.json`) |
| `02_Du_lieu/van_ban_goc/` | Source legal texts: consolidated PDFs (VBHN 86/2026, VBHN 42/2026), texts from vbpl.vn, distractor documents |
| `04_Thi_nghiem/goi_du_lieu/` | Exactly what the notebooks read: `cau_hoi.json` (v1.0 questions + paraphrases), `kho_A.jsonl`, `kho_B.jsonl`, `oracle.json` (gold clause text per question), `tim_tai_lieu.json` (top-5 passage ids per question, corpus and retriever), `cham_diem.py` |
| `04_Thi_nghiem/chinh/*.ipynb` | Experiment notebooks (outputs stripped): `buoc1` retrieval, `buoc2_<model>` main run, `buoc3_can_thiep_<model>` intervention |
| `04_Thi_nghiem/chinh/ket_qua/<model>.jsonl` | Main-run answers |
| `04_Thi_nghiem/chinh/ket_qua/<model>_can_thiep.jsonl` | Intervention answers |
| `04_Thi_nghiem/chinh/ket_qua/*_thong_tin_chay.jsonl` | Run records: model revision, hardware, library versions, decoding settings, wall time |
| `04_Thi_nghiem/chinh/ket_qua/khoa_cham_tay.csv` | Hand-label sample: which answer, stratum, sampling fraction, machine label |
| `04_Thi_nghiem/chinh/ket_qua/nhan_tay.csv` | Hand labels (graders coded A, B; C = rechecker) |
| `04_Thi_nghiem/chinh/*.txt`, `recall_tim_tai_lieu.csv` | Outputs of the analysis scripts, as reported in the paper |
| `03_Code/` | Scripts (see below) |

## Questions

Fields of `cau_hoi.json`: `ID`, `Nhóm` (clause group), `Loại câu` (question type), `Câu hỏi` (question),
`Đáp án hiện hành` (answer under the wording in force), `Đáp án cũ` (answer under the superseded wording, empty for
unamended clauses), `Căn cứ` (gold reference: `Đ2-K6` = Circular 39 Article 2 clause 6, `TT35:Đ23-K1` = Circular 35
Article 23 clause 1; several references separated by `;`), four grading-marker fields used by `cham_diem.py`,
`Nguồn` (drafting batch), `bo` (`goc` original / `viet_lai` paraphrase), `ID gốc` (original question of a paraphrase).

Clause groups of the 128 original questions:

| Group | Questions |
|---|---|
| Sửa 2023 | 10 |
| Sửa 2024 | 9 |
| Sửa sau 12/2025 | 16 |
| TT35 sửa 10/2025 | 13 |
| TT35 sửa 2026 | 2 |
| TT35 ổn định (từ 6/2024) | 7 |
| Ổn định (từ 2016) | 71 |

Question types:

| Type | Questions |
|---|---|
| Bẫy: không quy định | 3 |
| Bẫy: đã bãi bỏ | 5 |
| Ghép nhiều khoản | 2 |
| Tra cứu một khoản | 118 |

"Sửa ..." groups are amended clauses (44 questions); "Ổn định" groups are unchanged clauses; "Bẫy" questions ask about a
repealed provision or something the regulation does not cover. Questions were drafted with an LLM from the clause texts
and every one was reviewed by a team member against verbatim evidence in the cited clause (`kiem_tra_cau_hoi.py`);
a second reviewer independently checked 40 questions.

## Conditions and models

| Condition | What the model gets |
|---|---|
| `hoi_thang` | Question only (closed book) |
| `rag_A` | Top-5 passages from corpus A (law in force only) |
| `rag_B` | Top-5 passages from corpus B (all versions, each with its validity period) |
| `dung_khoan` | The gold clause text (oracle) |
| `rag_B_lai` | Intervention run: plain `rag_B` rerun in the same session (control) |
| `rag_B_nhan` | Intervention: each corpus-B passage carries an explicit status line (in force / expired on the reference date) |
| `rag_B_xep` | Intervention: the version in force is moved to the top |

Retrieval: BGE-M3 dense retrieval (main) and BM25 with pyvi word segmentation (robustness, two models). Retrieval
results are precomputed, so every model sees the same passages. Decoding: greedy, `max_new_tokens` 200, 4-bit NF4
quantisation (bitsandbytes), same prompt for all models.

| Key | Model | Revision | Hardware | Main answers | Intervention answers |
|---|---|---|---|---|---|
| `llama3` | [meta-llama/Meta-Llama-3-8B-Instruct](https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct) | `8afb486c1db24fe5011ec46dfbe5b5dccdb575c2` | colab | 712 | 156 |
| `qwen7b` | [Qwen/Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | `a09a35458c702b33eeacc393d103063234e8bc28` | colab | 968 | 156 |
| `llama31` | [meta-llama/Llama-3.1-8B-Instruct](https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct) | `0e9e39f249a16976918f6564b8830bc894c89659` | colab | 712 | 156 |
| `gemma12` | [google/gemma-3-12b-it](https://huggingface.co/google/gemma-3-12b-it) | `96b6f1eccf38110c56df3a15bffe176da04bfd80` | kaggle | 712 | 156 |
| `qwen32` | [Qwen/Qwen2.5-32B-Instruct](https://huggingface.co/Qwen/Qwen2.5-32B-Instruct) | `5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd` | kaggle | 968 | 156 |

## Labels

Machine labels come from `cham_diem.py` (v1.0, frozen) and `03_Code/cham_diem_v1_1.py` (v1.1: tone-mark and
spelled-number normalisation): **Mới** (matches the answer in force), **Cũ** (matches the superseded answer),
**Khác** (anything else). Only the answer part is graded; the "Căn cứ:" citation line is graded separately by
`chi_so_can_cu.py`.

Hand labels: 450 BGE-M3 / closed-book / oracle answers drawn without looking at the machine label, stratified by
question group × condition with equal numbers per model (sampling fractions in `khoa_cham_tay.csv`). Graders A and B
each labelled half, blind to model and condition; grader C rechecked 60 answers from each half. Grader B rechecked 51
of their own rows that had been flagged where they differed from the machine; `nhan_truoc_soat` keeps the labels from
before that recheck, which are the ones to use for agreement statistics. `can_cu` is the graders' judgement of the
citation (right document and article).

## Reproducing the numbers

Python 3.10+, `pip install -r 03_Code/requirements.txt` (plus `rank_bm25`, `pyvi`, `sentence-transformers` to rerun
retrieval). Run from this folder:

```
python3 -I 03_Code/phan_tich_so_bo.py 04_Thi_nghiem out.csv llama3,qwen7b,llama31,gemma12,qwen32
python3 -I 03_Code/hieu_chinh_nhan_tay.py .
python3 -I 03_Code/chi_so_can_cu.py .
python3 -I 03_Code/phan_tich_can_thiep.py .
```

Rerunning the models: open a notebook from `04_Thi_nghiem/chinh/` in Colab or Kaggle with `04_Thi_nghiem/goi_du_lieu`
attached; model revisions are pinned in the notebooks. Rebuilding the corpora from the source texts:
`parse_vbhn.py` → `build_versions.py` / `build_versions_tt35.py` → `build_goi_du_lieu.py`.

## Licence

- Data (questions, corpora, labels, answers): CC BY 4.0, see `LICENSE-DATA`. The legal texts themselves are official
  normative documents of Viet Nam, which are not subject to copyright (Law on Intellectual Property, Article 15).
- Code: MIT, see `LICENSE-CODE`.
- Model answers were generated with Meta Llama 3 and Llama 3.1 (Meta community licences), Gemma 3 (Gemma Terms of Use)
  and Qwen2.5-7B / 32B Instruct (Apache 2.0); reuse of the generated text should respect those terms.

## Limitations

One jurisdiction, two document families, one reference date; 44 amended-clause questions grouped in 37 clause clusters,
so confidence intervals are wide; intervention rates rely on machine labels (no hand labels for those conditions).
The benchmark is not legal advice and the answers in it must not be relied on as statements of current law.
