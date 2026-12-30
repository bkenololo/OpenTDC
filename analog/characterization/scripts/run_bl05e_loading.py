from pathlib import Path
import subprocess
import statistics
import hashlib
import json
import math
import re
import gzip
import shutil
import time
import traceback
import threading

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/E"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

source = ROOT / "datasets/BL01/reference_device_TT.json"
device = json.loads(source.read_text())
cond = device["conditions"]

assert cond["process"] == "TT"
# BL05-E: TT, fixed nominal supply, swept temperature.

VDD = cond["supply_V"]
TEMP = cond["temperature_C"]
WN = cond["nmos_width_um"]
LN = cond["nmos_length_um"]
WP = cond["pmos_width_um"]
LP = cond["pmos_length_um"]

N = 9
STOP_NS = 45
THRESHOLD = VDD / 2

OUT.mkdir(parents=True, exist_ok=True)


def inverter(name, vin, vout, supply):

    return f"""
XN{name} {vout} {vin} 0 0 sg13_lv_nmos
+ w={WN}u l={LN}u ng=1 m=1
XP{name} {vout} {vin} {supply} {supply} sg13_lv_pmos
+ w={WP}u l={LP}u ng=1 m=1
"""


def crossings(rows, column, level):

    events = []

    for a, b in zip(rows, rows[1:]):

        va, vb = a[column], b[column]

        if va < level <= vb:
            direction = "rise"
        elif va > level >= vb:
            direction = "fall"
        else:
            continue

        alpha = (level - va) / (vb - va)
        t = a[0] + alpha * (b[0] - a[0])

        events.append((t, direction))

    return events


def value_at(rows, column, t):

    lo, hi = 0, len(rows) - 1

    assert rows[lo][0] <= t <= rows[hi][0]

    while hi - lo > 1:

        mid = (lo + hi) // 2

        if rows[mid][0] <= t:
            lo = mid
        else:
            hi = mid

    a, b = rows[lo], rows[hi]

    alpha = (t - a[0]) / (b[0] - a[0])

    return a[column] + alpha * (
        b[column] - a[column]
    )


def average_power(rows, column, start, stop):

    points = [(start, value_at(rows, column, start))]

    points.extend(
        (r[0], r[column])
        for r in rows if start < r[0] < stop
    )

    points.append(
        (stop, value_at(rows, column, stop))
    )

    charge = sum(
        0.5 * (tb - ta) * (ia + ib)
        for (ta, ia), (tb, ib)
        in zip(points, points[1:])
    )

    return -VDD * charge / (stop - start)


def phase_analysis(rows, offset, start, stop):

    events = []

    for node in range(N):

        events.extend(
            (t, node, edge)
            for t, edge in crossings(
                rows, offset + node, THRESHOLD
            )
            if start <= t < stop
        )

    events.sort()

    anchors = [
        t for t, node, edge in events
        if node == 0 and edge == "rise"
    ]

    assert len(anchors) >= 6, (
        "Insufficient complete cycles", anchors
    )

    cycles = []

    for a, b in zip(anchors, anchors[1:]):

        ev = [
            (t, node, edge)
            for t, node, edge in events
            if a <= t < b
        ]

        assert len(ev) == 18, (
            "Unexpected phase-event count", len(ev)
        )

        for node in range(N):

            for edge in ["rise", "fall"]:

                assert sum(
                    n == node and e == edge
                    for _, n, e in ev
                ) == 1

        times = [t for t, _, _ in ev] + [b]

        widths = [
            (v - u) * 1e12
            for u, v in zip(times, times[1:])
        ]

        assert all(w > 0 for w in widths)

        states = []

        for u, v in zip(times, times[1:]):

            mid = (u + v) / 2

            bits = "".join(
                "1" if value_at(
                    rows, offset + node, mid
                ) > THRESHOLD else "0"
                for node in range(N)
            )

            states.append(bits)

        assert len(set(states)) == 18

        for s1, s2 in zip(
            states, states[1:] + states[:1]
        ):

            assert sum(
                x != y for x, y in zip(s1, s2)
            ) == 1

        cycles.append({
            "period_ps": (b - a) * 1e12,
            "widths_ps": widths,
            "states": states,
            "edge_order": [
                f"q{node}_{edge}"
                for _, node, edge in ev
            ]
        })

    order = cycles[0]["edge_order"]
    states = cycles[0]["states"]

    assert all(
        c["edge_order"] == order
        and c["states"] == states
        for c in cycles
    ), "Phase sequence changes between cycles"

    periods = [c["period_ps"] for c in cycles]

    period = statistics.mean(periods)

    widths = [
        statistics.mean(
            c["widths_ps"][i] for c in cycles
        )
        for i in range(18)
    ]

    mean = period / 18

    assert math.isclose(
        sum(widths), period, rel_tol=1e-9
    )

    dnl = [w / mean - 1 for w in widths]

    inl = [0.0]

    for d in dnl:
        inl.append(inl[-1] + d)

    assert abs(inl[-1]) < 1e-8

    period_span_pct = (
        100 * (max(periods) - min(periods))
        / period
    )

    return {
        "complete_cycles": len(cycles),
        "period_ps": period,
        "frequency_GHz": 1000 / period,
        "mean_bin_ps": mean,
        "period_span_pct": period_span_pct,
        "bin_widths_ps": widths,
        "min_bin_ps": min(widths),
        "max_bin_ps": max(widths),
        "phase_states_q0_to_q8": states,
        "edge_order": order,
        "dnl_lsb": dnl,
        "endpoint_inl_lsb": inl,
        "max_abs_dnl_lsb": max(map(abs, dnl)),
        "max_abs_inl_lsb": max(map(abs, inl)),
        "measurement_start_s": anchors[0],
        "measurement_stop_s": anchors[-1]
    }


def node_metrics(rows, column, start, stop):

    events = crossings(rows, column, THRESHOLD)

    times = [start]

    times.extend(
        t for t, _ in events if start < t < stop
    )

    times.append(stop)

    high_time = sum(
        b - a
        for a, b in zip(times, times[1:])
        if value_at(
            rows, column, (a + b) / 2
        ) > THRESHOLD
    )

    # Pair 10% and 90% crossings with each
    # corresponding 50% transition.

    low = crossings(rows, column, 0.1 * VDD)
    high = crossings(rows, column, 0.9 * VDD)

    rise_times = []
    fall_times = []

    for t, edge in events:

        if not start <= t < stop:
            continue

        if edge == "rise":

            before = [
                u for u, e in low
                if e == "rise" and u <= t
            ]

            after = [
                u for u, e in high
                if e == "rise" and u >= t
            ]

        else:

            before = [
                u for u, e in high
                if e == "fall" and u <= t
            ]

            after = [
                u for u, e in low
                if e == "fall" and u >= t
            ]

        assert before and after, (
            "Incomplete voltage swing", column, edge
        )

        a, b = before[-1], after[0]

        assert not any(
            a < u < b and e != edge
            for u, e in events
        ), "Transition pairing crosses another edge"

        duration = (b - a) * 1e12

        assert duration > 0

        if edge == "rise":
            rise_times.append(duration)
        else:
            fall_times.append(duration)

    values = [
        r[column]
        for r in rows if start <= r[0] <= stop
    ]

    assert rise_times and fall_times and values

    return {
        "duty_cycle_pct":
            100 * high_time / (stop - start),
        "mean_rise_time_ps":
            statistics.mean(rise_times),
        "mean_fall_time_ps":
            statistics.mean(fall_times),
        "voltage_min_V": min(values),
        "voltage_max_V": max(values)
    }



def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

assert VDD == 1.2 and TEMP == 27
charge = device["large_signal_gate_charge"]["B03_OPPOSING"]
CREF_FF = (charge["rise_ceff_fF"] + charge["fall_ceff_fF"]) / 2
assert CREF_FF > 0
POINTS = [("TT", 1.2, 27, k) for k in (1, 2)]
def point_name(process, voltage, temperature, k):
    return f"load_{k}Cref"

baseline_path = ROOT / "results/BL05/B/summary.json"
baseline_data = json.loads(baseline_path.read_text())
baseline = next(r for r in baseline_data["results"] if r["configuration"] == "RO_B" and r["supply_V"] == 1.2 and r["max_timestep_ps"] == 0.0625)
assert baseline_data["status"] == "PASS"

results = []
heartbeat_stop = threading.Event()
def heartbeat():
    while not heartbeat_stop.wait(15):
        print("BL05-E runner alive", flush=True)
threading.Thread(target=heartbeat, daemon=True).start()

for process, voltage, temperature, k in POINTS:
    TEMP = temperature
    VDD = voltage
    THRESHOLD = VDD / 2
    for buffered in [True]:

        name = "RO_B" if buffered else "RO_A"

        for step_ps in [0.125, 0.0625]:

            work = OUT / point_name(process, VDD, TEMP, k) / name / f"step_{step_ps:g}ps"
            work.mkdir(parents=True, exist_ok=False)

            netlist = work / "experiment.spice"
            data = work / "waveform.dat"
            log = work / "ngspice.log"

            circuit = ""

            for i in range(N):

                circuit += inverter(
                    f"R{i}",
                    f"q{(i - 1) % N}",
                    f"q{i}",
                    "vddr"
                )

            vectors = " ".join(
                f"v(q{i})" for i in range(N)
            )

            if buffered:

                circuit += f"\nVBUF vddb 0 {VDD}\n"

                for i in range(N):

                    circuit += inverter(
                        f"B{i}", f"q{i}",
                        f"b{i}", "vddb"
                    )

                for i in range(N):
                    circuit += f"\nCLOAD{i} b{i} 0 {k*CREF_FF:.15g}f\n"

                vectors += " " + " ".join(
                    f"v(b{i})" for i in range(N)
                )

            vectors += " i(VRO)"

            if buffered:
                vectors += " i(VBUF)"

            # Alternating initial node voltages.
            # One inconsistent connection initiates
            # the propagating transition.

            initial = ".ic " + " ".join(
                f"v(q{i})={VDD if i % 2 == 0 else 0}"
                for i in range(N)
            )

            save_names = [f"v(q{i})" for i in range(N)]
            if buffered:
                save_names.extend(f"v(b{i})" for i in range(N))
            save_names.append("i(VRO)")
            if buffered:
                save_names.append("i(VBUF)")
            save_vectors = " ".join(save_names)

            text = f"""BL05-E {name}
    .lib /foss/pdks/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib mos_{process.lower()}
    .temp {TEMP}
    .options reltol=1e-5 vntol=1e-8 abstol=1e-14

    VRO vddr 0 {VDD}

    {circuit}

    {initial}

    .save {save_vectors}
    .control
    set wr_vecnames
    set wr_singlescale
    set numdgt=15

    tran {step_ps}p {STOP_NS}n 0 {step_ps}p uic

    wrdata {data.relative_to(ROOT)} {vectors}

    quit
    .endc
    .end
    """

            netlist.write_text(text)
            data.unlink(missing_ok=True)

            print(
                f"\n=== load={k*CREF_FF:.6f} fF/tap, TEMP={TEMP} C, VDD={VDD:.2f} V, {name}, {step_ps} ps ===",
                flush=True
            )

            with log.open("w") as f:

                run = subprocess.Popen(
                    ["ngspice", "-b", str(netlist)],
                    cwd=ROOT, stdout=f, stderr=subprocess.STDOUT
                )
                started = time.monotonic()
                while True:
                    try:
                        run.wait(timeout=15)
                        break
                    except subprocess.TimeoutExpired:
                        print(f"ngspice active: PID={run.pid}, elapsed={time.monotonic()-started:.0f}s", flush=True)
            print("ngspice exited; extracting waveform", flush=True)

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
                "time",
                *[f"v(q{i})" for i in range(N)]
            ]

            if buffered:
                expected_header.extend(
                    f"v(b{i})" for i in range(N)
                )

            expected_header.append("i(vro)")

            if buffered:
                expected_header.append("i(vbuf)")

            assert (
                lines[0].lower().split()
                == expected_header
            ), lines[0]

            rows = [
                [float(x) for x in line.split()]
                for line in lines[1:] if line.strip()
            ]

            assert len(rows) > 2

            assert all(
                len(r) == len(expected_header)
                and all(math.isfinite(x) for x in r)
                for r in rows
            )

            assert abs(
                rows[-1][0] - STOP_NS * 1e-9
            ) < 1e-15

            assert all(
                0 < b[0] - a[0]
                <= step_ps * 1e-12 * 1.001
                for a, b in zip(rows, rows[1:])
            )

            # Analyze after 20 ns, excluding
            # the final 0.5 ns for transition pairing.

            start = 20e-9
            stop = (STOP_NS - 0.5) * 1e-9

            core = phase_analysis(
                rows, 1, start, stop
            )

            a = core["measurement_start_s"]
            b = core["measurement_stop_s"]

            core_nodes = [
                node_metrics(rows, 1 + i, a, b)
                for i in range(N)
            ]

            core_supply_column = 1 + N * (
                2 if buffered else 1
            )

            pcore = average_power(
                rows, core_supply_column, a, b
            )

            result = {
                "configuration": name,
                "load_per_tap_fF": k*CREF_FF,
                "load_multiplier": k,
                "process": process,
                "supply_V": VDD,
                "temperature_C": TEMP,
                "conditions": dict(cond, process=process, supply_V=VDD, temperature_C=TEMP),
                "max_timestep_ps": step_ps,
                "points": len(rows),
                "core": core,
                "core_nodes": core_nodes,
                "core_power_uW": pcore * 1e6,
                "netlist_sha256": hashlib.sha256(
                    netlist.read_bytes()
                ).hexdigest()
            }

            if buffered:

                observed = phase_analysis(
                    rows, 1 + N, start, stop
                )

                oa = observed["measurement_start_s"]
                ob = observed["measurement_stop_s"]

                result["observed"] = observed

                result["buffer_nodes"] = [
                    node_metrics(
                        rows, 1 + N + i, oa, ob
                    )
                    for i in range(N)
                ]

                pbuf = average_power(
                    rows, core_supply_column + 1, a, b
                )

                result["buffer_power_uW"] = pbuf * 1e6

                result["total_power_uW"] = (
                    pcore + pbuf
                ) * 1e6

            else:

                result["total_power_uW"] = pcore * 1e6

            waveform_hash = sha256_file(data)
            waveform_archive = data.with_suffix(data.suffix + ".gz")
            with data.open("rb") as source_stream:
                with gzip.open(waveform_archive, "wb", compresslevel=6) as archive_stream:
                    shutil.copyfileobj(source_stream, archive_stream)
            digest = hashlib.sha256()
            with gzip.open(waveform_archive, "rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            assert digest.hexdigest() == waveform_hash
            data.unlink()
            result["waveform_sha256"] = waveform_hash
            result["waveform_archive"] = str(waveform_archive.relative_to(ROOT))
            (work / "summary.json").write_text(
                json.dumps(result, indent=2) + "\n"
            )

            del rows, lines
            results.append(result)

            print(json.dumps({
                "configuration": name,
                "load_per_tap_fF": k*CREF_FF,
                "load_multiplier": k,
                "process": process,
                    "supply_V": VDD,
                "temperature_C": TEMP,
                "max_timestep_ps": step_ps,
                "core_period_ps": core["period_ps"],
                "core_frequency_GHz": core["frequency_GHz"],
                "core_mean_bin_ps": core["mean_bin_ps"],
                "core_min_bin_ps": core["min_bin_ps"],
                "core_max_bin_ps": core["max_bin_ps"],
                "core_period_span_pct":
                    core["period_span_pct"],
                "core_max_abs_dnl_lsb":
                    core["max_abs_dnl_lsb"],
                "total_power_uW":
                    result["total_power_uW"]
            }, indent=2))

TOL = 0.1
def verify():
    checks = []

    for process, voltage, temperature, k in POINTS:
        for config in ["RO_B"]:

            folder = OUT / point_name(process, voltage, temperature, k) / config

            def load(step):
                p = folder / f"step_{step}ps" / "summary.json"
                data = json.loads(p.read_text())
                if "results" in data:
                    assert len(data["results"]) == 1
                    return data["results"][0]
                return data

            a = load("0.125")
            b = load("0.0625")

            errors = {}

            def compare(name, x, y):
                assert math.isfinite(x)
                assert math.isfinite(y)
                assert y != 0
                errors[name] = 100 * abs(x-y) / abs(y)

            interfaces = ["core"]
            groups = ["core_nodes"]
            powers = ["core_power_uW", "total_power_uW"]

            if config == "RO_B":
                interfaces.append("observed")
                groups.append("buffer_nodes")
                powers.append("buffer_power_uW")

            for interface in interfaces:
                x, y = a[interface], b[interface]

                assert x["edge_order"] == y["edge_order"]
                assert (
                    x["phase_states_q0_to_q8"]
                    == y["phase_states_q0_to_q8"]
                )

                for key in [
                    "period_ps",
                    "frequency_GHz",
                    "mean_bin_ps"
                ]:
                    compare(f"{interface}.{key}", x[key], y[key])

                assert len(x["bin_widths_ps"]) == 18
                assert len(y["bin_widths_ps"]) == 18

                for i, (u, v) in enumerate(zip(
                    x["bin_widths_ps"], y["bin_widths_ps"]
                )):
                    assert u > 0 and v > 0
                    compare(f"{interface}.bin_{i}", u, v)

            for group in groups:
                assert len(a[group]) == len(b[group]) == 9

                for i, (x, y) in enumerate(zip(a[group], b[group])):
                    for key in [
                        "mean_rise_time_ps",
                        "mean_fall_time_ps",
                        "duty_cycle_pct"
                    ]:
                        compare(f"{group}.{i}.{key}", x[key], y[key])

            for key in powers:
                compare(key, a[key], b[key])

            expected = 50 if config == "RO_A" else 99
            assert len(errors) == expected

            worst = max(errors, key=errors.get)

            checks.append({
                "temperature_C": temperature,
                "process": process,
                "supply_V": voltage,
                "configuration": config,
                "load_per_tap_fF": k*CREF_FF,
                "load_multiplier": k,
                "metrics_checked": len(errors),
                "worst_metric": worst,
                "max_relative_difference_pct": errors[worst],
                "failed_metrics": {
                    k: v for k, v in errors.items() if v > TOL
                },
                "relative_differences_pct": errors,
                "status": "PASS" if errors[worst] <= TOL else "FAIL"
            })

            print(
                process, voltage, temperature, config,
                checks[-1]["status"],
                f'{errors[worst]:.6f}%'
            )

    passed = all(c["status"] == "PASS" for c in checks)

    report = {
        "experiment": "BL05-E full verification",
        "tolerance_pct": TOL,
        "configurations_checked": len(checks),
        "total_metrics_checked": sum(
            c["metrics_checked"] for c in checks
        ),
        "status": "PASS" if passed else "FAIL",
        "checks": checks
    }

    (OUT / "full_verification.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )

    print("Total metrics:", report["total_metrics_checked"])
    print("FINAL STATUS:", report["status"])

    return 0 if passed else 1

code = verify()
report = json.loads((OUT / "full_verification.json").read_text())
summary = {
    "experiment": "BL05-E_observation_load",
    "reference_capacitance_fF": CREF_FF,
    "nominal_unloaded_reference": baseline,
    "baseline_summary_sha256": sha256_file(baseline_path),
    "status": report["status"],
    "reference_geometry_conditions": cond,
    "targeted_points": POINTS,
    "results": results,
    "numerical_verification": report,
    "limitations": ["Linear grounded capacitors, not actual DFF input models", "Nominal TT only; no PVT load bounds", "Forced initial conditions"],
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
heartbeat_stop.set()
raise SystemExit(code)
