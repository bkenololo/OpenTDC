from pathlib import Path
from bisect import bisect_right
import subprocess
import math
import json
import csv
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL01/E02/B"

branch = subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip()

assert branch == "ken-dev"

OUT.mkdir(parents=True, exist_ok=True)

VDD = 1.2

CASES = [
    ("B01_FIXED_LOW", 0.0, 0.0),
    ("B02_FIXED_HIGH", 1.2, 1.2),
    ("B03_OPPOSING", 1.2, 0.0),
]

STEPS_PS = [0.5, 0.25]

MODEL = """
.lib /foss/pdks/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib mos_tt
.temp 27

VSUP vdd 0 1.2

XN out gate 0 0 sg13_lv_nmos
+ w=0.35u l=0.34u ng=1 m=1

XP out gate vdd vdd sg13_lv_pmos
+ w=0.35u l=0.28u ng=1 m=1
"""

def run_spice(work, name, text, data_name):

    work.mkdir(parents=True, exist_ok=True)

    netlist = work / f"{name}.spice"
    log = work / f"{name}.log"
    data = work / data_name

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

    return data


def read_data(path, expected_header):

    lines = path.read_text().splitlines()

    assert lines[0].split() == expected_header, (
        path, lines[0]
    )

    rows = [
        [float(x) for x in line.split()]
        for line in lines[1:]
        if line.strip()
    ]

    assert len(rows) > 2

    for row in rows:
        assert len(row) == len(expected_header)
        assert all(math.isfinite(x) for x in row)

    assert all(
        b[0] > a[0]
        for a, b in zip(rows, rows[1:])
    )

    return rows


def interpolate(xs, ys, x):

    assert xs[0] - 1e-9 <= x <= xs[-1] + 1e-9

    if x <= xs[0]:
        return ys[0]

    if x >= xs[-1]:
        return ys[-1]

    i = bisect_right(xs, x) - 1

    alpha = (
        (x - xs[i]) /
        (xs[i+1] - xs[i])
    )

    return ys[i] + alpha * (
        ys[i+1] - ys[i]
    )


def integrate_window(times, values, start, stop):

    assert times[0] <= start < stop <= times[-1]

    selected_t = [start]
    selected_y = [
        interpolate(times, values, start)
    ]

    for t, y in zip(times, values):
        if start < t < stop:
            selected_t.append(t)
            selected_y.append(y)

    selected_t.append(stop)
    selected_y.append(
        interpolate(times, values, stop)
    )

    return sum(
        0.5 * (b - a) * (ya + yb)
        for a, b, ya, yb in zip(
            selected_t,
            selected_t[1:],
            selected_y,
            selected_y[1:]
        )
    )


results = []

for case, vd_start, vd_end in CASES:

    case_dir = OUT / case
    case_dir.mkdir(exist_ok=True)

    # DC reference for conductive gate current.
    # Drain follows the same imposed Vg trajectory.
    slope = (vd_end - vd_start) / VDD

    dc_path = (
        case_dir / "gate_leakage.dat"
    ).relative_to(ROOT)

    dc_text = f"""BL01-E02B {case} DC reference
{MODEL}

VG gate 0 0

VOFF offset 0 {vd_start}
ED out offset gate 0 {slope}

.control
set wr_vecnames
set wr_singlescale
set numdgt=15

dc VG 0 1.2 0.0025

let vg_v = v(gate)
let vd_v = v(out)
let ig_a = -i(VG)

wrdata {dc_path} vg_v vd_v ig_a

quit
.endc
.end
"""

    dc_data = run_spice(
        case_dir,
        "dc_reference",
        dc_text,
        "gate_leakage.dat"
    )

    dc_rows = read_data(
        dc_data,
        ["v-sweep", "vg_v", "vd_v", "ig_a"]
    )

    assert len(dc_rows) == 481

    for i, row in enumerate(dc_rows):
        assert abs(row[0] - i * 0.0025) < 1e-8
        assert abs(row[1] - row[0]) < 1e-8
        assert abs(
            row[2] - (vd_start + slope * row[1])
        ) < 1e-8

    dc_vg = [r[1] for r in dc_rows]
    dc_ig = [r[3] for r in dc_rows]

    for step_ps in STEPS_PS:

        label = f"step_{step_ps:g}ps"
        work = case_dir / label

        path = (
            work / "gate_charge.dat"
        ).relative_to(ROOT)

        tran_text = f"""BL01-E02B {case} {label}
{MODEL}

VG gate 0 PWL(
+ 0     0
+ 100p  0
+ 200p  1.2
+ 400p  1.2
+ 500p  0
+ 700p  0
+ )

VD out 0 PWL(
+ 0     {vd_start}
+ 100p  {vd_start}
+ 200p  {vd_end}
+ 400p  {vd_end}
+ 500p  {vd_start}
+ 700p  {vd_start}
+ )

.control
set wr_vecnames
set wr_singlescale
set numdgt=15

tran {step_ps}p 700p 0 {step_ps}p

let vg_v = v(gate)
let vd_v = v(out)
let ig_a = -i(VG)

wrdata {path} vg_v vd_v ig_a

quit
.endc
.end
"""

        data = run_spice(
            work,
            "transient",
            tran_text,
            "gate_charge.dat"
        )

        rows = read_data(
            data,
            ["time", "vg_v", "vd_v", "ig_a"]
        )

        times = [r[0] for r in rows]
        gate = [r[1] for r in rows]
        drain = [r[2] for r in rows]
        ig = [r[3] for r in rows]

        assert abs(times[0]) < 1e-15
        assert abs(times[-1] - 700e-12) < 1e-15

        max_dt = max(
            b - a
            for a, b in zip(times, times[1:])
        )

        assert max_dt <= step_ps * 1e-12 * 1.001

        for vg, vd in zip(gate, drain):

            assert -1e-8 <= vg <= VDD + 1e-8

            assert abs(
                vd - (vd_start + slope * vg)
            ) < 1e-8

        leakage = [
            interpolate(dc_vg, dc_ig, vg)
            for vg in gate
        ]

        charge_current = [
            total - conductive
            for total, conductive in zip(
                ig, leakage
            )
        ]

        # Include post-transition settling.
        rise_window = (100e-12, 400e-12)
        fall_window = (400e-12, 700e-12)

        qr = integrate_window(
            times, charge_current, *rise_window
        )

        qf = integrate_window(
            times, charge_current, *fall_window
        )

        qr_raw = integrate_window(
            times, ig, *rise_window
        )

        qf_raw = integrate_window(
            times, ig, *fall_window
        )

        assert qr > 0
        assert qf < 0

        closure_pct = (
            100 * abs(qr + qf) /
            max(abs(qr), abs(qf))
        )

        result = {
            "case": case,
            "max_timestep_ps": step_ps,
            "points": len(rows),
            "drain_start_V": vd_start,
            "drain_end_V": vd_end,
            "rise_charge_fC": qr * 1e15,
            "fall_charge_fC": qf * 1e15,
            "rise_raw_charge_fC": qr_raw * 1e15,
            "fall_raw_charge_fC": qf_raw * 1e15,
            "rise_ceff_fF": qr / VDD * 1e15,
            "fall_ceff_fF": -qf / VDD * 1e15,
            "charge_closure_pct": closure_pct,
            "peak_abs_dc_gate_current_A": max(
                abs(x) for x in dc_ig
            )
        }

        results.append(result)

        print(
            json.dumps(result, indent=2),
            flush=True
        )

        with (work / "processed_charge.csv").open(
            "w", newline=""
        ) as f:

            writer = csv.writer(f)

            writer.writerow([
                "time_s",
                "gate_V",
                "drain_V",
                "total_gate_current_A",
                "dc_gate_current_A",
                "corrected_gate_current_A"
            ])

            writer.writerows(zip(
                times,
                gate,
                drain,
                ig,
                leakage,
                charge_current
            ))


# Numerical verification.
TOLERANCE_PCT = 0.1
CLOSURE_TOLERANCE_PCT = 0.1

checks = []

for case, _, _ in CASES:

    coarse, fine = [
        r for r in results
        if r["case"] == case
    ]

    differences = {}

    for key in [
        "rise_charge_fC",
        "fall_charge_fC",
        "rise_ceff_fF",
        "fall_ceff_fF"
    ]:

        differences[key] = (
            100 * abs(coarse[key] - fine[key])
            / abs(fine[key])
        )

    max_difference = max(differences.values())

    passed = (
        max_difference <= TOLERANCE_PCT
        and fine["charge_closure_pct"]
        <= CLOSURE_TOLERANCE_PCT
    )

    checks.append({
        "case": case,
        "relative_differences_pct": differences,
        "max_difference_pct": max_difference,
        "fine_charge_closure_pct":
            fine["charge_closure_pct"],
        "status": "PASS" if passed else "FAIL"
    })


passed = all(
    c["status"] == "PASS"
    for c in checks
)

summary = {
    "experiment": "BL01-E02-B",
    "process": "TT",
    "temperature_C": 27,
    "supply_V": VDD,
    "nmos_width_um": 0.35,
    "nmos_length_um": 0.34,
    "pmos_width_um": 0.35,
    "pmos_length_um": 0.28,
    "transition_duration_ps": 100,
    "timestep_tolerance_pct": TOLERANCE_PCT,
    "charge_closure_tolerance_pct":
        CLOSURE_TOLERANCE_PCT,
    "status": "PASS" if passed else "FAIL",
    "checks": checks,
    "results": results
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

with (OUT / "charge_summary.csv").open(
    "w", newline=""
) as f:

    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )

    writer.writeheader()
    writer.writerows(results)

print("\n=== E02-B VERIFICATION ===")
print(json.dumps(checks, indent=2))

assert passed, "Charge verification requires review"

print("\nPASS: BL01-E02-B charge characterization")
