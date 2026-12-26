"""Unit tests for 1.2 - PLL-free frequency control."""
import math
import pytest
from models.config import RO_NOMINAL_PERIOD_PS
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.frequency_control import PLLFreeRO

@pytest.fixture
def nominal_model():
    return PLLFreeRO(FreeRunningRO())

@pytest.fixture(params=PVT_CASES, ids=lambda p: p.name)
def pvt_model(request):
    pvt = request.param
    ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
    return pvt, PLLFreeRO(ro)

# Nominal and controlled conditions
def test_nominal_frequency_error(nominal_model):
    assert nominal_model.frequency_error_pct() == pytest.approx(0)

def test_nominal_equivalent_cycles(nominal_model):
    assert nominal_model.equivalent_cycles(9000) == pytest.approx(10)

def test_nominal_interval(nominal_model):
    assert nominal_model.uncalibrated_interval_ps(10000) == pytest.approx(10000)

def test_nominal_timebase_error(nominal_model):
    assert nominal_model.timebase_error_ps(10000) == pytest.approx(0)

def test_zero_interval(nominal_model):
    assert nominal_model.equivalent_cycles(0) == 0
    assert nominal_model.uncalibrated_interval_ps(0) == 0
    assert nominal_model.timebase_error_ps(0) == 0
    assert nominal_model.corrected_interval_ps(0, 900) == 0

def test_slow_oscillator():
    model = PLLFreeRO(FreeRunningRO(stage_delay_ps=60))
    assert model.frequency_error_pct() == pytest.approx(-100 / 6)
    assert model.uncalibrated_interval_ps(10800) == pytest.approx(9000)
    assert model.timebase_error_ps(10800) == pytest.approx(-1800)

def test_fast_oscillator():
    model = PLLFreeRO(FreeRunningRO(stage_delay_ps=40))
    assert model.frequency_error_pct() == pytest.approx(25)
    assert model.uncalibrated_interval_ps(7200) == pytest.approx(9000)
    assert model.timebase_error_ps(7200) == pytest.approx(1800)

def test_custom_nominal_period():
    model = PLLFreeRO(
        FreeRunningRO(stage_delay_ps=60),
        nominal_period_ps=1080,
    )
    assert model.frequency_error_pct() == pytest.approx(0)
    assert model.timebase_error_ps(10800) == pytest.approx(0)

# PVT functional verification
def test_pvt_frequency_error(pvt_model):
    pvt, model = pvt_model
    expected = (1 / pvt.scale - 1) * 100
    assert model.frequency_error_pct() == pytest.approx(expected)

def test_pvt_equivalent_cycles(pvt_model):
    pvt, model = pvt_model
    interval_ps = 100000
    expected = interval_ps / (RO_NOMINAL_PERIOD_PS * pvt.scale)
    assert model.equivalent_cycles(interval_ps) == pytest.approx(expected)

def test_pvt_uncalibrated_interval(pvt_model):
    pvt, model = pvt_model
    interval_ps = 100000
    expected = interval_ps / pvt.scale
    assert model.uncalibrated_interval_ps(interval_ps) == pytest.approx(expected)

def test_pvt_timebase_error(pvt_model):
    pvt, model = pvt_model
    for interval_ps in (100, 1000, 10000, 100000, 1000000):
        expected = interval_ps * (1 / pvt.scale - 1)
        assert model.timebase_error_ps(interval_ps) == pytest.approx(
            expected, abs=1e-8
        )

def test_pvt_ideal_correction(pvt_model):
    pvt, model = pvt_model
    actual_period = RO_NOMINAL_PERIOD_PS * pvt.scale
    for interval_ps in (100, 1000, 10000, 100000, 1000000):
        corrected = model.corrected_interval_ps(
            interval_ps,
            actual_period,
        )
        assert corrected == pytest.approx(interval_ps)

def test_pvt_period_estimation_error(pvt_model):
    pvt, model = pvt_model
    interval_ps = 100000
    actual_period = RO_NOMINAL_PERIOD_PS * pvt.scale
    # Verify residual error for imperfect period estimation.
    for relative_error in (-0.01, -0.001, 0, 0.001, 0.01):
        estimated_period = actual_period * (1 + relative_error)
        corrected = model.corrected_interval_ps(
            interval_ps,
            estimated_period,
        )
        expected = interval_ps * (1 + relative_error)
        assert corrected == pytest.approx(expected)

# Invalid input handling
@pytest.mark.parametrize("period", [0, -900, math.inf, math.nan])
def test_invalid_nominal_period(period):
    with pytest.raises(ValueError):
        PLLFreeRO(FreeRunningRO(), nominal_period_ps=period)

@pytest.mark.parametrize("interval", [-1, math.inf, -math.inf, math.nan])
def test_invalid_interval(nominal_model, interval):
    with pytest.raises(ValueError):
        nominal_model.equivalent_cycles(interval)

@pytest.mark.parametrize("period", [0, -900, math.inf, math.nan])
def test_invalid_estimated_period(nominal_model, period):
    with pytest.raises(ValueError):
        nominal_model.corrected_interval_ps(10000, period)

@pytest.mark.parametrize("interval", [-1, math.inf, -math.inf, math.nan])
def test_invalid_corrected_interval(nominal_model, interval):
    with pytest.raises(ValueError):
        nominal_model.corrected_interval_ps(interval, 900)