import re
from pathlib import Path

P = Path(__file__).resolve().parent.parent
t = (P / "main.tex").read_text(encoding="utf-8")
n = (P / "tables" / "numbers.tex").read_text(encoding="utf-8")
defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", n))
used = set(re.findall(r"\\([A-Z][A-Za-z]+)", t))
std = {"IEEEPARstart", "IEEEkeywords", "MakeLowercase", "Delta", "LaTeX"}
print("undefined:", sorted(u for u in used if u not in defined and u not in std))
print("line 30:", t.splitlines()[29][:200])
