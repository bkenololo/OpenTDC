"""3.2 - Independent LUT-based fine phase decoder reference model."""
from models.config import RO_STAGES

class PhaseDecoder:
    def __init__(self, stages: int = RO_STAGES):
        if type(stages) is not int or stages < 3 or stages % 2 == 0:
            raise ValueError("RO stages must be an odd integer >= 3")

        self.stages = stages
        self.num_phases = 2 * stages
        self.num_patterns = 2 ** stages
        self.phase_patterns = self._generate_phase_patterns()
        self.lut = {pattern: phase for phase, pattern in enumerate(self.phase_patterns)}

    # Generate ideal phase states independently from the RTL.
    def _generate_phase_patterns(self):
        patterns = []
        taps = [i % 2 for i in range(self.stages)]

        for phase in range(self.num_phases):
            patterns.append(tuple(taps))
            taps[phase % self.stages] ^= 1

        return tuple(patterns)

    def _validate_phase(self, phase):
        if type(phase) is not int or not 0 <= phase < self.num_phases:
            raise ValueError("Phase index is outside the valid range")

    def _validate_pattern(self, pattern):
        if not isinstance(pattern, (tuple, list)) or len(pattern) != self.stages:
            raise ValueError("Pattern must contain one bit per RO stage")
        if any(type(bit) is not int or bit not in (0, 1) for bit in pattern):
            raise ValueError("Pattern must contain integer binary values")
        return tuple(pattern)

    def _validate_word(self, word):
        if type(word) is not int or not 0 <= word < self.num_patterns:
            raise ValueError("Raw word is outside the valid range")

    def encode(self, phase):
        self._validate_phase(phase)
        return self.phase_patterns[phase]

    def decode(self, pattern):
        return self.lut.get(self._validate_pattern(pattern))

    def is_valid(self, pattern):
        return self.decode(pattern) is not None

    # Q0 is represented as the least significant bit of the raw word.
    def pattern_to_word(self, pattern):
        pattern = self._validate_pattern(pattern)
        return sum(bit << index for index, bit in enumerate(pattern))

    def word_to_pattern(self, word):
        self._validate_word(word)
        return tuple((word >> index) & 1 for index in range(self.stages))

    def encode_word(self, phase):
        return self.pattern_to_word(self.encode(phase))

    def decode_word(self, word):
        return self.decode(self.word_to_pattern(word))

    def valid_pattern_count(self):
        return len(self.lut)

    def invalid_pattern_count(self):
        return self.num_patterns - self.valid_pattern_count()

    def valid_pattern_fraction(self):
        return self.valid_pattern_count() / self.num_patterns

    def fine_code_bits(self):
        return (self.num_phases - 1).bit_length()

    def hamming_distance(self, first, second):
        first = self._validate_pattern(first)
        second = self._validate_pattern(second)
        return sum(a != b for a, b in zip(first, second))

    def transition_distance(self, phase):
        self._validate_phase(phase)
        next_phase = (phase + 1) % self.num_phases
        return self.hamming_distance(self.encode(phase), self.encode(next_phase))
