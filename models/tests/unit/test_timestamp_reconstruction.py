"""Unit tests for 5.2 timestamp reconstruction."""
import math
import numpy as np
import pytest
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.timestamp_reconstruction import TimestampReconstruction

# Independent uniform-bin reference.
def reference_timestamp(coarse, phase, period, phases=18):
    return coarse * period + (phase + 0.5) * period / phases

# T1 - Nominal configuration.
def test_configuration():
    model = TimestampReconstruction()
    assert model.period_ps == 900
    assert model.num_phases == 18
    assert model.modulus == 4096
    assert model.timestamp_modulus_ps == 3686400
    assert model.minimum_integer_timestamp_bits() == 22
    assert model.minimum_fixed_point_bits(8) == 30

# T2 - Known timestamp reconstruction.
def test_known_timestamp():
    model = TimestampReconstruction()
    result = model.reconstruct(5, 14)
    assert result.coarse_time_ps == 4500
    assert result.fine_time_ps == 725
    assert result.timestamp_ps == 5225

# T3 - Known START-STOP measurement.
def test_known_interval():
    model = TimestampReconstruction()
    result = model.measure(5, 14, 8, 3)
    assert result.start.timestamp_ps == 5225
    assert result.stop.timestamp_ps == 7375
    assert result.interval_ps == 2150
    assert result.corrected_interval_ps == 2150
    assert not result.wrapped

# T4 - Reconstruction across PVT and coarse states.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_pvt_reconstruction(pvt):
    period = 18 * pvt.stage_delay_ps()
    model = TimestampReconstruction(period_ps=period)

    for coarse in (0, 1, 5, 127, 1023, 2047, 4095):
        for phase in range(18):
            expected = reference_timestamp(coarse, phase, period)
            result = model.reconstruct(coarse, phase)
            assert result.timestamp_ps == pytest.approx(expected, abs=1e-8)

# T5 - Gray and binary reconstruction equivalence.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_gray_equivalence(pvt):
    model = TimestampReconstruction(period_ps=18 * pvt.stage_delay_ps())

    for coarse in range(4096):
        gray = coarse ^ (coarse >> 1)

        for phase in (0, 8, 17):
            assert model.reconstruct_gray(gray, phase) == model.reconstruct(coarse, phase)

    assert model.measure_gray(7, 14, 12, 3) == model.measure(5, 14, 8, 3)

# T6 - Signed fine difference and same-cycle measurement.
@pytest.mark.parametrize("start_phase", range(18))
@pytest.mark.parametrize("stop_phase", range(18))
def test_fine_difference(start_phase, stop_phase):
    model = TimestampReconstruction()
    expected = 900 + (stop_phase - start_phase) * 50
    result = model.measure(5, start_phase, 6, stop_phase)
    assert result.interval_ps == expected

    if stop_phase >= start_phase:
        same_cycle = model.measure(5, start_phase, 5, stop_phase)
        assert same_cycle.interval_ps == (stop_phase - start_phase) * 50

# T7 - Nonuniform calibrated fine bins.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_nonuniform_bins(pvt):
    period = 18 * pvt.stage_delay_ps()
    widths = np.tile([0.8, 1.2], 9) * period / 18
    model = TimestampReconstruction(period_ps=period, bin_widths_ps=widths)
    boundaries = np.concatenate(([0], np.cumsum(widths)))

    for phase in range(18):
        expected = (boundaries[phase] + boundaries[phase + 1]) / 2
        assert model.fine_time_ps(phase) == pytest.approx(expected)
        assert model.encode_event(expected) == (0, phase)

    expected_rms = math.sqrt(np.sum(widths ** 3) / (6 * period))
    assert model.interval_rms_ps() == pytest.approx(expected_rms)

# T8 - Event encoder and exact nominal boundaries.
def test_event_encoder():
    model = TimestampReconstruction()

    for cycle in (0, 1, 4095, 4096):
        for phase in range(18):
            time = cycle * 900 + phase * 50
            assert model.encode_event(time) == (cycle % 4096, phase)
            assert model.encode_event(time + 49.999) == (cycle % 4096, phase)

# T9 - Basic modular subtraction.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_modular_subtraction(pvt):
    model = TimestampReconstruction(period_ps=18 * pvt.stage_delay_ps())
    q = model.period_ps / 18
    result = model.measure(4095, 17, 0, 0)
    assert result.wrapped
    assert result.interval_ps == pytest.approx(q, abs=1e-8)
    assert model.measure(0, 0, 0, 0).interval_ps == 0

# T10 - Channel offset compensation.
@pytest.mark.parametrize("start_offset,stop_offset", [(0, 0), (70, 95), (95, 70), (-10, 20), (50, 50)])
def test_offset_compensation(start_offset, stop_offset):
    model = TimestampReconstruction(start_offset_ps=start_offset, stop_offset_ps=stop_offset)
    result = model.measure(5, 14, 8, 3)
    assert result.interval_ps == 2150
    assert result.corrected_interval_ps == 2150 - (stop_offset - start_offset)

# T11 - Analytical quantization metrics.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_quantization_metrics(pvt):
    q = pvt.stage_delay_ps()
    model = TimestampReconstruction(period_ps=18 * q)
    assert model.event_rms_ps() == pytest.approx(q / math.sqrt(12))
    assert model.interval_rms_ps() == pytest.approx(q / math.sqrt(6))
    assert model.maximum_event_error_ps() == pytest.approx(q / 2)
    assert model.maximum_interval_error_ps() == pytest.approx(q)

# T12 - Independent random event-pair validation.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_random_pairs(pvt):
    model = TimestampReconstruction(period_ps=18 * pvt.stage_delay_ps())
    rng = np.random.default_rng(42)
    starts = rng.uniform(0, model.timestamp_modulus_ps, 2000)
    intervals = rng.uniform(100, 1000000, 2000)
    q = model.period_ps / 18
    modulus_bins = model.modulus * model.num_phases

    for start, interval in zip(starts, intervals):
        stop = start + interval
        expected = ((math.floor(stop / q) - math.floor(start / q)) % modulus_bins) * q
        result = model.measure_events(float(start), float(stop))
        assert result.interval_ps == pytest.approx(expected, abs=1e-7)
        assert abs(result.interval_ps - interval) <= q + 1e-7

# T13 - Invalid configuration and input.
@pytest.mark.parametrize("kwargs", [
    {"period_ps": 0}, {"period_ps": float("nan")},
    {"stages": 2}, {"stages": 4}, {"bits": 0},
    {"bin_widths_ps": [50] * 17},
    {"bin_widths_ps": [40] * 18},
    {"bin_widths_ps": [0] + [50] * 17},
    {"start_offset_ps": float("inf")},
])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        TimestampReconstruction(**kwargs)

@pytest.mark.parametrize("coarse,phase", [(-1, 0), (4096, 0), (0, -1), (0, 18), (1.5, 0), (0, True)])
def test_invalid_state(coarse, phase):
    model = TimestampReconstruction()

    with pytest.raises(ValueError):
        model.reconstruct(coarse, phase)

def test_invalid_event():
    model = TimestampReconstruction()

    with pytest.raises(ValueError):
        model.measure_events(100, 50)
    with pytest.raises(ValueError):
        model.measure_events(0, model.timestamp_modulus_ps)
    with pytest.raises(ValueError):
        model.encode_event(float("nan"))
    with pytest.raises(ValueError):
        model.minimum_fixed_point_bits(-1)
