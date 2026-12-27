
"""Unit tests for 3.2 fine phase decoder."""
import math
import pytest
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.fine_measurement.phase_decoder import PhaseDecoder

STAGES = [3, 5, 7, 9, 11, 15]

# Independent structural oracle for valid odd-stage RO patterns.
def reference_decode(pattern):
    stages = len(pattern)
    equal_edges = [i for i in range(stages) if pattern[i] == pattern[(i + 1) % stages]]

    if len(equal_edges) != 1:
        return None

    edge = equal_edges[0]
    position = (edge + 1) % stages
    half_cycle = pattern[edge] ^ (position % 2)
    return position + stages * half_cycle

# T1 - Decoder configuration.
@pytest.mark.parametrize("stages", STAGES)
def test_configuration(stages):
    decoder = PhaseDecoder(stages)
    assert decoder.stages == stages
    assert decoder.num_phases == 2 * stages
    assert decoder.num_patterns == 2 ** stages
    assert decoder.valid_pattern_count() == 2 * stages
    assert decoder.invalid_pattern_count() == 2 ** stages - 2 * stages
    assert decoder.valid_pattern_fraction() == pytest.approx(2 * stages / 2 ** stages)
    assert decoder.fine_code_bits() == math.ceil(math.log2(2 * stages))

# T2 - Known phase patterns.
@pytest.mark.parametrize("phase,pattern", [
    (0, "010101010"),
    (1, "110101010"),
    (2, "100101010"),
    (3, "101101010"),
    (9, "101010101"),
    (17, "010101011"),
])
def test_known_patterns(phase, pattern):
    decoder = PhaseDecoder()
    expected = tuple(int(bit) for bit in pattern)
    assert decoder.encode(phase) == expected
    assert decoder.decode(expected) == phase

# T3 - Unique patterns and complete phase coverage.
@pytest.mark.parametrize("stages", STAGES)
def test_unique_patterns(stages):
    decoder = PhaseDecoder(stages)
    patterns = [decoder.encode(phase) for phase in range(2 * stages)]
    assert len(set(patterns)) == 2 * stages
    assert set(decoder.lut.values()) == set(range(2 * stages))

# T4 - Exhaustive independent structural verification.
@pytest.mark.parametrize("stages", STAGES)
def test_exhaustive_decoding(stages):
    decoder = PhaseDecoder(stages)
    valid = 0
    invalid = 0

    for word in range(2 ** stages):
        pattern = tuple((word >> index) & 1 for index in range(stages))
        expected = reference_decode(pattern)
        actual = decoder.decode(pattern)

        assert actual == expected
        assert decoder.decode_word(word) == expected
        assert decoder.is_valid(pattern) == (expected is not None)

        if expected is None:
            invalid += 1
        else:
            valid += 1

    assert valid == 2 * stages
    assert invalid == 2 ** stages - 2 * stages

# T5 - Phase and packed-word round trips.
@pytest.mark.parametrize("stages", STAGES)
def test_round_trip(stages):
    decoder = PhaseDecoder(stages)

    for phase in range(2 * stages):
        pattern = decoder.encode(phase)
        word = decoder.encode_word(phase)
        assert decoder.decode(pattern) == phase
        assert decoder.decode_word(word) == phase
        assert decoder.word_to_pattern(word) == pattern
        assert decoder.pattern_to_word(pattern) == word

@pytest.mark.parametrize("stages", STAGES)
def test_all_word_round_trips(stages):
    decoder = PhaseDecoder(stages)

    for word in range(2 ** stages):
        assert decoder.pattern_to_word(decoder.word_to_pattern(word)) == word

def test_packed_word_convention():
    decoder = PhaseDecoder()
    assert decoder.pattern_to_word((1, 0, 0, 0, 0, 0, 0, 0, 0)) == 1
    assert decoder.pattern_to_word((0, 0, 0, 0, 0, 0, 0, 0, 1)) == 256
    assert decoder.encode_word(0) == 170
    assert decoder.encode_word(9) == 341

# T6 - Cyclic transitions and complementary half-cycles.
@pytest.mark.parametrize("stages", STAGES)
def test_cyclic_transitions(stages):
    decoder = PhaseDecoder(stages)

    for phase in range(2 * stages):
        current = decoder.encode(phase)
        following = decoder.encode((phase + 1) % (2 * stages))
        changed = [i for i in range(stages) if current[i] != following[i]]

        assert changed == [phase % stages]
        assert decoder.transition_distance(phase) == 1

    assert decoder.transition_distance(2 * stages - 1) == 1

@pytest.mark.parametrize("stages", STAGES)
def test_half_cycle_complement(stages):
    decoder = PhaseDecoder(stages)

    for phase in range(stages):
        expected = tuple(1 - bit for bit in decoder.encode(phase))
        assert decoder.encode(phase + stages) == expected

# T7 - Compatibility with the independent ideal RO model.
@pytest.mark.parametrize("stages", STAGES)
def test_ro_model_compatibility(stages):
    ro = FreeRunningRO(stages=stages)
    decoder = PhaseDecoder(stages)

    for transition in range(4 * stages):
        time_ps = (transition + 0.5) * ro.stage_delay_ps
        expected = transition % (2 * stages)
        pattern = ro.tap_states(time_ps)

        assert decoder.encode(expected) == pattern
        assert decoder.decode(pattern) == expected

@pytest.mark.parametrize("pvt", PVT_CASES)
def test_ro_pvt_compatibility(pvt):
    ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
    decoder = PhaseDecoder()

    for phase in range(18):
        time_ps = (phase + 0.5) * pvt.stage_delay_ps()
        assert decoder.decode(ro.tap_states(time_ps)) == phase

@pytest.mark.parametrize("initial_phase", range(18))
def test_ro_initial_phase(initial_phase):
    ro = FreeRunningRO(initial_phase=initial_phase)
    decoder = PhaseDecoder()

    for transition in range(36):
        time_ps = (transition + 0.5) * ro.stage_delay_ps
        expected = (initial_phase + transition) % 18
        assert decoder.decode(ro.tap_states(time_ps)) == expected

# T8 - Well-formed but invalid patterns.
@pytest.mark.parametrize("pattern", [
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (1, 1, 1, 1, 1, 1, 1, 1, 1),
    (0, 0, 0, 1, 0, 1, 0, 1, 0),
    (0, 1, 0, 1, 1, 1, 0, 1, 0),
])
def test_invalid_patterns(pattern):
    decoder = PhaseDecoder()
    assert decoder.decode(pattern) is None
    assert not decoder.is_valid(pattern)

# T9 - Malformed input rejection.
@pytest.mark.parametrize("stages", [0, 1, 2, 4, 8, -3, 9.0, True, None, "9"])
def test_invalid_stage_count(stages):
    with pytest.raises(ValueError):
        PhaseDecoder(stages)

@pytest.mark.parametrize("phase", [-1, 18, 19, 1.5, 2.0, True, None, "2"])
def test_invalid_phase(phase):
    decoder = PhaseDecoder()

    with pytest.raises(ValueError):
        decoder.encode(phase)

@pytest.mark.parametrize("word", [-1, 512, 513, 1.5, 2.0, True, None, "2"])
def test_invalid_word(word):
    decoder = PhaseDecoder()

    with pytest.raises(ValueError):
        decoder.decode_word(word)

@pytest.mark.parametrize("pattern", [
    (),
    (0,) * 8,
    (0,) * 10,
    (2,) + (0,) * 8,
    (-1,) + (0,) * 8,
    (0.0,) + (0,) * 8,
    (True,) + (0,) * 8,
    ("0",) + (0,) * 8,
    None,
    "010101010",
])
def test_malformed_pattern(pattern):
    decoder = PhaseDecoder()

    with pytest.raises(ValueError):
        decoder.decode(pattern)
