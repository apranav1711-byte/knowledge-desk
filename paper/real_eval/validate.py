"""Check the real-document evaluation set before running it.

    python validate.py [--dir .]

ERRORs must be fixed; WARNINGs are advice. Each document is parsed with Knowledge Desk's real parsers, so an answer span that
the parser cannot find verbatim (after whitespace normalisation) is reported, exactly as the evaluation would see it.
"""
import argparse, csv, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.acl import CLASSIFICATIONS  # noqa: E402
from app.services.parsing import ParseError, SUPPORTED, parse_document  # noqa: E402

norm = lambda t: re.sub(r"\s+", " ", t.replace(" ", " ")).strip().lower()


def load(d: Path):
    man = list(csv.DictReader(open(d / "manifest.csv", encoding="utf-8-sig")))
    qs = list(csv.DictReader(open(d / "questions.csv", encoding="utf-8-sig")))
    return man, qs


def doc_path(d: Path, name: str) -> Path:
    p = Path(name)
    return p if p.is_absolute() else (d / "docs" / name if (d / "docs" / name).exists() else (d / name))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default=".")
    d = Path(ap.parse_args().dir).resolve()
    errors, warns = [], []
    man, qs = load(d)
    text = {}
    for i, m in enumerate(man, 2):
        f = m.get("file", "").strip()
        if m.get("classification") not in CLASSIFICATIONS:
            errors.append(f"manifest line {i}: classification '{m.get('classification')}' must be one of {CLASSIFICATIONS}")
        for col in ("source_url", "license"):
            if not m.get(col, "").strip():
                warns.append(f"manifest line {i} ({f}): '{col}' is empty - the paper must cite every source")
        p = doc_path(d, f)
        if not p.exists():
            errors.append(f"manifest line {i}: file not found: {p}"); continue
        if p.suffix.lower() not in SUPPORTED:
            errors.append(f"manifest line {i}: unsupported format {p.suffix}"); continue
        try:
            parsed = parse_document(p.name, p.read_bytes())
            text[f] = norm(" ".join(b.text for b in parsed.blocks))
        except ParseError as e:
            errors.append(f"manifest line {i} ({f}): cannot be parsed: {e}")

    ids, seen_q = Counter(q.get("id") for q in qs), Counter(norm(q.get("question", "")) for q in qs)
    for i, q in enumerate(qs, 2):
        tag = f"questions line {i} ({q.get('id')})"
        if ids[q.get("id")] > 1: errors.append(f"{tag}: duplicate id")
        if seen_q[norm(q.get("question", ""))] > 1: warns.append(f"{tag}: duplicate question text")
        ans = q.get("answerable", "").strip().lower()
        if ans not in ("yes", "no"):
            errors.append(f"{tag}: answerable must be yes or no"); continue
        if q.get("style") not in ("keyword", "rephrased"): errors.append(f"{tag}: style must be keyword or rephrased")
        if not q.get("checked_by", "").strip(): warns.append(f"{tag}: not checked by a second person yet")
        if ans == "yes":
            span, src = q.get("answer_span", ""), q.get("source_file", "").strip()
            if src not in text: errors.append(f"{tag}: source_file '{src}' is not a parsed document in the manifest"); continue
            if len(span.strip()) < 20: errors.append(f"{tag}: answer_span shorter than 20 characters")
            elif norm(span) not in text[src]:
                errors.append(f"{tag}: answer_span not found verbatim in {src} (copy it exactly from the document)")
            others = [f for f, t in text.items() if f != src and norm(span) in t]
            if others: warns.append(f"{tag}: the same span also appears in {others[:3]} - the question may be ambiguous")
            if not q.get("answer_key", "").strip(): warns.append(f"{tag}: answer_key empty (needed to score the LLM baseline)")
            elif norm(q["answer_key"]) not in norm(span): warns.append(f"{tag}: answer_key does not appear inside answer_span")
        elif q.get("answer_span", "").strip():
            errors.append(f"{tag}: unanswerable question must have an empty answer_span")

    cls_of = {m["file"].strip(): m.get("classification") for m in man}
    a = [q for q in qs if q.get("answerable", "").lower() == "yes"]
    print(f"documents: {len(man)} | formats: {dict(Counter(Path(m['file']).suffix.lower() for m in man))}")
    print(f"documents by level: {dict(Counter(m.get('classification') for m in man))}")
    print(f"questions: {len(qs)} | answerable {len(a)} | unanswerable {len(qs) - len(a)}")
    print(f"answerable by level: {dict(Counter(cls_of.get(q.get('source_file', '').strip()) for q in a))}")
    print(f"style: {dict(Counter(q.get('style') for q in qs))} | writers: {dict(Counter(q.get('writer') for q in qs))}")
    if len(qs) < 300: warns.append(f"only {len(qs)} questions; aim for 300+ for the paper")
    if qs and not 0.2 <= (len(qs) - len(a)) / len(qs) <= 0.4: warns.append("aim for 20-40% unanswerable questions")
    for w in warns: print("WARNING", w)
    for e in errors: print("ERROR  ", e)
    print(f"\n{len(errors)} error(s), {len(warns)} warning(s)" + (" - ready to run" if not errors else " - fix errors first"))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
