"""1.4 - Single-edge and dual-edge RO utilization model."""
import math
from models.ring_oscillator.operating_mode import FreeRunningRO

class EdgeUtilization:
    """Evaluate fine measurement using single or dual edges."""
    def __init__(self, ro: FreeRunningRO, mode: str = "dual"):
        if mode not in ("single", "dual"):
            raise ValueError("Mode must be 'single' or 'dual'")
        self.ro = ro
        self.mode = mode

    def num_bins(self) -> int:
        return self.ro.stages if self.mode == "single" else self.ro.num_phases

    def bin_width_ps(self) -> float:
        return self.ro.period_ps() / self.num_bins()

    def fine_code(self, phase_ps: float) -> int:
        if not math.isfinite(phase_ps) or not 0 <= phase_ps < self.ro.period_ps():
            raise ValueError("Phase must be within one RO period")

        # Resolve floating-point ambiguity at bin boundaries.
        position = phase_ps / self.bin_width_ps()
        nearest = round(position)

        if abs(position - nearest) <= 2 * math.ulp(position):
            position = nearest

        return min(math.floor(position), self.num_bins() - 1)

    def quantized_phase_ps(self, phase_ps: float) -> float:
        # Estimate the event position using the bin center.
        return (self.fine_code(phase_ps) + 0.5) * self.bin_width_ps()

    def event_rms_ps(self) -> float:
        return self.bin_width_ps() / math.sqrt(12)

    def interval_rms_ps(self) -> float:
        # Assumes independent uniformly distributed event phases.
        return self.bin_width_ps() / math.sqrt(6)