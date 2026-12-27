"""4.4 - Capture reliability through settling and validation."""
import math
from dataclasses import dataclass
from models.config import RO_STAGES, COARSE_COUNTER_BITS
from models.fine_measurement.phase_decoder import PhaseDecoder

@dataclass(frozen=True)
class ReliabilityResult:
    status: str
    ready_time_ps: float
    decoded_phase: int | None
    coarse_gray: int | None

    @property
    def accepted(self):
        return self.status == "accepted"

class CaptureReliability:
    def __init__(self, stages=RO_STAGES, counter_bits=COARSE_COUNTER_BITS, settling_ps=50.0, validation_ps=20.0):
        for value in (settling_ps, validation_ps):
            if not math.isfinite(value) or value < 0:
                raise ValueError("Timing parameters must be finite and nonnegative")

        if type(counter_bits) is not int or counter_bits < 1:
            raise ValueError("Counter width must be a positive integer")

        self.decoder = PhaseDecoder(stages)
        self.stages = stages
        self.counter_bits = counter_bits
        self.settling_ps = float(settling_ps)
        self.validation_ps = float(validation_ps)

    def total_latency_ps(self):
        return self.settling_ps + self.validation_ps

    def ready_time_ps(self, capture_time_ps):
        if not math.isfinite(capture_time_ps) or capture_time_ps < 0:
            raise ValueError("Invalid capture time")

        return capture_time_ps + self.total_latency_ps()

    # Captured inputs represent the settled register state.
    def validate(self, capture_time_ps, read_time_ps, fine_word, coarse_gray):
        ready = self.ready_time_ps(capture_time_ps)

        if not math.isfinite(read_time_ps) or read_time_ps < capture_time_ps:
            raise ValueError("Invalid read time")

        if read_time_ps < ready:
            return ReliabilityResult("pending", ready, None, None)

        if type(fine_word) is not int or not 0 <= fine_word < 2 ** self.stages:
            return ReliabilityResult("invalid_fine", ready, None, None)

        phase = self.decoder.decode_word(fine_word)

        if phase is None:
            return ReliabilityResult("invalid_fine", ready, None, None)

        if type(coarse_gray) is not int or not 0 <= coarse_gray < 2 ** self.counter_bits:
            return ReliabilityResult("invalid_coarse", ready, None, None)

        return ReliabilityResult("accepted", ready, phase, coarse_gray)

    def timing_margin_ps(self, available_ps):
        if not math.isfinite(available_ps) or available_ps < 0:
            raise ValueError("Invalid timing budget")

        return available_ps - self.total_latency_ps()

    def timing_pass(self, available_ps):
        return self.timing_margin_ps(available_ps) >= 0

    # Residual independent bit flips after settling.
    def fault_probabilities(self, bit_error_probability):
        p = bit_error_probability

        if not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("Invalid bit error probability")

        correct = (1 - p) ** self.stages
        undetected = 2 * sum(p ** k * (1 - p) ** (self.stages - k) for k in range(1, self.stages)) + p ** self.stages
        rejected = max(0.0, 1 - correct - undetected)

        return correct, undetected, rejected
