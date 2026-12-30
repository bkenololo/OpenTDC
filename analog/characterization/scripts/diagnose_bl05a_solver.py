from pathlib import Path
import subprocess
import sys
import tarfile
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/A_solver_test/FF"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

source = ROOT / "scripts/bl05a_ff_refined.py"
code = source.read_text()

replacements = {
    'OUT = ROOT / "results/BL05/A_refinement/FF"':
        'OUT = ROOT / "results/BL05/A_solver_test/FF"',

    ".temp {TEMP}":
        ".temp {TEMP}\n"
        ".options reltol=1e-5 "
        "vntol=1e-8 abstol=1e-14"
}

for old, new in replacements.items():
    assert code.count(old) == 1, old
    code = code.replace(old, new)

runner = ROOT / "scripts/bl05a_ff_solver.py"

compile(code, str(runner), "exec")
runner.write_text(code)

OUT.mkdir(parents=True, exist_ok=True)

print("Running controlled solver experiment...")
print("Timestep: 0.125 ps")
print("RELTOL: 1e-5")
print("VNTOL: 1e-8 V")
print("ABSTOL: 1e-14 A")
print("Detailed output saved to execution.log",
      flush=True)

with (OUT / "execution.log").open("w") as log:
    run = subprocess.run(
        [sys.executable, "-u", str(runner)],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT
    )

files = [
    OUT / "execution.log",
    runner,
    ROOT / "results/BL05/A_refinement/FF/summary.json",
    ROOT / "results/BL05/A/FF/summary.json"
]

if run.returncode == 0:
    data = json.loads(
        (OUT / "summary.json").read_text()
    )
    assert len(data["results"]) == 1
    r = data["results"][0]
    assert r["configuration"] == "RO_B"
    assert r["max_timestep_ps"] == 0.125
    files.append(OUT / "summary.json")

for name in ["experiment.spice", "ngspice.log"]:
    p = OUT / "RO_B/step_0.125ps" / name
    if p.is_file():
        files.append(p)

archive = ROOT / "results/BL05/BL05A_solver_test.tar.gz"

with tarfile.open(archive, "w:gz") as tar:
    for p in files:
        tar.add(p, arcname=str(p.relative_to(ROOT)))

print("Archive:", archive, flush=True)

assert run.returncode == 0, "Simulation failed"

print("PASS: Controlled solver experiment completed")
