"""5.2 - Reconstruct-then-subtract timestamp reference model."""
import math
from dataclasses import dataclass
from models.config import RO_STAGES, RO_STAGE_DELAY_PS, COARSE_COUNTER_BITS
from models.coarse_counter.counter_encoding import GrayCounter

@dataclass(frozen=True)
class TimestampResult:
    coarse: int
    fine_phase: int
    coarse_time_ps: float
    fine_time_ps: float
    timestamp_ps: float

@dataclass(frozen=True)
class IntervalResult:
    start: TimestampResult
    stop: TimestampResult
    interval_ps: float
    corrected_interval_ps: float
    wrapped: bool

class TimestampReconstruction:
    def __init__(self, period_ps=2 * RO_STAGES * RO_STAGE_DELAY_PS, stages=RO_STAGES, bits=COARSE_COUNTER_BITS, bin_widths_ps=None, start_offset_ps=0.0, stop_offset_ps=0.0):
        if type(stages) is not int or stages < 3 or stages % 2 == 0:
            raise ValueError("Invalid stage count")
        if type(bits) is not int or bits < 1:
            raise ValueError("Invalid counter width")
        if not math.isfinite(period_ps) or period_ps <= 0:
            raise ValueError("Invalid RO period")
        if not all(math.isfinite(v) for v in (start_offset_ps, stop_offset_ps)):
            raise ValueError("Invalid channel offset")

        self.period_ps = float(period_ps)
        self.stages = stages
        self.bits = bits
        self.num_phases = 2 * stages
        self.modulus = 2 ** bits
        self.timestamp_modulus_ps = self.modulus * self.period_ps
        self.start_offset_ps = float(start_offset_ps)
        self.stop_offset_ps = float(stop_offset_ps)
        self.counter = GrayCounter(bits)

        if bin_widths_ps is None:
            widths = [self.period_ps / self.num_phases] * self.num_phases
        else:
            widths = [float(width) for width in bin_widths_ps]

        if len(widths) != self.num_phases or any(not math.isfinite(w) or w <= 0 for w in widths):
            raise ValueError("Invalid fine-bin widths")
        if not math.isclose(math.fsum(widths), self.period_ps, rel_tol=1e-12, abs_tol=1e-9):
            raise ValueError("Fine-bin widths must sum to the RO period")

        self.bin_widths_ps = tuple(widths)
        self.boundaries_ps = tuple(math.fsum(widths[:i]) for i in range(self.num_phases + 1))
        self.centers_ps = tuple(self.boundaries_ps[i] + widths[i] / 2 for i in range(self.num_phases))

    def _validate_state(self, coarse, phase):
        if type(coarse) is not int or not 0 <= coarse < self.modulus:
            raise ValueError("Invalid coarse count")
        if type(phase) is not int or not 0 <= phase < self.num_phases:
            raise ValueError("Invalid fine phase")

    def fine_time_ps(self, phase):
        if type(phase) is not int or not 0 <= phase < self.num_phases:
            raise ValueError("Invalid fine phase")
        return self.centers_ps[phase]

    # Reconstruct an absolute timestamp using calibrated bin centers.
    def reconstruct(self, coarse, phase):
        self._validate_state(coarse, phase)
        coarse_time = coarse * self.period_ps
        fine_time = self.fine_time_ps(phase)
        return TimestampResult(coarse, phase, coarse_time, fine_time, coarse_time + fine_time)

    def reconstruct_gray(self, gray_word, phase):
        return self.reconstruct(self.counter.gray_to_binary(gray_word), phase)

    # Reconstruct START and STOP independently before subtraction.
    def measure(self, start_coarse, start_phase, stop_coarse, stop_phase):
        start = self.reconstruct(start_coarse, start_phase)
        stop = self.reconstruct(stop_coarse, stop_phase)
        difference = stop.timestamp_ps - start.timestamp_ps
        interval = difference % self.timestamp_modulus_ps
        corrected = interval - (self.stop_offset_ps - self.start_offset_ps)
        return IntervalResult(start, stop, interval, corrected, difference < 0)

    def measure_gray(self, start_gray, start_phase, stop_gray, stop_phase):
        start_coarse = self.counter.gray_to_binary(start_gray)
        stop_coarse = self.counter.gray_to_binary(stop_gray)
        return self.measure(start_coarse, start_phase, stop_coarse, stop_phase)

    # Ideal event encoder for numerical validation only.
    def encode_event(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Invalid event time")

        cycles = math.floor(time_ps / self.period_ps)
        relative = time_ps - cycles * self.period_ps
        tolerance = 2 * math.ulp(time_ps)

        if self.period_ps - relative <= tolerance:
            cycles += 1
            relative = 0.0

        phase = 0

        for index in range(1, self.num_phases):
            boundary = self.boundaries_ps[index]
            if relative >= boundary or abs(relative - boundary) <= tolerance:
                phase = index
            else:
                break

        return cycles % self.modulus, phase

    def measure_events(self, start_ps, stop_ps):
        if not all(math.isfinite(v) for v in (start_ps, stop_ps)):
            raise ValueError("Invalid event time")
        if start_ps < 0 or stop_ps < start_ps:
            raise ValueError("Invalid event sequence")
        if stop_ps - start_ps >= self.timestamp_modulus_ps:
            raise ValueError("Interval exceeds unambiguous range")

        start = self.encode_event(start_ps)
        stop = self.encode_event(stop_ps)
        return self.measure(*start, *stop)

    # Quantization RMS for uniformly distributed event times.
    def event_rms_ps(self):
        return math.sqrt(math.fsum(w ** 3 for w in self.bin_widths_ps) / (12 * self.period_ps))

    def interval_rms_ps(self):
        return math.sqrt(2) * self.event_rms_ps()

    def maximum_event_error_ps(self):
        return max(self.bin_widths_ps) / 2

    def maximum_interval_error_ps(self):
        return max(self.bin_widths_ps)

    def precision_pass(self, target_ps=30.0):
        return self.interval_rms_ps() <= target_ps

    def resolution_pass(self, target_ps=50.0):
        return self.period_ps / self.num_phases <= target_ps

    def minimum_integer_timestamp_bits(self):
        return max(1, math.ceil(math.log2(self.timestamp_modulus_ps)))

    def minimum_fixed_point_bits(self, fractional_bits):
        if type(fractional_bits) is not int or fractional_bits < 0:
            raise ValueError("Invalid fractional width")
        return self.minimum_integer_timestamp_bits() + fractional_bits
