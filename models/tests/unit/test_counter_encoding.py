"""Unit tests for 2.1 - Coarse counter Gray encoding."""
import pytest
from models.config import COARSE_COUNTER_BITS, COARSE_COUNTER_MODULUS
from models.coarse_counter.counter_encoding import GrayCounter

@pytest.fixture
def counter():
    return GrayCounter()

# Default configuration.
def test_default_width(counter):
    assert counter.bits == COARSE_COUNTER_BITS == 12

def test_default_modulus(counter):
    assert counter.modulus == COARSE_COUNTER_MODULUS == 4096

def test_default_mask(counter):
    assert counter.mask == 4095

# Known encoding and decoding values.
@pytest.mark.parametrize("binary, gray", [
    (0, 0), (1, 1), (2, 3), (3, 2),
    (4, 6), (7, 4), (8, 12), (15, 8),
    (2047, 1024), (2048, 3072), (4095, 2048),
])
def test_known_encoding(counter, binary, gray):
    assert counter.binary_to_gray(binary) == gray
    assert counter.gray_to_binary(gray) == binary

# Exhaustive verification across the complete counter state space.
def test_exhaustive_round_trip(counter):
    for value in range(counter.modulus):
        assert counter.gray_to_binary(counter.binary_to_gray(value)) == value
        assert counter.binary_to_gray(counter.gray_to_binary(value)) == value

def test_exhaustive_unique_states(counter):
    states = {counter.binary_to_gray(n) for n in range(counter.modulus)}
    assert states == set(range(counter.modulus))

def test_exhaustive_gray_adjacency(counter):
    for n in range(counter.modulus):
        assert counter.hamming_distance(counter.gray_at(n), counter.gray_at(n + 1)) == 1

def test_exhaustive_code_range(counter):
    for n in range(counter.modulus):
        assert 0 <= counter.gray_at(n) <= counter.mask

def test_exhaustive_count_sequence(counter):
    for n in range(2 * counter.modulus):
        assert counter.count_at(n) == n % counter.modulus
        assert counter.gray_to_binary(counter.gray_at(n)) == n % counter.modulus

# Counter rollover and periodicity.
@pytest.mark.parametrize("increments, expected", [
    (0, 0), (1, 1), (4095, 4095), (4096, 0),
    (4097, 1), (8191, 4095), (8192, 0), (8193, 1),
])
def test_counter_rollover(counter, increments, expected):
    assert counter.count_at(increments) == expected
    assert counter.gray_to_binary(counter.gray_at(increments)) == expected

def test_gray_rollover_adjacency(counter):
    assert counter.hamming_distance(counter.gray_at(4095), counter.gray_at(4096)) == 1

def test_counter_periodicity(counter):
    for n in range(counter.modulus):
        assert counter.gray_at(n) == counter.gray_at(n + counter.modulus)

# Hamming distance and output switching activity.
@pytest.mark.parametrize("a, b, expected", [
    (0, 0, 0), (0, 1, 1), (7, 8, 4),
    (2047, 2048, 12), (4095, 0, 12), (4095, 4095, 0),
])
def test_hamming_distance(counter, a, b, expected):
    assert counter.hamming_distance(a, b) == expected
    assert counter.hamming_distance(b, a) == expected

def test_binary_switching_activity(counter):
    transitions = sum(counter.hamming_distance(counter.count_at(n), counter.count_at(n + 1)) for n in range(counter.modulus))
    assert transitions == 8190

def test_gray_switching_activity(counter):
    transitions = sum(counter.hamming_distance(counter.gray_at(n), counter.gray_at(n + 1)) for n in range(counter.modulus))
    assert transitions == 4096

# Verify configurable counter widths.
@pytest.mark.parametrize("bits", [1, 2, 3, 4, 8, 10, 11, 12, 13, 16])
def test_configurable_width(bits):
    counter = GrayCounter(bits)
    assert counter.modulus == 2 ** bits
    assert counter.count_at(counter.modulus) == 0

    for n in range(counter.modulus):
        assert counter.gray_to_binary(counter.gray_at(n)) == n
        assert counter.hamming_distance(counter.gray_at(n), counter.gray_at(n + 1)) == 1

# Invalid input handling.
@pytest.mark.parametrize("bits", [0, -1, 1.5, "12", None, True])
def test_invalid_width(bits):
    with pytest.raises(ValueError):
        GrayCounter(bits)

@pytest.mark.parametrize("value", [-1, 4096, 4097, 1.5, "7", None, True])
def test_invalid_binary_code(counter, value):
    with pytest.raises(ValueError):
        counter.binary_to_gray(value)

@pytest.mark.parametrize("value", [-1, 4096, 4097, 1.5, "7", None, True])
def test_invalid_gray_code(counter, value):
    with pytest.raises(ValueError):
        counter.gray_to_binary(value)

@pytest.mark.parametrize("value", [-1, 4096, 4097, 1.5, "7", None, True])
def test_invalid_hamming_code(counter, value):
    with pytest.raises(ValueError):
        counter.hamming_distance(value, 0)
    with pytest.raises(ValueError):
        counter.hamming_distance(0, value)

@pytest.mark.parametrize("increments", [-1, 1.5, "7", None, True])
def test_invalid_increment_count(counter, increments):
    with pytest.raises(ValueError):
        counter.count_at(increments)
    with pytest.raises(ValueError):
        counter.gray_at(increments)