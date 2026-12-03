"""Run the M1 data collection and EDA pipeline end-to-end.

Usage: uv run --no-sync main.py [--force]
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
FORCE = "--force" in sys.argv


def run(script, out=None, skip_if_exists=None):
    if skip_if_exists and not FORCE and (ROOT / skip_if_exists).exists():
        print(f"Skipping {script} ({skip_if_exists} already exists)")
        return
    script_path = ROOT / script
    if not script_path.exists():
        raise SystemExit(f"Not found: {script_path}")
    print(f"Running {script}" + (f" -> {out}" if out else ""))
    if out:
        (ROOT / out).parent.mkdir(parents=True, exist_ok=True)
        with open(ROOT / out, "w") as f:
            subprocess.run(["uv", "run", "--no-sync", str(script_path)], stdout=f, check=True, cwd=ROOT)
    else:
        subprocess.run(["uv", "run", "--no-sync", str(script_path)], check=True, cwd=ROOT)


def main():
    run("scripts/scrapers/scriptPT.py", "data/input/pt.txt", skip_if_exists="data/input/pt.txt")
    run("scripts/scrapers/scriptBR.py", "data/input/br.txt", skip_if_exists="data/input/br.txt")
    run("scripts/collect.py", skip_if_exists="data/battles.jsonl")
    run("scripts/scrapers/scriptLocations.py", skip_if_exists="data/locations.jsonl")
    run("scripts/scrapers/scriptCommanders.py", skip_if_exists="data/commanders.jsonl")
    run("scripts/eda.py")


if __name__ == "__main__":
    main()