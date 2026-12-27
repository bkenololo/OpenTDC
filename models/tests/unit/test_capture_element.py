"""Unit tests for 4.2 capture element architectures."""
import math
import pytest
import numpy as np
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_element import DFFCapture, LatchCapture

WINDOWS = [0, 5, 10, 20, 25, 40, 50, 75, 100, 150]

# Independent expected timestamp-bin displacement.
def reference_error(event_time, transparency, delay):
    return math.floor((event_time + transparency) / delay) - math.floor(event_time / delay)

# T1 - Configuration.
def test_configuration():
    dff = DFFCapture()
    latch = LatchCapture()

    assert dff.acquisition_latency_ps() == 30
    assert latch.acquisition_latency_ps() == 70
    assert dff.aperture_width_ps() == 15
    assert latch.aperture_width_ps() == 10
    assert dff.timing_margin_ps(100) == 70
    assert latch.timing_margin_ps(100) == 30

# T2 - Ideal DFF snapshot correctness.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("initial_phase", range(18))
def test_dff_capture(pvt, initial_phase):
    delay = pvt.stage_delay_ps()
    model = DFFCapture(FreeRunningRO(stage_delay_ps=delay, initial_phase=initial_phase))

    for transition in range(72):
        time = (transition + 0.5) * delay
        result = model.capture(time)
        coarse, phase = divmod(initial_phase + transition, 18)

        assert result.correct
        assert result.sample_time_ps == time
        assert result.expected_phase == phase
        assert result.captured_phase == phase
        assert result.expected_coarse == coarse
        assert result.captured_coarse == coarse
        assert result.timestamp_error_ps == 0
        assert result.output_ready_ps == pytest.approx(time + 30)

# T3 - Latch transparency and overwrite behavior.
@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_latch_capture(window, pvt):
    delay = pvt.stage_delay_ps()
    model = LatchCapture(FreeRunningRO(stage_delay_ps=delay), transparency_ps=window)

    for index in range(180):
        time = (index + 0.371) * delay / 10
        result = model.capture(time)
        expected_error = reference_error(time, window, delay)

        assert result.sample_time_ps == pytest.approx(time + window)
        assert result.timestamp_error_bins == expected_error
        assert result.timestamp_error_ps == pytest.approx(expected_error * delay)
        assert result.correct == (expected_error == 0)
        assert result.captured_phase == (result.expected_phase + expected_error) % 18
        assert result.output_ready_ps == pytest.approx(time + window + 20)

# T4 - Known nominal examples.
@pytest.mark.parametrize("time,window,expected", [
    (10, 0, 0),
    (10, 20, 0),
    (40, 20, 1),
    (10, 50, 1),
    (40, 75, 2),
    (875, 50, 1),
    (895, 100, 2),
])
def test_known_examples(time, window, expected):
    result = LatchCapture(transparency_ps=window).capture(time)
    assert result.timestamp_error_bins == expected
    assert result.timestamp_error_ps == expected * 50

# T5 - Setup and hold aperture boundaries.
@pytest.mark.parametrize("time,expected", [
    (100, True),
    (105, True),
    (110, True),
    (111, False),
    (125, False),
    (144, False),
    (145, True),
    (149, True),
    (150, True),
])
def test_aperture_boundaries(time, expected):
    assert DFFCapture().aperture_risk(time) == expected

@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("element", [DFFCapture, LatchCapture])
def test_aperture_probability(pvt, element):
    delay = pvt.stage_delay_ps()
    model = element(FreeRunningRO(stage_delay_ps=delay))
    samples = (np.arange(2000) + 0.5) * delay / 2000
    empirical = np.mean([model.aperture_risk(float(time)) for time in samples])
    expected = min(1, (model.setup_ps + model.hold_ps) / delay)

    assert model.analytical_aperture_risk() == pytest.approx(expected)
    assert empirical == pytest.approx(expected, abs=0.001)

# T6 - Analytical latch error moments.
@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_latch_statistics(window, pvt):
    delay = pvt.stage_delay_ps()
    model = LatchCapture(FreeRunningRO(stage_delay_ps=delay), transparency_ps=window)
    times = (np.arange(2000) + 0.5) * delay / 2000
    errors = np.array([model.capture(float(time)).timestamp_error_ps for time in times])

    empirical_overwrite = np.mean(errors != 0)
    empirical_bias = np.mean(errors)
    empirical_rms = np.sqrt(np.mean(errors ** 2))

    assert empirical_overwrite == pytest.approx(model.analytical_overwrite_probability(), abs=0.001)
    assert empirical_bias == pytest.approx(model.analytical_timestamp_bias_ps(), abs=delay / 1000)
    assert empirical_rms == pytest.approx(model.analytical_timestamp_rms_ps(), abs=0.5)

# T7 - Fine and coarse rollover.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("cycle", [1, 4095, 4096, 8192])
def test_rollover(pvt, cycle):
    delay = pvt.stage_delay_ps()
    ro = FreeRunningRO(stage_delay_ps=delay)
    time = cycle * ro.period_ps() - delay / 2

    dff = DFFCapture(ro).capture(time)
    latch = LatchCapture(ro, transparency_ps=delay).capture(time)

    assert dff.captured_phase == 17
    assert dff.captured_coarse == (cycle - 1) % 4096
    assert latch.captured_phase == 0
    assert latch.captured_coarse == cycle % 4096
    assert latch.phase_error_bins == 1
    assert latch.timestamp_error_bins == 1
    assert latch.timestamp_error_ps == pytest.approx(delay)

# T8 - Timing margin.
@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("spacing", [0, 20, 30, 50, 70, 100, 200])
def test_timing_margin(window, spacing):
    dff = DFFCapture()
    latch = LatchCapture(transparency_ps=window)

    assert dff.spacing_pass(spacing) == (spacing >= 30)
    assert latch.spacing_pass(spacing) == (spacing >= window + 20)
    assert latch.timing_margin_ps(spacing) == spacing - window - 20

# T9 - Zero-transparency latch equivalence.
@pytest.mark.parametrize("time", [0, 25, 50, 875, 900, 5237, 7357])
def test_zero_transparency(time):
    dff = DFFCapture().capture(time)
    latch = LatchCapture(transparency_ps=0).capture(time)

    assert latch.captured_phase == dff.captured_phase
    assert latch.captured_coarse == dff.captured_coarse
    assert latch.timestamp_error_ps == 0

# T10 - Long transparency and cyclic phase ambiguity.
def test_long_transparency():
    model = LatchCapture(transparency_ps=1000)
    result = model.capture(25)

    assert result.timestamp_error_bins == 20
    assert result.phase_error_bins == 2
    assert result.timestamp_error_ps == 1000
    assert result.captured_coarse == 1

# T11 - Overlapping setup-hold windows.
def test_overlapping_aperture():
    model = DFFCapture(setup_ps=30, hold_ps=30)

    assert model.analytical_aperture_risk() == 1
    assert all(model.aperture_risk(time) for time in range(100))

# T12 - Invalid inputs.
@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
@pytest.mark.parametrize("parameter", ["setup_ps", "hold_ps", "propagation_ps"])
def test_invalid_parameters(value, parameter):
    with pytest.raises(ValueError):
        DFFCapture(**{parameter: value})

@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_transparency(value):
    with pytest.raises(ValueError):
        LatchCapture(transparency_ps=value)

@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_time(value):
    with pytest.raises(ValueError):
        DFFCapture().capture(value)

    with pytest.raises(ValueError):
        LatchCapture().capture(value)

    with pytest.raises(ValueError):
        DFFCapture().spacing_pass(value)
