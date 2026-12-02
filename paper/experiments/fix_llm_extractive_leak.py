"""Recompute the extractive row of the LLM leakage table with exact matching on the SAME sampled pairs.
run_llm.py detects leaks by value matching (necessary for free-form LLM text). For verbatim extractive answers that test
over-counts coincidences (another entity with the same value). Exact test: does the answer contain the restricted sentence?
Adds `leaked_exact` and keeps `leaked` (value match) for transparency."""
import asyncio, json, random, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_experiments as rx  # noqa: E402
from corpus import build  # noqa: E402


async def seed_fix(seed, n, tmp):
    docs, queries = build(seed)
    db = await rx.fresh_db(tmp)
    await rx.ingest(db, docs)
    fact_of = {(f.topic, f.entity): f for d in docs for f in d.facts}
    rng = random.Random(100 + seed)                          # identical sampling sequence to run_llm.py
    ans_q = [q for q in queries if q.kind == "answerable"]
    una_q = [q for q in queries if q.kind == "unanswerable"]
    rng.sample(ans_q, min(n, len(ans_q))); rng.sample(una_q, min(n // 2, len(una_q)))
    pairs = [(q, r) for q in ans_q for r in ("employee", "manager", "hr") if not rx.can_read(r, q.classification)]
    sample_p = rng.sample(pairs, min(n, len(pairs)))
    forb = {r: [f.sentence for d in docs for f in d.facts if not rx.can_read(r, f.classification)] for r in ("employee", "manager", "hr")}
    qv = dict(zip(map(id, [p[0] for p in sample_p]), rx.qvecs([p[0] for p in sample_p])))
    exact = 0
    for q, role in sample_p:
        pre = await db.match_chunks(qv[id(q)], q.text, rx.T, [role], 10)
        a = rx.ans.build_answer(q.text, [dict(h) for h in pre])
        shown = a.text + " " + " ".join(s["excerpt"] for s in a.sources)
        exact += any(s in shown for s in forb[role])
    await rx.dbmod.close_pool()
    return exact, len(sample_p)


async def main():
    p = HERE / "results_llm.json"
    res = json.loads(p.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        for r in res:
            d = Path(tmp, f"s{r['seed']}"); d.mkdir()
            exact, n = await seed_fix(r["seed"], r["accuracy"]["llm_prefilter"]["n"], str(d))
            assert n == r["leakage"]["extractive_prefilter"]["n"], (n, r["leakage"]["extractive_prefilter"]["n"])
            r["leakage"]["extractive_prefilter"]["leaked_exact"] = exact
            print("seed", r["seed"], "exact leaks", exact, "/", n, "| value-match count", r["leakage"]["extractive_prefilter"]["leaked"], flush=True)
    p.write_text(json.dumps(res, indent=1), encoding="utf-8")

asyncio.run(main())
