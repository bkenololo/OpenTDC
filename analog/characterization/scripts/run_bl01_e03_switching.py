from pathlib import Path
import subprocess
import json
import math
import csv
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL01/E03"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip() == "ken-dev"

dataset = json.loads(
    (ROOT / "datasets/BL01/reference_device_TT.json")
    .read_text()
)

drive = dataset["drive_current"]

cg = dataset["analytical_reference"][
    "opposing_gate_ceff_mean_fF"
]

VDD = 1.2
THRESHOLD = VDD / 2

OUT.mkdir(parents=True, exist_ok=True)

def crossings(rows, column, level, direction):

    result = []

    for a, b in zip(rows, rows[1:]):

        va = a[column]
        vb = b[column]

        hit = (
            va < level <= vb
            if direction == "rise"
            else va > level >= vb
        )

        if hit:
            alpha = (level - va) / (vb - va)

            result.append(
                a[0] + alpha * (b[0] - a[0])
            )

    return result


def first_after(events, start, stop):

    selected = [
        t for t in events
        if start <= t < stop
    ]

    assert len(selected) == 1, selected

    return selected[0]


def integrate(times, values):

    return sum(
        0.5 * (b - a) * (ya + yb)
        for a, b, ya, yb in zip(
            times,
            times[1:],
            values,
            values[1:]
        )
    )


results = []

for load_index in [0, 1, 2]:

    cap_fF = load_index * cg

    for step_ps in [0.5, 0.25]:

        work = (
            OUT / f"load_{load_index}"
            / f"step_{step_ps:g}ps"
        )

        work.mkdir(parents=True, exist_ok=True)

        netlist = work / "experiment.spice"
        data = work / "waveform.dat"
        log = work / "ngspice.log"

        # Omit capacitor entirely for zero load.
        load = (
            f"CL out 0 {cap_fF:.15g}f"
            if cap_fF > 0 else ""
        )

        text = f"""BL01-E03 load {load_index}
.lib /foss/pdks/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib mos_tt
.temp 27

VSUP vdd 0 1.2
VIN in 0 PULSE(0 1.2 1n 20p 20p 1n 4n)

XN out in 0 0 sg13_lv_nmos
+ w=0.35u l=0.34u ng=1 m=1

XP out in vdd vdd sg13_lv_pmos
+ w=0.35u l=0.28u ng=1 m=1

{load}

.control
set wr_vecnames
set wr_singlescale
set numdgt=15

tran {step_ps}p 4n 0 {step_ps}p

let vin_v = v(in)
let vout_v = v(out)
let isupply_a = -i(VSUP)

wrdata {data.relative_to(ROOT)} vin_v vout_v isupply_a

quit
.endc
.end
"""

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
            raise RuntimeError(log_text[:4000])

        lines = data.read_text().splitlines()

        assert lines[0].split() == [
            "time", "vin_v", "vout_v", "isupply_a"
        ]

        rows = [
            [float(x) for x in line.split()]
            for line in lines[1:]
            if line.strip()
        ]

        assert len(rows) > 2

        assert all(
            len(r) == 4
            and all(math.isfinite(x) for x in r)
            for r in rows
        )

        times = [r[0] for r in rows]

        assert abs(times[0]) < 1e-15
        assert abs(times[-1] - 4e-9) < 1e-15

        assert all(
            b > a for a, b in zip(times, times[1:])
        )

        assert max(
            b - a for a, b in zip(times, times[1:])
        ) <= step_ps * 1e-12 * 1.001

        in_rise = crossings(
            rows, 1, THRESHOLD, "rise"
        )

        in_fall = crossings(
            rows, 1, THRESHOLD, "fall"
        )

        assert len(in_rise) == 1
        assert len(in_fall) == 1

        tr = in_rise[0]
        tf = in_fall[0]

        out_fall = first_after(
            crossings(rows, 2, THRESHOLD, "fall"),
            tr, tf
        )

        out_rise = first_after(
            crossings(rows, 2, THRESHOLD, "rise"),
            tf, times[-1]
        )

        tphl = (out_fall - tr) * 1e12
        tplh = (out_rise - tf) * 1e12

        assert tphl > 0 and tplh > 0

        # Output 90%-10% falling transition.
        fall90 = first_after(
            crossings(rows, 2, 0.9 * VDD, "fall"),
            1e-9, out_fall
        )

        fall10 = first_after(
            crossings(rows, 2, 0.1 * VDD, "fall"),
            out_fall, tf
        )

        # Output 10%-90% rising transition.
        rise10 = first_after(
            crossings(rows, 2, 0.1 * VDD, "rise"),
            2.02e-9, out_rise
        )

        rise90 = first_after(
            crossings(rows, 2, 0.9 * VDD, "rise"),
            out_rise, times[-1]
        )

        energy_J = integrate(
            times,
            [VDD * r[3] for r in rows]
        )

        result = {
            "load_index": load_index,
            "external_cap_fF": cap_fF,
            "max_timestep_ps": step_ps,
            "points": len(rows),
            "tphl_ps": tphl,
            "tplh_ps": tplh,
            "mean_delay_ps": (tphl + tplh) / 2,
            "fall_time_ps": (fall10 - fall90) * 1e12,
            "rise_time_ps": (rise90 - rise10) * 1e12,
            "vout_min_V": min(r[2] for r in rows),
            "vout_max_V": max(r[2] for r in rows),
            "supply_energy_4ns_fJ": energy_J * 1e15
        }

        results.append(result)

        print(json.dumps(result, indent=2))


# Timestep sensitivity verification.
metrics = [
    "tphl_ps",
    "tplh_ps",
    "fall_time_ps",
    "rise_time_ps"
]

checks = []

for load_index in [0, 1, 2]:

    coarse, fine = [
        r for r in results
        if r["load_index"] == load_index
    ]

    errors = {
        key: 100 * abs(coarse[key] - fine[key])
        / abs(fine[key])
        for key in metrics
    }

    checks.append({
        "load_index": load_index,
        "relative_differences_pct": errors,
        "max_difference_pct": max(errors.values())
    })


fine = [
    r for r in results
    if r["max_timestep_ps"] == 0.25
]

slopes = []

for a, b in zip(fine, fine[1:]):

    dc = (
        b["external_cap_fF"]
        - a["external_cap_fF"]
    )

    fall_slope = (
        b["tphl_ps"] - a["tphl_ps"]
    ) / dc

    rise_slope = (
        b["tplh_ps"] - a["tplh_ps"]
    ) / dc

    slopes.append({
        "from_load": a["load_index"],
        "to_load": b["load_index"],
        "fall_slope_ps_per_fF": fall_slope,
        "rise_slope_ps_per_fF": rise_slope,
        "fall_model_difference_pct":
            100 * (
                fall_slope
                / drive["fall_delay_ps_per_fF"] - 1
            ),
        "rise_model_difference_pct":
            100 * (
                rise_slope
                / drive["rise_delay_ps_per_fF"] - 1
            )
    })

# Numerical tolerance only.
# Model prediction differences are reported,
# not automatically classified as simulator errors.

tolerance_pct = 0.1

passed = all(
    r["max_difference_pct"] <= tolerance_pct
    for r in checks
)

summary = {
    "experiment": "BL01-E03",
    "input_transition_ps": 20,
    "numerical_tolerance_pct": tolerance_pct,
    "numerical_status": "PASS" if passed else "FAIL",
    "checks": checks,
    "incremental_delay_slopes": slopes,
    "results": results
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

with (OUT / "switching_summary.csv").open(
    "w", newline=""
) as f:

    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )

    writer.writeheader()
    writer.writerows(results)

print("\n=== NUMERICAL VERIFICATION ===")
print(json.dumps(checks, indent=2))

print("\n=== MODEL COMPARISON ===")
print(json.dumps(slopes, indent=2))

assert passed, "Timestep refinement required"

print("\nPASS: BL01-E03 numerical validation")
