
"""Unit tests for 3.1 fine measurement architecture."""
import math
import numpy as np
import pytest
from models.config import TARGET_RESOLUTION_PS, TARGET_PRECISION_PS, RANDOM_SEED
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.edge_utilization import EdgeUtilization
from models.fine_measurement.measurement_architecture import FineMeasurement

FACTORS = [1, 2, 3, 4]
MISMATCH_VALUES = [0.0, 0.05, 0.1, 0.2, 0.3]
JITTER_VALUES = [0, 5, 10, 15, 20, 25, 30]

# T1 - Architecture configuration.
@pytest.mark.parametrize("factor", FACTORS)
def test_architecture_configuration(factor):
    model = FineMeasurement(FreeRunningRO(), factor)
    assert model.base_bins == 18
    assert model.num_bins == 18 * factor
    assert model.period_ps == pytest.approx(900)
    assert model.mean_bin_width_ps() == pytest.approx(50 / factor)
    assert model.architecture_name() == ("RO Phase Sampling" if factor == 1 else "Additional Interpolation")

# T2 - Compatibility with the existing dual-edge model.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_baseline_compatibility(pvt):
    ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
    baseline = EdgeUtilization(ro, mode="dual")
    model = FineMeasurement(ro)
    assert model.num_bins == baseline.num_bins()
    assert model.mean_bin_width_ps() == pytest.approx(baseline.bin_width_ps())
    assert model.event_quantization_rms_ps() == pytest.approx(baseline.event_rms_ps())
    assert model.interval_quantization_rms_ps() == pytest.approx(baseline.interval_rms_ps())

    for phase in np.linspace(0, ro.period_ps(), 1000, endpoint=False):
        assert model.fine_code(phase) == baseline.fine_code(phase)
        assert model.quantized_phase_ps(phase) == pytest.approx(baseline.quantized_phase_ps(phase))

# T3 - Fine code generation and reconstruction.
@pytest.mark.parametrize("factor", FACTORS)
def test_all_fine_codes(factor):
    model = FineMeasurement(FreeRunningRO(), factor)
    width = 900 / (18 * factor)

    for code in range(18 * factor):
        center = (code + 0.5) * width
        assert model.fine_code(center) == code
        assert model.reconstruct_phase_ps(code) == pytest.approx(center)
        assert model.quantization_error_ps(center) == pytest.approx(0, abs=1e-10)

@pytest.mark.parametrize("factor,code,estimated", [
    (1, 4, 225.0),
    (2, 9, 237.5),
    (3, 14, 725 / 3),
    (4, 18, 231.25),
])
def test_known_event_phase(factor, code, estimated):
    model = FineMeasurement(FreeRunningRO(), factor)
    assert model.fine_code(237) == code
    assert model.quantized_phase_ps(237) == pytest.approx(estimated)
    assert model.quantization_error_ps(237) == pytest.approx(estimated - 237)

# T4 - Bin boundaries and period limits.
@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_uniform_bin_boundaries(factor, pvt):
    model = FineMeasurement(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps()), factor)
    width = model.period_ps / model.num_bins
    epsilon = width * 1e-8

    assert model.fine_code(0) == 0
    assert model.fine_code(np.nextafter(model.period_ps, 0)) == model.num_bins - 1

    for code in range(1, model.num_bins):
        boundary = code * width
        assert model.fine_code(boundary - epsilon) == code - 1
        assert model.fine_code(boundary) == code
        assert model.fine_code(boundary + epsilon) == code

@pytest.mark.parametrize("factor", FACTORS)
def test_nonuniform_bin_boundaries(factor):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.2)
    assert model.fine_code(0) == 0
    assert model.fine_code(np.nextafter(model.period_ps, 0)) == model.num_bins - 1

    for code in range(1, model.num_bins):
        boundary = model.bin_boundaries[code]
        assert model.fine_code(np.nextafter(boundary, 0)) == code - 1
        assert model.fine_code(boundary) == code
        assert model.fine_code(np.nextafter(boundary, math.inf)) == code

# T5 - Uniform quantization precision.
@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_uniform_quantization_precision(factor, pvt):
    model = FineMeasurement(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps()), factor)
    width = pvt.stage_delay_ps() / factor

    assert model.event_error_bias_ps() == 0
    assert model.event_quantization_rms_ps() == pytest.approx(width / math.sqrt(12))
    assert model.event_quantization_std_ps() == pytest.approx(width / math.sqrt(12))
    assert model.interval_quantization_rms_ps() == pytest.approx(width / math.sqrt(6))
    assert model.maximum_event_error_ps() == pytest.approx(width / 2)

@pytest.mark.parametrize("factor", FACTORS)
def test_uniform_calibration_equivalence(factor):
    model = FineMeasurement(FreeRunningRO(), factor)

    for code in range(model.num_bins):
        assert model.reconstruct_phase_ps(code, True) == pytest.approx(model.reconstruct_phase_ps(code, False))

    assert model.event_quantization_rms_ps(True) == pytest.approx(model.event_quantization_rms_ps(False))
    assert model.interval_quantization_rms_ps(True) == pytest.approx(model.interval_quantization_rms_ps(False))

# T6 - Nonuniform bin generation.
@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("mismatch", MISMATCH_VALUES)
def test_bin_width_properties(factor, mismatch):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=mismatch)
    assert len(model.bin_widths) == 18 * factor
    assert len(model.bin_boundaries) == 18 * factor + 1
    assert np.all(model.bin_widths > 0)
    assert np.all(np.diff(model.bin_boundaries) > 0)
    assert model.bin_boundaries[0] == 0
    assert model.bin_boundaries[-1] == pytest.approx(900)
    assert model.bin_widths.sum() == pytest.approx(900)
    assert model.bin_widths.mean() == pytest.approx(50 / factor)
    assert model.minimum_bin_width_ps() <= model.mean_bin_width_ps()
    assert model.maximum_bin_width_ps() >= model.mean_bin_width_ps()

    if mismatch == 0:
        assert model.actual_mismatch_cv() == pytest.approx(0, abs=1e-12)
    else:
        assert model.actual_mismatch_cv() > 0

@pytest.mark.parametrize("factor", FACTORS)
def test_mismatch_reproducibility(factor):
    first = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.2, seed=42)
    second = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.2, seed=42)
    third = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.2, seed=43)
    np.testing.assert_array_equal(first.bin_widths, second.bin_widths)
    assert not np.array_equal(first.bin_widths, third.bin_widths)

# T7 - Nonuniform reconstruction and ideal calibration.
@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("mismatch", MISMATCH_VALUES[1:])
def test_calibrated_nonuniform_precision(factor, mismatch):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=mismatch)
    widths = model.bin_widths
    expected_event_rms = math.sqrt(sum(width ** 3 for width in widths) / (12 * model.period_ps))
    expected_interval_rms = math.sqrt(sum(width ** 3 for width in widths) / (6 * model.period_ps))

    assert model.event_error_bias_ps(True) == 0
    assert model.event_quantization_rms_ps(True) == pytest.approx(expected_event_rms)
    assert model.interval_quantization_rms_ps(True) == pytest.approx(expected_interval_rms)
    assert model.interval_quantization_rms_ps(True) >= model.mean_bin_width_ps() / math.sqrt(6)
    assert model.event_quantization_rms_ps(False) >= model.event_quantization_rms_ps(True)
    assert model.interval_quantization_rms_ps(False) >= model.interval_quantization_rms_ps(True)

    for code in range(model.num_bins):
        center = (model.bin_boundaries[code] + model.bin_boundaries[code + 1]) / 2
        assert model.fine_code(center) == code
        assert model.reconstruct_phase_ps(code, True) == pytest.approx(center)
        assert model.quantization_error_ps(center, True) == pytest.approx(0, abs=1e-10)

@pytest.mark.parametrize("factor", FACTORS)
def test_uncalibrated_error_moments(factor):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.3)
    bias = 0.0
    second_moment = 0.0

    for code in range(model.num_bins):
        left = model.bin_boundaries[code]
        right = model.bin_boundaries[code + 1]
        estimate = (code + 0.5) * model.period_ps / model.num_bins
        bias += (right - left) * (estimate - (left + right) / 2)
        second_moment += ((right - estimate) ** 3 - (left - estimate) ** 3) / 3

    bias /= model.period_ps
    second_moment /= model.period_ps
    expected_std = math.sqrt(second_moment - bias ** 2)

    assert model.event_error_bias_ps(False) == pytest.approx(bias)
    assert model.event_quantization_rms_ps(False) == pytest.approx(math.sqrt(second_moment))
    assert model.event_quantization_std_ps(False) == pytest.approx(expected_std)
    assert model.interval_quantization_rms_ps(False) == pytest.approx(math.sqrt(2) * expected_std)

@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("calibrated", [True, False])
def test_maximum_quantization_error(factor, calibrated):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=0.2)
    errors = []

    for code in range(model.num_bins):
        estimate = model.reconstruct_phase_ps(code, calibrated)
        errors.extend([abs(estimate - model.bin_boundaries[code]), abs(estimate - model.bin_boundaries[code + 1])])

    assert model.maximum_event_error_ps(calibrated) == pytest.approx(max(errors))

# T8 - Additional independent timing uncertainty.
@pytest.mark.parametrize("factor", FACTORS)
@pytest.mark.parametrize("jitter", JITTER_VALUES)
def test_jitter_error_propagation(factor, jitter):
    model = FineMeasurement(FreeRunningRO(), factor, jitter_ps=jitter)
    width = 50 / factor
    expected_event = math.sqrt(width ** 2 / 12 + jitter ** 2)
    expected_interval = math.sqrt(width ** 2 / 6 + 2 * jitter ** 2)

    assert model.event_total_rms_ps() == pytest.approx(expected_event)
    assert model.interval_total_rms_ps() == pytest.approx(expected_interval)
    assert model.precision_pass() == (expected_interval <= TARGET_PRECISION_PS)

@pytest.mark.parametrize("factor", FACTORS)
def test_maximum_jitter_budget(factor):
    model = FineMeasurement(FreeRunningRO(), factor)
    budget = math.sqrt((TARGET_PRECISION_PS ** 2 - (50 / factor) ** 2 / 6) / 2)
    assert model.maximum_tolerable_jitter_ps() == pytest.approx(budget)

    below = FineMeasurement(FreeRunningRO(), factor, jitter_ps=budget - 1e-6)
    above = FineMeasurement(FreeRunningRO(), factor, jitter_ps=budget + 1e-6)
    assert below.precision_pass()
    assert not above.precision_pass()

def test_no_remaining_jitter_budget():
    model = FineMeasurement(FreeRunningRO(stage_delay_ps=100), 1)
    assert model.maximum_tolerable_jitter_ps() is None
    assert not model.precision_pass()

# T9 - Monte Carlo validation of analytical error moments.
@pytest.mark.parametrize("factor,mismatch,jitter", [
    (1, 0.0, 0),
    (2, 0.0, 0),
    (4, 0.0, 10),
    (1, 0.2, 0),
    (2, 0.2, 10),
    (4, 0.3, 20),
])
@pytest.mark.parametrize("calibrated", [True, False])
def test_monte_carlo_precision(factor, mismatch, jitter, calibrated):
    model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=mismatch, jitter_ps=jitter)
    rng = np.random.default_rng(RANDOM_SEED)
    samples = 20000
    start = rng.uniform(0, model.period_ps, samples)
    stop = rng.uniform(0, model.period_ps, samples)
    errors = np.array([model.sample_interval_error_ps(a, b, rng, calibrated) for a, b in zip(start, stop)])
    empirical_rms = math.sqrt(np.mean(errors ** 2))
    analytical_rms = model.interval_total_rms_ps(calibrated)

    assert empirical_rms == pytest.approx(analytical_rms, rel=0.03)
    assert abs(errors.mean()) <= 4 * analytical_rms / math.sqrt(samples)

# T10 - PVT compliance and minimum interpolation factor.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("factor", FACTORS)
def test_pvt_compliance(pvt, factor):
    model = FineMeasurement(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps()), factor)
    width = pvt.stage_delay_ps() / factor
    resolution_pass = width <= TARGET_RESOLUTION_PS
    precision_pass = width / math.sqrt(6) <= TARGET_PRECISION_PS

    assert model.mean_bin_width_ps() == pytest.approx(width)
    assert model.resolution_pass() == resolution_pass
    assert model.precision_pass() == precision_pass
    assert model.specification_pass() == (resolution_pass and precision_pass)

@pytest.mark.parametrize("pvt", PVT_CASES)
def test_minimum_required_factor(pvt):
    ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
    model = FineMeasurement(ro)
    expected = next(k for k in range(1, 10) if pvt.stage_delay_ps() / k <= TARGET_RESOLUTION_PS and pvt.stage_delay_ps() / (k * math.sqrt(6)) <= TARGET_PRECISION_PS)

    assert model.minimum_required_factor() == expected
    assert FineMeasurement(ro, expected).specification_pass()

    if expected > 1:
        assert not FineMeasurement(ro, expected - 1).specification_pass()

def test_pvt_compliance_totals():
    results = {}

    for factor in FACTORS:
        models = [FineMeasurement(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps()), factor) for pvt in PVT_CASES]
        results[factor] = (sum(m.resolution_pass() for m in models), sum(m.precision_pass() for m in models), sum(m.specification_pass() for m in models))

    assert results[1] == (6, 10, 6)
    assert results[2] == (11, 11, 11)
    assert results[3] == (11, 11, 11)
    assert results[4] == (11, 11, 11)

# T11 - Logical complexity and resolution improvement.
@pytest.mark.parametrize("factor,bits,additional", [
    (1, 5, 0),
    (2, 6, 18),
    (3, 6, 36),
    (4, 7, 54),
])
def test_logical_complexity(factor, bits, additional):
    model = FineMeasurement(FreeRunningRO(), factor)
    assert model.fine_code_bits() == bits
    assert model.additional_bins() == additional
    assert model.resolution_improvement_factor() == pytest.approx(factor)

@pytest.mark.parametrize("stages", [3, 5, 7, 9, 11, 15])
@pytest.mark.parametrize("factor", FACTORS)
def test_variable_ro_stages(stages, factor):
    model = FineMeasurement(FreeRunningRO(stages=stages), factor)
    assert model.base_bins == 2 * stages
    assert model.num_bins == 2 * stages * factor
    assert model.mean_bin_width_ps() == pytest.approx(50 / factor)
    assert model.fine_code_bits() == math.ceil(math.log2(2 * stages * factor))

# T12 - Invalid input handling.
@pytest.mark.parametrize("factor", [0, -1, 1.5, 2.0, True, None, "2"])
def test_invalid_interpolation_factor(factor):
    with pytest.raises(ValueError):
        FineMeasurement(FreeRunningRO(), factor)

@pytest.mark.parametrize("mismatch", [-0.1, math.inf, -math.inf, math.nan])
def test_invalid_mismatch(mismatch):
    with pytest.raises(ValueError):
        FineMeasurement(FreeRunningRO(), mismatch_cv=mismatch)

@pytest.mark.parametrize("jitter", [-1, math.inf, -math.inf, math.nan])
def test_invalid_jitter(jitter):
    with pytest.raises(ValueError):
        FineMeasurement(FreeRunningRO(), jitter_ps=jitter)

@pytest.mark.parametrize("phase", [-1, 900, 901, math.inf, -math.inf, math.nan])
def test_invalid_phase(phase):
    model = FineMeasurement(FreeRunningRO())

    with pytest.raises(ValueError):
        model.fine_code(phase)

@pytest.mark.parametrize("code", [-1, 18, 19, 1.5, 2.0, True, None, "2"])
def test_invalid_fine_code(code):
    model = FineMeasurement(FreeRunningRO())

    with pytest.raises(ValueError):
        model.reconstruct_phase_ps(code)
