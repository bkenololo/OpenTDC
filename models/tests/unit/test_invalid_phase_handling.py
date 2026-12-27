"""Unit tests for 3.3 invalid phase pattern handling."""
import math
import pytest
from models.pvt import PVT_CASES
from models.fine_measurement.invalid_phase_handling import InvalidPhaseHandling

STAGES = [3, 5, 7, 9, 11]
PROBABILITIES = [0, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.2, 0.5, 0.9, 1]

# Independent closed-form phase pattern and structural decoder.
def reference_word(phase, stages):
    half, position = divmod(phase, stages)
    return sum(((i % 2) ^ half ^ int(i < position)) << i for i in range(stages))

def reference_decode(word, stages):
    pattern = tuple((word >> i) & 1 for i in range(stages))
    edges = [i for i in range(stages) if pattern[i] == pattern[(i + 1) % stages]]

    if len(edges) != 1:
        return None

    edge = edges[0]
    position = (edge + 1) % stages
    return position + stages * (pattern[edge] ^ (position % 2))

# T1 - Configuration and fault mask completeness.
@pytest.mark.parametrize("stages", STAGES)
def test_configuration(stages):
    model = InvalidPhaseHandling(stages)
    assert model.num_phases == 2 * stages
    assert model.num_patterns == 2 ** stages

    masks = []
    for k in range(stages + 1):
        group = model.fault_masks(k)
        assert len(group) == math.comb(stages, k)
        assert all(mask.bit_count() == k for mask in group)
        masks.extend(group)

    assert sorted(masks) == list(range(2 ** stages))

# T2 - No-fault behavior.
@pytest.mark.parametrize("phase", range(18))
def test_no_fault(phase):
    result = InvalidPhaseHandling().inject_fault(phase, 0)
    assert result.classification == "correct"
    assert result.accepted
    assert result.decoded_phase == phase
    assert result.phase_error_bins == 0
    assert result.phase_error_ps == 0

# T3 - Exhaustive classification against independent oracle.
@pytest.mark.parametrize("stages", STAGES)
def test_exhaustive_fault_classification(stages):
    model = InvalidPhaseHandling(stages)
    count = 0

    for result in model.exhaustive_faults():
        expected_word = reference_word(result.true_phase, stages) ^ result.fault_mask
        expected_phase = reference_decode(expected_word, stages)
        expected_class = "rejected" if expected_phase is None else "correct" if expected_phase == result.true_phase else "undetected"

        assert result.captured_word == expected_word
        assert result.decoded_phase == expected_phase
        assert result.classification == expected_class
        assert result.accepted == (expected_phase is not None)

        if expected_phase is None:
            assert result.phase_error_bins is None
            assert result.phase_error_ps is None
        else:
            candidates = [expected_phase - result.true_phase + offset * 2 * stages for offset in (-1, 0, 1)]
            expected_error = min(candidates, key=lambda value: (abs(value), value))
            assert result.phase_error_bins == expected_error
            assert result.phase_error_ps == pytest.approx(expected_error * model.bin_width_ps)

        count += 1

    assert count == 2 * stages * 2 ** stages

# T4 - Single-bit fault detection and residual error.
@pytest.mark.parametrize("phase", range(18))
def test_single_bit_faults(phase):
    model = InvalidPhaseHandling()
    results = [model.inject_fault(phase, 1 << tap) for tap in range(9)]
    rejected = [r for r in results if r.classification == "rejected"]
    undetected = [r for r in results if r.classification == "undetected"]

    assert len(rejected) == 7
    assert len(undetected) == 2
    assert sorted(r.phase_error_bins for r in undetected) == [-1, 1]
    assert sorted(r.phase_error_ps for r in undetected) == [-50, 50]

# T5 - Analytical fault counts for all Hamming distances.
@pytest.mark.parametrize("stages", STAGES)
def test_analytical_fault_counts(stages):
    model = InvalidPhaseHandling(stages)

    for k in range(stages + 1):
        actual = model.fault_counts(k)
        expected = model.analytical_fault_counts(k)

        assert actual == expected
        assert sum(actual.values()) == 2 * stages * math.comb(stages, k)

        if k == 0:
            assert model.detection_coverage(k) is None
        else:
            assert model.detection_coverage(k) == pytest.approx(expected["rejected"] / sum(expected.values()))

def test_nominal_fault_counts():
    model = InvalidPhaseHandling()
    assert model.fault_counts(0) == {"correct": 18, "rejected": 0, "undetected": 0}
    assert model.fault_counts(1) == {"correct": 0, "rejected": 126, "undetected": 36}
    assert model.fault_counts(9) == {"correct": 0, "rejected": 0, "undetected": 18}
    assert model.detection_coverage(1) == pytest.approx(7 / 9)

# T6 - Cyclic phase error including rollover and half-cycle ties.
@pytest.mark.parametrize("true,decoded,expected", [
    (0, 0, 0),
    (17, 0, 1),
    (0, 17, -1),
    (0, 9, -9),
    (9, 0, -9),
    (2, 10, 8),
    (10, 2, -8),
])
def test_cyclic_phase_error(true, decoded, expected):
    assert InvalidPhaseHandling().cyclic_phase_error(true, decoded) == expected

# T7 - Probability conservation and exhaustive weighted oracle.
@pytest.mark.parametrize("p", PROBABILITIES)
def test_event_probabilities(p):
    model = InvalidPhaseHandling()
    actual = model.event_probabilities(p)
    weighted = {"correct": [], "rejected": [], "undetected": []}
    squared_errors = []
    original = reference_word(0, 9)

    for mask in range(512):
        k = mask.bit_count()
        weight = p ** k * (1 - p) ** (9 - k)
        decoded = reference_decode(original ^ mask, 9)
        classification = "rejected" if decoded is None else "correct" if decoded == 0 else "undetected"
        weighted[classification].append(weight)

        if decoded is not None:
            error = min(decoded, 18 - decoded) * 50
            squared_errors.append(weight * error ** 2)

    for key in weighted:
        assert actual[key] == pytest.approx(math.fsum(weighted[key]), abs=1e-12)

    assert actual["correct"] + actual["undetected"] + actual["rejected"] == pytest.approx(1)
    assert actual["accepted"] == pytest.approx(actual["correct"] + actual["undetected"])
    assert model.accepted_error_probability(p) == pytest.approx(actual["undetected"] / actual["accepted"])
    assert model.accepted_phase_error_rms_ps(p) == pytest.approx(math.sqrt(math.fsum(squared_errors) / actual["accepted"]))

    if p == 0:
        assert model.conditional_detection_probability(p) is None
    else:
        expected = actual["rejected"] / (actual["rejected"] + actual["undetected"])
        assert model.conditional_detection_probability(p) == pytest.approx(expected)

def test_uniform_random_patterns():
    model = InvalidPhaseHandling()
    probabilities = model.event_probabilities(0.5)
    assert probabilities["correct"] == pytest.approx(1 / 512)
    assert probabilities["undetected"] == pytest.approx(17 / 512)
    assert probabilities["rejected"] == pytest.approx(494 / 512)
    assert probabilities["accepted"] == pytest.approx(18 / 512)

# T8 - START-STOP pair acceptance.
@pytest.mark.parametrize("p", PROBABILITIES)
def test_pair_probabilities(p):
    model = InvalidPhaseHandling()
    event = model.event_probabilities(p)
    pair = model.pair_probabilities(p)

    assert pair["correct"] == pytest.approx(event["correct"] ** 2)
    assert pair["accepted"] == pytest.approx(event["accepted"] ** 2)
    assert pair["correct"] + pair["corrupted_accepted"] + pair["rejected"] == pytest.approx(1)
    assert pair["corrupted_accepted"] == pytest.approx(pair["accepted"] - pair["correct"])

# T9 - PVT timing-error scaling.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_pvt_scaling(pvt):
    width = pvt.stage_delay_ps()
    model = InvalidPhaseHandling(bin_width_ps=width)

    for phase in range(18):
        results = [model.inject_fault(phase, mask) for mask in model.fault_masks(1)]
        errors = sorted(r.phase_error_ps for r in results if r.accepted)
        assert errors == pytest.approx([-width, width])

    result = model.inject_fault(0, 511)
    assert result.phase_error_bins == -9
    assert result.phase_error_ps == pytest.approx(-9 * width)

# T10 - Invalid inputs.
@pytest.mark.parametrize("width", [0, -1, float("inf"), float("-inf"), float("nan")])
def test_invalid_bin_width(width):
    with pytest.raises(ValueError):
        InvalidPhaseHandling(bin_width_ps=width)

@pytest.mark.parametrize("mask", [-1, 512, 1.5, True, None, "1"])
def test_invalid_fault_mask(mask):
    with pytest.raises(ValueError):
        InvalidPhaseHandling().inject_fault(0, mask)

@pytest.mark.parametrize("count", [-1, 10, 1.5, True, None, "1"])
def test_invalid_flip_count(count):
    with pytest.raises(ValueError):
        InvalidPhaseHandling().fault_masks(count)

@pytest.mark.parametrize("p", [-0.1, 1.1, float("inf"), float("nan")])
def test_invalid_probability(p):
    model = InvalidPhaseHandling()

    with pytest.raises(ValueError):
        model.event_probabilities(p)

    with pytest.raises(ValueError):
        model.pair_probabilities(p)

    with pytest.raises(ValueError):
        model.accepted_phase_error_rms_ps(p)

@pytest.mark.parametrize("phase", [-1, 18, 1.5, True, None])
def test_invalid_phase(phase):
    with pytest.raises(ValueError):
        InvalidPhaseHandling().inject_fault(phase, 0)
