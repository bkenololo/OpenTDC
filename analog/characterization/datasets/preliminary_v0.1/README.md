# OpenTDC Preliminary Characterization Dataset v0.1

## IMPORTANT — PRELIMINARY REFERENCE ONLY

This dataset represents preliminary characterization of
a conventional CMOS inverter-based ring oscillator in
IHP SG13G2 technology.

It is NOT a finalized circuit design, optimized
architecture, sign-off dataset, or silicon-validated
performance specification.

The following limitations must be considered before
using this dataset:

- The target mean timing bin of 50 ps has not been
  achieved by the characterized reference architecture.
- Conventional CMOS inverter topology is a reference
  architecture, not the final architecture selection.
- Transistor dimensions have not been optimized.
- Evaluated PVT conditions do not constitute guaranteed
  global worst-case operating bounds.
- Observation loading uses ideal linear capacitors,
  not actual capture DFF or counter input models.
- Numerical convergence does not establish physical
  accuracy, manufacturability, or silicon reliability.
- Device mismatch, stochastic jitter, metastability,
  extracted interconnect parasitics, and post-layout
  performance remain uncharacterized.
- This dataset will be superseded following architecture
  exploration, transistor sizing, capture integration,
  and extracted circuit verification.

## 1. Purpose

Provide physically consistent preliminary reference
data for digital architecture development, behavioral
modeling, calibration development, and subsequent
analog circuit optimization.

The dataset preserves correlations between operating
conditions, oscillator frequency, individual phase-bin
widths, phase states, transition characteristics,
and power consumption.

## 2. Reference Architecture

Technology: IHP SG13G2 low-voltage CMOS.

Nominal characterization conditions:

- Process: TT
- Supply voltage: 1.2 V
- Temperature: 27 degrees Celsius
- Ring oscillator stages: 9
- Observable transitions per period: 18

Reference transistor geometry:

| Device | Width (um) | Length (um) |
|--------|------------|-------------|
| NMOS   | 0.35       | 0.34        |
| PMOS   | 0.35       | 0.28        |

Configurations:

- RO_A: Nine-stage conventional CMOS ring oscillator
  without observation buffers.
- RO_B: Nine-stage conventional CMOS ring oscillator
  with one inverting observation buffer per stage.

RO_B is the preliminary buffered capture-interface
reference, not a finalized capture circuit.

## 3. Characterization Campaign

| Block | Description |
|-------|-------------|
| BL00 | Environment and model qualification |
| BL01 | Device-level characterization |
| BL02 | Physical inverter loading |
| BL03 | Analytical oscillator predictions |
| BL04 | Transistor-level oscillator baseline |
| BL05-A | Process sensitivity |
| BL05-B | Supply voltage sensitivity |
| BL05-C | Temperature sensitivity |
| BL05-D | Selected combined PVT conditions |
| BL05-E | Observation buffer loading |
| BL06 | Dataset consolidation and verification |
| BL07 | Documentation and publication |

The consolidated dataset contains:

- 24 operating configurations
- 666 phase-bin records
- 333 node-metric records
- 1837 numerical convergence comparisons

## 4. Dataset Contents

| File | Purpose |
|------|---------|
| device_reference.json | Device-level reference characterization |
| ro_characterization.json | Complete correlated operating-point records |
| operating_points.csv | Operating conditions and aggregate metrics |
| phase_bins.csv | Individual bin widths, states, and timing boundaries |
| node_metrics.csv | Rise time, fall time, and duty-cycle metrics |
| design_targets.json | Architecture and performance targets |
| validation_report.json | Structural and numerical verification evidence |
| manifest.json | Dataset file integrity hashes |

The complete JSON dataset is the primary correlated
representation. CSV files are convenient projections
of the same characterization records.

## 5. Characterized Results Versus Design Targets

### CHARACTERIZED

Nominal buffered RO_B reference:

- Frequency: approximately 450.059 MHz
- Period: approximately 2221.929 ps
- Mean bin width: approximately 123.440 ps
- Total power: approximately 43.012 uW

Selected combined PVT cases for unloaded RO_B:

| Condition | Frequency (MHz) | Mean bin (ps) |
|-----------|-----------------|---------------|
| SS, 1.08 V, 85 C | 300.447 | 184.910 |
| TT, 1.20 V, 27 C | 450.059 | 123.440 |
| FF, 1.32 V, -20 C | 636.535 | 87.278 |

These are evaluated reference operating points,
not guaranteed frequency or delay bounds.

### TARGET

- Mean timing bin: 50 ps
- Interval precision: 30 ps RMS

For an architecture with 18 distinct bins per period:

    mean_bin = oscillator_period / 18

The corresponding target oscillator period is 900 ps,
requiring a nominal oscillator frequency of approximately
1.111 GHz.

This frequency requirement is conditional on retaining
the 18-bin architecture.

### OPEN

- Final delay-cell topology
- Optimized transistor geometry
- Final number of usable timing bins
- Integrated oscillator frequency envelope
- Actual capture and counter loading
- Capture aperture and metastability behavior
- Random jitter and mismatch
- Post-layout timing, power, and area

## 6. Usage Guide — M1 Digital Architecture

Use operating_points.csv and ro_characterization.json
for preliminary functional and timing-model development.

The characterized oscillator frequency range must not
be interpreted as the final maximum counter clock
requirement.

For the current 18-bin target architecture, the
nominal target clock frequency is approximately
1.111 GHz. The maximum optimized operating frequency
remains unknown.

For a full-rate W-bit coarse counter:

    wrap_interval = 2**W * oscillator_period

For W = 12 and a target period of 900 ps:

    wrap_interval = 3.6864 us

This is a conditional counter wrap interval, not a
guaranteed usable measurement range.

Counter timing closure, coarse-fine boundary correction,
capture loading, and clock-domain crossing must be
verified independently.

## 7. Usage Guide — M3 Modeling and Calibration

Use phase_bins.csv and ro_characterization.json.

For each operating point:

1. Select one point_id.
2. Select the appropriate measurement interface.
3. Preserve the recorded phase-state sequence.
4. Preserve all 18 individual bin widths.
5. Use the period corresponding to that interface.
6. Construct cumulative bin boundaries and centers.

Do not combine individual minimum or maximum parameters
from unrelated operating points.

Core and observed interfaces have separate phase
references. Do not assume their phase-state indices
are directly interchangeable.

For bin widths w_i and period T:

    sum(w_i) = T
    mean_bin = T / 18
    DNL_i = w_i / mean_bin - 1
    bin_center_i = sum(w_j for j < i) + w_i / 2

Calibration may compensate deterministic bin-width
nonuniformity and scale errors. It does not eliminate
physical quantization uncertainty, random jitter,
or metastability.

For independent uniformly distributed START and STOP
quantization errors with uniform bin width w:

    interval_quantization_RMS = w / sqrt(6)

This gives approximately 50.39 ps for the nominal
123.440 ps reference bin and 20.41 ps for the
50 ps target bin.

These are idealized analytical estimates, not
simulated or measured total interval precision.

## 8. Observation Loading

BL05-E evaluates additional ideal linear capacitance
at each observation-buffer output.

Evaluated external capacitances:

- 0 fF
- Approximately 2.611236 fF
- Approximately 5.222472 fF

Zero external capacitance does not imply zero
intrinsic device capacitance.

The nonzero capacitances are derived from preliminary
inverter gate-charge characterization. They are not
actual DFF capacitances or guaranteed loading bounds.

The oscillator exhibits load-dependent behavior,
including a frequency increase under the evaluated
buffer-output loading conditions.

The underlying physical mechanism has not been
isolated through terminal-current decomposition.

## 9. Verification Scope

Structural validation:

- 24 of 24 operating configurations passed.
- Positive phase-bin widths.
- Valid cyclic phase-state sequences.
- Period and bin-width closure.
- Frequency-period consistency.
- DNL and INL consistency.
- Power accounting consistency.

Numerical convergence:

- 1837 of 1837 metric comparisons passed.
- Relative acceptance tolerance: 0.1 percent.
- Worst observed deviation: approximately 0.080655 percent.

Core/observed period agreement uses a separate
project-defined relative tolerance of 10 ppm.

The FF buffered oscillator uses the accepted
BL05-A-R03 refinement result.

Verification was performed on extracted numerical
summaries. Independent raw waveform re-extraction
was not performed during BL06.

## 10. Provenance

The source paths and SHA-256 hashes are preserved
within the consolidated operating-point records.

Historical baseline results and superseded numerical
runs remain part of the engineering evidence but are
not selected as primary dataset records.

The manifest records file-level SHA-256 hashes.
It excludes itself to avoid recursive hashing.

## 11. Next Research Campaign

- Delay-cell architecture exploration
- Conventional CMOS performance-ceiling investigation
- Transistor and observation-buffer sizing optimization
- Custom capture DFF characterization
- Integrated oscillator and capture characterization
- Optimized PVT and stochastic verification
- Physical implementation and extracted verification

Until these activities are completed, this dataset
must remain classified as PRELIMINARY_REFERENCE.
