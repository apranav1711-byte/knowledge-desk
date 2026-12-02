# Real-document evaluation kit

Goal: test Knowledge Desk on **real** policy documents with questions written by **people**, so the paper no longer rests only on
a synthetic benchmark. Budget about 1-2 weeks for a team of four. When the folders below are filled, one command produces
paper-ready numbers.

## 1. Collect documents (2 people, about 2 days)

Use documents that are **public and openly licensed**, so they can be shared with reviewers:

| Source | Why | Licence (check and record it) |
| --- | --- | --- |
| **GitLab Handbook** (handbook.gitlab.com): people policies, spending company money, travel, security, leave, code of conduct | Real company policies, very large | CC BY-SA 4.0 (stated on its "Handbook Usage" page) |
| Indian government service rules (e.g. leave, travel allowance, conduct rules) on official ministry sites | Real policies in Indian context, many numbers | Check each site's terms |
| University policies (HR, IT acceptable use, travel), including RVCE's own if public | Realistic, mixed formats | Check each site's terms |

Aim for **40-80 documents** and a **mix of formats**: save some pages as PDF ("Print > Save as PDF"), some as Word (.docx), keep
some as HTML/Markdown. Do not use anything confidential, internal or personal.

Put files in `docs/` and add one row per file to `manifest.csv` (see `manifest_template.csv`):

- `file`: file name inside `docs/`
- `classification`: one of `Public`, `General_Internal`, `Management`, `HR_Confidential`, `Restricted`. Real public documents have no
  real access level, so **assign plausible ones** (e.g. salary or disciplinary policy = HR_Confidential, purchasing and budgets =
  Management, acquisitions/board/legal strategy = Restricted, everything else General_Internal or Public). Aim for at least 15% of
  documents in each restricted level. Write a one-line reason in `rationale`.
- `source_url`, `license`, `retrieved_on`: so the paper can cite where everything came from.

## 2. Write questions (2 people, about 3-4 days)

Copy `questions_template.csv` to `questions.csv`. Target **300+ questions**:

- **About 70% answerable**: the answer is stated in one document.
  - `answer_span`: copy the **exact** sentence (or table row) that answers it, verbatim from the document, at least 20 characters.
  - `answer_key`: the short fact itself (`24 days`, `INR 8,500`, `two weeks`), used to score the LLM.
  - `style`: `keyword` if the question reuses the document's words, `rephrased` if you deliberately use different words
    (e.g. "vacation" for "annual leave"). Aim for half and half.
- **About 30% unanswerable**: plausible questions the collection does NOT answer (`answerable` = `no`, spans empty). Make some
  of them close to real topics (e.g. ask about a benefit that is not offered) - those are the hard ones.
- Spread questions across documents and access levels. Include questions whose answer is only in HR_Confidential, Management or
  Restricted documents: they test access control.

**Rules that make the results credible**
1. Read the document, close it, then write the question in your own words. Do not copy sentences into questions.
2. Never write questions by looking at what Knowledge Desk returns.
3. Each question is **checked by a second person** (put their name in `checked_by`) who confirms the span really answers it.
4. Do not use an AI tool to write questions or answers - the point is human-written test data. (Say so in the paper.)

## 3. Check, then run

```powershell
cd paper\real_eval
..\..\backend\.venv\Scripts\python validate.py            # fix every ERROR before running
..\..\backend\.venv\Scripts\python run_real.py            # retrieval, access control, answer guards  (~10-20 min)
..\..\backend\.venv\Scripts\python run_real.py --llm      # also the LLM baseline (needs Ollama running)
```

`validate.py` parses every document with the real parsers and checks that each `answer_span` appears verbatim, that classifications
are valid, and that the question mix is balanced. `run_real.py` writes `results_real.json` with 95% confidence intervals, which
`paper/experiments/make_artifacts.py` can turn into tables.

## 4. Try the pipeline first

`pilot/` contains a tiny example (13 questions over the demo documents) so you can see the expected format and output:

```powershell
..\..\backend\.venv\Scripts\python validate.py --dir pilot
..\..\backend\.venv\Scripts\python run_real.py --dir pilot
```

The pilot uses the project's own demo documents and is **not** evidence for the paper.

## Who does what (suggested)

| Person | Task |
| --- | --- |
| A | Collect GitLab handbook pages, save in mixed formats, fill manifest |
| B | Collect government/university policies, fill manifest |
| C | Write questions for A's documents; check B's documents' questions |
| D | Write questions for B's documents; check C's questions |
