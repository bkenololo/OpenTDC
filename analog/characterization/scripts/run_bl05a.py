from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/A"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

baseline = json.loads(
    (ROOT / "results/BL04/convergence_summary.json")
    .read_text()
)

assert baseline["status"] == "PASS"

source = (ROOT / "scripts/run_bl04_ro.py").read_text()

OUT.mkdir(parents=True, exist_ok=True)

for corner in ["ss", "ff", "sf", "fs"]:

    work = OUT / corner.upper()
    work.mkdir(parents=True, exist_ok=True)

    replacements = {
        'OUT = ROOT / "results/BL04"':
            f'OUT = ROOT / "results/BL05/A/{corner.upper()}"',
        "mos_tt": f"mos_{corner}",
        'assert cond["process"] == "TT"':
            f'assert cond["process"] == "TT"\n'
            f'cond = dict(cond, process="{corner.upper()}")',
        "STOP_NS = 45": "STOP_NS = 80"
    }

    code = source

    for old, new in replacements.items():
        assert code.count(old) == 1, old
        code = code.replace(old, new)

    runner = ROOT / "scripts" / f"bl05a_{corner}.py"

    compile(code, str(runner), "exec")
    runner.write_text(code)

    print(f"Running {corner.upper()}...", flush=True)

    with (work / "execution.log").open("w") as log:

        run = subprocess.run(
            [sys.executable, "-u", str(runner)],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT
        )

    print(
        f"{corner.upper()}: "
        f"{'COMPLETE' if run.returncode == 0 else 'FAIL'}",
        flush=True
    )

    if run.returncode != 0:
        print(f"Inspect {work / 'execution.log'}")
        sys.exit(run.returncode)

print("PASS: BL05-A simulation campaign")
