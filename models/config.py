"""Shared specifications and baseline assumptions for OpenTDC."""

# Target specifications
TARGET_RESOLUTION_PS = 50.0
TARGET_PRECISION_PS = 30.0
TARGET_RANGE_PS = 1_000_000.0

# Ring oscillator baseline assumptions
RO_STAGES = 9
RO_STAGE_DELAY_PS = 50.0

# Derived nominal parameters
RO_NOMINAL_PERIOD_PS = 2 * RO_STAGES * RO_STAGE_DELAY_PS
RO_NOMINAL_FREQUENCY_HZ = 1e12 / RO_NOMINAL_PERIOD_PS

#coarse counter
COARSE_COUNTER_BITS = 12
COARSE_COUNTER_MODULUS = 2 ** COARSE_COUNTER_BITS

# Preliminary RO timing sensitivity sweep
PVT_SCALE_MIN = 0.70
PVT_SCALE_MAX = 1.52
PVT_SCALE_STEP = 0.01

# Reproducibility
RANDOM_SEED = 42