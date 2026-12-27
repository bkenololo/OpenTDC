
"""4.1 - Shared event capture bank reference model."""
import math
from dataclasses import dataclass
from models.config import COARSE_COUNTER_BITS
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.coarse_counter.counter_encoding import GrayCounter
from models.fine_measurement.phase_decoder import PhaseDecoder

@dataclass(frozen=True)
class CaptureSnapshot:
    event: str
    time_ps: float
    coarse_binary: int
    coarse_gray: int
    fine_phase: int
    fine_pattern: tuple[int, ...]

@dataclass(frozen=True)
class CaptureResult:
    status: str
    snapshot: CaptureSnapshot | None

    @property
    def accepted(self):
        return self.status == "accepted"

class SharedCaptureBank:
    def __init__(self, ro=None, counter_bits=COARSE_COUNTER_BITS, busy_time_ps=80.0):
        if not math.isfinite(busy_time_ps) or busy_time_ps < 0:
            raise ValueError("Busy time must be finite and nonnegative")

        self.ro = FreeRunningRO() if ro is None else ro
        self.counter = GrayCounter(counter_bits)
        self.decoder = PhaseDecoder(self.ro.stages)
        self.busy_time_ps = float(busy_time_ps)
        self.ready_at_ps = 0.0
        self.last_event_ps = 0.0
        self.pending = None
        self.start_snapshot = None
        self.stop_snapshot = None
        self.state = "waiting_start"

    def _validate_time(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < self.last_event_ps:
            raise ValueError("Event time must be finite and nondecreasing")

    def raw_snapshot_bits(self):
        return self.counter.bits + self.ro.stages

    def is_busy(self, time_ps):
        self._validate_time(time_ps)
        return time_ps < self.ready_at_ps

    # Derive the continuous counter state from RO phase wraps.
    def snapshot_at(self, event, time_ps):
        if event not in ("START", "STOP"):
            raise ValueError("Invalid event type")
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Invalid snapshot time")

        transitions = self.ro.transition_count(time_ps)
        absolute_phase = self.ro.initial_phase + transitions
        cycles, phase = divmod(absolute_phase, self.ro.num_phases)
        coarse = self.counter.count_at(cycles)

        return CaptureSnapshot(event, float(time_ps), coarse, self.counter.binary_to_gray(coarse), phase, self.ro.tap_states(time_ps))

    # Transfer the pending capture into persistent storage.
    def advance(self, time_ps):
        self._validate_time(time_ps)
        self.last_event_ps = float(time_ps)

        if self.pending is not None and time_ps >= self.ready_at_ps:
            if self.pending.event == "START":
                self.start_snapshot = self.pending
                self.state = "waiting_stop"
            else:
                self.stop_snapshot = self.pending
                self.state = "complete"

            self.pending = None

    def capture(self, event, time_ps):
        if event not in ("START", "STOP"):
            raise ValueError("Invalid event type")

        self.advance(time_ps)

        if self.pending is not None:
            return CaptureResult("busy", None)

        expected = {"waiting_start": "START", "waiting_stop": "STOP"}.get(self.state)

        if event != expected:
            return CaptureResult("invalid_sequence", None)

        snapshot = self.snapshot_at(event, time_ps)
        self.pending = snapshot
        self.ready_at_ps = time_ps + self.busy_time_ps
        self.state = "capturing_start" if event == "START" else "capturing_stop"
        self.advance(time_ps)

        return CaptureResult("accepted", snapshot)

    def measurement_ready(self, time_ps):
        self.advance(time_ps)
        return self.state == "complete"

    # Consume the completed pair without resetting the timebase.
    def consume(self, time_ps):
        self.advance(time_ps)

        if self.state != "complete":
            return None

        pair = (self.start_snapshot, self.stop_snapshot)
        self.start_snapshot = None
        self.stop_snapshot = None
        self.state = "waiting_start"

        return pair

    def minimum_spacing_ps(self):
        return self.busy_time_ps

    def spacing_margin_ps(self, spacing_ps):
        if not math.isfinite(spacing_ps) or spacing_ps < 0:
            raise ValueError("Spacing must be finite and nonnegative")

        return spacing_ps - self.busy_time_ps

    def spacing_pass(self, spacing_ps):
        return self.spacing_margin_ps(spacing_ps) >= 0
