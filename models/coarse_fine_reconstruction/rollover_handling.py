"""5.3 - Modular counter rollover reference model."""
import math
from dataclasses import dataclass
from models.config import RO_STAGES, RO_STAGE_DELAY_PS, COARSE_COUNTER_BITS
from models.coarse_counter.counter_encoding import GrayCounter

@dataclass(frozen=True)
class RolloverResult:
    start_bin: int
    stop_bin: int
    interval_bins: int
    interval_ps: float
    wrapped: bool

class RolloverHandling:
    def __init__(self, bits=COARSE_COUNTER_BITS, stages=RO_STAGES, stage_delay_ps=RO_STAGE_DELAY_PS):
        if type(bits) is not int or bits < 1:
            raise ValueError("Invalid counter width")
        if type(stages) is not int or stages < 3 or stages % 2 == 0:
            raise ValueError("Invalid stage count")
        if not math.isfinite(stage_delay_ps) or stage_delay_ps <= 0:
            raise ValueError("Invalid stage delay")

        self.bits = bits
        self.stages = stages
        self.num_phases = 2 * stages
        self.bin_width_ps = float(stage_delay_ps)
        self.period_ps = self.num_phases * self.bin_width_ps
        self.counter_modulus = 2 ** bits
        self.timestamp_modulus_bins = self.counter_modulus * self.num_phases
        self.timestamp_modulus_ps = self.timestamp_modulus_bins * self.bin_width_ps
        self.counter = GrayCounter(bits)

    def _validate_state(self, coarse, phase):
        if type(coarse) is not int or not 0 <= coarse < self.counter_modulus:
            raise ValueError("Invalid coarse count")
        if type(phase) is not int or not 0 <= phase < self.num_phases:
            raise ValueError("Invalid fine phase")

    def _validate_bin(self, timestamp_bin):
        if type(timestamp_bin) is not int or not 0 <= timestamp_bin < self.timestamp_modulus_bins:
            raise ValueError("Invalid timestamp bin")

    # Reconstruct the complete timestamp before modular subtraction.
    def timestamp_bin(self, coarse, phase):
        self._validate_state(coarse, phase)
        return coarse * self.num_phases + phase

    def decode_timestamp_bin(self, timestamp_bin):
        self._validate_bin(timestamp_bin)
        return divmod(timestamp_bin, self.num_phases)

    def modular_coarse_difference(self, start_coarse, stop_coarse):
        self._validate_state(start_coarse, 0)
        self._validate_state(stop_coarse, 0)
        return (stop_coarse - start_coarse) % self.counter_modulus

    def modular_bin_difference(self, start_bin, stop_bin):
        self._validate_bin(start_bin)
        self._validate_bin(stop_bin)
        return (stop_bin - start_bin) % self.timestamp_modulus_bins

    def measure(self, start_coarse, start_phase, stop_coarse, stop_phase):
        start = self.timestamp_bin(start_coarse, start_phase)
        stop = self.timestamp_bin(stop_coarse, stop_phase)
        interval = self.modular_bin_difference(start, stop)
        return RolloverResult(start, stop, interval, interval * self.bin_width_ps, stop < start)

    def measure_gray(self, start_gray, start_phase, stop_gray, stop_phase):
        start = self.counter.gray_to_binary(start_gray)
        stop = self.counter.gray_to_binary(stop_gray)
        return self.measure(start, start_phase, stop, stop_phase)

    # Generate ideal wrapped states from unwrapped transition indices.
    def encode_transition(self, transition):
        if type(transition) is not int or transition < 0:
            raise ValueError("Invalid transition index")
        return divmod(transition % self.timestamp_modulus_bins, self.num_phases)

    def encode_event(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Invalid event time")

        position = time_ps / self.bin_width_ps
        nearest = round(position)
        transition = nearest if abs(position - nearest) <= 2 * math.ulp(position) else math.floor(position)
        return self.encode_transition(transition)

    def interval_is_unambiguous(self, interval_ps):
        if not math.isfinite(interval_ps) or interval_ps < 0:
            raise ValueError("Invalid interval")
        return interval_ps < self.timestamp_modulus_ps

    def measure_transitions(self, start_transition, stop_transition):
        start = self.encode_transition(start_transition)
        stop = self.encode_transition(stop_transition)
        difference = stop_transition - start_transition

        if not 0 <= difference < self.timestamp_modulus_bins:
            raise ValueError("Interval outside unambiguous bin range")

        return self.measure(*start, *stop)

    def measure_events(self, start_ps, stop_ps):
        start = self.encode_event(start_ps)
        stop = self.encode_event(stop_ps)

        if not self.interval_is_unambiguous(stop_ps - start_ps):
            raise ValueError("Interval outside unambiguous time range")

        # A sub-modulus physical interval can still span a full modulus
        # of quantized transitions near the upper range boundary.
        start_position = start_ps / self.bin_width_ps
        stop_position = stop_ps / self.bin_width_ps

        def transition(position):
            nearest = round(position)
            return nearest if abs(position - nearest) <= 2 * math.ulp(position) else math.floor(position)

        if transition(stop_position) - transition(start_position) >= self.timestamp_modulus_bins:
            raise ValueError("Quantized interval aliases at rollover")

        return self.measure(*start, *stop)

    def maximum_representable_interval_ps(self):
        return (self.timestamp_modulus_bins - 1) * self.bin_width_ps

    def guaranteed_range_ps(self):
        return self.maximum_representable_interval_ps()

    def range_pass(self, target_ps=1000000.0):
        if not math.isfinite(target_ps) or target_ps < 0:
            raise ValueError("Invalid range target")
        return target_ps <= self.guaranteed_range_ps()

    def range_headroom_ps(self, target_ps=1000000.0):
        return self.guaranteed_range_ps() - target_ps

    def minimum_timestamp_bin_bits(self):
        return (self.timestamp_modulus_bins - 1).bit_length()

    def minimum_required_counter_bits(self, target_ps=1000000.0):
        if not math.isfinite(target_ps) or target_ps < 0:
            raise ValueError("Invalid range target")

        bits = 1
        while (2 ** bits * self.num_phases - 1) * self.bin_width_ps < target_ps:
            bits += 1
        return bits
