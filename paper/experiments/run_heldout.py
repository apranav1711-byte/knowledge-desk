"""E9: held-out evaluation of answer guards.
Guards: standard (deployed), entity-span (capitalisation rule, designed on the main corpus) and rare-term
(the question's low-document-frequency terms must appear in the quoted text; its threshold is tuned ONLY on main-corpus seed 1).
Then all three are applied unchanged to (a) main-corpus seeds 2-5 and (b) the held-out corpus (new topics and lowercase entities).
Writes results_heldout.json.
"""
import asyncio, json, math, re, statistics as st, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_experiments as rx  # noqa: E402
import run_guard as rg  # noqa: E402
import corpus, corpus_heldout  # noqa: E402

ans = rx.ans
CITE = re.compile(r"\s*\[C\d\]")


def make_rare_guard(df, n_chunks, thr):
    def rare_terms(question):
        return {t for t in ans.terms(question) if df.get(t, 0) / n_chunks <= thr}

    def guard(q, hits):
        a = ans.build_answer(q.text, [dict(h) for h in hits])
        if a.mode == "fallback": return a
        quoted = set()
        for ln in a.text.splitlines():
            quoted |= ans.terms(CITE.sub("", ln))
        need = rare_terms(q.text)
        return a if need <= quoted else ans.Answer(ans.FALLBACK, "fallback", [], "rare_terms")
    return guard


async def prepare(build_fn, seed, tmp):
    docs, queries = build_fn(seed)
    db = await rx.fresh_db(tmp)
    chunk_facts = await rx.ingest(db, docs)
    rows = await db.fetch("select content from chunks")
    df = {}
    for r in rows:
        for t in ans.terms(r["content"]): df[t] = df.get(t, 0) + 1
    fact_of = {(f.topic, f.entity): f for d in docs for f in d.facts}
    qv = dict(zip(map(id, queries), rx.qvecs(queries)))
    cache = {id(q): await db.match_chunks(qv[id(q)], q.text, rx.T, rx.ALL_ROLES, 10) for q in queries}
    await rx.dbmod.close_pool()
    return queries, fact_of, cache, df, len(rows)


def score(queries, fact_of, cache, fn):
    out = {}
    for var in ("all", "keyword", "synonym"):
        sa = [q for q in queries if q.kind == "answerable" and (var == "all" or (q.variant == "syn") == (var == "synonym"))]
        su = [q for q in queries if q.kind == "unanswerable" and (var == "all" or (q.variant == "syn") == (var == "synonym"))]
        out[var] = rg.tally(sa, su, fn, fact_of, cache)
    return out


async def main():
    std = lambda q, h: ans.build_answer(q.text, [dict(x) for x in h])
    res = {"tuning": {}, "main_heldout_seeds": [], "heldout_corpus": []}
    with tempfile.TemporaryDirectory() as tmp:
        # ---- tune the rare-term threshold on main-corpus seed 1 only
        Path(tmp, "tune").mkdir()
        q1, f1, c1, df1, n1 = await prepare(corpus.build, 1, str(Path(tmp, "tune")))
        best = None
        for thr in (0.01, 0.02, 0.03, 0.05, 0.08, 0.12, 0.2):
            s = score(q1, f1, c1, make_rare_guard(df1, n1, thr))["all"]
            util = s["correct"] - s["wrong_entity"] - s["false_answer_unanswerable"]
            res["tuning"][str(thr)] = dict(s, utility=util)
            if best is None or util > best[0]: best = (util, thr)
        thr = best[1]; res["chosen_threshold"] = thr
        print("tuned rare-term threshold on seed 1:", thr, flush=True)

        for label, build_fn, seeds in (("main_heldout_seeds", corpus.build, (2, 3, 4, 5)), ("heldout_corpus", corpus_heldout.build, (1, 2, 3, 4, 5))):
            for s in seeds:
                d = Path(tmp, f"{label}{s}"); d.mkdir()
                q, f, c, df, n = await prepare(build_fn, s, str(d))
                r = {"seed": s, "standard": score(q, f, c, std), "entity_span": score(q, f, c, rg.esg), "rare_term": score(q, f, c, make_rare_guard(df, n, thr)),
                     "n_answerable": sum(x.kind == "answerable" for x in q), "n_unanswerable": sum(x.kind == "unanswerable" for x in q)}
                res[label].append(r)
                print(label, s, {g: {k: round(v, 3) for k, v in r[g]["all"].items() if k in ("correct", "wrong_entity", "false_answer_unanswerable")}
                                 for g in ("standard", "entity_span", "rare_term")}, flush=True)
    (HERE / "results_heldout.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("wrote results_heldout.json")

if __name__ == "__main__":
    asyncio.run(main())
