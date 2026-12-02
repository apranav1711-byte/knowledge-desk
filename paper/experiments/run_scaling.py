"""Re-run only the scaling experiment (E5) with the current retrieval code and merge it into results.json.
Run it with nothing else busy on the machine, since it measures latency."""
import asyncio, json, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_experiments as rx  # noqa: E402


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        sc = await rx.scaling_experiment(tmp)
    p = HERE / "results.json"
    r = json.loads(p.read_text(encoding="utf-8"))
    r["E5_scaling"] = sc
    p.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print("updated E5_scaling in results.json")

if __name__ == "__main__":
    asyncio.run(main())
