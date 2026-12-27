"""2.5 - Coarse counter width and rollover validation model."""

import math

from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS, TARGET_RANGE_PS
from models.coarse_counter.counter_clocking import CounterClocking


class CounterWidth(CounterClocking):
    """Full-rate counter width and modular timestamp reference model."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS, ro_period_ps: float = RO_NOMINAL_PERIOD_PS, target_range_ps: float = TARGET_RANGE_PS):
        super().__init__(prescaler=1, bits=bits, ro_period_ps=ro_period_ps)

        if not math.isfinite(target_range_ps) or target_range_ps <= 0:
            raise ValueError("Target range must be finite and positive")

        self.target_range_ps = target_range_ps

    # Minimum width must provide a rollover period strictly above the target.
    def minimum_required_bits(self) -> int:
        bits = 1

        while (2 ** bits) * self.ro_period_ps <= self.target_range_ps:
            bits += 1

        return bits

    def range_pass(self) -> bool:
        return self.rollover_period_ps() > self.target_range_ps

    def range_safety_factor(self) -> float:
        return self.rollover_period_ps() / self.target_range_ps

    def range_headroom_ps(self) -> float:
        return self.rollover_period_ps() - self.target_range_ps

    def range_headroom_pct(self) -> float:
        return 100 * self.range_headroom_ps() / self.target_range_ps

    # Exclusive RO frequency upper bound imposed by measurement range.
    def frequency_limit_hz(self) -> float:
        return self.modulus * 1e12 / self.target_range_ps

    def width_margin_bits(self) -> int:
        return self.bits - self.minimum_required_bits()

    # Modular coarse subtraction handles rollover within one counter modulus.
    def modular_count_difference(self, start_count: int, stop_count: int) -> int:
        self.counter._validate_code(start_count)
        self.counter._validate_code(stop_count)
        return (stop_count - start_count) % self.modulus

    def modular_coarse_difference_ps(self, start_count: int, stop_count: int) -> float:
        return self.modular_count_difference(start_count, stop_count) * self.ro_period_ps

    # Include fine phase before applying full timestamp rollover correction.
    def modular_timestamp_difference_ps(self, start_count: int, stop_count: int, start_phase_ps: float = 0.0, stop_phase_ps: float = 0.0) -> float:
        self.counter._validate_code(start_count)
        self.counter._validate_code(stop_count)
        self._validate_fine_phase(start_phase_ps)
        self._validate_fine_phase(stop_phase_ps)

        coarse_difference = (stop_count - start_count) * self.ro_period_ps
        fine_difference = stop_phase_ps - start_phase_ps

        return (coarse_difference + fine_difference) % self.rollover_period_ps()

    def interval_is_unambiguous(self, interval_ps: float) -> bool:
        if not math.isfinite(interval_ps) or interval_ps < 0:
            raise ValueError("Interval must be finite and non-negative")

        return interval_ps < self.rollover_period_ps()

    def relative_clock_activity_pct(self, reference_bits: int = COARSE_COUNTER_BITS) -> float:
        if type(reference_bits) is not int or reference_bits < 1:
            raise ValueError("Reference width must be a positive integer")

        return 100 * self.clock_activity() / reference_bits