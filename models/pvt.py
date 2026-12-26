"""Shared PVT conditions for OpenTDC behavioral models."""
from dataclasses import dataclass
from models.config import RO_STAGE_DELAY_PS

@dataclass(frozen=True)
class PVTCase:
    """Operating condition with relative RO timing variation."""
    name: str
    process: str
    voltage_v: float
    temperature_c: float
    scale: float
    # Apply PVT variation to the ideal stage delay.
    def stage_delay_ps(self) -> float:
        return RO_STAGE_DELAY_PS * self.scale

# Preliminary normalized RO_A timing factors from ken-dev.
# Source: analog/characterization/datasets/preliminary_v0.1/
# operating_points.csv
# Nominal model parameters remain specification-based.

PVT_CASES = (
    PVTCase("PVT01", "TT", 1.20, 27, 1.000000000),
    PVTCase("PVT02", "SS", 1.20, 27, 1.147685378),
    PVTCase("PVT03", "FF", 1.20, 27, 0.872257985),
    PVTCase("PVT04", "SF", 1.20, 27, 0.990092076),
    PVTCase("PVT05", "FS", 1.20, 27, 1.010286844),
    PVTCase("PVT06", "TT", 1.08, 27, 1.193358213),
    PVTCase("PVT07", "TT", 1.32, 27, 0.866624218),
    PVTCase("PVT08", "TT", 1.20, -20, 0.918757120),
    PVTCase("PVT09", "TT", 1.20, 85, 1.100636507),
    PVTCase("PVT10", "FF", 1.32, -20, 0.700450196),
    PVTCase("PVT11", "SS", 1.08, 85, 1.514599680),
)

NOMINAL_PVT = PVT_CASES[0]