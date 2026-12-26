"""1.1 - Ideal free-running ring oscillator behavioural model."""
import math
from models.config import RO_STAGES, RO_STAGE_DELAY_PS

class FreeRunningRO:
    """Uniform-delay ring oscillator with continuous phase evolution."""

    def __init__(
        self,
        stages: int = RO_STAGES,
        stage_delay_ps: float = RO_STAGE_DELAY_PS,
        initial_phase: int = 0,
    ):
        # A conventional inverter ring requires an odd stage count.
        if not isinstance(stages, int) or stages < 3 or stages % 2 == 0:
            raise ValueError("Stage count must be an odd integer >= 3")
        if not math.isfinite(stage_delay_ps) or stage_delay_ps <= 0:
            raise ValueError("Stage delay must be finite and positive")
        if not isinstance(initial_phase, int):
            raise ValueError("Initial phase must be an integer")
        if not 0 <= initial_phase < 2 * stages:
            raise ValueError("Initial phase is out of range")

        self.stages = stages
        self.stage_delay_ps = stage_delay_ps
        self.initial_phase = initial_phase

        # Each stage contributes a rising and a falling transition.
        self.num_phases = 2 * stages

    def period_ps(self) -> float:
        """Return the nominal oscillation period."""
        # T_RO = 2*N*t_pd
        return self.num_phases * self.stage_delay_ps

    def frequency_hz(self) -> float:
        """Return the nominal oscillation frequency."""
        # Convert the period from picoseconds to seconds.
        return 1e12 / self.period_ps()

    def transition_count(self, time_ps: float) -> int:
        """Return the number of transitions since time zero."""
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Time must be finite and non-negative")

        transitions = time_ps / self.stage_delay_ps
        nearest = round(transitions)

        # Resolve floating-point ambiguity at transition boundaries.
        tolerance = 2 * math.ulp(transitions)
        if abs(transitions - nearest) <= tolerance:
            return nearest

        return math.floor(transitions)

    def completed_cycles(self, time_ps: float) -> int:
        """Return the number of full periods elapsed since time zero."""
        return self.transition_count(time_ps) // self.num_phases

    def phase_index(self, time_ps: float) -> int:
        """Return the current physical phase index."""
        transitions = self.transition_count(time_ps)

        # Wrap the phase index after one complete oscillation.
        return (self.initial_phase + transitions) % self.num_phases

    def tap_states(self, time_ps: float) -> tuple[int, ...]:
        """Return the instantaneous logic state of every RO tap."""
        phase = self.phase_index(time_ps)

        # A full pass through the ring inverts all tap states.
        full_passes, remaining = divmod(phase, self.stages)

        # Start from an alternating pattern and apply propagated
        # transitions. Tap ordering follows the 3.2 decoder reference.
        return tuple(
            (i % 2) ^ (full_passes % 2) ^ int(i < remaining)
            for i in range(self.stages)
        )

    def next_transition_ps(self, time_ps: float) -> float:
        """Return the time of the next transition."""
        transitions = self.transition_count(time_ps)
        return (transitions + 1) * self.stage_delay_ps