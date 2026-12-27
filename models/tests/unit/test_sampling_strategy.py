"""Unit tests for 4.3 direct asynchronous sampling."""
import math
import pytest
import numpy as np
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.sampling_strategy import DirectAsyncCapture

OFFSETS = [-100, -50, -25, -10, -5, 0, 5, 10, 25, 50, 100]

# Independent mathematical oracle.
def reference_state(time_ps, delay_ps, initial_phase=0):
    transitions = math.floor(time_ps / delay_ps)
    coarse, phase = divmod(initial_phase + transitions, 18)
    coarse %= 4096
    half, position = divmod(phase, 9)
    pattern = tuple((i % 2) ^ half ^ int(i < position) for i in range(9))

    return coarse, coarse ^ (coarse >> 1), phase, pattern

# T1 - Direct capture without synchronization delay.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("initial_phase", range(18))
def test_direct_capture(pvt, initial_phase):
    delay = pvt.stage_delay_ps()
    model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay, initial_phase=initial_phase))

    for transition in range(72):
        time = (transition + 0.371) * delay
        result = model.capture(time)
        expected = reference_state(time, delay, initial_phase)

        assert result.sample_time_ps == time
        assert result.correct
        assert result.error_ps == 0
        assert (result.captured_coarse, result.captured_gray, result.captured_phase, result.captured_pattern) == expected

# T2 - Signed event-path displacement.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("offset", OFFSETS)
def test_sampling_offset(pvt, offset):
    delay = pvt.stage_delay_ps()
    model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay))

    for index in range(180):
        time = (100 + (index + 0.371) / 10) * delay
        result = model.capture(time, offset)
        expected = reference_state(time + offset, delay)
        error = math.floor((time + offset) / delay) - math.floor(time / delay)

        assert result.sample_time_ps == pytest.approx(time + offset)
        assert result.error_bins == error
        assert result.error_ps == pytest.approx(error * delay)
        assert result.correct == (error == 0)
        assert (result.captured_coarse, result.captured_gray, result.captured_phase, result.captured_pattern) == expected

# T3 - Exact transition boundary convention.
@pytest.mark.parametrize("transition", range(37))
def test_transition_boundary(transition):
    result = DirectAsyncCapture().capture(transition * 50)

    assert result.captured_phase == transition % 18
    assert result.captured_coarse == transition // 18
    assert result.aperture_risk
    assert result.correct

# T4 - Aperture boundaries.
@pytest.mark.parametrize("time,expected", [
    (100, True), (105, True), (110, True), (111, False),
    (125, False), (144, False), (145, True), (149, True),
    (150, True),
])
def test_aperture_boundary(time, expected):
    assert DirectAsyncCapture().aperture_risk(time) == expected

# T5 - Aperture probability across PVT.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("aperture", [0, 5, 10, 15, 30, 50, 80])
def test_aperture_probability(pvt, aperture):
    delay = pvt.stage_delay_ps()
    model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay), setup_ps=aperture * 2 / 3, hold_ps=aperture / 3)
    times = (np.arange(2000) + 0.5) * delay / 2000
    empirical = np.mean([model.aperture_risk(float(time)) for time in times])
    expected = min(1, aperture / delay)

    assert model.analytical_aperture_probability() == pytest.approx(expected)
    assert empirical == pytest.approx(expected, abs=0.001)

# T6 - Displacement probability and error moments.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("offset", OFFSETS)
def test_error_statistics(pvt, offset):
    delay = pvt.stage_delay_ps()
    model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay))
    times = (100 + (np.arange(2000) + 0.5) / 2000) * delay
    errors = np.array([model.capture(float(time), offset).error_ps for time in times])

    assert np.mean(errors != 0) == pytest.approx(model.analytical_displacement_probability(offset), abs=0.001)
    assert np.mean(errors) == pytest.approx(model.analytical_bias_ps(offset), abs=delay / 1000)
    assert np.sqrt(np.mean(errors ** 2)) == pytest.approx(model.analytical_rms_ps(offset), abs=0.5)

# T7 - Forward and backward rollover.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("cycle", [1, 4095, 4096, 4097, 8192])
@pytest.mark.parametrize("direction", [-1, 1])
def test_rollover(pvt, cycle, direction):
    delay = pvt.stage_delay_ps()
    ro = FreeRunningRO(stage_delay_ps=delay)
    model = DirectAsyncCapture(ro)
    boundary = cycle * ro.period_ps()
    time = boundary - direction * delay / 2
    result = model.capture(time, direction * delay)

    assert result.error_bins == direction
    assert result.error_ps == pytest.approx(direction * delay)

    if direction == 1:
        assert result.expected_phase == 17
        assert result.captured_phase == 0
        assert result.captured_coarse == cycle % 4096
    else:
        assert result.expected_phase == 0
        assert result.captured_phase == 17
        assert result.captured_coarse == (cycle - 1) % 4096

# T8 - Independent event-phase interval error statistics.
@pytest.mark.parametrize("start_offset,stop_offset", [
    (0, 0), (5, 5), (10, 10), (25, 25), (50, 50),
    (-10, 10), (0, 10), (10, 20), (-25, 25),
])
def test_interval_statistics(start_offset, stop_offset):
    model = DirectAsyncCapture()
    phases = 5000 + (np.arange(100) + 0.5) * 0.5
    start_errors = np.array([model.capture(float(time), start_offset).error_ps for time in phases])
    stop_errors = np.array([model.capture(float(time + 900), stop_offset).error_ps for time in phases])
    errors = stop_errors[:, None] - start_errors[None, :]

    assert np.mean(errors) == pytest.approx(model.analytical_interval_bias_ps(start_offset, stop_offset))
    assert np.sqrt(np.mean(errors ** 2)) == pytest.approx(model.analytical_interval_rms_ps(start_offset, stop_offset))

# T9 - Individual interval calculation.
def test_interval_error():
    model = DirectAsyncCapture()

    assert model.interval_error_ps(5237, 7357) == 0
    assert model.interval_error_ps(5237, 7357, 20, 0) == -50
    assert model.interval_error_ps(5237, 7357, 0, 50) == 50
    assert model.interval_error_ps(5237, 7357, 50, 50) == 0

# T10 - Invalid inputs.
@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
@pytest.mark.parametrize("parameter", ["setup_ps", "hold_ps"])
def test_invalid_parameters(value, parameter):
    with pytest.raises(ValueError):
        DirectAsyncCapture(**{parameter: value})

@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_time(value):
    with pytest.raises(ValueError):
        DirectAsyncCapture().capture(value)

@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_invalid_offset(value):
    model = DirectAsyncCapture()

    with pytest.raises(ValueError):
        model.capture(100, value)

    with pytest.raises(ValueError):
        model.analytical_rms_ps(value)

    with pytest.raises(ValueError):
        model.analytical_displacement_probability(value)

def test_negative_sample_time():
    with pytest.raises(ValueError):
        DirectAsyncCapture().capture(5, -10)

def test_invalid_interval():
    with pytest.raises(ValueError):
        DirectAsyncCapture().interval_error_ps(200, 100)
