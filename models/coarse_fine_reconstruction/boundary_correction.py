"""5.1 - Coarse-fine boundary correction architectures."""
import math
from dataclasses import dataclass
from itertools import product
from models.config import RO_STAGES, RO_STAGE_DELAY_PS, COARSE_COUNTER_BITS
from models.coarse_counter.counter_encoding import GrayCounter

@dataclass(frozen=True)
class BoundarySnapshot:
    phase: int
    primary_gray: int
    secondary_gray: int
    redundant_gray: int

@dataclass(frozen=True)
class CorrectionResult:
    status: str
    coarse: int | None
    candidates: tuple

    @property
    def accepted(self):
        return self.status == "accepted"

class BoundaryCorrection:
    ARCHITECTURES = ("phase_based", "dual_edge", "redundant")

    def __init__(self, stage_delay_ps=RO_STAGE_DELAY_PS, stages=RO_STAGES, bits=COARSE_COUNTER_BITS, update_delay_ps=80.0, uncertainty_ps=10.0):
        if type(stages) is not int or stages < 3 or stages % 2 == 0:
            raise ValueError("Invalid stage count")
        if type(bits) is not int or bits < 1:
            raise ValueError("Invalid counter width")
        if not math.isfinite(stage_delay_ps) or stage_delay_ps <= 0:
            raise ValueError("Invalid stage delay")
        if not math.isfinite(update_delay_ps) or update_delay_ps < 0:
            raise ValueError("Invalid update delay")
        if not math.isfinite(uncertainty_ps) or uncertainty_ps < 0:
            raise ValueError("Invalid timing uncertainty")

        self.stages = stages
        self.bits = bits
        self.modulus = 2 ** bits
        self.num_phases = 2 * stages
        self.bin_width_ps = float(stage_delay_ps)
        self.period_ps = self.num_phases * self.bin_width_ps
        self.update_delay_ps = float(update_delay_ps)
        self.uncertainty_ps = float(uncertainty_ps)
        self.delay_min_ps = max(0.0, update_delay_ps - uncertainty_ps)
        self.delay_max_ps = update_delay_ps + uncertainty_ps

        if self.delay_max_ps >= self.period_ps:
            raise ValueError("Update delay must be shorter than one RO period")

        self.counter = GrayCounter(bits)
        self.offsets = (0.0, self.period_ps / 2, self.period_ps / 3)
        self._candidate_offsets = self._build_candidate_offsets()

    def _floor(self, value):
        nearest = round(value)
        return nearest if abs(value - nearest) <= 2 * math.ulp(value) else math.floor(value)

    # Independent ground truth for verification.
    def ideal_state(self, time_ps):
        if not math.isfinite(time_ps) or time_ps < 0:
            raise ValueError("Invalid event time")

        transitions = self._floor(time_ps / self.bin_width_ps)
        coarse, phase = divmod(transitions, self.num_phases)
        return coarse % self.modulus, phase

    # Generate delayed coarse observations with optional injected faults.
    def snapshot(self, time_ps, delays_ps=None, faults=(0, 0, 0)):
        _, phase = self.ideal_state(time_ps)
        delays = (self.update_delay_ps,) * 3 if delays_ps is None else tuple(delays_ps)

        if len(delays) != 3 or any(not math.isfinite(d) or d < 0 or d >= self.period_ps for d in delays):
            raise ValueError("Invalid capture delays")
        if len(faults) != 3 or any(type(f) is not int for f in faults):
            raise ValueError("Invalid counter faults")

        counts = [self._floor((time_ps - offset - delay) / self.period_ps) for offset, delay in zip(self.offsets, delays)]
        words = [self.counter.binary_to_gray((count + fault) % self.modulus) for count, fault in zip(counts, faults)]
        return BoundarySnapshot(phase, *words)

    # Precompute possible counter offsets for each quantized fine bin.
    def _build_candidate_offsets(self):
        table = {}

        for phase in range(self.num_phases):
            low = phase * self.bin_width_ps
            high = (phase + 1) * self.bin_width_ps

            for path, offset in enumerate(self.offsets):
                minimum = self._floor((low - offset - self.delay_max_ps) / self.period_ps)
                upper = (high - offset - self.delay_min_ps) / self.period_ps
                nearest = round(upper)

                if abs(upper - nearest) <= 2 * math.ulp(upper):
                    upper = float(nearest)

                maximum = math.ceil(upper) - 1
                table[phase, path] = tuple(range(minimum, maximum + 1))

        return table

    def candidates(self, phase, gray_word, path=0):
        if type(phase) is not int or not 0 <= phase < self.num_phases:
            raise ValueError("Invalid fine phase")
        if path not in (0, 1, 2):
            raise ValueError("Invalid counter path")

        raw = self.counter.gray_to_binary(gray_word)
        return {(raw - offset) % self.modulus for offset in self._candidate_offsets[phase, path]}

    # Resolve the coarse count without access to the true event time.
    def correct(self, snapshot, architecture="phase_based"):
        if architecture not in self.ARCHITECTURES:
            raise ValueError("Invalid architecture")

        candidates = self.candidates(snapshot.phase, snapshot.primary_gray, 0)

        if architecture in ("dual_edge", "redundant"):
            candidates &= self.candidates(snapshot.phase, snapshot.secondary_gray, 1)

        if architecture == "redundant":
            candidates &= self.candidates(snapshot.phase, snapshot.redundant_gray, 2)

        ordered = tuple(sorted(candidates))

        if not ordered:
            return CorrectionResult("inconsistent", None, ordered)
        if len(ordered) > 1:
            return CorrectionResult("ambiguous", None, ordered)

        return CorrectionResult("accepted", ordered[0], ordered)

    def coarse_error_cycles(self, estimated, expected):
        return (estimated - expected + self.modulus // 2) % self.modulus - self.modulus // 2

    def timestamp_error_ps(self, estimated, expected):
        return self.coarse_error_cycles(estimated, expected) * self.period_ps

    def raw_coarse(self, snapshot):
        return self.counter.gray_to_binary(snapshot.primary_gray)

    def ambiguous_phases(self, architecture):
        if architecture not in self.ARCHITECTURES:
            raise ValueError("Invalid architecture")

        paths = {"phase_based": 1, "dual_edge": 2, "redundant": 3}[architecture]
        return tuple(phase for phase in range(self.num_phases) if all(len(self._candidate_offsets[phase, path]) > 1 for path in range(paths)))

    def storage_bits(self, architecture):
        paths = {"phase_based": 1, "dual_edge": 2, "redundant": 3}

        if architecture not in paths:
            raise ValueError("Invalid architecture")

        return paths[architecture] * self.bits

    def bounded_delay_cases(self):
        values = sorted({self.delay_min_ps, self.update_delay_ps, self.delay_max_ps})
        return tuple(product(values, repeat=3))
