"""Unit tests for 2.4 - Coarse counter clocking."""
import math
import pytest
from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS, RO_STAGES
from models.pvt import PVT_CASES
from models.coarse_counter.counter_encoding import GrayCounter
from models.coarse_counter.counter_architecture import SynchronousCounter
from models.coarse_counter.counter_clocking import CounterClocking

PRESCALERS = [1, 2, 4, 8, 16]

# Clock frequency and timing requirements.
def test_default_configuration():
    model = CounterClocking()
    assert model.prescaler == 1
    assert model.bits == COARSE_COUNTER_BITS
    assert model.ro_period_ps == RO_NOMINAL_PERIOD_PS
    assert model.modulus == 4096

@pytest.mark.parametrize("factor", PRESCALERS)
def test_counter_period(factor):
    model = CounterClocking(factor)
    assert model.counter_period_ps() == factor * 900

@pytest.mark.parametrize("factor", PRESCALERS)
def test_counter_frequency(factor):
    model = CounterClocking(factor)
    assert model.counter_frequency_hz() == pytest.approx(1e12 / (factor * 900))

@pytest.mark.parametrize("factor", PRESCALERS)
def test_setup_slack(factor):
    model = CounterClocking(factor)
    assert model.setup_slack_ps() == factor * 900 - 580
    assert model.setup_pass()

@pytest.mark.parametrize("factor, passed", [(1, False), (2, True), (4, True)])
def test_setup_failure_and_recovery(factor, passed):
    model = CounterClocking(factor, ro_period_ps=400)
    assert model.setup_pass() == passed


def test_custom_counter_timing():
    counter = SynchronousCounter(logic_delay_ps=800)
    model = CounterClocking(2, counter=counter)
    assert model.setup_slack_ps() == 1800 - 980


# Exhaustive counter and divider state verification.
@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_main_counter(factor):
    model = CounterClocking(factor)

    for n in range(model.effective_modulus):
        assert model.count_at(n) == n // factor


@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_divider_state(factor):
    model = CounterClocking(factor)

    for n in range(model.effective_modulus):
        assert model.divider_state_at(n) == n % factor


@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_equivalent_count(factor):
    model = CounterClocking(factor)

    for n in range(model.effective_modulus):
        assert model.equivalent_count_at(n) == n


@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_gray_encoding(factor):
    model = CounterClocking(factor)
    reference = GrayCounter()

    for n in range(model.effective_modulus):
        expected = reference.binary_to_gray(n // factor)
        assert model.gray_at(n) == expected


# Timestamp reconstruction and missing-cycle ambiguity.
@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_corrected_timestamp(factor):
    model = CounterClocking(factor)

    for n in range(model.effective_modulus):
        expected = n * 900 + 200
        assert model.timestamp_at(n, 200, True) == expected


@pytest.mark.parametrize("factor", PRESCALERS)
def test_exhaustive_uncorrected_timestamp(factor):
    model = CounterClocking(factor)

    for n in range(model.effective_modulus):
        actual = n * 900 + 200
        reconstructed = model.timestamp_at(n, 200, False)
        assert actual - reconstructed == (n % factor) * 900


@pytest.mark.parametrize("factor", PRESCALERS)
def test_maximum_ambiguity(factor):
    model = CounterClocking(factor)
    errors = [model.timestamp_at(n, 200, True) - model.timestamp_at(n, 200, False) for n in range(factor)]

    assert max(errors) == model.maximum_ambiguity_ps()
    assert max(errors) == (factor - 1) * 900


@pytest.mark.parametrize("factor", PRESCALERS)
def test_mean_ambiguity(factor):
    model = CounterClocking(factor)
    errors = [model.timestamp_at(n, 200, True) - model.timestamp_at(n, 200, False) for n in range(factor)]

    assert sum(errors) / len(errors) == pytest.approx((factor - 1) * 900 / 2)


@pytest.mark.parametrize("factor", PRESCALERS)
def test_timestamp_reconstruction(factor):
    model = CounterClocking(factor)
    state = factor - 1
    expected = (factor * 10 + state) * 900 + 250

    assert model.reconstruct_timestamp_ps(10, 250, state) == expected


@pytest.mark.parametrize("phase", [0, 0.001, 200, 450, 899.999])
def test_fine_phase_preservation(phase):
    model = CounterClocking(4)
    assert model.timestamp_at(7, phase) == pytest.approx(6300 + phase)


# Effective modulus and rollover behaviour.
@pytest.mark.parametrize("factor", PRESCALERS)
def test_effective_modulus(factor):
    model = CounterClocking(factor)
    assert model.effective_modulus == 4096 * factor


@pytest.mark.parametrize("factor", PRESCALERS)
def test_rollover_period(factor):
    model = CounterClocking(factor)
    assert model.rollover_period_ps() == 4096 * factor * 900


@pytest.mark.parametrize("factor", PRESCALERS)
def test_rollover_boundary(factor):
    model = CounterClocking(factor)
    limit = model.effective_modulus

    assert model.count_at(limit - 1) == 4095
    assert model.divider_state_at(limit - 1) == factor - 1
    assert model.equivalent_count_at(limit - 1) == limit - 1

    assert model.count_at(limit) == 0
    assert model.divider_state_at(limit) == 0
    assert model.equivalent_count_at(limit) == 0


@pytest.mark.parametrize("factor", PRESCALERS)
def test_timestamp_rollover(factor):
    model = CounterClocking(factor)
    limit = model.effective_modulus

    assert model.timestamp_at(limit - 1, 200) == model.rollover_period_ps() - 700
    assert model.timestamp_at(limit, 200) == 200
    assert model.timestamp_at(limit + 1, 200) == 1100


@pytest.mark.parametrize("factor", PRESCALERS)
def test_multiple_rollovers(factor):
    model = CounterClocking(factor)

    for wraps in [1, 2, 10, 100]:
        cycles = wraps * model.effective_modulus + 17
        assert model.equivalent_count_at(cycles) == 17
        assert model.timestamp_at(cycles, 200) == 17 * 900 + 200


# State width and normalized clock activity.
@pytest.mark.parametrize("factor, divider_bits", [(1, 0), (2, 1), (4, 2), (8, 3), (16, 4)])
def test_state_width(factor, divider_bits):
    model = CounterClocking(factor)
    assert model.additional_state_bits() == divider_bits
    assert model.total_state_bits() == 12 + divider_bits


@pytest.mark.parametrize("factor", PRESCALERS)
def test_main_clock_activity(factor):
    model = CounterClocking(factor)
    assert model.main_clock_activity() == 12 / factor


@pytest.mark.parametrize("factor, activity", [(1, 0), (2, 1), (4, 1.5), (8, 1.75), (16, 1.875)])
def test_divider_clock_activity(factor, activity):
    model = CounterClocking(factor)
    assert model.divider_clock_activity() == activity


@pytest.mark.parametrize("factor, activity", [(1, 12), (2, 7), (4, 4.5), (8, 3.25), (16, 2.625)])
def test_total_clock_activity(factor, activity):
    model = CounterClocking(factor)
    assert model.clock_activity() == activity


@pytest.mark.parametrize("factor", PRESCALERS)
def test_clock_activity_reduction(factor):
    model = CounterClocking(factor)
    expected = 100 * (1 - model.clock_activity() / 12)
    assert model.clock_activity_reduction_pct() == pytest.approx(expected)


# Compatibility with previous counter models.
def test_full_rate_equivalence():
    model = CounterClocking()
    reference = GrayCounter()

    for n in range(8192):
        assert model.count_at(n) == reference.count_at(n)
        assert model.gray_at(n) == reference.gray_at(n)
        assert model.divider_state_at(n) == 0


@pytest.mark.parametrize("bits", [1, 2, 4, 8, 10, 11, 12, 16])
def test_configurable_width(bits):
    model = CounterClocking(4, bits=bits)

    assert model.modulus == 2 ** bits
    assert model.effective_modulus == 4 * 2 ** bits
    assert model.total_state_bits() == bits + 2
    assert model.main_clock_activity() == bits / 4
    assert model.equivalent_count_at(model.effective_modulus) == 0


# RO-period sensitivity across all PVT cases.
@pytest.mark.parametrize("factor", PRESCALERS)
@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_sensitivity(factor, case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterClocking(factor, ro_period_ps=period)

    assert model.counter_period_ps() == pytest.approx(factor * period)
    assert model.counter_frequency_hz() == pytest.approx(1e12 / (factor * period))
    assert model.setup_slack_ps() == pytest.approx(factor * period - 580)
    assert model.setup_pass() == (factor * period >= 580)
    assert model.rollover_period_ps() == pytest.approx(4096 * factor * period)
    assert model.maximum_ambiguity_ps() == pytest.approx((factor - 1) * period)


@pytest.mark.parametrize("factor", PRESCALERS)
@pytest.mark.parametrize("case", PVT_CASES, ids=[case.name for case in PVT_CASES])
def test_pvt_timestamp_reconstruction(factor, case):
    period = 2 * RO_STAGES * case.stage_delay_ps()
    model = CounterClocking(factor, ro_period_ps=period)
    phase = 0.25 * period

    for n in [0, 1, factor - 1, factor, 100, model.effective_modulus - 1]:
        actual = (n % model.effective_modulus) * period + phase
        corrected = model.timestamp_at(n, phase, True)
        uncorrected = model.timestamp_at(n, phase, False)

        assert corrected == pytest.approx(actual)
        assert actual - uncorrected == pytest.approx((n % factor) * period, abs=1e-7)


# Invalid input handling.
@pytest.mark.parametrize("factor", [0, -1, 3, 5, 6, 1.5, 2.0, True, None])
def test_invalid_prescaler(factor):
    with pytest.raises(ValueError):
        CounterClocking(factor)


@pytest.mark.parametrize("period", [0, -1, math.inf, -math.inf, math.nan])
def test_invalid_ro_period(period):
    with pytest.raises(ValueError):
        CounterClocking(ro_period_ps=period)


@pytest.mark.parametrize("bits", [0, -1, 1.5, True, None])
def test_invalid_counter_width(bits):
    with pytest.raises(ValueError):
        CounterClocking(bits=bits)


def test_counter_width_mismatch():
    with pytest.raises(ValueError):
        CounterClocking(bits=12, counter=SynchronousCounter(bits=8))


@pytest.mark.parametrize("cycles", [-1, 1.5, True, None])
def test_invalid_cycle_count(cycles):
    model = CounterClocking(4)

    with pytest.raises(ValueError):
        model.count_at(cycles)

    with pytest.raises(ValueError):
        model.divider_state_at(cycles)

    with pytest.raises(ValueError):
        model.equivalent_count_at(cycles)


@pytest.mark.parametrize("state", [-1, 4, 5, 1.5, True])
def test_invalid_divider_state(state):
    model = CounterClocking(4)

    with pytest.raises(ValueError):
        model.reconstruct_timestamp_ps(0, 200, state)


@pytest.mark.parametrize("phase", [-1, 900, 1000, math.inf, -math.inf, math.nan])
def test_invalid_fine_phase(phase):
    model = CounterClocking(4)

    with pytest.raises(ValueError):
        model.reconstruct_timestamp_ps(0, phase, 0)


@pytest.mark.parametrize("count", [-1, 4096, 1.5, True, None])
def test_invalid_coarse_count(count):
    model = CounterClocking(4)

    with pytest.raises(ValueError):
        model.reconstruct_timestamp_ps(count, 200, 0)