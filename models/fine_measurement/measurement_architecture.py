"""3.1 - Fine measurement architecture and interpolation reference model."""
import math
import numpy as np
from models.config import TARGET_RESOLUTION_PS, TARGET_PRECISION_PS, RANDOM_SEED
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.edge_utilization import EdgeUtilization

class FineMeasurement:
    def __init__(self, ro: FreeRunningRO, interpolation_factor: int = 1, mismatch_cv: float = 0.0, jitter_ps: float = 0.0, seed: int = RANDOM_SEED):
        if type(interpolation_factor) is not int or interpolation_factor < 1:
            raise ValueError("Interpolation factor must be a positive integer")
        if not math.isfinite(mismatch_cv) or mismatch_cv < 0:
            raise ValueError("Mismatch CV must be finite and nonnegative")
        if not math.isfinite(jitter_ps) or jitter_ps < 0:
            raise ValueError("Jitter must be finite and nonnegative")

        self.ro = ro
        self.baseline = EdgeUtilization(ro, mode="dual")
        self.interpolation_factor = interpolation_factor
        self.mismatch_cv = mismatch_cv
        self.jitter_ps = jitter_ps
        self.period_ps = ro.period_ps()
        self.base_bins = self.baseline.num_bins()
        self.num_bins = self.base_bins * interpolation_factor

        self.bin_widths = self._generate_bin_widths(seed)
        self.bin_boundaries = np.concatenate(([0.0], np.cumsum(self.bin_widths)))
        self.bin_boundaries[-1] = self.period_ps
        if not np.all(np.diff(self.bin_boundaries) > 0):
            raise ValueError("Bin boundaries must be strictly increasing")
        self.bin_widths = np.diff(self.bin_boundaries)
        self.bin_centers = (self.bin_boundaries[:-1] + self.bin_boundaries[1:]) / 2

    # Generate positive bin widths while preserving the RO period.
    def _generate_bin_widths(self, seed):
        if self.mismatch_cv == 0:
            return np.full(self.num_bins, self.mean_bin_width_ps())

        rng = np.random.default_rng(seed)
        sigma = math.sqrt(math.log1p(self.mismatch_cv ** 2))
        weights = rng.lognormal(mean=-sigma ** 2 / 2, sigma=sigma, size=self.num_bins)
        return self.period_ps * weights / weights.sum()

    def _validate_phase(self, phase_ps):
        if not math.isfinite(phase_ps) or not 0 <= phase_ps < self.period_ps:
            raise ValueError("Phase must be within one RO period")

    def _validate_code(self, code):
        if type(code) is not int or not 0 <= code < self.num_bins:
            raise ValueError("Fine code is outside the valid range")

    def architecture_name(self):
        return "RO Phase Sampling" if self.interpolation_factor == 1 else "Additional Interpolation"

    def mean_bin_width_ps(self):
        return self.period_ps / self.num_bins

    def minimum_bin_width_ps(self):
        return float(self.bin_widths.min())

    def maximum_bin_width_ps(self):
        return float(self.bin_widths.max())

    def actual_mismatch_cv(self):
        return float(self.bin_widths.std() / self.mean_bin_width_ps())

    # Locate the physical bin containing the event phase.
    def fine_code(self, phase_ps):
        self._validate_phase(phase_ps)

        if self.mismatch_cv == 0:
            position = phase_ps / self.mean_bin_width_ps()
            nearest = round(position)
            if abs(position - nearest) <= 2 * math.ulp(position):
                position = nearest
            return min(math.floor(position), self.num_bins - 1)

        return int(np.searchsorted(self.bin_boundaries, phase_ps, side="right") - 1)

    def reconstruct_phase_ps(self, code, calibrated=True):
        self._validate_code(code)
        if calibrated and self.mismatch_cv != 0:
            return float(self.bin_centers[code])
        return (code + 0.5) * self.mean_bin_width_ps()

    def quantized_phase_ps(self, phase_ps, calibrated=True):
        return self.reconstruct_phase_ps(self.fine_code(phase_ps), calibrated)

    def quantization_error_ps(self, phase_ps, calibrated=True):
        return self.quantized_phase_ps(phase_ps, calibrated) - phase_ps

    # Analytical error moments for uniformly distributed event phases.
    def event_error_bias_ps(self, calibrated=True):
        if calibrated or self.mismatch_cv == 0:
            return 0.0

        uniform_centers = (np.arange(self.num_bins) + 0.5) * self.mean_bin_width_ps()
        offsets = uniform_centers - self.bin_centers
        probabilities = self.bin_widths / self.period_ps
        return float(np.sum(probabilities * offsets))

    def event_quantization_rms_ps(self, calibrated=True):
        if self.mismatch_cv == 0:
            return self.mean_bin_width_ps() / math.sqrt(12)

        probabilities = self.bin_widths / self.period_ps
        variance_within_bins = self.bin_widths ** 2 / 12

        if calibrated:
            return math.sqrt(float(np.sum(probabilities * variance_within_bins)))

        uniform_centers = (np.arange(self.num_bins) + 0.5) * self.mean_bin_width_ps()
        offsets = uniform_centers - self.bin_centers
        return math.sqrt(float(np.sum(probabilities * (variance_within_bins + offsets ** 2))))

    def event_quantization_std_ps(self, calibrated=True):
        rms = self.event_quantization_rms_ps(calibrated)
        bias = self.event_error_bias_ps(calibrated)
        return math.sqrt(max(0.0, rms ** 2 - bias ** 2))

    # Assumes identical START and STOP distributions with independent phases.
    def interval_quantization_rms_ps(self, calibrated=True):
        if self.mismatch_cv == 0:
            return self.mean_bin_width_ps() / math.sqrt(6)
        return math.sqrt(2) * self.event_quantization_std_ps(calibrated)

    def event_total_rms_ps(self, calibrated=True):
        return math.hypot(self.event_quantization_rms_ps(calibrated), self.jitter_ps)

    def interval_total_rms_ps(self, calibrated=True):
        return math.hypot(self.interval_quantization_rms_ps(calibrated), math.sqrt(2) * self.jitter_ps)

    def maximum_event_error_ps(self, calibrated=True):
        if self.mismatch_cv == 0:
            return self.mean_bin_width_ps() / 2
        if calibrated:
            return self.maximum_bin_width_ps() / 2

        uniform_centers = (np.arange(self.num_bins) + 0.5) * self.mean_bin_width_ps()
        left_errors = np.abs(uniform_centers - self.bin_boundaries[:-1])
        right_errors = np.abs(uniform_centers - self.bin_boundaries[1:])
        return float(max(left_errors.max(), right_errors.max()))

    # Generate independent additive timing errors for Monte Carlo experiments.
    def sample_event_error_ps(self, phase_ps, rng, calibrated=True):
        quantization_error = self.quantization_error_ps(phase_ps, calibrated)
        return quantization_error + float(rng.normal(0.0, self.jitter_ps))

    def sample_interval_error_ps(self, start_phase_ps, stop_phase_ps, rng, calibrated=True):
        start_error = self.sample_event_error_ps(start_phase_ps, rng, calibrated)
        stop_error = self.sample_event_error_ps(stop_phase_ps, rng, calibrated)
        return stop_error - start_error

    def resolution_pass(self):
        return self.mean_bin_width_ps() <= TARGET_RESOLUTION_PS

    def precision_pass(self, calibrated=True):
        return self.interval_total_rms_ps(calibrated) <= TARGET_PRECISION_PS

    def specification_pass(self, calibrated=True):
        return self.resolution_pass() and self.precision_pass(calibrated)

    def maximum_tolerable_jitter_ps(self, calibrated=True):
        remaining_variance = TARGET_PRECISION_PS ** 2 - self.interval_quantization_rms_ps(calibrated) ** 2
        if remaining_variance < 0:
            return None
        return math.sqrt(remaining_variance / 2)

    # Ideal uniform-bin requirements without additional timing uncertainty.
    def minimum_resolution_factor(self):
        return max(1, math.ceil(self.period_ps / (self.base_bins * TARGET_RESOLUTION_PS)))

    def minimum_precision_factor(self):
        return max(1, math.ceil(self.period_ps / (self.base_bins * math.sqrt(6) * TARGET_PRECISION_PS)))

    def minimum_required_factor(self):
        return max(self.minimum_resolution_factor(), self.minimum_precision_factor())

    def fine_code_bits(self):
        return (self.num_bins - 1).bit_length()

    def additional_bins(self):
        return self.num_bins - self.base_bins

    def resolution_improvement_factor(self):
        return self.baseline.bin_width_ps() / self.mean_bin_width_ps()
