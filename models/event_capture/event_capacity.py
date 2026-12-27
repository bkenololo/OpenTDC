"""4.5 - Single-hit and buffered multi-hit event capacity."""
import math
from collections import deque
from dataclasses import dataclass

@dataclass(frozen=True)
class Measurement:
    start_ps: float
    stop_ps: float

    @property
    def interval_ps(self):
        return self.stop_ps - self.start_ps

class EventCapacity:
    def __init__(self, depth=1, recovery_ps=80.0, service_ps=1_000_000.0, output_bits=24):
        if type(depth) is not int or depth < 1:
            raise ValueError("Depth must be a positive integer")

        if type(output_bits) is not int or output_bits < 1:
            raise ValueError("Output width must be a positive integer")

        if not math.isfinite(recovery_ps) or recovery_ps < 0:
            raise ValueError("Invalid recovery time")

        if not math.isfinite(service_ps) or service_ps <= 0:
            raise ValueError("Invalid service time")

        self.depth = depth
        self.recovery_ps = float(recovery_ps)
        self.service_ps = float(service_ps)
        self.output_bits = output_bits
        self.reset()

    def reset(self):
        self.queue = deque()
        self.active_start = None
        self.pending = None
        self.ready_at = 0.0
        self.last_time = 0.0
        self.next_readout = math.inf
        self.accepted_starts = 0
        self.completed = 0
        self.delivered = 0
        self.capacity_rejections = 0
        self.busy_rejections = 0
        self.sequence_rejections = 0
        self.peak_occupancy = 0

    def occupancy(self):
        return len(self.queue) + int(self.active_start is not None or self.pending is not None)

    def storage_bits(self):
        return self.depth * self.output_bits

    def additional_storage_bits(self):
        return (self.depth - 1) * self.output_bits

    def maximum_readout_rate_hz(self):
        return 1e12 / self.service_ps

    # Completed measurements enter the queue after STOP recovery.
    def advance(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < self.last_time:
            raise ValueError("Time must be finite and nondecreasing")

        delivered = []

        while True:
            completion = self.ready_at if self.pending is not None else math.inf
            next_time = min(completion, self.next_readout)

            if next_time > time_ps:
                break

            if self.next_readout <= completion:
                delivered.append(self.queue.popleft())
                self.delivered += 1
                self.next_readout = next_time + self.service_ps if self.queue else math.inf
            else:
                was_empty = not self.queue
                self.queue.append(self.pending)
                self.pending = None
                self.completed += 1

                if was_empty:
                    self.next_readout = next_time + self.service_ps

        self.last_time = float(time_ps)
        return delivered

    # Reserve storage at START to prevent losing an accepted pair.
    def capture(self, event, time_ps):
        if event not in ("START", "STOP"):
            raise ValueError("Invalid event")

        self.advance(time_ps)

        if time_ps < self.ready_at:
            self.busy_rejections += 1
            return "busy"

        if event == "START":
            if self.active_start is not None:
                self.sequence_rejections += 1
                return "invalid_sequence"

            if self.occupancy() >= self.depth:
                self.capacity_rejections += 1
                return "full"

            self.active_start = float(time_ps)
            self.accepted_starts += 1
            self.ready_at = time_ps + self.recovery_ps
            self.peak_occupancy = max(self.peak_occupancy, self.occupancy())
            return "accepted"

        if self.active_start is None:
            self.sequence_rejections += 1
            return "invalid_sequence"

        self.pending = Measurement(self.active_start, float(time_ps))
        self.active_start = None
        self.ready_at = time_ps + self.recovery_ps
        self.advance(time_ps)
        return "accepted"

    def drain(self):
        if self.active_start is not None:
            raise RuntimeError("Incomplete measurement")

        delivered = []

        while self.pending is not None or self.queue:
            completion = self.ready_at if self.pending is not None else math.inf
            delivered.extend(self.advance(min(completion, self.next_readout)))

        return delivered

class SingleHitCapture(EventCapacity):
    def __init__(self, recovery_ps=80.0, service_ps=1_000_000.0, output_bits=24):
        super().__init__(1, recovery_ps, service_ps, output_bits)

class MultiHitCapture(EventCapacity):
    def __init__(self, depth=4, recovery_ps=80.0, service_ps=1_000_000.0, output_bits=24):
        if type(depth) is not int or depth < 2:
            raise ValueError("Multi-hit depth must be at least two")

        super().__init__(depth, recovery_ps, service_ps, output_bits)
