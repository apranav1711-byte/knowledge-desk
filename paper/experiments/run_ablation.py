"""E11: retrieval ablations on the main benchmark (seeds 1-3):
  * reciprocal-rank-fusion constant RRF_K in {10, 30, 60, 100}
  * candidate depth per ranked list in {10, 24, 50}
  * "Title > Section" prefix on the embedded text: on (default) vs off
Writes results_ablation.json.
"""
import asyncio, json, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_experiments as rx  # noqa: E402
from corpus import build  # noqa: E402
from app.services.chunking import chunk_blocks  # noqa: E402
from app.services.parsing import parse_document  # noqa: E402


async def ingest_noprefix(db, docs):
    emb, chunk_facts, rows = rx.embedder(), {}, []
    for d in docs:
        parsed = parse_document(f"{d.id}.md", d.text.encode())
        chunks = chunk_blocks(parsed.title, parsed.blocks)
        vecs = emb.embed_passages([c.content for c in chunks])  # <- no "Title > Section" prefix
        ts = rx.dbmod.now(); did = f"doc-{d.id}"
        await db.execute("insert into documents (id, tenant_id, title, filename, file_type, file_size, checksum, classification, status,"
                         " created_at, updated_at) values (?,?,?,?,?,?,?,?,'ready',?,?)", did, rx.T, d.title, f"{d.id}.md", "md", 1, did,
                         d.classification, ts, ts)
        for c, v in zip(chunks, vecs):
            cid = rx.dbmod.new_id()
            rows.append((cid, did, rx.T, c.index, c.page, c.section, c.kind, c.content, c.tokens, d.classification,
                         json.dumps(rx.roles_for_classification(d.classification)), rx.dbmod.vec(v)))
            chunk_facts[cid] = [f for f in d.facts if f.sentence in c.content]
    async with db.acquire() as conn:
        async with conn.transaction():
            await conn.executemany("insert into chunks (id, document_id, tenant_id, chunk_index, page, section, kind, content, token_count,"
                                   " classification, allowed_roles, embedding) values (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return chunk_facts


async def evaluate(db, chunk_facts, queries, qv, mode="hybrid"):
    out = {}
    for typ in ("keyword", "synonym"):
        sel = [q for q in queries if q.kind == "answerable" and (q.variant == "syn") == (typ == "synonym")]
        ranks = [rx.gold_rank(await db.match_chunks(qv[id(q)], q.text, rx.T, rx.ALL_ROLES, 10, mode), q, chunk_facts) for q in sel]
        out[typ] = rx.metrics_at(ranks, ks=(1, 5))
    return out


async def main(seeds=(1, 2, 3)):
    res = {"rrf_k": {}, "depth": {}, "prefix": {}}
    with tempfile.TemporaryDirectory() as tmp:
        for s in seeds:
            docs, queries = build(s)
            qv = dict(zip(map(id, queries), rx.qvecs(queries)))
            d = Path(tmp, f"p{s}"); d.mkdir()
            db = await rx.fresh_db(str(d)); cf = await rx.ingest(db, docs)
            for kk in (10, 30, 60, 100):
                rx.dbmod.RRF_K = kk
                res["rrf_k"].setdefault(str(kk), []).append(await evaluate(db, cf, queries, qv))
            rx.dbmod.RRF_K = 60
            for depth in (10, 24, 50):
                rx.dbmod.CANDIDATES = depth
                res["depth"].setdefault(str(depth), []).append(await evaluate(db, cf, queries, qv))
            rx.dbmod.CANDIDATES = 24
            res["prefix"].setdefault("on", []).append(await evaluate(db, cf, queries, qv))
            await rx.dbmod.close_pool()
            d2 = Path(tmp, f"n{s}"); d2.mkdir()
            db = await rx.fresh_db(str(d2)); cf2 = await ingest_noprefix(db, docs)
            res["prefix"].setdefault("off", []).append(await evaluate(db, cf2, queries, qv))
            await rx.dbmod.close_pool()
            print("seed", s, "done", flush=True)
    (HERE / "results_ablation.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for group, d in res.items():
        for setting, runs in d.items():
            kw = sum(r["keyword"]["recall@1"] for r in runs) / len(runs); sy = sum(r["synonym"]["recall@1"] for r in runs) / len(runs)
            print(f"{group:6} {setting:4} R@1 keyword={100 * kw:.1f} synonym={100 * sy:.1f}")

if __name__ == "__main__":
    asyncio.run(main())
