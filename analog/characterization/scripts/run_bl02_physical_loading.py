from pathlib import Path
import subprocess
import hashlib
import json
import math
import csv
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL02"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip() == "ken-dev"

OUT.mkdir(parents=True, exist_ok=True)

DEVICE_PATH = (
    ROOT / "datasets/BL01/reference_device_TT.json"
)

REFERENCE_PATH = (
    ROOT / "results/BL01/E03/summary.json"
)

device = json.loads(DEVICE_PATH.read_text())
reference = json.loads(REFERENCE_PATH.read_text())

assert reference["numerical_status"] == "PASS"

conditions = device["conditions"]

assert conditions["process"] == "TT"

VDD = conditions["supply_V"]
TEMP = conditions["temperature_C"]

WN = conditions["nmos_width_um"]
LN = conditions["nmos_length_um"]

WP = conditions["pmos_width_um"]
LP = conditions["pmos_length_um"]

assert VDD == 1.2
assert TEMP == 27

THRESHOLD = VDD / 2

SLEW_PS = reference["input_transition_ps"]

assert SLEW_PS == 20

TOLERANCE_PCT = 0.1


def crossings(rows, column, level, direction):

    events = []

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

            events.append(
                a[0] + alpha * (b[0] - a[0])
            )

    return events


def unique_crossing(events, start, stop):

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
            times, times[1:],
            values, values[1:]
        )
    )


def inverter(name, input_node, output_node, supply):

    return f"""
XN{name} {output_node} {input_node} 0 0 sg13_lv_nmos
+ w={WN}u l={LN}u ng=1 m=1

XP{name} {output_node} {input_node} {supply} {supply} sg13_lv_pmos
+ w={WP}u l={LP}u ng=1 m=1
"""


results = []

for fanout in [1, 2]:

    for step_ps in [0.5, 0.25]:

        work = (
            OUT / f"fanout_{fanout}"
            / f"step_{step_ps:g}ps"
        )

        work.mkdir(parents=True, exist_ok=True)

        netlist = work / "experiment.spice"
        data = work / "waveform.dat"
        log = work / "ngspice.log"

        # Separate ideal supply sources permit
        # driver and receiver energy measurements.

        receivers = ""
        vectors = ""

        for i in range(1, fanout + 1):

            receivers += f"""
VLOAD{i} vddl{i} 0 {VDD}

* Zero-volt input current sensor.
VSENSE{i} x g{i} 0
"""

            receivers += inverter(
                f"L{i}", f"g{i}", f"y{i}", f"vddl{i}"
            )

            vectors += (
                f" v(y{i}) i(VSENSE{i}) i(VLOAD{i})"
            )

        text = f"""BL02 physical fanout {fanout}
.lib /foss/pdks/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib mos_tt
.temp {TEMP}

VDRV vddd 0 {VDD}

VIN in 0 PULSE(0 {VDD} 1n {SLEW_PS}p {SLEW_PS}p 1n 4n)

{inverter("D", "in", "x", "vddd")}

{receivers}

.control
set wr_vecnames
set wr_singlescale
set numdgt=15

tran {step_ps}p 4n 0 {step_ps}p

wrdata {data.relative_to(ROOT)} v(in) v(x) i(VDRV){vectors}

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

        assert data.is_file()

        lines = data.read_text().splitlines()

        expected_header = [
            "time", "v(in)", "v(x)", "i(vdrv)"
        ]

        for i in range(1, fanout + 1):

            expected_header.extend([
                f"v(y{i})",
                f"i(vsense{i})",
                f"i(vload{i})"
            ])

        assert (
            lines[0].lower().split()
            == expected_header
        ), lines[0]

        rows = [
            [float(x) for x in line.split()]
            for line in lines[1:]
            if line.strip()
        ]

        assert len(rows) > 2

        assert all(
            len(r) == 4 + 3 * fanout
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

        tr = unique_crossing(
            crossings(rows, 1, THRESHOLD, "rise"),
            0, times[-1]
        )

        tf = unique_crossing(
            crossings(rows, 1, THRESHOLD, "fall"),
            tr, times[-1]
        )

        xf = unique_crossing(
            crossings(rows, 2, THRESHOLD, "fall"),
            tr, tf
        )

        xr = unique_crossing(
            crossings(rows, 2, THRESHOLD, "rise"),
            tf, times[-1]
        )

        tphl = (xf - tr) * 1e12
        tplh = (xr - tf) * 1e12

        assert tphl > 0 and tplh > 0

        fall90 = unique_crossing(
            crossings(rows, 2, 0.9 * VDD, "fall"),
            1e-9, xf
        )

        fall10 = unique_crossing(
            crossings(rows, 2, 0.1 * VDD, "fall"),
            xf, tf
        )

        rise10 = unique_crossing(
            crossings(rows, 2, 0.1 * VDD, "rise"),
            2.02e-9, xr
        )

        rise90 = unique_crossing(
            crossings(rows, 2, 0.9 * VDD, "rise"),
            xr, times[-1]
        )

        driver_energy = integrate(
            times,
            [-VDD * r[3] for r in rows]
        )

        load_energy = 0.0
        load_details = []

        for i in range(fanout):

            y_col = 4 + 3 * i
            gate_col = y_col + 1
            supply_col = y_col + 2

            yr = unique_crossing(
                crossings(
                    rows, y_col, THRESHOLD, "rise"
                ),
                xf, tf
            )

            yf = unique_crossing(
                crossings(
                    rows, y_col, THRESHOLD, "fall"
                ),
                xr, times[-1]
            )

            energy = integrate(
                times,
                [-VDD * r[supply_col] for r in rows]
            )

            load_energy += energy

            # Split at the settled input-high interval.
            # These are raw terminal-current integrals,
            # including any conductive gate current.

            split = 1.8e-9

            falling_rows = [
                r for r in rows if r[0] <= split
            ]

            rising_rows = [
                r for r in rows if r[0] >= split
            ]

            qfall = integrate(
                [r[0] for r in falling_rows],
                [r[gate_col] for r in falling_rows]
            )

            qrise = integrate(
                [r[0] for r in rising_rows],
                [r[gate_col] for r in rising_rows]
            )

            load_details.append({
                "receiver": i + 1,
                "tphl_ps": (yf - xr) * 1e12,
                "tplh_ps": (yr - xf) * 1e12,
                "raw_falling_gate_charge_fC":
                    qfall * 1e15,
                "raw_rising_gate_charge_fC":
                    qrise * 1e15,
                "output_min_V":
                    min(r[y_col] for r in rows),
                "output_max_V":
                    max(r[y_col] for r in rows),
                "supply_energy_4ns_fJ":
                    energy * 1e15
            })

        ideal = next(
            r for r in reference["results"]
            if r["load_index"] == fanout
            and r["max_timestep_ps"] == 0.25
        )

        result = {
            "fanout": fanout,
            "max_timestep_ps": step_ps,
            "points": len(rows),
            "tphl_ps": tphl,
            "tplh_ps": tplh,
            "mean_delay_ps": (tphl + tplh) / 2,
            "fall_time_ps":
                (fall10 - fall90) * 1e12,
            "rise_time_ps":
                (rise90 - rise10) * 1e12,
            "output_min_V": min(r[2] for r in rows),
            "output_max_V": max(r[2] for r in rows),
            "driver_energy_4ns_fJ":
                driver_energy * 1e15,
            "receiver_energy_4ns_fJ":
                load_energy * 1e15,
            "total_supply_energy_4ns_fJ":
                (driver_energy + load_energy) * 1e15,
            "ideal_cap_reference_fF":
                ideal["external_cap_fF"],
            "fall_delay_vs_ideal_cap_pct":
                100 * (tphl / ideal["tphl_ps"] - 1),
            "rise_delay_vs_ideal_cap_pct":
                100 * (tplh / ideal["tplh_ps"] - 1),
            "receivers": load_details
        }

        results.append(result)

        print(json.dumps(result, indent=2))


metrics = [
    "tphl_ps",
    "tplh_ps",
    "fall_time_ps",
    "rise_time_ps"
]

checks = []

for fanout in [1, 2]:

    coarse, fine = [
        r for r in results
        if r["fanout"] == fanout
    ]

    differences = {
        key:
            100 * abs(coarse[key] - fine[key])
            / abs(fine[key])
        for key in metrics
    }

    maximum = max(differences.values())

    checks.append({
        "fanout": fanout,
        "relative_differences_pct": differences,
        "max_difference_pct": maximum,
        "status":
            "PASS" if maximum <= TOLERANCE_PCT
            else "FAIL"
    })

passed = all(
    r["status"] == "PASS" for r in checks
)

summary = {
    "experiment": "BL02_physical_loading",
    "conditions": conditions,
    "input_transition_ps": SLEW_PS,
    "numerical_tolerance_pct": TOLERANCE_PCT,
    "numerical_status": "PASS" if passed else "FAIL",
    "checks": checks,
    "results": results,
    "provenance": {
        str(p.relative_to(ROOT)):
            hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [DEVICE_PATH, REFERENCE_PATH]
    },
    "limitations": [
        "Reference geometry only.",
        "Receiver outputs externally unloaded.",
        "Not a closed ring oscillator.",
        "Raw gate charge includes conductive current.",
        "Numerical acceptance applies to driver timing.",
        "Voltage reliability limits not yet assessed."
    ]
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

flat = [
    {
        k: v for k, v in r.items()
        if k != "receivers"
    }
    for r in results
]

with (OUT / "loading_summary.csv").open(
    "w", newline=""
) as f:

    writer = csv.DictWriter(
        f, fieldnames=list(flat[0])
    )

    writer.writeheader()
    writer.writerows(flat)

print("\n=== BL02 NUMERICAL VERIFICATION ===")
print(json.dumps(checks, indent=2))

assert passed, "Timestep refinement required"

print("\nPASS: BL02 physical loading characterization")
