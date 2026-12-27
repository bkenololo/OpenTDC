"""2.2 - Synchronous and asynchronous counter architecture models."""
import math
from models.config import COARSE_COUNTER_BITS
from models.coarse_counter.counter_encoding import GrayCounter
def validate_delay(value: float):
    if not math.isfinite(value) or value < 0:
        raise ValueError("Delay must be finite and non-negative")

class SynchronousCounter(GrayCounter):
    """Parameterized synchronous counter timing model."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS, clock_to_q_ps: float = 80.0, logic_delay_ps: float = 400.0, setup_ps: float = 60.0, margin_ps: float = 40.0):
        super().__init__(bits)
        for delay in (clock_to_q_ps, logic_delay_ps, setup_ps, margin_ps):
            validate_delay(delay)
        self.clock_to_q_ps = clock_to_q_ps
        self.logic_delay_ps = logic_delay_ps
        self.setup_ps = setup_ps
        self.margin_ps = margin_ps
        if self.minimum_clock_period_ps() <= 0:
            raise ValueError("Required clock period must be positive")

    def minimum_clock_period_ps(self) -> float:
        return self.clock_to_q_ps + self.logic_delay_ps + self.setup_ps + self.margin_ps

    def maximum_frequency_hz(self) -> float:
        return 1e12 / self.minimum_clock_period_ps()

    def setup_slack_ps(self, clock_period_ps: float) -> float:
        if not math.isfinite(clock_period_ps) or clock_period_ps <= 0:
            raise ValueError("Clock period must be finite and positive")

        return clock_period_ps - self.minimum_clock_period_ps()

    def setup_pass(self, clock_period_ps: float) -> bool:
        return self.setup_slack_ps(clock_period_ps) >= 0

    def settling_time_ps(self) -> float:
        return self.clock_to_q_ps

    def state_at(self, old_count: int, elapsed_ps: float) -> int:
        self._validate_code(old_count)
        validate_delay(elapsed_ps)

        # Ideal simultaneous output transition.
        return self.count_at(old_count + 1) if elapsed_ps >= self.clock_to_q_ps else old_count

    def clock_activity(self) -> float:
        return float(self.bits)

class RippleCounter(GrayCounter):
    """Conventional binary ripple counter timing model."""

    def __init__(self, bits: int = COARSE_COUNTER_BITS, stage_delay_ps: float = 80.0):
        super().__init__(bits)

        if not math.isfinite(stage_delay_ps) or stage_delay_ps <= 0:
            raise ValueError("Stage delay must be finite and positive")

        self.stage_delay_ps = stage_delay_ps

    def toggling_bits(self, old_count: int) -> int:
        self._validate_code(old_count)
        return self.hamming_distance(old_count, self.count_at(old_count + 1))

    def settling_time_ps(self, old_count: int) -> float:
        return self.toggling_bits(old_count) * self.stage_delay_ps

    def worst_case_settling_ps(self) -> float:
        return self.bits * self.stage_delay_ps

    def transition_sequence(self, old_count: int) -> list[tuple[float, int]]:
        self._validate_code(old_count)
        state = old_count
        sequence = [(0.0, state)]

        # Ripple propagation starts from the least significant bit.
        for bit in range(self.toggling_bits(old_count)):
            state ^= 1 << bit
            sequence.append(((bit + 1) * self.stage_delay_ps, state))

        return sequence

    def state_at(self, old_count: int, elapsed_ps: float) -> int:
        validate_delay(elapsed_ps)
        state = old_count

        for transition_ps, next_state in self.transition_sequence(old_count):
            if transition_ps > elapsed_ps:
                break
            state = next_state

        return state

    def settling_slack_ps(self, old_count: int, clock_period_ps: float) -> float:
        if not math.isfinite(clock_period_ps) or clock_period_ps <= 0:
            raise ValueError("Clock period must be finite and positive")

        return clock_period_ps - self.settling_time_ps(old_count)

    def clock_activity(self) -> float:
        return sum(2.0 ** -bit for bit in range(self.bits))