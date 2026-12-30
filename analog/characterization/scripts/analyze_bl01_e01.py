from pathlib import Path
import csv
import json
import math

ROOT = Path("results/BL01/E01")
VDD_V = 1.2
VSTEP_V = 0.01
EXPECTED_POINTS = 121

lines = (ROOT / "drive_current.dat").read_text().splitlines()
assert lines, "Empty simulation output"

rows = [
    [float(value) for value in line.split()]
    for line in lines[1:]
    if line.strip()
]

assert len(rows) == EXPECTED_POINTS, "Unexpected sweep length"
assert all(len(row) == 4 for row in rows), "Unexpected columns"
assert all(math.isfinite(x) for row in rows for x in row)

# Columns: sweep scale, VDS, NMOS current, PMOS current
vds = [row[1] for row in rows]
idn = [row[2] for row in rows]
idp = [row[3] for row in rows]

assert abs(vds[0]) < 1e-9
assert abs(vds[-1] - VDD_V) < 1e-9

for i, row in enumerate(rows):
    assert abs(row[0] - row[1]) < 1e-9
    assert abs(vds[i] - i * VSTEP_V) < 1e-8

assert all(i > 0 for i in idn[1:]), "Invalid NMOS current sign"
assert all(i > 0 for i in idp[1:]), "Invalid PMOS current sign"

half_index = round((VDD_V / 2) / VSTEP_V)

def effective_resistance(voltage, current):
    """Integrate dV/I(V) using the trapezoidal rule."""
    resistance_ohm = 0.0

    for i in range(half_index, len(voltage) - 1):
        dv = voltage[i + 1] - voltage[i]

        resistance_ohm += 0.5 * dv * (
            1.0 / current[i] +
            1.0 / current[i + 1]
        )

    assert resistance_ohm > 0
    return resistance_ohm

rn = effective_resistance(vds, idn)
rp = effective_resistance(vds, idp)

summary = {
    "experiment": "BL01-E01",
    "process": "TT",
    "temperature_C": 27,
    "supply_V": VDD_V,
    "nmos_width_um": 0.35,
    "nmos_length_um": 0.34,
    "pmos_width_um": 0.35,
    "pmos_length_um": 0.28,
    "sweep_points": len(rows),
    "nmos_current_half_uA": idn[half_index] * 1e6,
    "pmos_current_half_uA": idp[half_index] * 1e6,
    "nmos_current_full_uA": idn[-1] * 1e6,
    "pmos_current_full_uA": idp[-1] * 1e6,
    "nmos_effective_resistance_ohm": rn,
    "pmos_effective_resistance_ohm": rp,
    "pmos_to_nmos_resistance_ratio": rp / rn,
    "ideal_fall_delay_ps_per_fF": rn * 1e-3,
    "ideal_rise_delay_ps_per_fF": rp * 1e-3,
    "approximation": "Ideal input step, constant load capacitance"
}

with (ROOT / "drive_current.csv").open("w") as f:
    writer = csv.writer(f)
    writer.writerow(["vds_V", "idn_A", "idp_A"])
    writer.writerows(zip(vds, idn, idp))

(ROOT / "summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print(json.dumps(summary, indent=2))
print("\nPASS: BL01-E01 data validation")
