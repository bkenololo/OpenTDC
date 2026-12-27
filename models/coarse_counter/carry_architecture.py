"""2.6 - Independent counter carry architecture reference models."""

import math

from models.config import COARSE_COUNTER_BITS
from models.coarse_counter.counter_encoding import GrayCounter
from models.coarse_counter.counter_architecture import SynchronousCounter


class IdealCounter(GrayCounter):
    """Architecture-independent mathematical counter reference."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS):
        super().__init__(bits)
        self.reset()

    def reset(self, initial_count: int = 0):
        self._validate_code(initial_count)
        self.count = initial_count

    def step(self) -> int:
        self.count = (self.count + 1) % self.modulus
        return self.count


class NormalCarryCounter(IdealCounter):
    """Conventional counter with combinational segment carries."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS, segment_bits: int = 3, logic_delay_ps: float = 400.0, clock_to_q_ps: float = 80.0, setup_ps: float = 60.0, margin_ps: float = 40.0):
        if type(bits) is not int or bits < 1:
            raise ValueError("Counter width must be a positive integer")

        if type(segment_bits) is not int or segment_bits < 1 or bits % segment_bits != 0:
            raise ValueError("Segment width must divide the counter width")

        self.segment_bits = segment_bits
        self.num_segments = bits // segment_bits
        self.radix = 2 ** segment_bits
        self.segment_mask = self.radix - 1
        self.timing = SynchronousCounter(bits=bits, clock_to_q_ps=clock_to_q_ps, logic_delay_ps=logic_delay_ps, setup_ps=setup_ps, margin_ps=margin_ps)

        super().__init__(bits)

    def segment_values(self) -> tuple:
        return tuple((self.count >> (i * self.segment_bits)) & self.segment_mask for i in range(self.num_segments))

    # Independent mathematical carry conditions.
    def required_carries(self) -> tuple:
        return tuple(int(self.count % self.radix ** i == self.radix ** i - 1) for i in range(1, self.num_segments))

    def combinational_carries(self) -> tuple:
        segments = self.segment_values()
        return tuple(int(all(s == self.segment_mask for s in segments[:i])) for i in range(1, self.num_segments))

    # Update each segment independently using its carry input.
    def _increment_segments(self, carries: tuple) -> int:
        segments = self.segment_values()
        increments = (1,) + carries
        updated = tuple((s + c) % self.radix for s, c in zip(segments, increments))

        return sum(s << (i * self.segment_bits) for i, s in enumerate(updated))

    def step(self) -> int:
        self.count = self._increment_segments(self.combinational_carries())
        return self.count

    def minimum_clock_period_ps(self) -> float:
        return self.timing.minimum_clock_period_ps()

    def maximum_frequency_hz(self) -> float:
        return self.timing.maximum_frequency_hz()

    def setup_slack_ps(self, period_ps: float) -> float:
        return self.timing.setup_slack_ps(period_ps)

    def setup_pass(self, period_ps: float) -> bool:
        return self.setup_slack_ps(period_ps) >= 0

    def register_count(self) -> int:
        return self.bits

    def clock_activity(self) -> float:
        return float(self.register_count())


class SegmentedCarryCounter(NormalCarryCounter):
    """Two-stage carry prediction with independent segment updates."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS, segment_bits: int = 3, compare_delay_ps: float = 100.0, combine_delay_ps: float = 80.0, increment_delay_ps: float = 150.0, clock_to_q_ps: float = 80.0, setup_ps: float = 60.0, margin_ps: float = 40.0):
        if type(segment_bits) is not int or segment_bits < 2:
            raise ValueError("Two-cycle prediction requires segments of at least two bits")

        delays = (compare_delay_ps, combine_delay_ps, increment_delay_ps)

        if any(not math.isfinite(d) or d < 0 for d in delays):
            raise ValueError("Logic delays must be finite and non-negative")

        self.prediction_depth = 2
        self.compare_delay_ps = compare_delay_ps
        self.combine_delay_ps = combine_delay_ps
        self.increment_delay_ps = increment_delay_ps

        super().__init__(bits, segment_bits, max(delays), clock_to_q_ps, setup_ps, margin_ps)

    # Calculate local prediction conditions from segment states.
    def _partial_predictions(self, count: int) -> tuple:
        segments = tuple((count >> (i * self.segment_bits)) & self.segment_mask for i in range(self.num_segments))

        return tuple(int(segments[i] == (self.segment_mask - self.prediction_depth if i == 0 else self.segment_mask)) for i in range(self.num_segments - 1))

    def _combine_predictions(self, partials: tuple) -> tuple:
        return tuple(int(all(partials[:i])) for i in range(1, self.num_segments))

    def reset(self, initial_count: int = 0):
        super().reset(initial_count)

        # Initialize consistent prediction history for arbitrary starting states.
        previous_count = (initial_count - 1) % self.modulus
        earlier_count = (initial_count - 2) % self.modulus

        self.partial_registers = self._partial_predictions(previous_count)
        self.carry_registers = self._combine_predictions(self._partial_predictions(earlier_count))

    def prediction_conditions(self) -> tuple:
        return self._partial_predictions(self.count)

    # Mathematical prediction reference, independent of the pipeline registers.
    def future_carries(self) -> tuple:
        return tuple(int(self.count % self.radix ** i == (self.radix ** i - 1 - self.prediction_depth) % self.radix ** i) for i in range(1, self.num_segments))

    def predicted_carries(self) -> tuple:
        return self.carry_registers

    def prediction_aligned(self) -> bool:
        return self.predicted_carries() == self.required_carries()

    # All sequential registers update simultaneously from their previous states.
    def step(self) -> int:
        next_count = self._increment_segments(self.carry_registers)
        next_partials = self._partial_predictions(self.count)
        next_carries = self._combine_predictions(self.partial_registers)

        self.count = next_count
        self.partial_registers = next_partials
        self.carry_registers = next_carries

        return self.count

    def logic_paths_ps(self) -> dict:
        return {
            "partial_comparison": self.compare_delay_ps,
            "carry_combination": self.combine_delay_ps,
            "local_increment": self.increment_delay_ps,
        }

    def critical_logic_delay_ps(self) -> float:
        return max(self.logic_paths_ps().values())

    def critical_paths(self) -> tuple:
        maximum = self.critical_logic_delay_ps()
        return tuple(name for name, delay in self.logic_paths_ps().items() if delay == maximum)

    def additional_register_count(self) -> int:
        return 2 * (self.num_segments - 1)

    def register_count(self) -> int:
        return self.bits + self.additional_register_count()

    def register_overhead_pct(self) -> float:
        return 100 * self.additional_register_count() / self.bits