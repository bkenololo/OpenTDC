import json
import math
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL06/R01"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

def load(path):
    return json.loads(path.read_text())

def close(a, b):
    assert math.isclose(
        a, b, rel_tol=1e-8, abs_tol=1e-9
    ), (a, b)

def validate_phase(p):
    w = p["bin_widths_ps"]
    states = p["phase_states_q0_to_q8"]
    T = p["period_ps"]

    assert len(w) == 18
    assert all(math.isfinite(x) and x > 0 for x in w)
    assert len(states) == 18

    states = [tuple(str(b) for b in s) for s in states]

    assert len(set(states)) == 18
    assert all(len(s) == 9 for s in states)
    assert all(set(s) <= {"0", "1"} for s in states)

    for i in range(18):
        a, b = states[i], states[(i+1) % 18]
        assert sum(x != y for x, y in zip(a, b)) == 1

    close(sum(w), T)
    close(p["frequency_GHz"] * T, 1000)
    close(p["mean_bin_ps"], T / 18)
    close(p["min_bin_ps"], min(w))
    close(p["max_bin_ps"], max(w))

    dnl = [x / (T / 18) - 1 for x in w]

    assert len(p["dnl_lsb"]) == 18

    for a, b in zip(dnl, p["dnl_lsb"]):
        close(a, b)

    close(sum(dnl), 0)
    close(max(map(abs, dnl)), p["max_abs_dnl_lsb"])

    cumulative = 0.0
    inl = [0.0]

    for d in dnl:
        cumulative += d
        inl.append(cumulative)

    close(
        max(map(abs, inl)),
        p["max_abs_inl_lsb"]
    )

    assert p["complete_cycles"] >= 5

sources = []

base = ROOT / "results/BL05"

for corner in ["SS", "SF", "FS", "FF"]:
    for config in ["RO_A", "RO_B"]:
        if corner == "FF" and config == "RO_B":
            folder = base / "A_R03/FF" / config
            step = "0.0625"
        else:
            folder = base / "A" / corner / config
            step = "0.25"

        sources.append(
            folder / f"step_{step}ps/summary.json"
        )

for stage in ["B", "C", "D", "E"]:
    sources.extend(sorted(
        (base / stage).glob(
            "*/RO_*/step_0.0625ps/summary.json"
        )
    ))

assert len(sources) == 24, len(sources)

records = []
failures = []

for path in sources:
    relative = str(path.relative_to(ROOT))

    try:
        d = load(path)

        validate_phase(d["core"])

        if "observed" in d:
            validate_phase(d["observed"])

            tc = d["core"]["period_ps"]
            tb = d["observed"]["period_ps"]

            relative_error = abs(tc - tb) / tc

            print(
                f"Period agreement: "
                f"{relative_error * 1e6:.6f} ppm",
                flush=True
            )

            assert relative_error <= 1e-5, (
                "Core/observed period mismatch",
                tc, tb, relative_error
            )

        close(
            d["core_power_uW"]
            + d.get("buffer_power_uW", 0),
            d["total_power_uW"]
        )

        for group in ["core_nodes", "buffer_nodes"]:
            if group not in d:
                continue

            assert len(d[group]) == 9

            for node in d[group]:
                assert node["mean_rise_time_ps"] > 0
                assert node["mean_fall_time_ps"] > 0
                assert 0 < node["duty_cycle_pct"] < 100

        records.append({
            "source": relative,
            "source_sha256": hashlib.sha256(
                path.read_bytes()
            ).hexdigest(),
            "status": "PASS",
            "data": d
        })

        print("PASS:", relative, flush=True)

    except Exception as exc:
        failures.append({
            "source": relative,
            "error": repr(exc)
        })
        print("FAIL:", relative, repr(exc), flush=True)

report = {
    "experiment": "BL06 structural validation",
    "expected_configurations": 24,
    "passed": len(records),
    "failed": len(failures),
    "failures": failures,
    "status": "PASS" if not failures else "FAIL"
}

(OUT / "validation_report.json").write_text(
    json.dumps(report, indent=2) + "\n"
)

(OUT / "validated_records.json").write_text(
    json.dumps(records, indent=2) + "\n"
)

print(json.dumps(report, indent=2))

raise SystemExit(1 if failures else 0)
