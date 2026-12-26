"""2.1 - Coarse counter Gray encoding model."""
from models.config import COARSE_COUNTER_BITS

class GrayCounter:
    """Implementation-independent Gray counter reference model."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS):
        if type(bits) is not int or bits < 1:
            raise ValueError("Counter width must be a positive integer")

        self.bits = bits
        self.modulus = 2 ** bits
        self.mask = self.modulus - 1

    def _validate_code(self, value: int):
        if type(value) is not int or not 0 <= value < self.modulus:
            raise ValueError("Code must fit within the counter width")

    def binary_to_gray(self, value: int) -> int:
        self._validate_code(value)
        return value ^ (value >> 1)

    def gray_to_binary(self, value: int) -> int:
        self._validate_code(value)
        binary = value

        # Recover binary using cumulative XOR.
        while value:
            value >>= 1
            binary ^= value

        return binary

    def hamming_distance(self, a: int, b: int) -> int:
        self._validate_code(a)
        self._validate_code(b)
        return (a ^ b).bit_count()

    def count_at(self, increments: int) -> int:
        if type(increments) is not int or increments < 0:
            raise ValueError("Increment count must be a non-negative integer")

        # Apply modular rollover.
        return increments & self.mask

    def gray_at(self, increments: int) -> int:
        return self.binary_to_gray(self.count_at(increments))