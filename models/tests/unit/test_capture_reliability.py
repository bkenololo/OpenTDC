"""Unit tests for 4.4 settling and validation."""
import math
import pytest
from models.event_capture.capture_reliability import CaptureReliability

# T1 - Nominal timing configuration.
def test_configuration():
    model = CaptureReliability()

    assert model.total_latency_ps() == 70
    assert model.ready_time_ps(1000) == 1070
    assert model.timing_margin_ps(100) == 30
    assert model.timing_pass(100)

# T2 - No data released before settling and validation.
@pytest.mark.parametrize("phase", range(18))
@pytest.mark.parametrize("elapsed", [0, 10, 49, 50, 69, 69.999])
def test_premature_read(phase, elapsed):
    model = CaptureReliability()
    result = model.validate(1000, 1000 + elapsed, model.decoder.encode_word(phase), 0)

    assert result.status == "pending"
    assert not result.accepted
    assert result.decoded_phase is None
    assert result.coarse_gray is None

# T3 - Correct capture after validation.
@pytest.mark.parametrize("phase", range(18))
@pytest.mark.parametrize("coarse_gray", [0, 1, 7, 2048, 4095])
@pytest.mark.parametrize("elapsed", [70, 71, 100, 1000])
def test_valid_capture(phase, coarse_gray, elapsed):
    model = CaptureReliability()
    result = model.validate(1000, 1000 + elapsed, model.decoder.encode_word(phase), coarse_gray)

    assert result.accepted
    assert result.decoded_phase == phase
    assert result.coarse_gray == coarse_gray

# T4 - Independent structural pattern oracle.
@pytest.mark.parametrize("word", range(512))
def test_pattern_validation(word):
    model = CaptureReliability()
    pattern = tuple((word >> i) & 1 for i in range(9))
    equal_pairs = sum(pattern[i] == pattern[(i + 1) % 9] for i in range(9))
    expected_valid = equal_pairs == 1
    result = model.validate(0, 70, word, 0)

    assert result.accepted == expected_valid

    if not expected_valid:
        assert result.status == "invalid_fine"
        assert result.decoded_phase is None

# T5 - Exhaustive fault injection.
@pytest.mark.parametrize("phase", range(18))
def test_fault_injection(phase):
    model = CaptureReliability()
    original = model.decoder.encode_word(phase)
    counts = {"correct": 0, "undetected": 0, "rejected": 0}

    for mask in range(512):
        result = model.validate(0, 70, original ^ mask, 0)

        if not result.accepted:
            counts["rejected"] += 1
        elif result.decoded_phase == phase:
            counts["correct"] += 1
        else:
            counts["undetected"] += 1

    assert counts == {"correct": 1, "undetected": 17, "rejected": 494}

# T6 - Parameterized timing budget.
@pytest.mark.parametrize("settling", [0, 10, 25, 50, 75, 100, 150])
@pytest.mark.parametrize("validation", [0, 10, 20, 30, 50])
@pytest.mark.parametrize("budget", [0, 25, 50, 70, 100, 150, 200])
def test_timing_budget(settling, validation, budget):
    model = CaptureReliability(settling_ps=settling, validation_ps=validation)

    assert model.total_latency_ps() == settling + validation
    assert model.timing_margin_ps(budget) == budget - settling - validation
    assert model.timing_pass(budget) == (budget >= settling + validation)

# T7 - Independent analytical fault probability oracle.
@pytest.mark.parametrize("p", [0, 0.0001, 0.001, 0.01, 0.05, 0.1, 0.2, 0.5, 1])
def test_fault_probabilities(p):
    model = CaptureReliability()
    original = model.decoder.encode_word(0)
    counts = {"correct": 0.0, "undetected": 0.0, "rejected": 0.0}

    for mask in range(512):
        k = mask.bit_count()
        probability = p ** k * (1 - p) ** (9 - k)
        result = model.validate(0, 70, original ^ mask, 0)

        if not result.accepted:
            counts["rejected"] += probability
        elif result.decoded_phase == 0:
            counts["correct"] += probability
        else:
            counts["undetected"] += probability

    assert model.fault_probabilities(p) == pytest.approx(tuple(counts.values()))
    assert sum(model.fault_probabilities(p)) == pytest.approx(1)

# T8 - Coarse Gray range validation.
@pytest.mark.parametrize("coarse_gray", [-1, 4096, 8192, 1.5, None])
def test_invalid_coarse(coarse_gray):
    model = CaptureReliability()
    result = model.validate(0, 70, model.decoder.encode_word(0), coarse_gray)

    assert result.status == "invalid_coarse"
    assert not result.accepted

@pytest.mark.parametrize("word", [-1, 512, 1024, 1.5, None])
def test_invalid_fine(word):
    result = CaptureReliability().validate(0, 70, word, 0)

    assert result.status == "invalid_fine"
    assert not result.accepted

# T9 - Invalid timing and probability inputs.
@pytest.mark.parametrize("parameter", ["settling_ps", "validation_ps"])
@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_parameters(parameter, value):
    with pytest.raises(ValueError):
        CaptureReliability(**{parameter: value})

@pytest.mark.parametrize("value", [-1, 2, float("inf"), float("nan")])
def test_invalid_probability(value):
    with pytest.raises(ValueError):
        CaptureReliability().fault_probabilities(value)

def test_invalid_read_time():
    with pytest.raises(ValueError):
        CaptureReliability().validate(100, 99, 0, 0)

def test_zero_latency():
    model = CaptureReliability(settling_ps=0, validation_ps=0)

    assert model.validate(100, 100, model.decoder.encode_word(0), 0).accepted
