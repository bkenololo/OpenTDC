"""Unit tests for 2.5 - Coarse counter width and rollover."""
import math
import pytest
from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS, RO_STAGES, TARGET_RANGE_PS
from models.pvt import PVT_CASES
from models.coarse_counter.counter_clocking import CounterClocking
from models.coarse_counter.counter_width import CounterWidth

WIDTHS = list(range(8, 17))

# Default configuration and range calculations.
def test_default_configuration():
    model = CounterWidth()
    assert model.bits == COARSE_COUNTER_BITS
    assert model.prescaler == 1
    assert model.modulus == 4096
    assert model.ro_period_ps == RO_NOMINAL_PERIOD_PS
    assert model.target_range_ps == TARGET_RANGE_PS

@pytest.mark.parametrize("bits", WIDTHS)
def test_counter_modulus(bits):
    model = CounterWidth(bits)
    assert model.modulus == 2 ** bits
    assert model.effective_modulus == 2 ** bits

@pytest.mark.parametrize("bits", WIDTHS)
def test_rollover_period(bits):
    model = CounterWidth(bits)
    assert model.rollover_period_ps() == 2 ** bits * 900

@pytest.mark.parametrize("bits", WIDTHS)
def test_range_requirement(bits):
    model = CounterWidth(bits)
    assert model.range_pass() == (bits >= 11)

@pytest.mark.parametrize("bits", WIDTHS)
def test_range_safety_factor(bits):
    model = CounterWidth(bits)
    assert model.range_safety_factor() == pytest.approx(2 ** bits * 900 / 1e6)

@pytest.mark.parametrize("bits", WIDTHS)
def test_range_headroom(bits):
    model = CounterWidth(bits)
    expected = 2 ** bits * 900 - 1e6
    assert model.range_headroom_ps() == expected
    assert model.range_headroom_pct() == pytest.approx(100 * expected / 1e6)

@pytest.mark.parametrize("bits", WIDTHS)
def test_width_margin(bits):
    model = CounterWidth(bits)
    assert model.minimum_required_bits() == 11
    assert model.width_margin_bits() == bits - 11

@pytest.mark.parametrize("bits", WIDTHS)
def test_frequency_limit(bits):
    model = CounterWidth(bits)
    assert model.frequency_limit_hz() == pytest.approx(2 ** bits * 1e6)


# Minimum width and strict rollover boundary.
@pytest.mark.parametrize("period, expected", [(500, 11), (630, 11), (900, 11), (1000, 10), (1500, 10), (2000, 9)])
def test_minimum_required_bits(period, expected):
    model = CounterWidth(ro_period_ps=period)
    assert model.minimum_required_bits() == expected


@pytest.mark.parametrize("bits", WIDTHS)
def test_exact_range_boundary(bits):
    target = 2 ** bits * 900
    model = CounterWidth(bits, target_range_ps=target)

    assert not model.range_pass()
    assert model.minimum_required_bits() == bits + 1
    assert model.range_headroom_ps() == 0
    assert model.range_safety_factor() == 1


@pytest.mark.parametrize("bits", WIDTHS)
def test_range_boundary_below(bits):
    target = 2 ** bits * 900 - 1
    model = CounterWidth(bits, target_range_ps=target)

    assert model.range_pass()
    assert model.minimum_required_bits() == bits


@pytest.mark.parametrize("bits", WIDTHS)
def test_range_boundary_above(bits):
    target = 2 ** bits * 900 + 1
    model = CounterWidth(bits, target_range_ps=target)

    assert not model.range_pass()
    assert model.minimum_required_bits() == bits + 1


@pytest.mark.parametrize("bits", WIDTHS)
def test_interval_ambiguity_boundary(bits):
    model = CounterWidth(bits)
    limit = model.rollover_period_ps()

    assert model.interval_is_unambiguous(0)
    assert model.interval_is_unambiguous(limit - 1)
    assert not model.interval_is_unambiguous(limit)
    assert not model.interval_is_unambiguous(limit + 1)
    assert not model.interval_is_unambiguous(2 * limit)


# Coarse modular subtraction and rollover.
@pytest.mark.parametrize("start, stop, expected", [
    (0, 0, 0),
    (0, 1, 1),
    (100, 105, 5),
    (4093, 2, 5),
    (4095, 0, 1),
    (4095, 4095, 0),
    (0, 4095, 4095),
    (100, 99, 4095),
])
def test_modular_count_difference(start, stop, expected):
    model = CounterWidth()
    assert model.modular_count_difference(start, stop) == expected
    assert model.modular_coarse_difference_ps(start, stop) == expected * 900


@pytest.mark.parametrize("bits", WIDTHS)
def test_exhaustive_single_increment(bits):
    model = CounterWidth(bits)

    for start in range(model.modulus):
        stop = model.count_at(start + 1)
        assert model.modular_count_difference(start, stop) == 1


@pytest.mark.parametrize("bits", WIDTHS)
def test_exhaustive_elapsed_counts(bits):
    model = CounterWidth(bits)
    starts = [0, model.modulus // 2, model.modulus - 1]

    for start in starts:
        for elapsed in range(model.modulus):
            stop = model.count_at(start + elapsed)
            assert model.modular_count_difference(start, stop) == elapsed


@pytest.mark.parametrize("bits", WIDTHS)
def test_exhaustive_rollover_positions(bits):
    model = CounterWidth(bits)
    elapsed = model.modulus // 2

    for start in range(model.modulus):
        stop = model.count_at(start + elapsed)
        assert model.modular_count_difference(start, stop) == elapsed


@pytest.mark.parametrize("bits", WIDTHS)
def test_multiple_rollover_ambiguity(bits):
    model = CounterWidth(bits)
    start = 10

    for wraps in [1, 2, 10, 100]:
        stop = model.count_at(start + wraps * model.modulus)
        assert model.modular_count_difference(start, stop) == 0

        stop = model.count_at(start + wraps * model.modulus + 5)
        assert model.modular_count_difference(start, stop) == 5


# Full timestamp subtraction with fine phase.
@pytest.mark.parametrize("start, stop, start_phase, stop_phase, expected", [
    (100, 105, 200, 700, 5000),
    (4093, 2, 700, 200, 4000),
    (4095, 0, 850, 50, 100),
    (100, 100, 200, 700, 500),
    (100, 100, 700, 200, 3685900),
    (0, 0, 0, 0, 0),
    (4095, 0, 0, 0, 900),
    (0, 4095, 0, 850, 3686350),
])
def test_modular_timestamp_difference(start, stop, start_phase, stop_phase, expected):
    model = CounterWidth()
    assert model.modular_timestamp_difference_ps(start, stop, start_phase, stop_phase) == expected


@pytest.mark.parametrize("bits", WIDTHS)
def test_timestamp_rollover_boundary(bits):
    model = CounterWidth(bits)
    last = model.modulus - 1

    assert model.modular_timestamp_difference_ps(last, 0, 899, 0) == 1
    assert model.modular_timestamp_difference_ps(0, last, 0, 899) == model.rollover_period_ps() - 1
    assert model.modular_timestamp_difference_ps(last, last, 899, 899) == 0


@pytest.mark.parametrize("bits", WIDTHS)
def test_exhaustive_timestamp_reconstruction(bits):
    model = CounterWidth(bits)
    starts = [0, model.modulus // 2, model.modulus - 1]

    for start in starts:
        for elapsed in range(model.modulus):
            stop = model.count_at(start + elapsed)
            expected = elapsed * 900 + 500
            assert model.modular_timestamp_difference_ps(start, stop, 200, 700) == expected


@pytest.mark.parametrize("bits", WIDTHS)
def test_negative_fine_difference(bits):
    model = CounterWidth(bits)

    for start in [0, model.modulus // 2, model.modulus - 1]:
        stop = model.count_at(start + 1)
        assert model.modular_timestamp_difference_ps(start, stop, 700, 200) == 400


# PVT sensitivity and range validation.
@pytest.mark.parametrize("bits", WIDTHS)
@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_range_validation(bits, case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterWidth(bits, period)
    expected = 2 ** bits * period

    assert model.rollover_period_ps() == pytest.approx(expected)
    assert model.range_pass() == (expected > TARGET_RANGE_PS)
    assert model.range_safety_factor() == pytest.approx(expected / TARGET_RANGE_PS)
    assert model.range_headroom_ps() == pytest.approx(expected - TARGET_RANGE_PS)


@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_minimum_width(case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterWidth(ro_period_ps=period)
    required = model.minimum_required_bits()

    assert 2 ** required * period > TARGET_RANGE_PS
    assert 2 ** (required - 1) * period <= TARGET_RANGE_PS
    assert required <= 11


@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_fixed_width_requirement(case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterWidth(12, period)

    assert model.range_pass()
    assert model.width_margin_bits() >= 1
    assert model.interval_is_unambiguous(TARGET_RANGE_PS)


@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_timestamp_reconstruction(case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterWidth(12, period)

    for start in [0, 100, 4093, 4095]:
        for elapsed in [0, 1, 5, 100, 4095]:
            stop = model.count_at(start + elapsed)
            expected = elapsed * period + 0.5 * period
            actual = model.modular_timestamp_difference_ps(start, stop, 0.25 * period, 0.75 * period)
            assert actual == pytest.approx(expected, rel=1e-12, abs=1e-7)


# Hardware activity and compatibility with previous models.
@pytest.mark.parametrize("bits", WIDTHS)
def test_clock_activity(bits):
    model = CounterWidth(bits)

    assert model.clock_activity() == bits
    assert model.relative_clock_activity_pct() == pytest.approx(100 * bits / 12)


@pytest.mark.parametrize("reference_bits", [8, 10, 11, 12, 13, 16])
def test_relative_clock_activity(reference_bits):
    model = CounterWidth()
    assert model.relative_clock_activity_pct(reference_bits) == pytest.approx(1200 / reference_bits)


@pytest.mark.parametrize("bits", WIDTHS)
def test_counter_clocking_compatibility(bits):
    model = CounterWidth(bits)
    reference = CounterClocking(1, bits=bits)

    for n in [0, 1, 100, model.modulus - 1, model.modulus, model.modulus + 1]:
        assert model.count_at(n) == reference.count_at(n)
        assert model.gray_at(n) == reference.gray_at(n)
        assert model.timestamp_at(n, 200) == reference.timestamp_at(n, 200)

    assert model.rollover_period_ps() == reference.rollover_period_ps()
    assert model.clock_activity() == reference.clock_activity()


# Invalid input handling.
@pytest.mark.parametrize("bits", [0, -1, 1.5, True, None])
def test_invalid_width(bits):
    with pytest.raises(ValueError):
        CounterWidth(bits)


@pytest.mark.parametrize("period", [0, -1, math.inf, -math.inf, math.nan])
def test_invalid_period(period):
    with pytest.raises(ValueError):
        CounterWidth(ro_period_ps=period)


@pytest.mark.parametrize("target", [0, -1, math.inf, -math.inf, math.nan])
def test_invalid_target_range(target):
    with pytest.raises(ValueError):
        CounterWidth(target_range_ps=target)


@pytest.mark.parametrize("count", [-1, 4096, 1.5, True, None])
def test_invalid_coarse_count(count):
    model = CounterWidth()

    with pytest.raises(ValueError):
        model.modular_count_difference(count, 0)

    with pytest.raises(ValueError):
        model.modular_count_difference(0, count)

    with pytest.raises(ValueError):
        model.modular_timestamp_difference_ps(count, 0)

    with pytest.raises(ValueError):
        model.modular_timestamp_difference_ps(0, count)


@pytest.mark.parametrize("phase", [-1, 900, 1000, math.inf, -math.inf, math.nan])
def test_invalid_fine_phase(phase):
    model = CounterWidth()

    with pytest.raises(ValueError):
        model.modular_timestamp_difference_ps(0, 1, phase, 0)

    with pytest.raises(ValueError):
        model.modular_timestamp_difference_ps(0, 1, 0, phase)


@pytest.mark.parametrize("interval", [-1, math.inf, -math.inf, math.nan])
def test_invalid_interval(interval):
    model = CounterWidth()

    with pytest.raises(ValueError):
        model.interval_is_unambiguous(interval)


@pytest.mark.parametrize("reference_bits", [0, -1, 1.5, True, None])
def test_invalid_reference_width(reference_bits):
    model = CounterWidth()

    with pytest.raises(ValueError):
        model.relative_clock_activity_pct(reference_bits)