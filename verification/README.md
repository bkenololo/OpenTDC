# OpenTDC V0.1 Verification

## Run
Inside the IIC-OSIC-TOOLS container, from this folder:

    make                              # complete regression (18 checks)
    make SUITE=unit/fine_decoder      # one suite

Each check prints PASS or FAIL. The command exits nonzero if any check fails.
Logs are written to `logs/`.

## Layout
- `unit/`: coarse_counter, fine_capture, coarse_capture, fine_decoder,
  timestamp_subtractor, ro_model, coarse_reconstruction
- `integration/`: dual_counter, digital_core, python-rtl

## Seeds
The regression sets COCOTB_RANDOM_SEED=12345. Random tests use fixed seeds
(12345 or 54321; python-rtl uses 42).

## Waveforms
- `integration/dual_counter/waveform.png`
- `integration/digital_core/waveform.png`

## Tools
IIC-OSIC-TOOLS 2026.12, cocotb 2.1.0, Icarus Verilog 14.0, Python 3.12, Yosys.
