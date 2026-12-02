# Research paper: Knowledge Desk

`main.tex` is an IEEE journal-format paper (IEEEtran). `main.pdf` is the compiled version.

Every number, table and figure in the paper is generated from raw experiment output; none is typed by hand.

| Folder | Contents |
| --- | --- |
| `experiments/corpus.py` | Deterministic synthetic enterprise corpus and labelled question generator |
| `experiments/run_experiments.py` | Retrieval ablation, access control, answer guard, faithfulness, audit, scaling (writes `results.json`) |
| `experiments/run_guard.py` | Entity-span guard experiment (writes `results_guard.json`) |
| `experiments/run_formats.py` | Eight-format parsing robustness (writes `results_formats.json`) |
| `experiments/run_llm.py` | Generative RAG baseline with a local LLM via Ollama: no access control, prompt-level control, role pre-filtering (writes `results_llm.json`) |
| `experiments/fix_llm_extractive_leak.py` | Exact (sentence-level) leak check for the extractive row of the LLM study, on the same sampled pairs |
| `experiments/corpus_heldout.py`, `run_heldout.py` | Held-out corpus and guard generalisation test (writes `results_heldout.json`) |
| `experiments/run_stats.py` | Paired McNemar tests with Holm correction and bootstrap CIs (writes `results_stats.json`) |
| `experiments/run_ablation.py` | RRF constant, candidate depth and title/section prefix ablations (writes `results_ablation.json`) |
| `experiments/run_scaling.py` | Re-runs only the latency experiment on an idle machine |
| `experiments/check_macros.py` | Lists any number macro used in `main.tex` that is not generated |
| `experiments/make_artifacts.py` | Results to `tables/*.tex`, `figures/*.pdf` and `tables/numbers.tex` (macros used in the text) |
| `refs/verify_refs.py` | Looks every reference up in arXiv / Crossref and writes `refs.bib` only from the retrieved metadata |

## Reproduce

```powershell
cd backend
.venv\Scripts\python -m pip install matplotlib
cd ..\paper\experiments
..\..\backend\.venv\Scripts\python run_experiments.py        # about 30 min
..\..\backend\.venv\Scripts\python run_guard.py              # about 20 min
..\..\backend\.venv\Scripts\python run_formats.py            # about 2 min
..\..\backend\.venv\Scripts\python run_llm.py                # needs Ollama + qwen2.5-coder:7b; about 30 min on a 6 GB GPU
..\..\backend\.venv\Scripts\python fix_llm_extractive_leak.py
..\..\backend\.venv\Scripts\python run_heldout.py            # about 25 min
..\..\backend\.venv\Scripts\python run_stats.py              # about 60 min
..\..\backend\.venv\Scripts\python run_ablation.py           # about 30 min
..\..\backend\.venv\Scripts\python run_scaling.py            # run with nothing else busy (measures latency)
..\..\backend\.venv\Scripts\python make_artifacts.py
cd ..
tectonic main.tex                                           # or upload paper/ to Overleaf
```

## Before submitting
- Fill the author names, department and contact in `main.tex` (placeholders are in square brackets).
- Acknowledgements: mention the industry contact only in wording that person has approved.
- Make the GitHub repository public (or change the Availability section) and add a licence.
- The benchmark is synthetic; see the Discussion and Limitations section before claiming more than it supports.
- The Acknowledgment includes an AI-assistance disclosure; adapt it to the target venue's policy, do not remove it.
