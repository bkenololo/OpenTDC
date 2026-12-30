from pathlib import Path
import subprocess
import json
import math

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/BL04"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip() == "ken-dev"

data = json.loads(
    (OUT / "summary.json").read_text()
)

assert len(data["results"]) == 4

TOL_PCT = 0.1

checks = []

def relative_error(coarse, fine):

    assert math.isfinite(coarse)
    assert math.isfinite(fine)
    assert fine != 0

    return 100 * abs(coarse - fine) / abs(fine)


for name in ["RO_A", "RO_B"]:

    cases = [
        r for r in data["results"]
        if r["configuration"] == name
    ]

    assert len(cases) == 2

    coarse = next(
        r for r in cases
        if r["max_timestep_ps"] == 0.5
    )

    fine = next(
        r for r in cases
        if r["max_timestep_ps"] == 0.25
    )

    errors = {}

    interfaces = ["core"]

    if name == "RO_B":
        interfaces.append("observed")

    for interface in interfaces:

        a = coarse[interface]
        b = fine[interface]

        assert a["edge_order"] == b["edge_order"]

        assert (
            a["phase_states_q0_to_q8"]
            == b["phase_states_q0_to_q8"]
        )

        for metric in [
            "period_ps",
            "frequency_GHz",
            "mean_bin_ps"
        ]:

            errors[f"{interface}.{metric}"] = (
                relative_error(a[metric], b[metric])
            )

        assert len(a["bin_widths_ps"]) == 18
        assert len(b["bin_widths_ps"]) == 18

        for i, (wa, wb) in enumerate(zip(
            a["bin_widths_ps"],
            b["bin_widths_ps"]
        )):

            assert wa > 0 and wb > 0

            errors[f"{interface}.bin_{i}"] = (
                relative_error(wa, wb)
            )

    node_groups = ["core_nodes"]

    if name == "RO_B":
        node_groups.append("buffer_nodes")

    for group in node_groups:

        assert len(coarse[group]) == 9
        assert len(fine[group]) == 9

        for i, (a, b) in enumerate(zip(
            coarse[group], fine[group]
        )):

            for metric in [
                "mean_rise_time_ps",
                "mean_fall_time_ps",
                "duty_cycle_pct"
            ]:

                errors[f"{group}.{i}.{metric}"] = (
                    relative_error(a[metric], b[metric])
                )

    power_metrics = [
        "core_power_uW",
        "total_power_uW"
    ]

    if name == "RO_B":
        power_metrics.append("buffer_power_uW")

    for metric in power_metrics:

        errors[metric] = relative_error(
            coarse[metric],
            fine[metric]
        )

    worst_metric = max(errors, key=errors.get)
    maximum = errors[worst_metric]

    check = {
        "configuration": name,
        "metrics_checked": len(errors),
        "worst_metric": worst_metric,
        "max_relative_difference_pct": maximum,
        "status": (
            "PASS" if maximum <= TOL_PCT
            else "FAIL"
        ),
        "relative_differences_pct": errors
    }

    checks.append(check)

    print(f"\n=== {name}: FINE TIMESTEP ===")

    report = {
        "configuration": name,
        "core": fine["core"],
        "core_nodes": fine["core_nodes"],
        "core_power_uW": fine["core_power_uW"],
        "total_power_uW": fine["total_power_uW"],
        "convergence": {
            k: v for k, v in check.items()
            if k != "relative_differences_pct"
        }
    }

    if name == "RO_B":

        report["observed"] = fine["observed"]
        report["buffer_nodes"] = fine["buffer_nodes"]
        report["buffer_power_uW"] = (
            fine["buffer_power_uW"]
        )

    print(json.dumps(report, indent=2))

passed = all(
    c["status"] == "PASS" for c in checks
)

summary = {
    "experiment": "BL04_convergence",
    "tolerance_pct": TOL_PCT,
    "status": "PASS" if passed else "FAIL",
    "checks": checks
}

(OUT / "convergence_summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

assert passed, "Further timestep refinement required"

print("\nPASS: BL04 numerical convergence")
