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
        with open(ROOT / out, "w") as f:
            subprocess.run(["uv", "run", str(script_path)], stdout=f, check=True, cwd=ROOT)
    else:
        subprocess.run(["uv", "run", str(script_path)], check=True, cwd=ROOT)


def main():
    run("scripts/scriptPT.py", "pt.txt", skip_if_exists="pt.txt")
    run("scripts/scriptBR.py", "br.txt", skip_if_exists="br.txt")
    run("scripts/collect.py", skip_if_exists="data/battles.jsonl")
    run("scripts/eda.py")


if __name__ == "__main__":
    main()