from pathlib import Path
import subprocess
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]

assert subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT, text=True
).strip() == "ken-dev"

source = ROOT / "results/BL02/summary.json"
raw = source.read_bytes()
data = json.loads(raw)

assert data["numerical_status"] == "PASS"

results = []

for fanout in [1, 2]:

    r = min(
        (r for r in data["results"]
         if r["fanout"] == fanout),
        key=lambda r: r["max_timestep_ps"]
    )

    tf = r["tphl_ps"]
    tr = r["tplh_ps"]

    mean = (tf + tr) / 2
    period = 9 * (tf + tr)

    widths = [tf, tr] * 9
    dnl = [w / mean - 1 for w in widths]

    assert abs(sum(widths) - period) < 1e-9
    assert abs(sum(dnl)) < 1e-9

    results.append({
        "fanout": fanout,
        "predicted_period_ps": period,
        "predicted_frequency_GHz": 1000 / period,
        "predicted_mean_bin_ps": mean,
        "illustrative_bin_widths_ps": widths,
        "illustrative_dnl_lsb": dnl,
        "max_abs_dnl_lsb": max(map(abs, dnl))
    })

out = ROOT / "datasets/BL03"
out.mkdir(parents=True, exist_ok=True)

summary = {
    "experiment": "BL03",
    "status": "ANALYTICAL_REFERENCE_ONLY",
    "conditions": data["conditions"],
    "results": results,
    "source_sha256": hashlib.sha256(raw).hexdigest(),
    "limitations": [
        "Imposed 20 ps input transitions.",
        "Receiver outputs externally unloaded.",
        "Not self-consistent ring timing.",
        "Illustrative bin order, not measured phase map.",
        "Not a physical PVT envelope."
    ]
}

(out / "ro_predictions.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
print("PASS: BL03 analytical consolidation")
