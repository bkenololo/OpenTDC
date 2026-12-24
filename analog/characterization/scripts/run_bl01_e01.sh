#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ "$(git branch --show-current)" != "ken-dev" ]]; then
    echo "FAIL: Not on ken-dev"
    exit 1
fi

OUT="results/BL01/E01"
mkdir -p "$OUT"

# Remove stale generated data, not archived evidence.
rm -f "$OUT/drive_current.dat"

echo "=== Running BL01-E01-R01 ==="

if ! ngspice -b netlists/bl01_e01_drive_current.spice \
    > "$OUT/ngspice.log" 2>&1; then

    echo "FAIL: ngspice execution"
    head -30 "$OUT/ngspice.log" | cut -c1-200
    exit 1
fi

if grep -qiE '(^error|fatal error|cannot compute|undefined parameter)' \
    "$OUT/ngspice.log"; then

    echo "FAIL: Simulator reported errors"
    exit 1
fi

if [[ ! -s "$OUT/drive_current.dat" ]]; then
    echo "FAIL: Simulation output missing"
    exit 1
fi

echo "=== Simulation log ==="
cat "$OUT/ngspice.log"

echo "=== First data points ==="
head -6 "$OUT/drive_current.dat"

echo "=== Last data points ==="
tail -5 "$OUT/drive_current.dat"

echo "=== Data analysis ==="
python3 scripts/analyze_bl01_e01.py

echo "PASS: BL01-E01 execution and validation"
