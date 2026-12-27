"""Unit tests for independent counter carry architecture models."""

import math
import pytest

from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS
from models.pvt import PVT_CASES
from models.coarse_counter.carry_architecture import IdealCounter, NormalCarryCounter, SegmentedCarryCounter


SEGMENT_WIDTHS = [2, 3, 4, 6, 12]
CONFIGURATIONS = [(4, 2), (6, 2), (6, 3), (8, 2), (8, 4), (12, 2), (12, 3), (12, 4), (12, 6), (12, 12), (16, 4)]


# T1 - Counter configuration

def test_default_configuration():
    model = SegmentedCarryCounter()
    assert model.bits == COARSE_COUNTER_BITS == 12
    assert model.segment_bits == 3
    assert model.num_segments == 4
    assert model.radix == 8
    assert model.segment_mask == 7
    assert model.modulus == 4096
    assert model.prediction_depth == 2


@pytest.mark.parametrize("bits,segment_bits", CONFIGURATIONS)
def test_segment_configuration(bits, segment_bits):
    model = SegmentedCarryCounter(bits=bits, segment_bits=segment_bits)
    assert model.num_segments == bits // segment_bits
    assert model.radix == 2 ** segment_bits
    assert model.modulus == 2 ** bits
    assert len(model.segment_values()) == model.num_segments
    assert len(model.partial_registers) == model.num_segments - 1
    assert len(model.carry_registers) == model.num_segments - 1


@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_exhaustive_segment_reconstruction(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    for count in range(model.modulus):
        model.reset(count)
        segments = model.segment_values()
        assert all(0 <= s < model.radix for s in segments)
        assert sum(s * model.radix ** i for i, s in enumerate(segments)) == count


# T2 - Independent golden reference

@pytest.mark.parametrize("bits", [1, 2, 4, 8, 12, 16])
def test_ideal_counter_sequence(bits):
    model = IdealCounter(bits=bits)
    for cycle in range(2 ** bits + 2):
        assert model.count == cycle % (2 ** bits)
        assert model.step() == (cycle + 1) % (2 ** bits)


@pytest.mark.parametrize("initial_count", [0, 1, 7, 63, 511, 2047, 4094, 4095])
def test_ideal_arbitrary_initial_count(initial_count):
    model = IdealCounter()
    model.reset(initial_count)
    for cycle in range(32):
        assert model.count == (initial_count + cycle) % 4096
        model.step()


# T3 - Normal carry correctness

@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_normal_carry_exhaustive(segment_bits):
    model = NormalCarryCounter(segment_bits=segment_bits)
    for count in range(model.modulus):
        assert model.count == count
        expected = tuple(int((count + 1) % (2 ** (segment_bits * i)) == 0) for i in range(1, model.num_segments))
        assert model.required_carries() == expected
        assert model.combinational_carries() == expected
        assert model.step() == (count + 1) % model.modulus


@pytest.mark.parametrize("count,expected", [
    (0, (0, 0, 0)),
    (6, (0, 0, 0)),
    (7, (1, 0, 0)),
    (15, (1, 0, 0)),
    (63, (1, 1, 0)),
    (511, (1, 1, 1)),
    (2047, (1, 1, 1)),
    (4095, (1, 1, 1)),
])
def test_normal_carry_boundaries(count, expected):
    model = NormalCarryCounter()
    model.reset(count)
    assert model.required_carries() == expected
    assert model.combinational_carries() == expected


# T4 - Independent prediction formulation

@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_exhaustive_future_prediction(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    for count in range(model.modulus):
        model.reset(count)
        future_count = (count + 2) % model.modulus
        expected = tuple(int((future_count + 1) % (2 ** (segment_bits * i)) == 0) for i in range(1, model.num_segments))
        partials = model.prediction_conditions()
        combined = tuple(int(all(partials[:i])) for i in range(1, model.num_segments))
        assert model.future_carries() == expected
        assert combined == expected


@pytest.mark.parametrize("count,expected", [
    (4, (0, 0, 0)),
    (5, (1, 0, 0)),
    (6, (0, 0, 0)),
    (61, (1, 1, 0)),
    (509, (1, 1, 1)),
    (4093, (1, 1, 1)),
    (4094, (0, 0, 0)),
    (4095, (0, 0, 0)),
])
def test_prediction_trigger_boundaries(count, expected):
    model = SegmentedCarryCounter()
    model.reset(count)
    assert model.future_carries() == expected


# T5 - Pipeline register alignment

@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_exhaustive_pipeline_alignment(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    for cycle in range(model.modulus):
        expected = tuple(int((cycle + 1) % (2 ** (segment_bits * i)) == 0) for i in range(1, model.num_segments))
        assert model.predicted_carries() == expected
        assert model.prediction_aligned()
        model.step()


@pytest.mark.parametrize("initial_count", [0, 5, 7, 61, 63, 509, 511, 4093, 4095])
def test_simultaneous_register_updates(initial_count):
    model = SegmentedCarryCounter()
    model.reset(initial_count)
    for _ in range(16):
        old_partials = model.partial_registers
        expected_partials = model.prediction_conditions()
        expected_carries = tuple(int(all(old_partials[:i])) for i in range(1, model.num_segments))
        expected_count = (model.count + 1) % model.modulus
        model.step()
        assert model.count == expected_count
        assert model.partial_registers == expected_partials
        assert model.carry_registers == expected_carries


def test_two_cycle_prediction_latency():
    model = SegmentedCarryCounter()
    model.reset(509)
    assert model.future_carries() == (1, 1, 1)
    assert model.predicted_carries() == (0, 0, 0)
    model.step()
    assert model.count == 510
    assert model.partial_registers == (1, 1, 1)
    assert model.predicted_carries() == (0, 0, 0)
    model.step()
    assert model.count == 511
    assert model.predicted_carries() == (1, 1, 1)
    model.step()
    assert model.count == 512
    assert model.predicted_carries() == (0, 0, 0)


# T6 - Exhaustive architecture equivalence

@pytest.mark.parametrize("bits,segment_bits", CONFIGURATIONS)
def test_exhaustive_architecture_equivalence(bits, segment_bits):
    ideal = IdealCounter(bits=bits)
    normal = NormalCarryCounter(bits=bits, segment_bits=segment_bits)
    segmented = SegmentedCarryCounter(bits=bits, segment_bits=segment_bits)
    for cycle in range(2 ** bits):
        expected = (cycle + 1) % (2 ** bits)
        assert segmented.prediction_aligned()
        assert ideal.step() == expected
        assert normal.step() == expected
        assert segmented.step() == expected
    assert ideal.count == normal.count == segmented.count == 0


@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_unique_counter_states(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    states = [model.step() for _ in range(model.modulus)]
    assert len(set(states)) == model.modulus
    assert set(states) == set(range(model.modulus))


# T7 - Multiple rollover behaviour

@pytest.mark.parametrize("rollovers", [1, 2, 3, 5, 10])
def test_multiple_rollovers(rollovers):
    model = SegmentedCarryCounter()
    ideal = IdealCounter()
    for _ in range(rollovers * model.modulus):
        assert model.prediction_aligned()
        assert model.step() == ideal.step()
    assert model.count == ideal.count == 0


@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_rollover_transition(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    model.reset(model.modulus - 1)
    assert model.predicted_carries() == (1,) * (model.num_segments - 1)
    assert model.step() == 0
    assert model.segment_values() == (0,) * model.num_segments
    assert model.step() == 1


# T8 - Reset and initialization

@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_zero_reset_cleared_pipeline(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    model.partial_registers = (0,) * (model.num_segments - 1)
    model.carry_registers = (0,) * (model.num_segments - 1)
    for cycle in range(2 * model.modulus):
        assert model.prediction_aligned()
        assert model.step() == (cycle + 1) % model.modulus


@pytest.mark.parametrize("segment_bits", SEGMENT_WIDTHS)
def test_exhaustive_arbitrary_initialization(segment_bits):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    for initial_count in range(model.modulus):
        model.reset(initial_count)
        for cycle in range(4):
            assert model.count == (initial_count + cycle) % model.modulus
            assert model.prediction_aligned()
            assert model.step() == (initial_count + cycle + 1) % model.modulus


@pytest.mark.parametrize("initial_count", [0, 1, 5, 7, 63, 511, 4095])
def test_reset_during_operation(initial_count):
    model = SegmentedCarryCounter()
    model.reset(initial_count)
    for _ in range(25):
        model.step()
    model.reset()
    assert model.count == 0
    for cycle in range(32):
        assert model.prediction_aligned()
        assert model.step() == cycle + 1


# T9 - Fault injection and error detection

@pytest.mark.parametrize("carry_index", [0, 1, 2])
def test_missing_carry_fault(carry_index):
    model = SegmentedCarryCounter()
    model.reset(4095)
    carries = list(model.carry_registers)
    carries[carry_index] = 0
    model.carry_registers = tuple(carries)
    assert not model.prediction_aligned()
    assert model.step() != 0


@pytest.mark.parametrize("carry_index", [0, 1, 2])
def test_unexpected_carry_fault(carry_index):
    model = SegmentedCarryCounter()
    carries = list(model.carry_registers)
    carries[carry_index] = 1
    model.carry_registers = tuple(carries)
    assert not model.prediction_aligned()
    assert model.step() != 1


def test_inconsistent_initialization_detected():
    model = SegmentedCarryCounter()
    model.reset(4095)
    model.partial_registers = (0, 0, 0)
    model.carry_registers = (0, 0, 0)
    assert not model.prediction_aligned()
    assert model.step() != 0


def test_corrupted_partial_prediction():
    model = SegmentedCarryCounter()
    model.reset(510)
    model.partial_registers = (0, 1, 1)
    assert model.step() == 511
    assert not model.prediction_aligned()
    assert model.step() != 512


# T10 - Analytical timing

def test_default_timing():
    normal = NormalCarryCounter()
    segmented = SegmentedCarryCounter()
    assert normal.minimum_clock_period_ps() == pytest.approx(580)
    assert segmented.minimum_clock_period_ps() == pytest.approx(330)
    assert normal.maximum_frequency_hz() == pytest.approx(1e12 / 580)
    assert segmented.maximum_frequency_hz() == pytest.approx(1e12 / 330)
    assert normal.setup_slack_ps(RO_NOMINAL_PERIOD_PS) == pytest.approx(320)
    assert segmented.setup_slack_ps(RO_NOMINAL_PERIOD_PS) == pytest.approx(570)


@pytest.mark.parametrize("compare,combine,increment,expected", [
    (100, 80, 150, ("local_increment",)),
    (300, 80, 150, ("partial_comparison",)),
    (100, 300, 150, ("carry_combination",)),
    (200, 200, 100, ("partial_comparison", "carry_combination")),
    (100, 200, 200, ("carry_combination", "local_increment")),
    (200, 200, 200, ("partial_comparison", "carry_combination", "local_increment")),
    (0, 0, 0, ("partial_comparison", "carry_combination", "local_increment")),
])
def test_critical_path_selection(compare, combine, increment, expected):
    model = SegmentedCarryCounter(compare_delay_ps=compare, combine_delay_ps=combine, increment_delay_ps=increment)
    assert model.critical_paths() == expected
    assert model.critical_logic_delay_ps() == max(compare, combine, increment)
    assert model.minimum_clock_period_ps() == pytest.approx(180 + max(compare, combine, increment))


@pytest.mark.parametrize("counter_class", [NormalCarryCounter, SegmentedCarryCounter])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_setup_boundary(counter_class, offset):
    model = counter_class()
    period = model.minimum_clock_period_ps() + offset
    assert model.setup_slack_ps(period) == pytest.approx(offset)
    assert model.setup_pass(period) == (offset >= 0)


@pytest.mark.parametrize("compare,combine,increment", [
    (50, 50, 50),
    (100, 200, 300),
    (300, 200, 100),
    (400, 400, 400),
    (500, 600, 700),
])
def test_timing_formula(compare, combine, increment):
    model = SegmentedCarryCounter(compare_delay_ps=compare, combine_delay_ps=combine, increment_delay_ps=increment, clock_to_q_ps=90, setup_ps=70, margin_ps=50)
    expected = 210 + max(compare, combine, increment)
    assert model.minimum_clock_period_ps() == pytest.approx(expected)
    assert model.maximum_frequency_hz() == pytest.approx(1e12 / expected)


# T11 - RO operating condition sensitivity

@pytest.mark.parametrize("pvt", PVT_CASES, ids=lambda p: p.name)
@pytest.mark.parametrize("counter_class,minimum_period", [(NormalCarryCounter, 580), (SegmentedCarryCounter, 330)])
def test_pvt_timing(counter_class, minimum_period, pvt):
    model = counter_class()
    period = RO_NOMINAL_PERIOD_PS * pvt.scale
    expected_slack = period - minimum_period
    assert model.setup_slack_ps(period) == pytest.approx(expected_slack)
    assert model.setup_pass(period) == (expected_slack >= 0)


# T12 - Logical hardware overhead

@pytest.mark.parametrize("segment_bits,additional,total", [
    (2, 10, 22),
    (3, 6, 18),
    (4, 4, 16),
    (6, 2, 14),
    (12, 0, 12),
])
def test_register_overhead(segment_bits, additional, total):
    model = SegmentedCarryCounter(segment_bits=segment_bits)
    assert model.additional_register_count() == additional
    assert model.register_count() == total
    assert model.register_overhead_pct() == pytest.approx(100 * additional / 12)
    assert model.clock_activity() == pytest.approx(total)


@pytest.mark.parametrize("bits,segment_bits", CONFIGURATIONS)
def test_general_register_formula(bits, segment_bits):
    normal = NormalCarryCounter(bits=bits, segment_bits=segment_bits)
    segmented = SegmentedCarryCounter(bits=bits, segment_bits=segment_bits)
    expected = bits + 2 * (bits // segment_bits - 1)
    assert normal.register_count() == bits
    assert normal.clock_activity() == bits
    assert segmented.register_count() == expected
    assert segmented.clock_activity() == expected


# T13 - Invalid inputs

@pytest.mark.parametrize("bits", [0, -1, 12.0, True, None])
@pytest.mark.parametrize("counter_class", [IdealCounter, NormalCarryCounter, SegmentedCarryCounter])
def test_invalid_counter_width(counter_class, bits):
    with pytest.raises(ValueError):
        counter_class(bits=bits)


@pytest.mark.parametrize("segment_bits", [0, -1, 1, 5, 7, 13, 3.0, True, None])
def test_invalid_segment_width(segment_bits):
    with pytest.raises(ValueError):
        SegmentedCarryCounter(segment_bits=segment_bits)


@pytest.mark.parametrize("initial_count", [-1, 4096, 4097, 1.5, True, None])
@pytest.mark.parametrize("counter_class", [IdealCounter, NormalCarryCounter, SegmentedCarryCounter])
def test_invalid_initial_count(counter_class, initial_count):
    model = counter_class()
    with pytest.raises(ValueError):
        model.reset(initial_count)


@pytest.mark.parametrize("parameter", ["compare_delay_ps", "combine_delay_ps", "increment_delay_ps"])
@pytest.mark.parametrize("value", [-1, math.inf, -math.inf, math.nan])
def test_invalid_logic_delay(parameter, value):
    with pytest.raises(ValueError):
        SegmentedCarryCounter(**{parameter: value})


@pytest.mark.parametrize("period", [0, -1, math.inf, -math.inf, math.nan])
@pytest.mark.parametrize("counter_class", [NormalCarryCounter, SegmentedCarryCounter])
def test_invalid_clock_period(counter_class, period):
    model = counter_class()
    with pytest.raises(ValueError):
        model.setup_slack_ps(period)