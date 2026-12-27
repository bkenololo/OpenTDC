"""Unit tests for 5.3 counter rollover handling."""
import math
import numpy as np
import pytest
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.rollover_handling import RolloverHandling

# T1 - Nominal configuration.
def test_configuration():
    model = RolloverHandling()
    assert model.counter_modulus == 4096
    assert model.num_phases == 18
    assert model.timestamp_modulus_bins == 73728
    assert model.timestamp_modulus_ps == 3686400
    assert model.minimum_timestamp_bin_bits() == 17
    assert model.maximum_representable_interval_ps() == 3686350

# T2 - Known rollover examples.
@pytest.mark.parametrize("start,stop,expected,wrapped", [
    ((5, 14), (8, 3), 43, False),
    ((4095, 17), (0, 0), 1, True),
    ((4095, 14), (0, 3), 7, True),
    ((4095, 0), (0, 0), 18, True),
    ((0, 0), (0, 0), 0, False),
    ((5, 17), (6, 0), 1, False),
    ((5, 17), (5, 0), 73711, True),
])
def test_known_intervals(start, stop, expected, wrapped):
    model = RolloverHandling()
    result = model.measure(*start, *stop)
    assert result.interval_bins == expected
    assert result.interval_ps == expected * 50
    assert result.wrapped == wrapped

# T3 - Exhaustive timestamp encoding and decoding.
def test_timestamp_encoding():
    model = RolloverHandling()

    for timestamp in range(73728):
        coarse, phase = divmod(timestamp, 18)
        assert model.timestamp_bin(coarse, phase) == timestamp
        assert model.decode_timestamp_bin(timestamp) == (coarse, phase)
        assert model.encode_transition(timestamp) == (coarse, phase)

# T4 - Every possible start state across representative intervals.
@pytest.mark.parametrize("interval", [0, 1, 17, 18, 19, 100, 20000, 73727])
def test_all_start_states(interval):
    model = RolloverHandling()

    for start in range(73728):
        result = model.measure_transitions(start, start + interval)
        assert result.interval_bins == interval
        assert result.wrapped == (start + interval >= 73728)

# T5 - Exhaustive fine-phase combinations at coarse rollover.
@pytest.mark.parametrize("start_phase", range(18))
@pytest.mark.parametrize("stop_phase", range(18))
def test_rollover_phases(start_phase, stop_phase):
    model = RolloverHandling()
    expected = 18 + stop_phase - start_phase
    result = model.measure(4095, start_phase, 0, stop_phase)
    assert result.interval_bins == expected
    assert result.wrapped

# T6 - Same coarse state with signed fine difference.
@pytest.mark.parametrize("start_phase", range(18))
@pytest.mark.parametrize("stop_phase", range(18))
def test_same_coarse_state(start_phase, stop_phase):
    model = RolloverHandling()
    expected = (stop_phase - start_phase) % 73728
    result = model.measure(5, start_phase, 5, stop_phase)
    assert result.interval_bins == expected
    assert result.wrapped == (stop_phase < start_phase)

# T7 - Gray input equivalence.
def test_gray_equivalence():
    model = RolloverHandling()

    for coarse in range(4096):
        stop_coarse = (coarse + 1) % 4096
        start_gray = coarse ^ (coarse >> 1)
        stop_gray = stop_coarse ^ (stop_coarse >> 1)

        for start_phase, stop_phase in ((0, 0), (17, 0), (14, 3), (0, 17)):
            binary = model.measure(coarse, start_phase, stop_coarse, stop_phase)
            gray = model.measure_gray(start_gray, start_phase, stop_gray, stop_phase)
            assert gray == binary

# T8 - Counter-width scalability.
@pytest.mark.parametrize("bits", range(3, 17))
def test_counter_width(bits):
    model = RolloverHandling(bits=bits)
    modulus = 2 ** bits * 18
    assert model.timestamp_modulus_bins == modulus
    assert model.measure(2 ** bits - 1, 17, 0, 0).interval_bins == 1
    assert model.measure_transitions(0, modulus - 1).interval_bins == modulus - 1
    assert model.minimum_timestamp_bin_bits() == (modulus - 1).bit_length()

# T9 - Rollover across all PVT conditions.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_pvt_rollover(pvt):
    q = pvt.stage_delay_ps()
    model = RolloverHandling(stage_delay_ps=q)
    modulus = 73728

    for epoch in (0, 1, 2, 10):
        for offset in range(-36, 37):
            start = epoch * modulus + offset

            if start < 0:
                continue

            for interval in (0, 1, 18, 100, modulus - 1):
                result = model.measure_transitions(start, start + interval)
                assert result.interval_bins == interval
                assert result.interval_ps == pytest.approx(interval * q)

# T10 - Exact nominal event boundaries.
def test_event_boundaries():
    model = RolloverHandling()

    for epoch in (0, 1, 2, 10):
        for phase in range(18):
            transition = epoch * 73728 + phase
            time = transition * 50
            expected = divmod(transition % 73728, 18)
            assert model.encode_event(time) == expected
            assert model.encode_event(time + 49.999) == expected

# T11 - Fundamental aliasing beyond one modulus.
def test_aliasing():
    model = RolloverHandling()
    start = 123
    modulus = model.timestamp_modulus_bins

    for interval in (0, 1, 100, modulus - 1):
        expected = model.encode_transition(start + interval)

        for wraps in (1, 2, 5):
            assert model.encode_transition(start + interval + wraps * modulus) == expected

    with pytest.raises(ValueError):
        model.measure_transitions(start, start + modulus)

# T12 - Quantized alias near the physical range boundary.
def test_quantized_alias():
    model = RolloverHandling()
    modulus = model.timestamp_modulus_ps
    start = 49.0
    stop = start + modulus - 1

    assert model.interval_is_unambiguous(stop - start)
    assert model.encode_event(start) == model.encode_event(stop)

    with pytest.raises(ValueError):
        model.measure_events(start, stop)

# T13 - Guaranteed measurement range.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_measurement_range(pvt):
    model = RolloverHandling(stage_delay_ps=pvt.stage_delay_ps())
    maximum = model.maximum_representable_interval_ps()
    assert model.range_pass(1000000)
    assert model.range_pass(maximum)
    assert not model.range_pass(maximum + 1)
    assert model.interval_is_unambiguous(maximum)
    assert not model.interval_is_unambiguous(model.timestamp_modulus_ps)
    assert model.range_headroom_ps() > 0

    minimum = model.minimum_required_counter_bits()
    assert RolloverHandling(bits=minimum, stage_delay_ps=pvt.stage_delay_ps()).range_pass()

    if minimum > 1:
        assert not RolloverHandling(bits=minimum - 1, stage_delay_ps=pvt.stage_delay_ps()).range_pass()

# T14 - Independent random physical interval verification.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_random_events(pvt):
    model = RolloverHandling(stage_delay_ps=pvt.stage_delay_ps())
    rng = np.random.default_rng(42)
    q = model.bin_width_ps
    starts = rng.uniform(0, model.timestamp_modulus_ps * 2, 5000)
    intervals = rng.uniform(100, 1000000, 5000)

    for start, interval in zip(starts, intervals):
        stop = start + interval
        expected = math.floor(stop / q) - math.floor(start / q)
        result = model.measure_events(float(start), float(stop))
        assert result.interval_bins == expected
        assert abs(result.interval_ps - interval) <= q + 1e-7

# T15 - Invalid parameters and states.
@pytest.mark.parametrize("kwargs", [
    {"bits": 0}, {"bits": 1.5}, {"stages": 2},
    {"stages": 4}, {"stage_delay_ps": 0},
    {"stage_delay_ps": float("nan")},
    {"stage_delay_ps": float("inf")},
])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        RolloverHandling(**kwargs)

def test_invalid_inputs():
    model = RolloverHandling()

    with pytest.raises(ValueError):
        model.timestamp_bin(4096, 0)
    with pytest.raises(ValueError):
        model.timestamp_bin(0, 18)
    with pytest.raises(ValueError):
        model.decode_timestamp_bin(73728)
    with pytest.raises(ValueError):
        model.encode_transition(-1)
    with pytest.raises(ValueError):
        model.encode_event(float("nan"))
    with pytest.raises(ValueError):
        model.measure_events(100, 50)
    with pytest.raises(ValueError):
        model.measure_events(0, model.timestamp_modulus_ps)
    with pytest.raises(ValueError):
        model.range_pass(-1)
