# main.py
import subprocess

JOBS = [
    ("scripts/scriptPT.py", "pt.txt"),
    ("scripts/scriptBR.py", "br.txt"),
]

def main():
    for script, out in JOBS:
        print(f"Running {script} -> {out}")
        with open(out, "w") as f:
            subprocess.run(["uv", "run", script], stdout=f, check=True)

if __name__ == "__main__":
    main()