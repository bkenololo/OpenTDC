"""1.1 - Functional verification of the free-running RO model."""
import math
import pytest
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.pvt import PVT_CASES
from models.config import (
    RO_NOMINAL_PERIOD_PS,
    RO_NOMINAL_FREQUENCY_HZ,
)

# Verify the nominal RO configuration against analytical values.
def test_nominal_parameters():
    ro = FreeRunningRO()
    assert ro.num_phases == 18
    assert ro.period_ps() == 900.0
    assert ro.frequency_hz() == pytest.approx(1e12 / 900)

# Verify that the model supports different stage counts and delays.
@pytest.mark.parametrize("stages, delay", [(3, 40), (5, 60), (7, 45), (11, 70)])
def test_parameter_variation(stages, delay):
    ro = FreeRunningRO(stages=stages, stage_delay_ps=delay)
    # Analytical relationships: T_RO = 2*N*t_pd and f_RO = 1/T_RO.
    assert ro.num_phases == 2 * stages
    assert ro.period_ps() == 2 * stages * delay
    assert ro.frequency_hz() == pytest.approx(1e12 / (2 * stages * delay))

# Verify transition counting, elapsed cycles, and phase wrapping.
def test_phase_evolution():
    ro = FreeRunningRO()
    # 1000 ps spans 20 transitions: one full cycle and two phases.
    assert ro.transition_count(1000) == 20
    assert ro.completed_cycles(1000) == 1
    assert ro.phase_index(1000) == 2

# Verify that every physical phase has a distinct tap pattern.
def test_unique_tap_patterns():
    ro = FreeRunningRO()
    # Collect all unique tap states within one oscillation period.
    patterns = {
        ro.tap_states(p * ro.stage_delay_ps)
        for p in range(ro.num_phases)
    }
    assert len(patterns) == ro.num_phases

# Verify that only one tap changes during each ideal transition.
def test_single_tap_transition():
    ro = FreeRunningRO()
    # Include the transition across the period boundary.
    for p in range(ro.num_phases):
        before = ro.tap_states(p * ro.stage_delay_ps)
        after = ro.tap_states((p + 1) * ro.stage_delay_ps)
        assert sum(a != b for a, b in zip(before, after)) == 1

# Verify that tap patterns repeat after one complete period.
def test_periodicity():
    ro = FreeRunningRO()
    for p in range(ro.num_phases):
        t = p * ro.stage_delay_ps
        assert ro.tap_states(t) == ro.tap_states(t + ro.period_ps())

# Verify that all tap states invert after half an oscillation period.
def test_half_cycle_inversion():
    ro = FreeRunningRO()
    for p in range(ro.num_phases):
        t = p * ro.stage_delay_ps
        before = ro.tap_states(t)
        after = ro.tap_states(t + ro.period_ps() / 2)
        assert after == tuple(bit ^ 1 for bit in before)

# Verify phase indexing and transition timing at the nominal boundary.
def test_transition_boundary():
    ro = FreeRunningRO()
    # Check sampling immediately before, at, and after a transition.
    assert ro.phase_index(49.999) == 0
    assert ro.phase_index(50.0) == 1
    assert ro.phase_index(50.001) == 1
    # The next transition must occur strictly after the sampling time.
    assert ro.next_transition_ps(49.999) == 50.0
    assert ro.next_transition_ps(50.0) == 100.0

# Verify phase evolution for every possible initial phase.
@pytest.mark.parametrize("initial_phase", range(18))
def test_initial_phase(initial_phase):
    ro = FreeRunningRO(initial_phase=initial_phase)
    assert ro.phase_index(0) == initial_phase
    # Advance one phase and verify wrapping after a complete period.
    assert ro.phase_index(50) == (initial_phase + 1) % 18
    assert ro.phase_index(900) == initial_phase

# Verify that sampling does not modify the free-running RO state.
def test_sampling_independence():
    ro = FreeRunningRO()
    expected = ro.tap_states(1000)
    # Observation order must not affect oscillator state.
    ro.tap_states(5000)
    ro.tap_states(100)
    ro.tap_states(750)
    assert ro.tap_states(1000) == expected

# Verify compatibility with the independent 3.2 phase decoder reference.
def test_decoder_reference_compatibility():
    ro = FreeRunningRO()
    # Initialize the reference with alternating tap states.
    taps = [i % 2 for i in range(ro.stages)]
    for phase in range(ro.num_phases):
        t = phase * ro.stage_delay_ps
        assert ro.tap_states(t) == tuple(taps)
        # Propagate one transition through the ring.
        taps[phase % ro.stages] ^= 1

# Reject stage counts that violate the conventional inverter RO topology.
@pytest.mark.parametrize("stages", [0, 1, 2, 4, 8, -3, 3.5])
def test_invalid_stages(stages):
    with pytest.raises(ValueError):
        FreeRunningRO(stages=stages)

# Reject non-positive and non-finite propagation delays.
@pytest.mark.parametrize("delay", [0, -50, math.inf, math.nan])
def test_invalid_stage_delay(delay):
    with pytest.raises(ValueError):
        FreeRunningRO(stage_delay_ps=delay)

# Reject non-integer phases and phases outside the valid range.
@pytest.mark.parametrize("phase", [-1, 18, 20, 1.5])
def test_invalid_initial_phase(phase):
    with pytest.raises(ValueError):
        FreeRunningRO(initial_phase=phase)

# Reject negative and non-finite sampling times.
@pytest.mark.parametrize("time", [-1, math.inf, math.nan])
def test_invalid_time(time):
    ro = FreeRunningRO()
    with pytest.raises(ValueError):
        ro.transition_count(time)

# Functional validation across PVT conditions.
@pytest.fixture(params=PVT_CASES, ids=lambda p: p.name)
def pvt_ro(request):
    pvt = request.param
    ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
    return pvt, ro

def test_pvt_period(pvt_ro):
    pvt, ro = pvt_ro
    expected = RO_NOMINAL_PERIOD_PS * pvt.scale
    assert ro.period_ps() == pytest.approx(expected)

def test_pvt_frequency(pvt_ro):
    pvt, ro = pvt_ro
    expected = RO_NOMINAL_FREQUENCY_HZ / pvt.scale
    assert ro.frequency_hz() == pytest.approx(expected)

def test_pvt_unique_phase_states(pvt_ro):
    _, ro = pvt_ro
    states = {
        ro.tap_states((i + 0.5) * ro.stage_delay_ps)
        for i in range(ro.num_phases)
    }
    assert len(states) == ro.num_phases

def test_pvt_single_tap_transition(pvt_ro):
    _, ro = pvt_ro
    for i in range(ro.num_phases):
        before = ro.tap_states(
            (i + 0.5) * ro.stage_delay_ps
        )
        after = ro.tap_states(
            (i + 1.5) * ro.stage_delay_ps
        )
        changes = sum(a != b for a, b in zip(before, after))
        assert changes == 1

def test_pvt_periodicity(pvt_ro):
    _, ro = pvt_ro
    for i in range(ro.num_phases):
        time_ps = (i + 0.5) * ro.stage_delay_ps
        assert ro.tap_states(time_ps) == ro.tap_states(
            time_ps + ro.period_ps()
        )

def test_pvt_transition_boundary(pvt_ro):
    _, ro = pvt_ro
    for i in range(1, 3 * ro.num_phases + 1):
        boundary = i * ro.stage_delay_ps
        assert ro.transition_count(boundary) == i

def test_pvt_cycle_boundary(pvt_ro):
    _, ro = pvt_ro
    for cycle in range(1, 4):
        time_ps = cycle * ro.period_ps()
        assert ro.completed_cycles(time_ps) == cycle
        assert ro.phase_index(time_ps) == 0