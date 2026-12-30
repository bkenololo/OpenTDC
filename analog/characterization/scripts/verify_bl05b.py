from pathlib import Path
import json
import math
import subprocess
import traceback

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL05/B"
TOL = 0.1

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

def main():
    checks = []

    for voltage in ["1.08", "1.20", "1.32"]:
        for config in ["RO_A", "RO_B"]:

            folder = OUT / f"VDD_{voltage}V" / config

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
                "voltage_V": float(voltage),
                "configuration": config,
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
                voltage, config,
                checks[-1]["status"],
                f'{errors[worst]:.6f}%'
            )

    passed = all(c["status"] == "PASS" for c in checks)

    report = {
        "experiment": "BL05-B full verification",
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

try:
    exit(main())
except Exception:
    traceback.print_exc()
    exit(1)
