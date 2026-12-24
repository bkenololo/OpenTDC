from pathlib import Path
import subprocess
import sys
import re
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/A_refinement/FF"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

source = ROOT / "scripts/bl05a_ff.py"
assert source.is_file()

code = source.read_text()

old = 'OUT = ROOT / "results/BL05/A/FF"'
new = 'OUT = ROOT / "results/BL05/A_refinement/FF"'

assert code.count(old) == 1
code = code.replace(old, new)

# Restrict simulation to buffered configuration.
code, n = re.subn(
    r'for buffered in [\[\(]False,\s*True[\]\)]',
    'for buffered in [True]',
    code
)
assert n == 1, "Inspect buffered configuration loop"

# Run only the finer timestep.
code, n = re.subn(
    r'for (\w+) in [\[\(]0\.5,\s*0\.25[\]\)]',
    r'for \1 in [0.125]',
    code
)
assert n == 1, "Inspect timestep loop"

runner = ROOT / "scripts/bl05a_ff_refined.py"

compile(code, str(runner), "exec")
runner.write_text(code)

OUT.mkdir(parents=True, exist_ok=True)

print("Running FF RO-B at 0.125 ps...", flush=True)

with (OUT / "execution.log").open("w") as log:
    run = subprocess.run(
        [sys.executable, "-u", str(runner)],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT
    )

assert run.returncode == 0, (
    "Simulation failed. Inspect execution.log"
)

data = json.loads((OUT / "summary.json").read_text())

assert len(data["results"]) == 1
result = data["results"][0]

assert result["configuration"] == "RO_B"
assert result["max_timestep_ps"] == 0.125

print("PASS: FF RO-B refinement completed")
print("Results:", OUT)
