from pathlib import Path
import subprocess
import math
import json
import csv
import re

ROOT = Path(__file__).resolve().parents[1]

SOURCE = (
    ROOT / "netlists/bl01_e02c_output_admittance.spice"
)

OUT = ROOT / "results/BL01/E02/C"

branch = subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip()

assert branch == "ken-dev"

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
    data = work / "output_admittance.dat"
    log = work / "ngspice.log"

    text = replace_once(
        source,
        "VG gate 0 DC 0.6 AC 0",
        f"VG gate 0 DC {vg:g} AC 0"
    )

    text = replace_once(
        text,
        "VD out 0 DC 0.6 AC 1",
        f"VD out 0 DC {vd:g} AC 1"
    )

    text = replace_once(
        text,
        "results/BL01/E02/C/output_admittance.dat",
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

    if run.returncode != 0 or re.search(
        r"error|cannot compute|undefined parameter",
        log_text,
        re.IGNORECASE
    ):
        raise RuntimeError(
            f"{log}\n{log_text[:4000]}"
        )

    assert data.is_file()
    assert data.stat().st_size > 0

    lines = data.read_text().splitlines()

    assert lines[0].split() == [
        "frequency",
        "gout_s",
        "bout_s",
        "cout_f"
    ], lines[0]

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

    # Signed capacitance is retained.
    # Do not hide unexpected signs using abs().
    dispersion_pct = (
        max(
            100 * abs(row[3] - c_ref) / abs(c_ref)
            for row in rows
        )
        if c_ref != 0
        else None
    )

    f1, g1, b1, c1 = rows[30]

    assert math.isclose(
        f1, 1e9, rel_tol=1e-9
    )

    result = {
        "case": name,
        "gate_bias_V": vg,
        "drain_bias_V": vd,
        "frequency_points": len(rows),
        "cout_1MHz_fF": rows[0][3] * 1e15,
        "cout_1GHz_fF": c1 * 1e15,
        "cout_10GHz_fF": rows[-1][3] * 1e15,
        "max_dispersion_pct": dispersion_pct,
        "gout_1MHz_S": rows[0][1],
        "gout_1GHz_S": g1,
        "gout_10GHz_S": rows[-1][1],
        "bout_1GHz_S": b1,
        "parallel_resistance_1GHz_ohm": (
            1 / g1 if g1 > 0 else None
        ),
        "g_over_b_1GHz": (
            g1 / b1 if b1 != 0 else None
        ),
        "negative_capacitance_points": sum(
            row[3] < 0 for row in rows
        ),
        "negative_conductance_points": sum(
            row[1] < 0 for row in rows
        )
    }

    results.append(result)

    print(json.dumps(result, indent=2))


caps = [
    r["cout_1GHz_fF"]
    for r in results
]

summary = {
    "experiment": "BL01-E02-C",
    "process": "TT",
    "temperature_C": 27,
    "supply_V": 1.2,
    "nmos_width_um": 0.35,
    "nmos_length_um": 0.34,
    "pmos_width_um": 0.35,
    "pmos_length_um": 0.28,
    "case_count": len(results),
    "total_frequency_points": sum(
        r["frequency_points"] for r in results
    ),
    "sampled_cout_min_1GHz_fF": min(caps),
    "sampled_cout_max_1GHz_fF": max(caps),
    "status": "PASS_DATA_VALIDATION",
    "results": results
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

with (OUT / "output_summary.csv").open(
    "w", newline=""
) as f:

    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )

    writer.writeheader()
    writer.writerows(results)

print("\n=== OUTPUT ADMITTANCE SUMMARY ===")
print(json.dumps(summary, indent=2))

print("\nPASS: BL01-E02-C data validation")
