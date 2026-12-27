"""4.3 - Direct asynchronous event sampling."""
import math
from dataclasses import dataclass
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_bank import SharedCaptureBank

@dataclass(frozen=True)
class SamplingResult:
    event_time_ps: float
    sample_time_ps: float
    expected_coarse: int
    expected_phase: int
    captured_coarse: int
    captured_gray: int
    captured_phase: int
    captured_pattern: tuple[int, ...]
    error_bins: int
    error_ps: float
    aperture_risk: bool

    @property
    def correct(self):
        return self.error_bins == 0

class DirectAsyncCapture:
    def __init__(self, ro=None, setup_ps=10.0, hold_ps=5.0):
        for value in (setup_ps, hold_ps):
            if not math.isfinite(value) or value < 0:
                raise ValueError("Timing parameters must be finite and nonnegative")

        self.ro = FreeRunningRO() if ro is None else ro
        self.bank = SharedCaptureBank(self.ro, busy_time_ps=0)
        self.setup_ps = float(setup_ps)
        self.hold_ps = float(hold_ps)
        self.bin_width_ps = self.ro.period_ps() / self.ro.num_phases

    def _validate_time(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Time must be finite and nonnegative")

    def aperture_risk(self, time_ps):
        self._validate_time(time_ps)
        position = time_ps % self.bin_width_ps
        tolerance = 2 * math.ulp(time_ps)

        if position <= tolerance or self.bin_width_ps - position <= tolerance:
            position = 0.0

        return position <= self.setup_ps or self.bin_width_ps - position <= self.hold_ps

    def analytical_aperture_probability(self):
        return min(1.0, (self.setup_ps + self.hold_ps) / self.bin_width_ps)

    # Sampling offset represents common event-path timing displacement.
    def capture(self, event_time_ps, offset_ps=0.0):
        self._validate_time(event_time_ps)

        if not math.isfinite(offset_ps):
            raise ValueError("Sampling offset must be finite")

        sample_time = event_time_ps + offset_ps
        self._validate_time(sample_time)
        expected = self.bank.snapshot_at("START", event_time_ps)
        captured = self.bank.snapshot_at("START", sample_time)
        error = self.ro.transition_count(sample_time) - self.ro.transition_count(event_time_ps)

        return SamplingResult(float(event_time_ps), sample_time, expected.coarse_binary, expected.fine_phase, captured.coarse_binary, captured.coarse_gray, captured.fine_phase, captured.fine_pattern, error, error * self.bin_width_ps, self.aperture_risk(sample_time))

    def analytical_displacement_probability(self, offset_ps):
        if not math.isfinite(offset_ps):
            raise ValueError("Sampling offset must be finite")

        return min(1.0, abs(offset_ps) / self.bin_width_ps)

    def analytical_bias_ps(self, offset_ps):
        if not math.isfinite(offset_ps):
            raise ValueError("Sampling offset must be finite")

        return float(offset_ps)

    def analytical_rms_ps(self, offset_ps):
        if not math.isfinite(offset_ps):
            raise ValueError("Sampling offset must be finite")

        position = abs(offset_ps) / self.bin_width_ps
        lower = math.floor(position)
        fraction = position - lower

        return self.bin_width_ps * math.sqrt((1 - fraction) * lower ** 2 + fraction * (lower + 1) ** 2)

    # Independent uniform event phases; deterministic START and STOP offsets.
    def analytical_interval_bias_ps(self, start_offset_ps, stop_offset_ps):
        return self.analytical_bias_ps(stop_offset_ps) - self.analytical_bias_ps(start_offset_ps)

    def analytical_interval_rms_ps(self, start_offset_ps, stop_offset_ps):
        start_variance = max(0.0, self.analytical_rms_ps(start_offset_ps) ** 2 - start_offset_ps ** 2)
        stop_variance = max(0.0, self.analytical_rms_ps(stop_offset_ps) ** 2 - stop_offset_ps ** 2)
        bias = self.analytical_interval_bias_ps(start_offset_ps, stop_offset_ps)

        return math.sqrt(start_variance + stop_variance + bias ** 2)

    def interval_error_ps(self, start_time_ps, stop_time_ps, start_offset_ps=0.0, stop_offset_ps=0.0):
        if stop_time_ps < start_time_ps:
            raise ValueError("STOP must not precede START")

        start = self.capture(start_time_ps, start_offset_ps)
        stop = self.capture(stop_time_ps, stop_offset_ps)

        return stop.error_ps - start.error_ps
