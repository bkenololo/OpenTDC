from pathlib import Path
import subprocess
import json
import math

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL01/E01/convergence"
OUT.mkdir(parents=True, exist_ok=True)

SOURCE = ROOT / "netlists/bl01_e01_drive_current.spice"

branch = subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip()

assert branch == "ken-dev", "Wrong development branch"

source = SOURCE.read_text()

assert source.count("dc VSWEEP 0 1.2 0.01") == 1
assert source.count(
    "results/BL01/E01/drive_current.dat"
) == 1

VDD = 1.2
STEPS = [0.01, 0.005, 0.0025]
TOLERANCE_PCT = 0.1

def integrate_resistance(rows, column):
    selected = [
        row for row in rows
        if row[1] >= VDD / 2 - 1e-9
    ]

    assert abs(selected[0][1] - VDD / 2) < 1e-8

    resistance = sum(
        0.5 * (b[1] - a[1]) *
        (1.0 / a[column] + 1.0 / b[column])
        for a, b in zip(selected, selected[1:])
    )

    assert math.isfinite(resistance)
    assert resistance > 0

    return resistance

results = []

for step in STEPS:
    label = f"step_{step * 1000:g}mV"
    work = OUT / label
    work.mkdir(exist_ok=True)

    netlist = work / "experiment.spice"
    data = work / "drive_current.dat"
    log = work / "ngspice.log"

    relative_data = data.relative_to(ROOT)

    text = source.replace(
        "dc VSWEEP 0 1.2 0.01",
        f"dc VSWEEP 0 1.2 {step}"
    ).replace(
        "results/BL01/E01/drive_current.dat",
        str(relative_data)
    )

    # Auxiliary measurements are unnecessary here.
    # Integration uses the exported DC sweep directly.
    lines = text.splitlines()

    measurement_lines = [
        line for line in lines
        if line.strip().lower().startswith("meas dc ")
    ]

    assert len(measurement_lines) == 4

    text = "\n".join(
        line for line in lines
        if not line.strip().lower().startswith("meas dc ")
    ) + "\n"

    netlist.write_text(text)
    data.unlink(missing_ok=True)

    print(f"\n=== {label} ===", flush=True)

    with log.open("w") as f:
        subprocess.run(
            ["ngspice", "-b", str(netlist)],
            cwd=ROOT,
            stdout=f,
            stderr=subprocess.STDOUT,
            check=True
        )

    log_text = log.read_text().lower()

    for error in [
        "fatal error",
        "error in netlist",
        "undefined parameter",
        "cannot compute substitute",
        "error:"
    ]:
        if error in log_text:
            matching = [
                line for line in log.read_text().splitlines()
                if error in line.lower()
            ]
            raise RuntimeError(
                f"Simulator diagnostic in {log}:\n"
                + "\n".join(matching)
            )

    assert data.exists(), "Missing simulation data"

    lines = data.read_text().splitlines()

    rows = [
        [float(x) for x in line.split()]
        for line in lines[1:]
        if line.strip()
    ]

    expected = round(VDD / step) + 1

    assert len(rows) == expected

    for i, row in enumerate(rows):
        assert len(row) == 4
        assert all(math.isfinite(x) for x in row)
        assert abs(row[0] - row[1]) < 1e-8
        assert abs(row[1] - i * step) < 1e-8

        if i > 0:
            assert row[2] > 0
            assert row[3] > 0

    rn = integrate_resistance(rows, 2)
    rp = integrate_resistance(rows, 3)

    result = {
        "step_mV": step * 1000,
        "points": len(rows),
        "rn_ohm": rn,
        "rp_ohm": rp,
        "rp_rn_ratio": rp / rn
    }

    results.append(result)
    print(json.dumps(result, indent=2))

reference = results[-1]

for result in results:
    for key in ["rn_ohm", "rp_ohm", "rp_rn_ratio"]:
        result[key + "_error_pct"] = (
            100 * abs(result[key] - reference[key])
            / abs(reference[key])
        )

keys = ["rn_ohm", "rp_ohm", "rp_rn_ratio"]

max_error = max(
    result[key + "_error_pct"]
    for result in results[:-1]
    for key in keys
)

summary = {
    "experiment": "BL01-E01",
    "finest_step_mV": STEPS[-1] * 1000,
    "tolerance_pct": TOLERANCE_PCT,
    "maximum_relative_difference_pct": max_error,
    "status": (
        "PASS" if max_error <= TOLERANCE_PCT
        else "FAIL"
    ),
    "results": results
}

(OUT / "convergence_summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print("\n=== CONVERGENCE SUMMARY ===")
print(json.dumps(summary, indent=2))

assert max_error <= TOLERANCE_PCT, (
    "Voltage sampling refinement required"
)

print("\nPASS: BL01-E01 numerical convergence")
