"""Held-out corpus for testing answer guards on data they were NOT designed on.
New topics, new phrasing, and entity styles the capitalisation-based guard was not designed for:
lowercase workforce groups ("night-shift staff"), mixed site names ("Pune warehouse") and lowercase codes ("band b2").
Same Doc / Fact / Query structure as corpus.py.
"""
from __future__ import annotations

import random

from corpus import Doc, Fact, Query

GROUPS = ["night-shift staff", "part-time staff", "interns", "contractors", "field engineers", "warehouse operators",
          "call-centre agents", "lab technicians", "drivers", "security guards", "trainee analysts", "remote staff"]
SITES = ["Pune warehouse", "Chennai plant", "Mysuru campus", "Kochi depot", "Indore hub", "Nagpur yard", "Surat store",
         "Goa office", "Patna depot", "Bhopal plant", "Noida campus", "Jaipur hub"]
BANDS = [f"band {b}{n}" for b in "abc" for n in (1, 2, 3, 4)]
VENDORS = ["courier vendors", "catering vendors", "cleaning vendors", "software vendors", "printing vendors", "hardware vendors",
           "travel vendors", "audit vendors"]

FILLER = [
    "This guidance is reviewed every year by the operations council.",
    "Local managers may issue supplementary instructions that do not conflict with this guidance.",
    "Disputes are escalated through the standard grievance process.",
    "Copies of this guidance must be displayed at every site.",
    "Updates are announced through the internal newsletter.",
]

TOPICS = {
    "overtime_rate": ("General_Internal", "Overtime for {e} is paid at {v} times the normal hourly rate.",
                      "What is the overtime rate for {e}?", "How much extra do {e} earn per hour worked beyond the standard shift?", GROUPS,
                      lambda r: r.choice(["1.25", "1.5", "1.75", "2"]), str),
    "shift_allowance": ("General_Internal", "{e} receive a shift allowance of INR {v} per night shift.",
                        "What shift allowance do {e} receive?", "How much additional pay is given to {e} for each night worked?", GROUPS,
                        lambda r: r.randrange(200, 1500, 50), lambda v: f"{v:,}"),
    "parking_fee": ("Public", "Monthly parking at the {e} costs INR {v}.",
                    "How much is monthly parking at the {e}?", "What is the charge for leaving a vehicle at the {e} each month?", SITES,
                    lambda r: r.randrange(300, 3000, 100), lambda v: f"{v:,}"),
    "site_hours": ("Public", "The {e} is open from {v} on working days.",
                   "What are the opening hours of the {e}?", "When can staff enter the {e} on a working day?", SITES,
                   lambda r: r.choice(["7 am to 7 pm", "8 am to 6 pm", "6 am to 10 pm", "9 am to 5 pm"]), str),
    "vendor_terms": ("Management", "Invoices from {e} are settled within {v} days of receipt.",
                     "Within how many days are invoices from {e} paid?", "How long does finance take to pay {e} after an invoice arrives?", VENDORS,
                     lambda r: r.choice([15, 30, 45, 60, 90]), str),
    "site_budget": ("Management", "The annual maintenance budget for the {e} is INR {v} lakh.",
                    "What is the annual maintenance budget for the {e}?", "How much money is allocated each year to keep the {e} in repair?", SITES,
                    lambda r: r.randint(5, 95), str),
    "band_salary": ("HR_Confidential", "The starting salary for {e} is INR {v} per year.",
                    "What is the starting salary for {e}?", "How much does a new joiner placed in {e} earn annually?", BANDS,
                    lambda r: r.randrange(300000, 2500000, 50000), lambda v: f"{v:,}"),
    "band_leave": ("HR_Confidential", "Employees in {e} accrue {v} days of sick leave per year.",
                   "How many sick leave days do employees in {e} accrue?", "How much paid time off for illness is given in {e} each year?", BANDS,
                   lambda r: r.randint(6, 15), str),
}


def build(seed: int = 1, facts_per_doc: int = 3) -> tuple[list[Doc], list[Query]]:
    rng = random.Random(seed + 1000)
    docs, queries = [], []
    for topic, (cls, sent_t, q_t, syn_t, pool, gen, fmt) in TOPICS.items():
        ents = pool[:]; rng.shuffle(ents)
        keep = ents[: max(3, int(len(ents) * 0.75))]; held = [e for e in ents if e not in keep]
        for start in range(0, len(keep), facts_per_doc):
            d = Doc(len(docs), f"{topic.replace('_', ' ').title()} note {len(docs) + 1}", cls, topic, "")
            lines = [f"# {d.title}", "", "## Details", ""]
            for e in keep[start:start + facts_per_doc]:
                v = fmt(gen(rng)); s = sent_t.format(e=e, v=v)
                s = s[0].upper() + s[1:]  # sentence case, as in real documents
                d.facts.append(Fact(topic, e, v, cls, d.id, s)); lines += [s, rng.choice(FILLER), ""]
            d.text = "\n".join(lines); docs.append(d)
            for f in d.facts:
                queries.append(Query(q_t.format(e=f.entity), "answerable", topic, f.entity, f.value, cls, d.id, "orig"))
                queries.append(Query(syn_t.format(e=f.entity), "answerable", topic, f.entity, f.value, cls, d.id, "syn"))
        for e in held:
            queries.append(Query(q_t.format(e=e), "unanswerable", topic, e, None, None, None, "orig"))
            queries.append(Query(syn_t.format(e=e), "unanswerable", topic, e, None, None, None, "syn"))
    return docs, queries


if __name__ == "__main__":
    d, q = build()
    from collections import Counter
    print(len(d), "docs,", sum(len(x.facts) for x in d), "facts,", len(q), "queries", Counter(x.kind for x in q))
    print(q[0].text, "|", q[1].text)
