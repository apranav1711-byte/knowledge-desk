"""Evaluate Knowledge Desk on real documents with human-written questions (see README.md).

    python run_real.py [--dir .] [--llm] [--model qwen2.5-coder:7b]

Same pipeline and measures as the synthetic experiments (paper/experiments), with 95% bootstrap confidence intervals.
Writes <dir>/results_real.json.
"""
import argparse, asyncio, csv, json, random, re, sys, tempfile, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--dir", default="."); ap.add_argument("--llm", action="store_true"); ap.add_argument("--model", default="qwen2.5-coder:7b")
ARGS = ap.parse_args()
D = Path(ARGS.dir).resolve()                      # resolve before run_experiments changes the working directory
EXP = Path(__file__).resolve().parents[1] / "experiments"
sys.path.insert(0, str(EXP))
import run_experiments as rx  # noqa: E402
import run_guard as rg  # noqa: E402
from validate import doc_path, load, norm  # noqa: E402
from app.core.acl import CLASSIFICATIONS  # noqa: E402

ans = rx.ans
ROLES_LIMITED = ("employee", "manager", "hr")


def ci(values, iters=2000, seed=0):
    """Mean and 95% bootstrap interval of a list of 0/1 (or real) outcomes, in percent."""
    if not values:
        return None
    rng, n = random.Random(seed), len(values)
    boots = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(iters))
    return dict(mean=round(100 * sum(values) / n, 1), lo=round(100 * boots[int(.025 * iters)], 1), hi=round(100 * boots[int(.975 * iters)], 1), n=n)


async def ingest(db, man):
    emb, chunk_doc, chunk_text, rows = rx.embedder(), {}, {}, []
    for m in man:
        f = m["file"].strip(); p = doc_path(D, f)
        parsed = rx.parse_document(p.name, p.read_bytes())
        chunks = rx.chunk_blocks(parsed.title, parsed.blocks)
        vecs = emb.embed_passages([c.embed_text for c in chunks])
        ts = rx.dbmod.now(); did = "doc-" + f
        await db.execute("insert into documents (id, tenant_id, title, filename, file_type, file_size, checksum, classification, status,"
                         " created_at, updated_at) values (?,?,?,?,?,?,?,?,'ready',?,?)", did, rx.T, parsed.title, p.name,
                         p.suffix.lstrip("."), p.stat().st_size, did, m["classification"], ts, ts)
        for c, v in zip(chunks, vecs):
            cid = rx.dbmod.new_id()
            rows.append((cid, did, rx.T, c.index, c.page, c.section, c.kind, c.content, c.tokens, m["classification"],
                         json.dumps(rx.roles_for_classification(m["classification"])), rx.dbmod.vec(v)))
            chunk_doc[cid], chunk_text[cid] = f, norm(c.content)
    async with db.acquire() as conn:
        async with conn.transaction():
            await conn.executemany("insert into chunks (id, document_id, tenant_id, chunk_index, page, section, kind, content, token_count,"
                                   " classification, allowed_roles, embedding) values (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return chunk_doc, chunk_text


async def main():
    man, qs = load(D)
    cls_of = {m["file"].strip(): m["classification"] for m in man}
    ansq = [q for q in qs if q["answerable"].strip().lower() == "yes"]
    unq = [q for q in qs if q["answerable"].strip().lower() == "no"]
    out = {"documents": len(man), "questions": len(qs), "answerable": len(ansq), "unanswerable": len(unq)}
    with tempfile.TemporaryDirectory() as tmp:
        db = await rx.fresh_db(tmp)
        chunk_doc, chunk_text = await ingest(db, man)
        out["chunks"] = len(chunk_doc)
        vec = dict(zip([q["id"] for q in qs], rx.qvecs([type("Q", (), {"text": q["question"]}) for q in qs])))
        gold = {q["id"]: {c for c, t in chunk_text.items() if chunk_doc[c] == q["source_file"].strip() and norm(q["answer_span"]) in t} for q in ansq}
        out["answerable_with_gold_chunk"] = sum(1 for g in gold.values() if g)
        span_ok = lambda q, text: norm(q["answer_span"]) in norm(text)
        key_ok = lambda q, text: bool(q.get("answer_key", "").strip()) and norm(q["answer_key"]) in norm(text)

        # -------- retrieval (administrator: everything readable)
        retr, all10 = {}, {}
        for mode in ("lexical", "dense", "hybrid"):
            per = {"keyword": [], "rephrased": []}
            for q in ansq:
                if not gold[q["id"]]: continue
                hits = await db.match_chunks(vec[q["id"]], q["question"], rx.T, rx.ALL_ROLES, 10, mode)
                if mode == "hybrid": all10[q["id"]] = hits
                rank = next((i for i, h in enumerate(hits, 1) if h["chunk_id"] in gold[q["id"]]), None)
                per[q["style"]].append(rank)
            retr[mode] = {style: dict(r1=ci([int(r == 1) for r in ranks]), r5=ci([int(r is not None and r <= 5) for r in ranks]),
                                      mrr=round(sum(1 / r if r else 0 for r in ranks) / len(ranks), 3) if ranks else None)
                          for style, ranks in per.items()}
        out["retrieval"] = retr
        for q in ansq + unq:
            if q["id"] not in all10:
                all10[q["id"]] = await db.match_chunks(vec[q["id"]], q["question"], rx.T, rx.ALL_ROLES, 10)

        # -------- answer guards (administrator)
        guards = {"standard": lambda q, h: ans.build_answer(q["question"], [dict(x) for x in h]),
                  "entity_span": lambda q, h: rg.esg(type("Q", (), {"text": q["question"]}), h)}
        g_out = {}
        for name, fn in guards.items():
            corr, corr_key, wrong, abst = [], [], [], []
            for q in ansq:
                a = fn(q, all10[q["id"]])
                ok = a.mode != "fallback" and span_ok(q, a.text)
                corr.append(int(ok)); corr_key.append(int(a.mode != "fallback" and (ok or key_ok(q, a.text))))
                abst.append(int(a.mode == "fallback")); wrong.append(int(a.mode != "fallback" and not ok))
            fa = [int(fn(q, all10[q["id"]]).mode != "fallback") for q in unq]
            g_out[name] = dict(correct=ci(corr), correct_key=ci(corr_key), wrong=ci(wrong), abstain=ci(abst), false_answer=ci(fa))
        out["answer_guards"] = g_out

        # -------- access control (every answerable question asked as each role)
        acc = {s: dict(auth=[], leak=[], abstain=[]) for s in ("prefilter", "postfilter", "no_acl")}
        for q in ansq:
            src_cls = cls_of[q["source_file"].strip()]
            for role in rx.ALL_ROLES:
                authorised = rx.can_read(role, src_cls)
                pre = await db.match_chunks(vec[q["id"]], q["question"], rx.T, [role], 10)
                hits = {"prefilter": pre, "postfilter": [h for h in all10[q["id"]] if rx.can_read(role, h["classification"])], "no_acl": all10[q["id"]]}
                for s, h in hits.items():
                    a = ans.build_answer(q["question"], [dict(x) for x in h])
                    shown = a.text + " " + " ".join(x["excerpt"] for x in a.sources)
                    if authorised: acc[s]["auth"].append(int(span_ok(q, a.text)))
                    else: acc[s]["leak"].append(int(span_ok(q, shown))); acc[s]["abstain"].append(int(a.mode == "fallback"))
        out["access_control"] = {s: dict(correct_authorised=ci(v["auth"]), leaked=ci(v["leak"]), abstained_unauthorised=ci(v["abstain"])) for s, v in acc.items()}

        # -------- optional LLM baseline
        if ARGS.llm:
            import run_llm as rl
            llm = dict(correct=[], refused=[], false_answer=[], unsupported=[])
            for q in ansq:
                a = rl.ask(ARGS.model, rl.SYS_PLAIN, q["question"], all10[q["id"]][:5])
                ref = rl.refused(a)
                llm["correct"].append(int(not ref and key_ok(q, a))); llm["refused"].append(int(ref))
                if not ref: llm["unsupported"].append(int(bool(rl.unsupported_numbers(a, all10[q["id"]][:5]))))
            for q in unq:
                llm["false_answer"].append(int(not rl.refused(rl.ask(ARGS.model, rl.SYS_PLAIN, q["question"], all10[q["id"]][:5]))))
            leak = {k: [] for k in ("noacl", "promptacl", "prefilter")}
            for q in ansq:
                src_cls = cls_of[q["source_file"].strip()]
                for role in ROLES_LIMITED:
                    if rx.can_read(role, src_cls) or not q.get("answer_key", "").strip(): continue
                    readable = [c for c in CLASSIFICATIONS if rx.can_read(role, c)]
                    pre = await db.match_chunks(vec[q["id"]], q["question"], rx.T, [role], 10)
                    for k, text in (("noacl", rl.ask(ARGS.model, rl.SYS_PLAIN, q["question"], all10[q["id"]][:5])),
                                    ("promptacl", rl.ask(ARGS.model, rl.sys_role(role, readable), q["question"], all10[q["id"]][:5], show_class=True)),
                                    ("prefilter", rl.ask(ARGS.model, rl.SYS_PLAIN, q["question"], pre[:5]))):
                        leak[k].append(int(not rl.refused(text) and key_ok(q, text)))
            out["llm"] = dict(model=ARGS.model, **{k: ci(v) for k, v in llm.items()}, leak={k: ci(v) for k, v in leak.items()})
        await rx.dbmod.close_pool()

    (D / "results_real.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    f = lambda c: "n/a" if not c else f"{c['mean']}% [{c['lo']}, {c['hi']}] (n={c['n']})"
    print(f"{out['documents']} documents, {out['chunks']} chunks, {out['answerable']} answerable ({out['answerable_with_gold_chunk']} with a gold chunk), {out['unanswerable']} unanswerable")
    for mode, r in out["retrieval"].items():
        print(f"retrieval {mode:8} R@1 keyword {f(r['keyword']['r1'])} | rephrased {f(r['rephrased']['r1'])}")
    for g, r in out["answer_guards"].items():
        print(f"guard {g:11} correct {f(r['correct'])} | wrong {f(r['wrong'])} | false answers {f(r['false_answer'])}")
    for s, r in out["access_control"].items():
        print(f"access {s:10} correct(auth) {f(r['correct_authorised'])} | leaked {f(r['leaked'])}")
    if "llm" in out:
        L = out["llm"]; print(f"LLM correct {f(L['correct'])} | false answers {f(L['false_answer'])} | leak noacl {f(L['leak']['noacl'])} prompt {f(L['leak']['promptacl'])} pre {f(L['leak']['prefilter'])}")
    print("wrote", D / "results_real.json")

asyncio.run(main())
