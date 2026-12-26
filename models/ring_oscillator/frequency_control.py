"""1.2 - PLL-free ring oscillator frequency control model."""
import math
from models.config import RO_NOMINAL_PERIOD_PS
from models.ring_oscillator.operating_mode import FreeRunningRO

class PLLFreeRO:
    """Evaluate systematic timebase errors in a PLL-free RO."""
    def __init__(
        self,
        ro: FreeRunningRO,
        nominal_period_ps: float = RO_NOMINAL_PERIOD_PS,
    ):
        if not math.isfinite(nominal_period_ps) or nominal_period_ps <= 0:
            raise ValueError("Nominal period must be finite and positive")
        self.ro = ro
        self.nominal_period_ps = nominal_period_ps

    def frequency_error_pct(self) -> float:
        nominal_frequency = 1e12 / self.nominal_period_ps
        return (
            self.ro.frequency_hz() / nominal_frequency - 1
        ) * 100

    def equivalent_cycles(self, interval_ps: float) -> float:
        if not math.isfinite(interval_ps) or interval_ps < 0:
            raise ValueError("Interval must be finite and non-negative")
        # Continuous cycle count excludes quantization effects.
        return interval_ps / self.ro.period_ps()

    def uncalibrated_interval_ps(self, interval_ps: float) -> float:
        cycles = self.equivalent_cycles(interval_ps)
        return cycles * self.nominal_period_ps

    def timebase_error_ps(self, interval_ps: float) -> float:
        return self.uncalibrated_interval_ps(interval_ps) - interval_ps

    def corrected_interval_ps(
        self,
        interval_ps: float,
        estimated_period_ps: float,
    ) -> float:
        if not math.isfinite(estimated_period_ps) or estimated_period_ps <= 0:
            raise ValueError("Estimated period must be finite and positive")
        cycles = self.equivalent_cycles(interval_ps)
        return cycles * estimated_period_ps