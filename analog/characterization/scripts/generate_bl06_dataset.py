import csv
import json
import math
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "datasets/preliminary_v0.1"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

def load(path):
    return json.loads(path.read_text())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_json(name, data):
    (OUT / name).write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )

def write_csv(name, rows):
    assert rows
    fields = list(dict.fromkeys(
        k for row in rows for k in row
    ))
    with (OUT / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

r01 = ROOT / "results/BL06/R01"
r02 = ROOT / "results/BL06/R02/BL06_R02_convergence.json"

records = load(r01 / "validated_records.json")
structural = load(r01 / "validation_report.json")
convergence = load(r02)

assert structural["status"] == "PASS"
assert convergence["status"] == "PASS"
assert len(records) == 24

checks = {
    x["source"]: x for x in convergence["checks"]
}

assert len(checks) == 24
assert sum(x["metrics"] for x in checks.values()) == 1837

operating = []
bins = []
nodes = []
complete = []

for record in records:
    source = record["source"]
    path = ROOT / source
    d = record["data"]

    assert sha(path) == record["source_sha256"]
    assert load(path) == d

    check = checks[source]
    assert check["status"] == "PASS"
    assert check["max_pct"] <= 0.1
    assert len(check["errors"]) == check["metrics"]
    assert all(
        math.isfinite(v) and 0 <= v <= 0.1
        for v in check["errors"].values()
    )

    parts = Path(source).parts
    stage = parts[2]
    case = parts[3]
    config = d["configuration"]

    if "conditions" in d:
        conditions = d["conditions"]
        condition_source = source
    else:
        assert stage in ("A", "A_R03")
        condition_source = (
            f"results/BL05/A/{case}/summary.json"
        )
        conditions = load(
            ROOT / condition_source
        )["conditions"]

    condition_hash = sha(ROOT / condition_source)

    load_ff = d.get("load_per_tap_fF", 0.0)

    point_id = f"{stage}_{case}_{config}"

    core = d["core"]
    obs = d.get("observed", core)

    row = {
        "point_id": point_id,
        "configuration": config,
        "process": conditions["process"],
        "supply_V": conditions["supply_V"],
        "temperature_C": conditions["temperature_C"],
        "external_load_per_tap_fF": load_ff,
        "capture_interface": (
            "buffer_output" if config == "RO_B"
            else "core_node"
        ),
        "core_frequency_MHz": core["frequency_GHz"] * 1000,
        "core_period_ps": core["period_ps"],
        "interface_period_ps": obs["period_ps"],
        "mean_bin_ps": obs["mean_bin_ps"],
        "min_bin_ps": obs["min_bin_ps"],
        "max_bin_ps": obs["max_bin_ps"],
        "max_abs_dnl_lsb": obs["max_abs_dnl_lsb"],
        "max_abs_inl_lsb": obs["max_abs_inl_lsb"],
        "core_power_uW": d["core_power_uW"],
        "buffer_power_uW": d.get("buffer_power_uW", 0),
        "total_power_uW": d["total_power_uW"],
        "max_timestep_ps": d["max_timestep_ps"],
        "convergence_max_pct": check["max_pct"],
        "source": source,
        "source_sha256": record["source_sha256"],
        "condition_source": condition_source,
        "condition_source_sha256": condition_hash
    }

    operating.append(row)

    complete.append({
        "operating_point": row,
        "conditions": conditions,
        "simulation_summary": d,
        "numerical_verification": check
    })

    for interface in ("core", "observed"):
        if interface not in d:
            continue

        p = d[interface]
        widths = p["bin_widths_ps"]
        states = p["phase_states_q0_to_q8"]
        edges = p["edge_order"]

        assert len(widths) == len(states) == len(edges) == 18

        start = 0.0

        for i, width in enumerate(widths):
            bins.append({
                "point_id": point_id,
                "interface": interface,
                "bin_index": i,
                "phase_state": states[i],
                "edge_at_bin_start": edges[i],
                "bin_width_ps": width,
                "bin_start_ps": start,
                "bin_center_ps": start + width / 2,
                "bin_end_ps": start + width,
                "dnl_lsb": p["dnl_lsb"][i]
            })
            start += width

        assert math.isclose(
            start, p["period_ps"], rel_tol=1e-8
        )

    for group in ("core_nodes", "buffer_nodes"):
        for i, metrics in enumerate(d.get(group, [])):
            nodes.append({
                "point_id": point_id,
                "node_group": group,
                "node_index": i,
                **metrics
            })

    print("PASS:", point_id, flush=True)

assert len({x["point_id"] for x in operating}) == 24
assert len(bins) == 666
assert len(nodes) == 333

device = load(
    ROOT / "datasets/BL01/reference_device_TT.json"
)

# Prevent accidental replacement of an existing dataset.
OUT.mkdir(parents=True, exist_ok=False)

write_json("device_reference.json", device)
write_json("ro_characterization.json", complete)

write_csv("operating_points.csv", operating)
write_csv("phase_bins.csv", bins)
write_csv("node_metrics.csv", nodes)

write_json("design_targets.json", {
    "status": "TARGET_NOT_CHARACTERIZED",
    "mean_bin_ps": 50,
    "interval_precision_rms_ps": 30,
    "reference_stage_count": 9,
    "reference_bins_per_period": 18,
    "required_period_ps": 900,
    "required_frequency_MHz": 1000000 / 900,
    "final_architecture_selected": False,
    "actual_capture_loading_characterized": False
})

write_json("validation_report.json", {
    "status": "PASS",
    "operating_configurations": len(operating),
    "phase_bin_rows": len(bins),
    "node_metric_rows": len(nodes),
    "structural_validation": structural,
    "numerical_verification": convergence,
    "raw_waveform_reextraction": False
})

write_json("manifest.json", {
    "dataset": "preliminary_v0.1",
    "status": "PRELIMINARY_REFERENCE",
    "files": {
        p.name: sha(p)
        for p in sorted(OUT.iterdir())
        if p.is_file()
    }
})

print("PASS: Dataset generated")
print("Operating points:", len(operating))
print("Phase bin rows:", len(bins))
print("Node metric rows:", len(nodes))
print("Output:", OUT)
