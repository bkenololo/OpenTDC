"""2.4 - Full-rate and prescaled coarse counter clocking model."""

import math

from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS
from models.coarse_counter.counter_architecture import SynchronousCounter


class CounterClocking:
    """Ideal counter clocking and timestamp reconstruction model."""

    def __init__(self, prescaler: int = 1, bits: int = COARSE_COUNTER_BITS, ro_period_ps: float = RO_NOMINAL_PERIOD_PS, counter: SynchronousCounter | None = None):
        if type(prescaler) is not int or prescaler < 1 or prescaler & (prescaler - 1):
            raise ValueError("Prescaler must be a positive power of two")

        if not math.isfinite(ro_period_ps) or ro_period_ps <= 0:
            raise ValueError("RO period must be finite and positive")

        self.counter = counter if counter is not None else SynchronousCounter(bits=bits)

        if self.counter.bits != bits:
            raise ValueError("Counter width mismatch")

        self.prescaler = prescaler
        self.bits = bits
        self.modulus = self.counter.modulus
        self.ro_period_ps = ro_period_ps
        self.divider_bits = prescaler.bit_length() - 1
        self.effective_modulus = self.modulus * prescaler

    def _validate_cycles(self, cycles: int):
        if type(cycles) is not int or cycles < 0:
            raise ValueError("RO cycle count must be a non-negative integer")

    def _validate_divider_state(self, state: int):
        if type(state) is not int or not 0 <= state < self.prescaler:
            raise ValueError("Invalid divider state")

    def _validate_fine_phase(self, phase_ps: float):
        if not math.isfinite(phase_ps) or not 0 <= phase_ps < self.ro_period_ps:
            raise ValueError("Fine phase must be within one RO period")

    # Clock frequency and main counter timing.
    def counter_period_ps(self) -> float:
        return self.prescaler * self.ro_period_ps

    def counter_frequency_hz(self) -> float:
        return 1e12 / self.counter_period_ps()

    def setup_slack_ps(self) -> float:
        return self.counter.setup_slack_ps(self.counter_period_ps())

    def setup_pass(self) -> bool:
        return self.counter.setup_pass(self.counter_period_ps())

    # Ideal settled counter and divider states.
    def count_at(self, cycles: int) -> int:
        self._validate_cycles(cycles)
        return self.counter.count_at(cycles // self.prescaler)

    def gray_at(self, cycles: int) -> int:
        return self.counter.binary_to_gray(self.count_at(cycles))

    def divider_state_at(self, cycles: int) -> int:
        self._validate_cycles(cycles)
        return cycles % self.prescaler

    def equivalent_count_at(self, cycles: int) -> int:
        return self.prescaler * self.count_at(cycles) + self.divider_state_at(cycles)

    def rollover_period_ps(self) -> float:
        return self.effective_modulus * self.ro_period_ps

    # Timestamp reconstruction within one effective rollover period.
    def reconstruct_timestamp_ps(self, coarse_count: int, fine_phase_ps: float, divider_state: int | None = None) -> float:
        self.counter._validate_code(coarse_count)
        self._validate_fine_phase(fine_phase_ps)

        # Missing divider state assumes the first RO cycle of the prescaler period.
        state = 0 if divider_state is None else divider_state
        self._validate_divider_state(state)

        equivalent_count = self.prescaler * coarse_count + state
        return equivalent_count * self.ro_period_ps + fine_phase_ps

    def timestamp_at(self, cycles: int, fine_phase_ps: float, include_divider: bool = True) -> float:
        state = self.divider_state_at(cycles) if include_divider else None
        return self.reconstruct_timestamp_ps(self.count_at(cycles), fine_phase_ps, state)

    def maximum_ambiguity_ps(self) -> float:
        return (self.prescaler - 1) * self.ro_period_ps

    def additional_state_bits(self) -> int:
        return self.divider_bits

    def total_state_bits(self) -> int:
        return self.bits + self.divider_bits

    # Normalized clock activity with a conventional ripple divider.
    def main_clock_activity(self) -> float:
        return self.counter.clock_activity() / self.prescaler

    def divider_clock_activity(self) -> float:
        return sum(2.0 ** -bit for bit in range(self.divider_bits))

    def clock_activity(self) -> float:
        return self.main_clock_activity() + self.divider_clock_activity()

    def clock_activity_reduction_pct(self) -> float:
        return 100 * (1 - self.clock_activity() / self.counter.clock_activity())