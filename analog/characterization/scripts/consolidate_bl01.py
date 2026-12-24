from pathlib import Path
import hashlib
import subprocess
import json
import math

ROOT = Path(__file__).resolve().parents[1]

branch = subprocess.check_output(
    ["git", "branch", "--show-current"],
    cwd=ROOT,
    text=True
).strip()

assert branch == "ken-dev"

SOURCES = {
    "E01": "results/BL01/E01/summary.json",
    "E01_convergence":
        "results/BL01/E01/convergence/convergence_summary.json",
    "E02_A":
        "results/BL01/E02/A/bias/summary.json",
    "E02_B":
        "results/BL01/E02/B/summary.json",
    "E02_C":
        "results/BL01/E02/C/summary.json"
}

records = {}
provenance = {}

for name, relative_path in SOURCES.items():

    path = ROOT / relative_path

    assert path.is_file(), path

    raw = path.read_bytes()

    records[name] = json.loads(raw)

    provenance[name] = {
        "path": relative_path,
        "sha256": hashlib.sha256(raw).hexdigest()
    }

e01 = records["E01"]
conv = records["E01_convergence"]
a = records["E02_A"]
b = records["E02_B"]
c = records["E02_C"]

assert conv["status"] == "PASS"
assert a["status"] == "PASS"
assert b["status"] == "PASS"
assert c["status"] == "PASS_DATA_VALIDATION"

conditions = {
    "process": "TT",
    "temperature_C": 27,
    "supply_V": 1.2,
    "nmos_width_um": 0.35,
    "nmos_length_um": 0.34,
    "pmos_width_um": 0.35,
    "pmos_length_um": 0.28
}

for record in [e01, a, b, c]:
    for key, expected in conditions.items():
        assert record[key] == expected, (
            key, record[key], expected
        )

fine_drive = min(
    conv["results"],
    key=lambda r: r["step_mV"]
)

rn = fine_drive["rn_ohm"]
rp = fine_drive["rp_ohm"]

assert rn > 0 and rp > 0

assert math.isclose(
    rp / rn,
    fine_drive["rp_rn_ratio"],
    rel_tol=1e-10
)

fine_charge = {}

for case in sorted({
    r["case"] for r in b["results"]
}):

    fine_charge[case] = min(
        [
            r for r in b["results"]
            if r["case"] == case
        ],
        key=lambda r: r["max_timestep_ps"]
    )

assert len(fine_charge) == 3

opposing = fine_charge["B03_OPPOSING"]

cg_rise = opposing["rise_ceff_fF"]
cg_fall = opposing["fall_ceff_fF"]

cg_mean = (cg_rise + cg_fall) / 2

cout_min = c["sampled_cout_min_1GHz_fF"]
cout_max = c["sampled_cout_max_1GHz_fF"]

assert 0 < cout_min <= cout_max
assert cg_mean > 0

# Units:
# ohm * fF * 1e-3 = ps

delay_coeff = (rn + rp) / 2 * 1e-3

# Nominal planning target, not a measured value.
target_bin_ps = 50

target_cap_fF = target_bin_ps / delay_coeff

scenarios = []

for fanout in [1, 2]:

    cap_min = fanout * cg_mean + cout_min
    cap_max = fanout * cg_mean + cout_max

    bin_min = delay_coeff * cap_min
    bin_max = delay_coeff * cap_max

    period_min = 18 * bin_min
    period_max = 18 * bin_max

    scenarios.append({
        "identical_reference_loads": fanout,
        "assumed_cap_min_fF": cap_min,
        "assumed_cap_max_fF": cap_max,
        "estimated_mean_bin_min_ps": bin_min,
        "estimated_mean_bin_max_ps": bin_max,
        "estimated_period_min_ps": period_min,
        "estimated_period_max_ps": period_max,
        "estimated_frequency_min_GHz":
            1000 / period_max,
        "estimated_frequency_max_GHz":
            1000 / period_min
    })

dataset = {
    "schema_version": 1,
    "dataset": "BL01_reference_device_TT",
    "status": "PRELIMINARY_DEVICE_CHARACTERIZATION",
    "conditions": conditions,
    "drive_current": {
        "voltage_step_mV": fine_drive["step_mV"],
        "rn_eff_ohm": rn,
        "rp_eff_ohm": rp,
        "rp_rn_ratio": rp / rn,
        "fall_delay_ps_per_fF": rn * 1e-3,
        "rise_delay_ps_per_fF": rp * 1e-3
    },
    "gate_admittance": a["results"],
    "large_signal_gate_charge": fine_charge,
    "output_admittance": c["results"],
    "analytical_reference": {
        "mean_delay_ps_per_fF": delay_coeff,
        "planning_target_bin_ps": target_bin_ps,
        "target_effective_cap_fF": target_cap_fF,
        "opposing_gate_ceff_mean_fF": cg_mean,
        "scenarios": scenarios
    },
    "numerical_verification": {
        "drive_convergence_max_pct":
            conv["maximum_relative_difference_pct"],
        "charge_checks": b["checks"]
    },
    "limitations": [
        "TT only; no PVT envelope established.",
        "Reference geometry, not final sizing.",
        "Gate charge uses prescribed trajectories.",
        "Output capacitance is small-signal.",
        "Analytical scenarios are not physical bounds.",
        "No interconnect or extracted layout parasitics.",
        "No self-consistent RO validation.",
        "Not suitable as a final calibration dataset."
    ],
    "provenance": provenance
}

OUT = ROOT / "datasets/BL01"
OUT.mkdir(parents=True, exist_ok=True)

path = OUT / "reference_device_TT.json"

path.write_text(
    json.dumps(dataset, indent=2) + "\n"
)

print("\n=== ACCEPTED DEVICE PARAMETERS ===")
print(json.dumps(dataset["drive_current"], indent=2))

print("\n=== ANALYTICAL REFERENCE ===")
print(json.dumps(dataset["analytical_reference"], indent=2))

print("\nDataset:", path)
print("PASS: BL01-E02-D consolidation")
