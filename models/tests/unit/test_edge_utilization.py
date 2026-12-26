"""Unit tests for 1.4 - RO edge utilization."""
import math
import pytest
from models.config import RO_STAGES, RO_NOMINAL_PERIOD_PS
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.edge_utilization import EdgeUtilization

@pytest.fixture(params=["single", "dual"])
def nominal_model(request):
    return EdgeUtilization(FreeRunningRO(), request.param)

@pytest.fixture(params=PVT_CASES, ids=lambda p: p.name)
def pvt_case(request):
    return request.param

@pytest.fixture(params=["single", "dual"])
def pvt_model(request, pvt_case):
    ro = FreeRunningRO(stage_delay_ps=pvt_case.stage_delay_ps())
    return pvt_case, EdgeUtilization(ro, request.param)

# Nominal architecture comparison.
def test_nominal_bin_count(nominal_model):
    expected = 9 if nominal_model.mode == "single" else 18
    assert nominal_model.num_bins() == expected

def test_nominal_bin_width(nominal_model):
    expected = 100 if nominal_model.mode == "single" else 50
    assert nominal_model.bin_width_ps() == pytest.approx(expected)

def test_nominal_fine_code(nominal_model):
    expected = 2 if nominal_model.mode == "single" else 4
    assert nominal_model.fine_code(235) == expected

def test_nominal_quantized_phase(nominal_model):
    expected = 250 if nominal_model.mode == "single" else 225
    assert nominal_model.quantized_phase_ps(235) == pytest.approx(expected)

def test_nominal_event_rms(nominal_model):
    q = 100 if nominal_model.mode == "single" else 50
    assert nominal_model.event_rms_ps() == pytest.approx(q / math.sqrt(12))

def test_nominal_interval_rms(nominal_model):
    q = 100 if nominal_model.mode == "single" else 50
    assert nominal_model.interval_rms_ps() == pytest.approx(q / math.sqrt(6))

# PVT functional verification.
def test_pvt_bin_count(pvt_model):
    _, model = pvt_model
    expected = RO_STAGES if model.mode == "single" else 2 * RO_STAGES
    assert model.num_bins() == expected

def test_pvt_bin_width(pvt_model):
    pvt, model = pvt_model
    nominal_width = 100 if model.mode == "single" else 50
    assert model.bin_width_ps() == pytest.approx(nominal_width * pvt.scale)

def test_pvt_period_closure(pvt_model):
    pvt, model = pvt_model
    expected = RO_NOMINAL_PERIOD_PS * pvt.scale
    assert model.num_bins() * model.bin_width_ps() == pytest.approx(expected)

def test_pvt_fine_code_mapping(pvt_model):
    _, model = pvt_model
    q = model.bin_width_ps()
    for i in range(model.num_bins()):
        phase = (i + 0.5) * q
        assert model.fine_code(phase) == i
        assert model.quantized_phase_ps(phase) == pytest.approx(phase)

def test_pvt_bin_boundaries(pvt_model):
    _, model = pvt_model
    q = model.bin_width_ps()
    assert model.fine_code(0) == 0
    for i in range(1, model.num_bins()):
        boundary = i * q
        epsilon = q * 1e-6
        assert model.fine_code(boundary - epsilon) == i - 1
        assert model.fine_code(boundary) == i
        assert model.fine_code(boundary + epsilon) == i

    last_phase = math.nextafter(model.ro.period_ps(), 0)
    assert model.fine_code(last_phase) == model.num_bins() - 1

def test_pvt_quantization_error_bound(pvt_model):
    _, model = pvt_model
    q = model.bin_width_ps()

    for i in range(model.num_bins()):
        for fraction in (0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.999):
            phase = (i + fraction) * q
            error = model.quantized_phase_ps(phase) - phase
            assert abs(error) <= q / 2 + 1e-9

def test_pvt_analytical_precision(pvt_model):
    pvt, model = pvt_model
    q = (100 if model.mode == "single" else 50) * pvt.scale

    assert model.event_rms_ps() == pytest.approx(q / math.sqrt(12))
    assert model.interval_rms_ps() == pytest.approx(q / math.sqrt(6))

# Invalid input handling.
@pytest.mark.parametrize("mode", ["invalid", "", None, "triple"])
def test_invalid_mode(mode):
    with pytest.raises(ValueError):
        EdgeUtilization(FreeRunningRO(), mode)

@pytest.mark.parametrize("phase", [-1, 900, 901, math.inf, -math.inf, math.nan])
def test_invalid_phase(nominal_model, phase):
    with pytest.raises(ValueError):
        nominal_model.fine_code(phase)