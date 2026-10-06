# main.py
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent

JOBS = [
    ("scripts/scriptPT.py", "pt.txt"),
    ("scripts/scriptBR.py", "br.txt"),
]

def run(script, out=None):
    script_path = ROOT / script
    if not script_path.exists():
        raise SystemExit(f"Not found: {script_path}")
    if out:
        print(f"Running {script} -> {out}")
        with open(ROOT / out, "w") as f:
            subprocess.run(["uv", "run", str(script_path)], stdout=f, check=True, cwd=ROOT)
    else:
        print(f"Running {script}")
        subprocess.run(["uv", "run", str(script_path)], check=True, cwd=ROOT)

def main():
    for script, out in JOBS:
        run(script, out)
    run("scripts/collect.py")  

if __name__ == "__main__":
    main()