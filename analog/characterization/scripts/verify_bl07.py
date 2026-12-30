import csv
import json
import math
import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "datasets/preliminary_v0.1"
OUT = ROOT / "results/BL07"

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(name):
    return json.loads((DATA / name).read_text())

def rows(name):
    with (DATA / name).open(newline="") as f:
        return list(csv.DictReader(f))

def close(a, b):
    assert math.isclose(
        float(a), float(b),
        rel_tol=1e-8, abs_tol=1e-9
    ), (a, b)

manifest = load("manifest.json")

for name, digest in manifest["files"].items():
    assert sha(DATA / name) == digest, name
    print("PASS existing hash:", name)

complete = load("ro_characterization.json")
operating = rows("operating_points.csv")
bins = rows("phase_bins.csv")
nodes = rows("node_metrics.csv")
validation = load("validation_report.json")

assert validation["status"] == "PASS"
assert len(complete) == len(operating) == 24
assert len(bins) == 666
assert len(nodes) == 333

by_id = {
    r["operating_point"]["point_id"]: r
    for r in complete
}

assert len(by_id) == 24
assert len({r["point_id"] for r in operating}) == 24

comparisons = 0

for row in operating:
    pid = row["point_id"]
    record = by_id[pid]
    op = record["operating_point"]
    sim = record["simulation_summary"]

    for key, value in op.items():
        if isinstance(value, (float, int)):
            close(row[key], value)
        else:
            assert row[key] == str(value), (pid, key)

    for key in ("source", "condition_source"):
        assert sha(ROOT / op[key]) == op[key + "_sha256"]

    assert json.loads(
        (ROOT / op["source"]).read_text()
    ) == sim

    check = record["numerical_verification"]
    assert check["status"] == "PASS"
    assert len(check["errors"]) == check["metrics"]
    assert all(
        math.isfinite(v) and 0 <= v <= 0.1
        for v in check["errors"].values()
    )

    comparisons += check["metrics"]

    for interface in ("core", "observed"):
        if interface not in sim:
            continue

        phase = sim[interface]

        selected = sorted(
            (b for b in bins
             if b["point_id"] == pid
             and b["interface"] == interface),
            key=lambda b: int(b["bin_index"])
        )

        assert len(selected) == 18
        start = 0.0

        for i, b in enumerate(selected):
            assert int(b["bin_index"]) == i

            w = phase["bin_widths_ps"][i]

            close(b["bin_width_ps"], w)
            close(b["bin_start_ps"], start)
            close(b["bin_center_ps"], start + w / 2)
            close(b["bin_end_ps"], start + w)
            close(b["dnl_lsb"], phase["dnl_lsb"][i])

            assert b["phase_state"] == str(
                phase["phase_states_q0_to_q8"][i]
            )
            assert b["edge_at_bin_start"] == str(
                phase["edge_order"][i]
            )

            start += w

        close(start, phase["period_ps"])

    for group in ("core_nodes", "buffer_nodes"):
        selected = sorted(
            (n for n in nodes
             if n["point_id"] == pid
             and n["node_group"] == group),
            key=lambda n: int(n["node_index"])
        )

        expected = sim.get(group, [])
        assert len(selected) == len(expected)

        for i, (row_n, ref) in enumerate(
            zip(selected, expected)
        ):
            assert int(row_n["node_index"]) == i

            for key, value in ref.items():
                if isinstance(value, (int, float)):
                    close(row_n[key], value)
                else:
                    assert row_n[key] == str(value)

    print("PASS correlated dataset:", pid, flush=True)

assert comparisons == 1837

readme = (DATA / "README.md").read_text()

assert "PRELIMINARY REFERENCE ONLY" in readme
assert "has not been" in readme
assert "not the final architecture selection" in readme

expected = {
    "README.md",
    "device_reference.json",
    "ro_characterization.json",
    "operating_points.csv",
    "phase_bins.csv",
    "node_metrics.csv",
    "design_targets.json",
    "validation_report.json",
    "manifest.json"
}

assert {p.name for p in DATA.iterdir()} == expected

manifest["files"] = {
    p.name: sha(p)
    for p in sorted(DATA.iterdir())
    if p.is_file() and p.name != "manifest.json"
}

manifest["status"] = "PRELIMINARY_REFERENCE"

(DATA / "manifest.json").write_text(
    json.dumps(manifest, indent=2) + "\n"
)

for name, digest in manifest["files"].items():
    assert sha(DATA / name) == digest

report = {
    "status": "PASS",
    "dataset": "preliminary_v0.1",
    "operating_points": 24,
    "phase_bin_rows": 666,
    "node_metric_rows": 333,
    "numerical_comparisons": comparisons,
    "hashed_dataset_files": len(manifest["files"]),
    "classification": "PRELIMINARY_REFERENCE",
    "raw_waveform_reextraction": False,
    "publication_performed": False,
    "manifest_sha256": sha(DATA / "manifest.json")
}

(OUT / "integrity_report.json").write_text(
    json.dumps(report, indent=2) + "\n"
)

print(json.dumps(report, indent=2))
