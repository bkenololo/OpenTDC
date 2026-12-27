"""4.2 - DFF and latch-based capture element comparison."""
import math
from dataclasses import dataclass
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_bank import SharedCaptureBank

@dataclass(frozen=True)
class ElementCaptureResult:
    event_time_ps: float
    sample_time_ps: float
    output_ready_ps: float
    expected_phase: int
    captured_phase: int
    expected_coarse: int
    captured_coarse: int
    phase_error_bins: int
    timestamp_error_bins: int
    timestamp_error_ps: float
    aperture_risk: bool

    @property
    def correct(self):
        return self.timestamp_error_bins == 0

class CaptureElement:
    def __init__(self, ro=None, setup_ps=10.0, hold_ps=5.0, propagation_ps=30.0):
        for value in (setup_ps, hold_ps, propagation_ps):
            if not math.isfinite(value) or value < 0:
                raise ValueError("Timing parameters must be finite and nonnegative")

        self.ro = FreeRunningRO() if ro is None else ro
        self.bank = SharedCaptureBank(self.ro, busy_time_ps=0)
        self.setup_ps = float(setup_ps)
        self.hold_ps = float(hold_ps)
        self.propagation_ps = float(propagation_ps)

    def _validate_time(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Event time must be finite and nonnegative")

    def sample_time_ps(self, event_time_ps):
        raise NotImplementedError

    def acquisition_latency_ps(self):
        return self.sample_time_ps(0) + self.propagation_ps

    def aperture_width_ps(self):
        return self.setup_ps + self.hold_ps

    # Flag transitions inside the setup-hold window without predicting metastability.
    def aperture_risk(self, sample_time_ps):
        self._validate_time(sample_time_ps)
        delay = self.ro.period_ps() / self.ro.num_phases
        position = sample_time_ps % delay
        tolerance = 2 * math.ulp(sample_time_ps)

        if position <= tolerance or delay - position <= tolerance:
            position = 0.0

        previous_distance = position
        next_distance = delay - position

        return previous_distance <= self.setup_ps or next_distance <= self.hold_ps

    def analytical_aperture_risk(self):
        delay = self.ro.period_ps() / self.ro.num_phases
        return min(1.0, self.aperture_width_ps() / delay)

    def capture(self, event_time_ps):
        self._validate_time(event_time_ps)
        sample_time = self.sample_time_ps(event_time_ps)
        expected = self.bank.snapshot_at("START", event_time_ps)
        captured = self.bank.snapshot_at("START", sample_time)

        phases = self.ro.num_phases
        phase_error = (captured.fine_phase - expected.fine_phase + phases // 2) % phases - phases // 2
        timestamp_error = self.ro.transition_count(sample_time) - self.ro.transition_count(event_time_ps)
        delay = self.ro.period_ps() / phases

        return ElementCaptureResult(
            float(event_time_ps), sample_time, sample_time + self.propagation_ps,
            expected.fine_phase, captured.fine_phase,
            expected.coarse_binary, captured.coarse_binary,
            phase_error, timestamp_error, timestamp_error * delay,
            self.aperture_risk(sample_time),
        )

    def timing_margin_ps(self, spacing_ps):
        self._validate_time(spacing_ps)
        return spacing_ps - self.acquisition_latency_ps()

    def spacing_pass(self, spacing_ps):
        return self.timing_margin_ps(spacing_ps) >= 0

class DFFCapture(CaptureElement):
    def sample_time_ps(self, event_time_ps):
        self._validate_time(event_time_ps)
        return float(event_time_ps)

class LatchCapture(CaptureElement):
    def __init__(self, ro=None, setup_ps=5.0, hold_ps=5.0, propagation_ps=20.0, transparency_ps=50.0):
        super().__init__(ro, setup_ps, hold_ps, propagation_ps)

        if not math.isfinite(transparency_ps) or transparency_ps < 0:
            raise ValueError("Transparency duration must be finite and nonnegative")

        self.transparency_ps = float(transparency_ps)

    # Event opens the latch; the closing edge determines the retained state.
    def sample_time_ps(self, event_time_ps):
        self._validate_time(event_time_ps)
        return event_time_ps + self.transparency_ps

    def analytical_overwrite_probability(self):
        delay = self.ro.period_ps() / self.ro.num_phases
        return min(1.0, self.transparency_ps / delay)

    def analytical_timestamp_bias_ps(self):
        return self.transparency_ps

    def analytical_timestamp_rms_ps(self):
        delay = self.ro.period_ps() / self.ro.num_phases
        position = self.transparency_ps / delay
        lower = math.floor(position)
        fraction = position - lower
        return delay * math.sqrt((1 - fraction) * lower ** 2 + fraction * (lower + 1) ** 2)
