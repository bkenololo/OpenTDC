"""3.3 - Invalid phase pattern rejection and fault analysis."""
import math
from dataclasses import dataclass
from itertools import combinations
from models.config import RO_STAGES, RO_STAGE_DELAY_PS
from models.fine_measurement.phase_decoder import PhaseDecoder

@dataclass(frozen=True)
class FaultResult:
    true_phase: int
    fault_mask: int
    flipped_bits: int
    captured_word: int
    decoded_phase: int | None
    classification: str
    phase_error_bins: int | None
    phase_error_ps: float | None

    @property
    def accepted(self):
        return self.decoded_phase is not None

class InvalidPhaseHandling:
    def __init__(self, stages=RO_STAGES, bin_width_ps=RO_STAGE_DELAY_PS):
        self.decoder = PhaseDecoder(stages)
        if not math.isfinite(bin_width_ps) or bin_width_ps <= 0:
            raise ValueError("Bin width must be finite and positive")

        self.stages = stages
        self.num_phases = self.decoder.num_phases
        self.num_patterns = self.decoder.num_patterns
        self.bin_width_ps = float(bin_width_ps)

    def _validate_probability(self, probability):
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("Probability must be between zero and one")

    def _validate_fault_mask(self, mask):
        if type(mask) is not int or not 0 <= mask < self.num_patterns:
            raise ValueError("Fault mask is outside the valid range")

    def _validate_flip_count(self, count):
        if type(count) is not int or not 0 <= count <= self.stages:
            raise ValueError("Invalid number of bit flips")

    def cyclic_phase_error(self, true_phase, decoded_phase):
        self.decoder.encode(true_phase)
        self.decoder.encode(decoded_phase)
        return (decoded_phase - true_phase + self.stages) % self.num_phases - self.stages

    def fault_masks(self, flipped_bits):
        self._validate_flip_count(flipped_bits)
        return tuple(sum(1 << index for index in positions) for positions in combinations(range(self.stages), flipped_bits))

    # Reject invalid patterns without attempting correction.
    def inject_fault(self, true_phase, fault_mask):
        original_word = self.decoder.encode_word(true_phase)
        self._validate_fault_mask(fault_mask)
        captured_word = original_word ^ fault_mask
        decoded = self.decoder.decode_word(captured_word)

        if decoded is None:
            classification = "rejected"
            error_bins = None
            error_ps = None
        else:
            error_bins = self.cyclic_phase_error(true_phase, decoded)
            error_ps = error_bins * self.bin_width_ps
            classification = "correct" if decoded == true_phase else "undetected"

        return FaultResult(true_phase, fault_mask, fault_mask.bit_count(), captured_word, decoded, classification, error_bins, error_ps)

    def exhaustive_faults(self):
        for phase in range(self.num_phases):
            for mask in range(self.num_patterns):
                yield self.inject_fault(phase, mask)

    def fault_counts(self, flipped_bits):
        masks = self.fault_masks(flipped_bits)
        counts = {"correct": 0, "rejected": 0, "undetected": 0}

        for phase in range(self.num_phases):
            for mask in masks:
                result = self.inject_fault(phase, mask)
                counts[result.classification] += 1

        return counts

    def detection_coverage(self, flipped_bits):
        counts = self.fault_counts(flipped_bits)
        corrupted = counts["rejected"] + counts["undetected"]
        return counts["rejected"] / corrupted if corrupted else None

    # Valid phases have two neighbors at each distance below N.
    def analytical_fault_counts(self, flipped_bits):
        self._validate_flip_count(flipped_bits)
        total = self.num_phases * math.comb(self.stages, flipped_bits)
        correct = self.num_phases if flipped_bits == 0 else 0
        neighbors = 0 if flipped_bits == 0 else 1 if flipped_bits == self.stages else 2
        undetected = self.num_phases * neighbors
        return {"correct": correct, "rejected": total - correct - undetected, "undetected": undetected}

    def event_probabilities(self, probability):
        self._validate_probability(probability)
        p = probability
        correct = (1 - p) ** self.stages
        undetected = math.fsum(2 * p ** k * (1 - p) ** (self.stages - k) for k in range(1, self.stages)) + p ** self.stages
        accepted = correct + undetected
        rejected = max(0.0, 1 - accepted)

        return {"correct": correct, "undetected": undetected, "rejected": rejected, "accepted": accepted}

    def conditional_detection_probability(self, probability):
        probabilities = self.event_probabilities(probability)
        corrupted = probabilities["rejected"] + probabilities["undetected"]
        return probabilities["rejected"] / corrupted if corrupted else None

    def accepted_error_probability(self, probability):
        probabilities = self.event_probabilities(probability)
        return probabilities["undetected"] / probabilities["accepted"]

    # START and STOP faults are assumed independent.
    def pair_probabilities(self, probability):
        event = self.event_probabilities(probability)
        correct = event["correct"] ** 2
        accepted = event["accepted"] ** 2
        corrupted_accepted = 2 * event["correct"] * event["undetected"] + event["undetected"] ** 2

        return {"correct": correct, "corrupted_accepted": corrupted_accepted, "rejected": max(0.0, 1 - accepted), "accepted": accepted}

    def accepted_phase_error_rms_ps(self, probability):
        self._validate_probability(probability)
        p = probability
        second_moment = math.fsum(2 * (k * self.bin_width_ps) ** 2 * p ** k * (1 - p) ** (self.stages - k) for k in range(1, self.stages))
        second_moment += (self.stages * self.bin_width_ps) ** 2 * p ** self.stages
        return math.sqrt(second_moment / self.event_probabilities(p)["accepted"])
