"""Unit tests for shared PVT conditions."""
import math
import pytest

from models.config import (
    RO_STAGE_DELAY_PS,
    PVT_SCALE_MIN,
    PVT_SCALE_MAX,
)
from models.pvt import PVT_CASES, NOMINAL_PVT

def test_case_count():
    assert len(PVT_CASES) == 11

def test_unique_case_names():
    names = {pvt.name for pvt in PVT_CASES}
    assert len(names) == len(PVT_CASES)

def test_unique_operating_conditions():
    conditions = {
        (pvt.process, pvt.voltage_v, pvt.temperature_c)
        for pvt in PVT_CASES
    }
    assert len(conditions) == len(PVT_CASES)

def test_nominal_condition():
    assert NOMINAL_PVT.name == "PVT01"
    assert NOMINAL_PVT.process == "TT"
    assert NOMINAL_PVT.voltage_v == 1.20
    assert NOMINAL_PVT.temperature_c == 27
    assert NOMINAL_PVT.scale == 1.0

def test_nominal_stage_delay():
    assert NOMINAL_PVT.stage_delay_ps() == RO_STAGE_DELAY_PS

@pytest.mark.parametrize("pvt", PVT_CASES, ids=lambda p: p.name)
def test_valid_operating_condition(pvt):
    assert pvt.process in {"TT", "SS", "FF", "SF", "FS"}
    assert 1.08 <= pvt.voltage_v <= 1.32
    assert -20 <= pvt.temperature_c <= 85

@pytest.mark.parametrize("pvt", PVT_CASES, ids=lambda p: p.name)
def test_valid_scaling_factor(pvt):
    assert math.isfinite(pvt.scale)
    assert PVT_SCALE_MIN <= pvt.scale <= PVT_SCALE_MAX

@pytest.mark.parametrize("pvt", PVT_CASES, ids=lambda p: p.name)
def test_scaled_stage_delay(pvt):
    expected = RO_STAGE_DELAY_PS * pvt.scale
    assert pvt.stage_delay_ps() == pytest.approx(expected)
    assert pvt.stage_delay_ps() > 0

def test_fastest_condition():
    fastest = min(PVT_CASES, key=lambda p: p.scale)
    assert fastest.name == "PVT10"
    assert fastest.stage_delay_ps() < RO_STAGE_DELAY_PS

def test_slowest_condition():
    slowest = max(PVT_CASES, key=lambda p: p.scale)
    assert slowest.name == "PVT11"
    assert slowest.stage_delay_ps() > RO_STAGE_DELAY_PS