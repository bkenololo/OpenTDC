from pathlib import Path
import subprocess
import sys
import tarfile
import json
import time
import re
import math
import traceback

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/A_R03/FF"
PREV = ROOT / "results/BL05/A_solver_test/FF"
SOURCE = ROOT / "scripts/bl05a_ff_solver.py"
RUNNER = ROOT / "scripts/bl05a_ff_r03.py"
ARCHIVE = ROOT / "results/BL05/BL05A_R03.tar.gz"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

assert SOURCE.is_file()
assert (PREV / "summary.json").is_file()

OUT.mkdir(parents=True, exist_ok=True)

def main():

    code = SOURCE.read_text()

    old = 'OUT = ROOT / "results/BL05/A_solver_test/FF"'
    new = 'OUT = ROOT / "results/BL05/A_R03/FF"'

    assert code.count(old) == 1
    code = code.replace(old, new)

    code, count = re.subn(
        r'for (\w+) in \[0\.125\]',
        r'for \1 in [0.0625]',
        code
    )

    assert count == 1, "Unexpected timestep loop"

    assert "reltol=1e-5" in code
    assert "vntol=1e-8" in code
    assert "abstol=1e-14" in code

    compile(code, str(RUNNER), "exec")
    RUNNER.write_text(code)

    print("=== BL05-A-R03 ===", flush=True)
    print("Configuration: FF RO-B", flush=True)
    print("Maximum timestep: 0.0625 ps", flush=True)
    print("Solver tolerance: unchanged", flush=True)

    started = time.monotonic()

    with (OUT / "execution.log").open("w") as log:

        with subprocess.Popen(
            [sys.executable, "-u", str(RUNNER)],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT
        ) as proc:

            while True:
                try:
                    rc = proc.wait(timeout=15)
                    break

                except subprocess.TimeoutExpired:

                    elapsed = time.monotonic() - started

                    print(
                        f"[RUNNING] PID={proc.pid} "
                        f"elapsed={elapsed:.0f}s",
                        flush=True
                    )

    assert rc == 0, "Simulation failed"

    print("Simulation complete. Verifying...", flush=True)

    a = json.loads(
        (PREV / "summary.json").read_text()
    )["results"]

    b = json.loads(
        (OUT / "summary.json").read_text()
    )["results"]

    assert len(a) == len(b) == 1

    a, b = a[0], b[0]

    assert a["configuration"] == b["configuration"] == "RO_B"
    assert a["max_timestep_ps"] == 0.125
    assert b["max_timestep_ps"] == 0.0625

    errors = {}

    def compare(name, x, y):

        assert math.isfinite(x)
        assert math.isfinite(y)
        assert y != 0

        errors[name] = 100 * abs(x - y) / abs(y)

    for interface in ["core", "observed"]:

        x, y = a[interface], b[interface]

        assert x["edge_order"] == y["edge_order"]

        assert (
            x["phase_states_q0_to_q8"]
            == y["phase_states_q0_to_q8"]
        )

        for metric in [
            "period_ps",
            "frequency_GHz",
            "mean_bin_ps"
        ]:
            compare(
                f"{interface}.{metric}",
                x[metric], y[metric]
            )

        assert len(x["bin_widths_ps"]) == 18
        assert len(y["bin_widths_ps"]) == 18

        for i, (u, v) in enumerate(zip(
            x["bin_widths_ps"],
            y["bin_widths_ps"]
        )):
            assert u > 0 and v > 0
            compare(f"{interface}.bin_{i}", u, v)

    for group in ["core_nodes", "buffer_nodes"]:

        assert len(a[group]) == len(b[group]) == 9

        for i, (x, y) in enumerate(zip(
            a[group], b[group]
        )):
            for metric in [
                "mean_rise_time_ps",
                "mean_fall_time_ps",
                "duty_cycle_pct"
            ]:
                compare(
                    f"{group}.{i}.{metric}",
                    x[metric], y[metric]
                )

    for metric in [
        "core_power_uW",
        "buffer_power_uW",
        "total_power_uW"
    ]:
        compare(metric, a[metric], b[metric])

    assert len(errors) == 99

    tolerance = 0.1
    worst = max(errors, key=errors.get)

    failed = {
        k: v for k, v in errors.items()
        if v > tolerance
    }

    report = {
        "experiment": "BL05-A-R03",
        "coarse_timestep_ps": 0.125,
        "fine_timestep_ps": 0.0625,
        "tolerance_pct": tolerance,
        "metrics_checked": len(errors),
        "phase_sequence_identical": True,
        "edge_order_identical": True,
        "worst_metric": worst,
        "max_relative_difference_pct": errors[worst],
        "failed_metrics": failed,
        "relative_differences_pct": errors,
        "status": "FAIL" if failed else "PASS"
    }

    (OUT / "convergence_summary.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )

    compact = {
        k: v for k, v in report.items()
        if k != "relative_differences_pct"
    }

    output = json.dumps(compact, indent=2)

    (OUT / "verification.log").write_text(output + "\n")

    print(output, flush=True)

    return not failed


passed = False

try:
    passed = main()

except Exception:
    error = traceback.format_exc()
    (OUT / "failure.log").write_text(error)
    print(error, flush=True)

finally:

    files = [
        Path(__file__),
        SOURCE,
        RUNNER,
        PREV / "summary.json",
        PREV / "RO_B/step_0.125ps/experiment.spice",
        OUT / "summary.json",
        OUT / "execution.log",
        OUT / "verification.log",
        OUT / "convergence_summary.json",
        OUT / "failure.log",
        OUT / "RO_B/step_0.0625ps/experiment.spice",
        OUT / "RO_B/step_0.0625ps/ngspice.log"
    ]

    with tarfile.open(ARCHIVE, "w:gz") as tar:
        for p in files:
            if p.is_file():
                tar.add(
                    p,
                    arcname=str(p.relative_to(ROOT))
                )

    print(f"\nArchive: {ARCHIVE}", flush=True)

sys.exit(0 if passed else 1)
