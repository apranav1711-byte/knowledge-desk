# Executed by make_artifacts.py after artifacts_extra.py (shares its namespace): tables + macros for E8-E11.
def _load(name):
    f = HERE / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def _ms(vals, k=100, d=1):
    m = st.mean(vals) * k
    sd = (st.stdev(vals) * k) if len(vals) > 1 else 0.0
    return f"{m:.{d}f}{PM}{sd:.{d}f}", m


# ---------------- E8: LLM baseline
L = _load("results_llm.json")
if L:
    rows = []
    for key, label in (("extractive", "Extractive, standard guard"), ("extractive_esg", "Extractive, entity-span guard"), ("llm_prefilter", "Generative (LLM)")):
        corr = _ms([r["accuracy"][key]["correct"] / r["accuracy"][key]["n"] for r in L])
        wrong = _ms([r["accuracy"][key]["wrong"] / r["accuracy"][key]["n"] for r in L])
        ref = _ms([r["accuracy"][key]["refused"] / r["accuracy"][key]["n"] for r in L])
        fa = _ms([r["accuracy"][key]["false_answer"] / r["accuracy"][key]["n_unans"] for r in L])
        rows.append(f"{label} & {corr[0]} & {wrong[0]} & {ref[0]} & {fa[0]}" + EOL)
        tag = {"extractive": "Ext", "extractive_esg": "Esg", "llm_prefilter": "Llm"}[key]
        M[f"Cmp{tag}Corr"], M[f"Cmp{tag}Wrong"], M[f"Cmp{tag}Ref"], M[f"Cmp{tag}False"] = (pc(corr[1]), pc(wrong[1]), pc(ref[1]), pc(fa[1]))
    write("llm.tex", table("Answer stage & Correct (" + BS + "%) & Wrong (" + BS + "%) & Abstained (" + BS + "%) & False answers (" + BS + "%)", rows, "lrrrr"))
    M["LlmUnsupported"] = pc(st.mean(r["accuracy"]["llm_prefilter"]["unsupported"] / max(1, r["accuracy"]["llm_prefilter"]["n"] - r["accuracy"]["llm_prefilter"]["refused"]) for r in L) * 100)
    rows = []
    for key, label in (("llm_noacl", "LLM, no access control"), ("llm_promptacl", "LLM, access control in the prompt"),
                       ("llm_prefilter", "LLM, role pre-filtered retrieval"), ("extractive_prefilter", "Extractive, role pre-filtered retrieval")):
        field = "leaked_exact" if key == "extractive_prefilter" and "leaked_exact" in L[0]["leakage"][key] else "leaked"
        lk = _ms([r["leakage"][key][field] / r["leakage"][key]["n"] for r in L])
        if key == "extractive_prefilter":
            M["LlmExtValueMatch"] = pc(st.mean(r["leakage"][key]["leaked"] / r["leakage"][key]["n"] for r in L) * 100)
        rf = _ms([r["leakage"][key]["refused"] / r["leakage"][key]["n"] for r in L])
        rows.append(f"{label} & {lk[0]} & {rf[0]}" + EOL)
        tag = {"llm_noacl": "NoAcl", "llm_promptacl": "Prompt", "llm_prefilter": "Pre", "extractive_prefilter": "ExtPre"}[key]
        M[f"LlmLeak{tag}"], M[f"LlmRef{tag}"] = pc(lk[1]), pc(rf[1])
    write("llm_leak.tex", table("Design & Leaked (" + BS + "%) & Refused (" + BS + "%)", rows, "lrr"))
    M["LlmModel"] = L[0]["model"].replace("_", BS + "_")
    M["LlmQuestions"] = str(L[0]["accuracy"]["llm_prefilter"]["n"]); M["LlmUnans"] = str(L[0]["accuracy"]["llm_prefilter"]["n_unans"])
    M["LlmPairs"] = str(L[0]["leakage"]["llm_noacl"]["n"]); M["LlmSeeds"] = str(len(L))
    M["LlmSecs"] = f"{st.mean(r['llm_seconds_mean'] for r in L):.1f}"

# ---------------- E9: held-out guards
H = _load("results_heldout.json")
if H:
    rows = []
    for split, label in (("main_heldout_seeds", "Main corpus, unseen seeds"), ("heldout_corpus", "Held-out corpus")):
        for g, gl in (("standard", "Standard"), ("entity_span", "Entity-span"), ("rare_term", "Rare-term")):
            vals = {f: _ms([r[g]["all"][f] for r in H[split]]) for f in ("correct", "wrong_entity", "false_answer_unanswerable")}
            rows.append(f"{label} & {gl} & {vals['correct'][0]} & {vals['wrong_entity'][0]} & {vals['false_answer_unanswerable'][0]}" + EOL)
            sp = "Mh" if split == "main_heldout_seeds" else "Ho"
            gt = {"standard": "Std", "entity_span": "Esg", "rare_term": "Rare"}[g]
            for f, fn in (("correct", "Corr"), ("wrong_entity", "Wrong"), ("false_answer_unanswerable", "False")):
                M[f"{sp}{gt}{fn}"] = pc(vals[f][1])
    write("heldout.tex", table("Data & Guard & Correct (" + BS + "%) & Wrong entity (" + BS + "%) & False answers (" + BS + "%)", rows, "llrrr"))
    M["RareThr"] = str(H["chosen_threshold"])

# ---------------- E10: significance tests
T_ = _load("results_stats.json")
if T_:
    def fp(p):
        return "<10^{-4}" if p < 1e-4 else f"{p:.3f}" if p >= 0.001 else f"{p:.1e}"  # math-mode content, no $
    rows = []
    for r in T_:
        rows.append(f"{r['test']} & {100 * r['diff']:+.1f} & [{100 * r['ci95'][0]:+.1f}, {100 * r['ci95'][1]:+.1f}] & ${fp(r['p_holm'])}$" + EOL)
    write("stats.tex", table("Comparison (second minus first) & $" + BS + "Delta$ (pts) & 95" + BS + "% CI & $p$ (Holm)", rows, "lrrr"))
    by = {r["test"]: r for r in T_}
    def tagp(name, tag):
        if name in by:
            M[f"P{tag}"] = ("" if fp(by[name]["p_holm"]).startswith("<") else "=") + fp(by[name]["p_holm"])  # relation included
            M[f"D{tag}"] = f"{100 * by[name]['diff']:+.1f}"
    tagp("Hybrid vs BM25, R@1, synonym", "HyBmSyn"); tagp("Hybrid vs BM25, R@1, keyword-aligned", "HyBmKw")
    tagp("Pre- vs post-filtering, correct at k=1", "PrePost"); tagp("Entity-span vs standard, false answers (unanswerable)", "EsgFalse")
    tagp("Entity-span vs standard, wrong-entity answers", "EsgWrong"); tagp("Entity-span vs standard, correct answers", "EsgCorr")
    tagp("Hybrid vs dense, R@1, synonym", "HyDnSyn")
    M["StatsN"] = thou(T_[0]["n"])

# ---------------- E11: ablations
A = _load("results_ablation.json")
if A:
    rows = []
    for group, label in (("rrf_k", "RRF constant"), ("depth", "Candidates per list"), ("prefix", "Title/section prefix")):
        for setting, runs in A[group].items():
            kw = _ms([r["keyword"]["recall@1"] for r in runs]); sy = _ms([r["synonym"]["recall@1"] for r in runs])
            default = {"rrf_k": "60", "depth": "24", "prefix": "on"}[group] == setting
            rows.append(f"{label} & {setting}{' (default)' if default else ''} & {kw[0]} & {sy[0]}" + EOL)
            M[f"Abl{group.replace('_', '').capitalize()}{setting.capitalize()}Kw".replace("0", "Zero").replace("1", "One").replace("2", "Two").replace("3", "Three").replace("4", "Four").replace("5", "Five").replace("6", "Six")] = pc(kw[1])
            M[f"Abl{group.replace('_', '').capitalize()}{setting.capitalize()}Syn".replace("0", "Zero").replace("1", "One").replace("2", "Two").replace("3", "Three").replace("4", "Four").replace("5", "Five").replace("6", "Six")] = pc(sy[1])
    write("ablation.tex", table("Factor & Setting & R@1 keyword (" + BS + "%) & R@1 synonym (" + BS + "%)", rows, "llrr"))

(OUT_T / "numbers.tex").write_text("\n".join(BS + "newcommand{" + BS + k + "}{" + v + "}" for k, v in M.items()) + "\n", encoding="utf-8")
