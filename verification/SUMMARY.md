# V0.1 Verification Summary

- RTL and RO model: commit b8ad9e3 (branch Marrr/RTL)
- Python reference model for python-rtl: commit 6bda834 (main)
- Regression code tested from a clean clone: commit 11e16c1
- Result: 18 of 18 checks passed, exit status 0
- Negative test: a 55 ps fine bin in a copy of the RTL gave 3 failures, exit 2
- Python-RTL: 10,550 cases, 0 mismatches

## Known limitations
- Reset must be released while Q0 = 0. Release while Q0 = 1 misaligns the
  timebase; agreement on this requirement is pending (Issues #10, #11).
- Ideal RTL simulation only: no jitter, calibration, PVT, CDC or metastability.
- Events exactly on a 50 ps transition are excluded from python-rtl.

## Unresolved bugs
No functional RTL bug was found under the tested conditions.
