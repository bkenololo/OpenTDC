"""Unit tests for 2.2 - Coarse counter architecture."""
import math
import pytest
from models.config import COARSE_COUNTER_BITS
from models.pvt import PVT_CASES
from models.coarse_counter.counter_architecture import SynchronousCounter, RippleCounter

@pytest.fixture
def sync():
    return SynchronousCounter()

@pytest.fixture
def ripple():
    return RippleCounter()

# Synchronous timing requirements.
def test_sync_default_width(sync):
    assert sync.bits == COARSE_COUNTER_BITS == 12

def test_sync_minimum_period(sync):
    assert sync.minimum_clock_period_ps() == 580.0

def test_sync_maximum_frequency(sync):
    assert sync.maximum_frequency_hz() == pytest.approx(1e12 / 580)

@pytest.mark.parametrize("period, slack, passed", [
    (900, 320, True), (630, 50, True),
    (580, 0, True), (579, -1, False),
    (500, -80, False), (1360, 780, True),
])
def test_sync_setup_timing(sync, period, slack, passed):
    assert sync.setup_slack_ps(period) == pytest.approx(slack)
    assert sync.setup_pass(period) == passed

def test_sync_custom_timing():
    counter = SynchronousCounter(clock_to_q_ps=100, logic_delay_ps=500, setup_ps=80, margin_ps=50)
    assert counter.minimum_clock_period_ps() == 730

def test_sync_settling_time(sync):
    assert sync.settling_time_ps() == 80

@pytest.mark.parametrize("old_count", [0, 1, 7, 15, 255, 2047, 4095])
def test_sync_transition(sync, old_count):
    expected = (old_count + 1) % sync.modulus
    assert sync.state_at(old_count, 0) == old_count
    assert sync.state_at(old_count, 79.999) == old_count
    assert sync.state_at(old_count, 80) == expected
    assert sync.state_at(old_count, 100) == expected

# Ripple propagation and settling.
@pytest.mark.parametrize("old_count, toggles", [
    (0, 1), (1, 2), (3, 3), (7, 4),
    (15, 5), (255, 9), (2047, 12), (4095, 12),
])
def test_ripple_settling(ripple, old_count, toggles):
    assert ripple.toggling_bits(old_count) == toggles
    assert ripple.settling_time_ps(old_count) == toggles * 80

def test_ripple_worst_case(ripple):
    assert ripple.worst_case_settling_ps() == 960

def test_ripple_transition_sequence(ripple):
    expected = [(0, 7), (80, 6), (160, 4), (240, 0), (320, 8)]
    assert ripple.transition_sequence(7) == expected

@pytest.mark.parametrize("elapsed, expected", [
    (0, 7), (79.999, 7), (80, 6),
    (159.999, 6), (160, 4), (239.999, 4),
    (240, 0), (319.999, 0), (320, 8), (400, 8),
])
def test_ripple_intermediate_states(ripple, elapsed, expected):
    assert ripple.state_at(7, elapsed) == expected

@pytest.mark.parametrize("period, slack", [
    (900, -60), (960, 0), (1000, 40),
    (630, -330), (1360, 400),
])
def test_ripple_settling_slack(ripple, period, slack):
    assert ripple.settling_slack_ps(2047, period) == pytest.approx(slack)

def test_ripple_rollover(ripple):
    assert ripple.state_at(4095, 0) == 4095
    assert ripple.state_at(4095, 959.999) == 2048
    assert ripple.state_at(4095, 960) == 0

# Exhaustive functional verification.
def test_exhaustive_sync_final_states(sync):
    for n in range(sync.modulus):
        assert sync.state_at(n, sync.settling_time_ps()) == (n + 1) % sync.modulus

def test_exhaustive_ripple_final_states(ripple):
    for n in range(ripple.modulus):
        assert ripple.state_at(n, ripple.settling_time_ps(n)) == (n + 1) % ripple.modulus

def test_exhaustive_ripple_transition_sequence(ripple):
    for n in range(ripple.modulus):
        sequence = ripple.transition_sequence(n)

        assert sequence[0] == (0, n)
        assert sequence[-1] == (ripple.settling_time_ps(n), (n + 1) % ripple.modulus)
        assert len(sequence) == ripple.toggling_bits(n) + 1

        for i in range(1, len(sequence)):
            previous_time, previous_state = sequence[i - 1]
            current_time, current_state = sequence[i]

            assert current_time - previous_time == ripple.stage_delay_ps
            assert previous_state ^ current_state == 1 << (i - 1)

def test_exhaustive_ripple_worst_case(ripple):
    maximum = max(ripple.settling_time_ps(n) for n in range(ripple.modulus))
    assert maximum == ripple.worst_case_settling_ps()

def test_exhaustive_ripple_average_settling(ripple):
    average = sum(ripple.settling_time_ps(n) for n in range(ripple.modulus)) / ripple.modulus
    assert average == pytest.approx(80 * (2 - 2 / ripple.modulus))

# Both architectures must reach equivalent settled states.
def test_exhaustive_architecture_equivalence(sync, ripple):
    for n in range(sync.modulus):
        sync_state = sync.state_at(n, sync.settling_time_ps())
        ripple_state = ripple.state_at(n, ripple.settling_time_ps(n))
        assert sync_state == ripple_state

# Aggregate flip-flop clock activity.
def test_sync_clock_activity(sync):
    assert sync.clock_activity() == 12

def test_ripple_clock_activity(ripple):
    assert ripple.clock_activity() == pytest.approx(1.99951171875)

def test_clock_activity_reduction(sync, ripple):
    reduction = 100 * (1 - ripple.clock_activity() / sync.clock_activity())
    assert reduction == pytest.approx(83.33740234375)

@pytest.mark.parametrize("bits", [1, 2, 4, 8, 10, 11, 12, 13, 16])
def test_configurable_width(bits):
    sync = SynchronousCounter(bits=bits)
    ripple = RippleCounter(bits=bits)

    assert sync.clock_activity() == bits
    assert ripple.clock_activity() == pytest.approx(2 - 2 ** (1 - bits))
    assert ripple.worst_case_settling_ps() == bits * ripple.stage_delay_ps
    assert ripple.state_at(ripple.mask, ripple.worst_case_settling_ps()) == 0

# RO-period sensitivity using fixed illustrative digital delays.
@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_sync_pvt_sensitivity(sync, case):
    period = 2 * 9 * case.stage_delay_ps()
    expected_slack = period - 580

    assert sync.setup_slack_ps(period) == pytest.approx(expected_slack)
    assert sync.setup_pass(period) == (expected_slack >= 0)

@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_ripple_pvt_sensitivity(ripple, case):
    period = 2 * 9 * case.stage_delay_ps()

    assert ripple.settling_slack_ps(2047, period) == pytest.approx(period - 960)
    assert ripple.settling_slack_ps(0, period) == pytest.approx(period - 80)

# Invalid timing parameters.
@pytest.mark.parametrize("parameter", [
    "clock_to_q_ps", "logic_delay_ps", "setup_ps", "margin_ps",
])
@pytest.mark.parametrize("value", [-1, math.inf, -math.inf, math.nan])
def test_invalid_sync_delay(parameter, value):
    with pytest.raises(ValueError):
        SynchronousCounter(**{parameter: value})

def test_zero_sync_period():
    with pytest.raises(ValueError):
        SynchronousCounter(clock_to_q_ps=0, logic_delay_ps=0, setup_ps=0, margin_ps=0)

@pytest.mark.parametrize("delay", [0, -1, math.inf, -math.inf, math.nan])
def test_invalid_ripple_delay(delay):
    with pytest.raises(ValueError):
        RippleCounter(stage_delay_ps=delay)

@pytest.mark.parametrize("period", [0, -1, math.inf, -math.inf, math.nan])
def test_invalid_clock_period(sync, ripple, period):
    with pytest.raises(ValueError):
        sync.setup_slack_ps(period)

    with pytest.raises(ValueError):
        ripple.settling_slack_ps(7, period)

@pytest.mark.parametrize("elapsed", [-1, math.inf, -math.inf, math.nan])
def test_invalid_elapsed_time(sync, ripple, elapsed):
    with pytest.raises(ValueError):
        sync.state_at(7, elapsed)

    with pytest.raises(ValueError):
        ripple.state_at(7, elapsed)

@pytest.mark.parametrize("count", [-1, 4096, 1.5, None, True])
def test_invalid_counter_state(sync, ripple, count):
    with pytest.raises(ValueError):
        sync.state_at(count, 0)

    with pytest.raises(ValueError):
        ripple.state_at(count, 0)