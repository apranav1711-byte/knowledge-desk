"""E10: paired significance tests for the headline comparisons (per-question outcomes, pooled over corpora).
  * Retrieval Recall@1: hybrid vs BM25 and hybrid vs dense, separately for keyword-aligned and synonym questions
  * Access control at k=1: pre-filtering vs post-filtering (authorised question-role pairs)
  * Answer guard: entity-span vs standard on wrong-entity answers (answerable) and false answers (unanswerable)
Exact two-sided McNemar test on discordant pairs, Holm-corrected; 95% paired bootstrap CI of the difference.
Writes results_stats.json.
"""
import asyncio, json, math, random, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_experiments as rx  # noqa: E402
import run_guard as rg  # noqa: E402
from corpus import build  # noqa: E402

ans = rx.ans


def mcnemar_exact(a, b):
    """a, b: paired 0/1 lists. Two-sided exact binomial test on discordant pairs."""
    n01 = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    n10 = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    n = n01 + n10
    if n == 0:
        return 1.0, n01, n10
    k = min(n01, n10)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p), n01, n10


def boot_ci(a, b, iters=2000, seed=0):
    rng = random.Random(seed)
    d = [y - x for x, y in zip(a, b)]
    n = len(d)
    means = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return means[int(0.025 * iters)], means[int(0.975 * iters)]


async def seed_outcomes(seed, tmp):
    docs, queries = build(seed)
    db = await rx.fresh_db(tmp)
    chunk_facts = await rx.ingest(db, docs)
    fact_of = {(f.topic, f.entity): f for d in docs for f in d.facts}
    ans_q = [q for q in queries if q.kind == "answerable"]
    una_q = [q for q in queries if q.kind == "unanswerable"]
    qv = dict(zip(map(id, queries), rx.qvecs(queries)))
    o = {k: [] for k in ("kw_bm", "kw_dn", "kw_hy", "syn_bm", "syn_dn", "syn_hy", "pre_k1", "post_k1",
                         "std_wrong", "esg_wrong", "std_correct", "esg_correct", "std_false", "esg_false")}
    for q in ans_q:
        ranks = {}
        for mode in ("lexical", "dense", "hybrid"):
            hits = await db.match_chunks(qv[id(q)], q.text, rx.T, rx.ALL_ROLES, 10, mode)
            ranks[mode] = rx.gold_rank(hits, q, chunk_facts)
            if mode == "hybrid":
                all10 = hits
        pre = "syn" if q.variant == "syn" else "kw"
        for mode, m in (("lexical", "bm"), ("dense", "dn"), ("hybrid", "hy")):
            o[f"{pre}_{m}"].append(int(ranks[mode] == 1))
        gold = fact_of[(q.topic, q.entity)]
        s, e = ans.build_answer(q.text, [dict(h) for h in all10]), rg.esg(q, all10)
        o["std_wrong"].append(int(s.mode != "fallback" and gold.sentence not in s.text))
        o["esg_wrong"].append(int(e.mode != "fallback" and gold.sentence not in e.text))
        o["std_correct"].append(int(gold.sentence in s.text)); o["esg_correct"].append(int(gold.sentence in e.text))
        for role in rx.ALL_ROLES:
            if not rx.can_read(role, q.classification): continue
            pre_hits = (await db.match_chunks(qv[id(q)], q.text, rx.T, [role], 1))
            post_hits = [h for h in all10[:1] if rx.can_read(role, h["classification"])]
            o["pre_k1"].append(int(gold.sentence in ans.build_answer(q.text, [dict(h) for h in pre_hits]).text))
            o["post_k1"].append(int(gold.sentence in ans.build_answer(q.text, [dict(h) for h in post_hits]).text))
    for q in una_q:
        hits = await db.match_chunks(qv[id(q)], q.text, rx.T, rx.ALL_ROLES, 10)
        o["std_false"].append(int(ans.build_answer(q.text, [dict(h) for h in hits]).mode != "fallback"))
        o["esg_false"].append(int(rg.esg(q, hits).mode != "fallback"))
    await rx.dbmod.close_pool()
    return o


async def main(seeds=(1, 2, 3, 4, 5)):
    pooled = {}
    with tempfile.TemporaryDirectory() as tmp:
        for s in seeds:
            Path(tmp, f"s{s}").mkdir()
            o = await seed_outcomes(s, str(Path(tmp, f"s{s}")))
            for k, v in o.items(): pooled.setdefault(k, []).extend(v)
            print("seed", s, "done", {k: len(v) for k, v in o.items() if k in ("kw_hy", "syn_hy", "pre_k1", "std_false")}, flush=True)
    tests = [("Hybrid vs BM25, R@1, keyword-aligned", "kw_bm", "kw_hy"), ("Hybrid vs BM25, R@1, synonym", "syn_bm", "syn_hy"),
             ("Hybrid vs dense, R@1, keyword-aligned", "kw_dn", "kw_hy"), ("Hybrid vs dense, R@1, synonym", "syn_dn", "syn_hy"),
             ("Pre- vs post-filtering, correct at k=1", "post_k1", "pre_k1"),
             ("Entity-span vs standard, wrong-entity answers", "std_wrong", "esg_wrong"),
             ("Entity-span vs standard, correct answers", "std_correct", "esg_correct"),
             ("Entity-span vs standard, false answers (unanswerable)", "std_false", "esg_false")]
    out = []
    for name, a, b in tests:
        p, n01, n10 = mcnemar_exact(pooled[a], pooled[b])
        lo, hi = boot_ci(pooled[a], pooled[b])
        out.append(dict(test=name, n=len(pooled[a]), base=sum(pooled[a]) / len(pooled[a]), other=sum(pooled[b]) / len(pooled[b]),
                        diff=(sum(pooled[b]) - sum(pooled[a])) / len(pooled[a]), ci95=[lo, hi], p=p, b_better=n01, a_better=n10))
    # Holm correction
    order = sorted(range(len(out)), key=lambda i: out[i]["p"])
    m, running = len(out), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * out[i]["p"]))
        out[i]["p_holm"] = running
    (HERE / "results_stats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for r in out:
        print(f"{r['test']:55} diff={100 * r['diff']:+6.2f} pts CI[{100 * r['ci95'][0]:+.2f},{100 * r['ci95'][1]:+.2f}] p_holm={r['p_holm']:.2g} n={r['n']}")

if __name__ == "__main__":
    asyncio.run(main())
