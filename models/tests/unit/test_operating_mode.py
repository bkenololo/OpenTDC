"""1.1 - Functional verification of the free-running RO model."""
import math
import pytest
from models.ring_oscillator.operating_mode import FreeRunningRO

def test_nominal_parameters():
    ro = FreeRunningRO()
    assert ro.num_phases == 18
    assert ro.period_ps() == 900.0
    assert ro.frequency_hz() == pytest.approx(1e12 / 900)

@pytest.mark.parametrize("stages, delay", [(3, 40), (5, 60), (7, 45), (11, 70)])
def test_parameter_variation(stages, delay):
    ro = FreeRunningRO(stages=stages, stage_delay_ps=delay)
    assert ro.num_phases == 2 * stages
    assert ro.period_ps() == 2 * stages * delay
    assert ro.frequency_hz() == pytest.approx(1e12 / (2 * stages * delay))

def test_phase_evolution():
    ro = FreeRunningRO()
    assert ro.transition_count(1000) == 20
    assert ro.completed_cycles(1000) == 1
    assert ro.phase_index(1000) == 2

def test_unique_tap_patterns():
    ro = FreeRunningRO()
    patterns = {
        ro.tap_states(p * ro.stage_delay_ps)
        for p in range(ro.num_phases)
    }
    assert len(patterns) == ro.num_phases

def test_single_tap_transition():
    ro = FreeRunningRO()
    # Include the transition across the period boundary.
    for p in range(ro.num_phases):
        before = ro.tap_states(p * ro.stage_delay_ps)
        after = ro.tap_states((p + 1) * ro.stage_delay_ps)
        assert sum(a != b for a, b in zip(before, after)) == 1

def test_periodicity():
    ro = FreeRunningRO()
    for p in range(ro.num_phases):
        t = p * ro.stage_delay_ps
        assert ro.tap_states(t) == ro.tap_states(t + ro.period_ps())

def test_half_cycle_inversion():
    ro = FreeRunningRO()
    for p in range(ro.num_phases):
        t = p * ro.stage_delay_ps
        before = ro.tap_states(t)
        after = ro.tap_states(t + ro.period_ps() / 2)
        assert after == tuple(bit ^ 1 for bit in before)

def test_transition_boundary():
    ro = FreeRunningRO()
    # Check sampling immediately around an ideal transition.
    assert ro.phase_index(49.999) == 0
    assert ro.phase_index(50.0) == 1
    assert ro.phase_index(50.001) == 1
    assert ro.next_transition_ps(49.999) == 50.0
    assert ro.next_transition_ps(50.0) == 100.0

@pytest.mark.parametrize("initial_phase", range(18))
def test_initial_phase(initial_phase):
    ro = FreeRunningRO(initial_phase=initial_phase)
    assert ro.phase_index(0) == initial_phase
    assert ro.phase_index(50) == (initial_phase + 1) % 18
    assert ro.phase_index(900) == initial_phase

def test_sampling_independence():
    ro = FreeRunningRO()
    expected = ro.tap_states(1000)
    # Observation order must not affect oscillator state.
    ro.tap_states(5000)
    ro.tap_states(100)
    ro.tap_states(750)
    assert ro.tap_states(1000) == expected

def test_decoder_reference_compatibility():
    ro = FreeRunningRO()
    taps = [i % 2 for i in range(ro.stages)]
    # Independent iterative reference following the 3.2 phase mapping.
    for phase in range(ro.num_phases):
        t = phase * ro.stage_delay_ps
        assert ro.tap_states(t) == tuple(taps)
        taps[phase % ro.stages] ^= 1

@pytest.mark.parametrize("stages", [0, 1, 2, 4, 8, -3, 3.5])
def test_invalid_stages(stages):
    with pytest.raises(ValueError):
        FreeRunningRO(stages=stages)

@pytest.mark.parametrize("delay", [0, -50, math.inf, math.nan])
def test_invalid_stage_delay(delay):
    with pytest.raises(ValueError):
        FreeRunningRO(stage_delay_ps=delay)

@pytest.mark.parametrize("phase", [-1, 18, 20, 1.5])
def test_invalid_initial_phase(phase):
    with pytest.raises(ValueError):
        FreeRunningRO(initial_phase=phase)

@pytest.mark.parametrize("time", [-1, math.inf, math.nan])
def test_invalid_time(time):
    ro = FreeRunningRO()
    with pytest.raises(ValueError):
        ro.transition_count(time)