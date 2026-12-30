from pathlib import Path
import subprocess
import math
import json
import csv
import re

ROOT = Path(__file__).resolve().parents[1]

SOURCE = (
    ROOT / "netlists/bl01_e02a_gate_admittance.spice"
)

OUT = ROOT / "results/BL01/E02/A/bias"

branch = subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip()

assert branch == "ken-dev", "Wrong development branch"

OUT.mkdir(parents=True, exist_ok=True)

source = SOURCE.read_text()

CASES = [
    ("LOW",          0.0, 1.2),
    ("HIGH",         1.2, 0.0),
    ("MID",          0.6, 0.6),
    ("MID_OUT_LOW",  0.6, 0.0),
    ("MID_OUT_HIGH", 0.6, 1.2),
]

def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)

results = []

for name, vg, vd in CASES:

    print(f"\n=== {name} ===", flush=True)

    work = OUT / name
    work.mkdir(exist_ok=True)

    netlist = work / "experiment.spice"
    data = work / "gate_admittance.dat"
    log = work / "ngspice.log"

    text = replace_once(
        source,
        "VG gate 0 DC 0.6 AC 1",
        f"VG gate 0 DC {vg:g} AC 1"
    )

    text = replace_once(
        text,
        "VD out 0 DC 0.6 AC 0",
        f"VD out 0 DC {vd:g} AC 0"
    )

    text = replace_once(
        text,
        "let cgg_f = bin_s / (2 * pi * frequency)",
        "let cgg_f = real(bin_s / (2 * pi * frequency))"
    )

    text = replace_once(
        text,
        "results/BL01/E02/A/gate_admittance.dat",
        str(data.relative_to(ROOT))
    )

    netlist.write_text(text)
    data.unlink(missing_ok=True)

    with log.open("w") as f:
        run = subprocess.run(
            ["ngspice", "-b", str(netlist)],
            cwd=ROOT,
            stdout=f,
            stderr=subprocess.STDOUT
        )

    log_text = log.read_text()

    if run.returncode != 0:
        raise RuntimeError(log_text[:4000])

    if re.search(
        r"error|cannot compute|undefined parameter",
        log_text,
        re.IGNORECASE
    ):
        raise RuntimeError(log_text[:4000])

    assert data.is_file(), "Missing data"

    lines = data.read_text().splitlines()

    header = lines[0].split()

    assert header == [
        "frequency",
        "gin_s",
        "bin_s",
        "cgg_f"
    ], header

    rows = [
        [float(x) for x in line.split()]
        for line in lines[1:]
        if line.strip()
    ]

    assert len(rows) == 41

    for i, row in enumerate(rows):

        assert len(row) == 4
        assert all(math.isfinite(x) for x in row)

        freq, conductance, susceptance, cap = row

        expected_freq = 1e6 * 10**(i / 10)

        assert math.isclose(
            freq, expected_freq, rel_tol=1e-9
        )

        assert cap > 0, (name, freq, cap)

        calculated_cap = (
            susceptance / (2 * math.pi * freq)
        )

        assert math.isclose(
            cap,
            calculated_cap,
            rel_tol=1e-9,
            abs_tol=1e-24
        )

    c_ref = rows[0][3]

    max_dispersion_pct = max(
        100 * abs(row[3] - c_ref) / c_ref
        for row in rows
    )

    # Index 30 corresponds to 1 GHz.
    row_1ghz = rows[30]

    assert math.isclose(
        row_1ghz[0], 1e9, rel_tol=1e-9
    )

    result = {
        "case": name,
        "gate_bias_V": vg,
        "drain_bias_V": vd,
        "frequency_points": len(rows),
        "cgg_1MHz_fF": rows[0][3] * 1e15,
        "cgg_1GHz_fF": row_1ghz[3] * 1e15,
        "cgg_10GHz_fF": rows[-1][3] * 1e15,
        "max_dispersion_pct": max_dispersion_pct,
        "g_1GHz_S": row_1ghz[1],
        "b_1GHz_S": row_1ghz[2],
        "g_over_b_1GHz": (
            row_1ghz[1] / row_1ghz[2]
        )
    }

    results.append(result)

    print(json.dumps(result, indent=2))

# Verify reproduction of the original MID experiment.
mid = next(
    r for r in results if r["case"] == "MID"
)

original = (
    ROOT / "results/BL01/E02/A/gate_admittance.dat"
)

original_rows = [
    [float(x) for x in line.split()]
    for line in original.read_text().splitlines()[1:]
    if line.strip()
]

assert len(original_rows) == 41

original_cgg_fF = original_rows[0][3] * 1e15

mid_error_pct = (
    100 * abs(mid["cgg_1MHz_fF"] - original_cgg_fF)
    / abs(original_cgg_fF)
)

assert mid_error_pct <= 0.1, mid_error_pct

caps = [r["cgg_1GHz_fF"] for r in results]

summary = {
    "experiment": "BL01-E02-A02",
    "process": "TT",
    "temperature_C": 27,
    "supply_V": 1.2,
    "nmos_width_um": 0.35,
    "nmos_length_um": 0.34,
    "pmos_width_um": 0.35,
    "pmos_length_um": 0.28,
    "case_count": len(results),
    "mid_reproduction_error_pct": mid_error_pct,
    "sampled_cgg_min_1GHz_fF": min(caps),
    "sampled_cgg_max_1GHz_fF": max(caps),
    "sampled_cgg_ratio": max(caps) / min(caps),
    "status": "PASS",
    "results": results
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

with (OUT / "bias_summary.csv").open(
    "w", newline=""
) as f:
    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )
    writer.writeheader()
    writer.writerows(results)

print("\n=== BIAS CHARACTERIZATION SUMMARY ===")
print(json.dumps(summary, indent=2))

print("\nPASS: BL01-E02-A02 data validation")
