"""Unit tests for 5.1 coarse-fine boundary correction."""
import math
import pytest
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.boundary_correction import BoundaryCorrection, BoundarySnapshot

ARCHITECTURES = BoundaryCorrection.ARCHITECTURES
DELAYS = [0, 20, 50, 80, 100, 150, 200, 300]
UNCERTAINTIES = [0, 5, 10, 25, 50]

# Independent coarse and fine reference.
def reference_state(time_ps, bin_width, phases=18, modulus=4096):
    transitions = math.floor(time_ps / bin_width)
    coarse, phase = divmod(transitions, phases)
    return coarse % modulus, phase

# T1 - Configuration.
def test_configuration():
    model = BoundaryCorrection()

    assert model.num_phases == 18
    assert model.modulus == 4096
    assert model.period_ps == 900
    assert model.delay_min_ps == 70
    assert model.delay_max_ps == 90
    assert model.offsets == (0, 450, 300)
    assert model.storage_bits("phase_based") == 12
    assert model.storage_bits("dual_edge") == 24
    assert model.storage_bits("redundant") == 36

# T2 - Known boundary mismatch.
def test_known_boundary():
    model = BoundaryCorrection()
    snapshot = model.snapshot(5450)

    assert model.ideal_state(5450) == (6, 1)
    assert model.raw_coarse(snapshot) == 5
    assert model.correct(snapshot, "phase_based").status == "ambiguous"
    assert model.correct(snapshot, "phase_based").candidates == (5, 6)
    assert model.correct(snapshot, "dual_edge").coarse == 6
    assert model.correct(snapshot, "redundant").coarse == 6
    assert model.timestamp_error_ps(5, 6) == -900

# T3 - Ideal operation without update delay.
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_zero_delay(architecture):
    model = BoundaryCorrection(update_delay_ps=0, uncertainty_ps=0)

    for index in range(180):
        time = (index + 0.371) * 50
        expected, phase = reference_state(time, 50)
        snapshot = model.snapshot(time)
        result = model.correct(snapshot, architecture)

        assert snapshot.phase == phase
        assert result.accepted
        assert result.coarse == expected

# T4 - Exhaustive phase sweep across PVT.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_pvt_phase_sweep(pvt, architecture):
    model = BoundaryCorrection(stage_delay_ps=pvt.stage_delay_ps())

    for index in range(180):
        time = (index + 0.371) * model.bin_width_ps / 10
        expected, phase = reference_state(time, model.bin_width_ps)

        for delays in model.bounded_delay_cases():
            snapshot = model.snapshot(time, delays)
            result = model.correct(snapshot, architecture)

            assert snapshot.phase == phase
            assert expected in result.candidates

            if result.accepted:
                assert result.coarse == expected

# T5 - Delay and uncertainty sensitivity.
@pytest.mark.parametrize("delay", DELAYS)
@pytest.mark.parametrize("uncertainty", UNCERTAINTIES)
def test_delay_uncertainty(delay, uncertainty):
    model = BoundaryCorrection(update_delay_ps=delay, uncertainty_ps=uncertainty)

    for index in range(180):
        time = (index + 0.371) * model.bin_width_ps / 10
        expected, _ = reference_state(time, model.bin_width_ps)

        for actual_delay in (model.delay_min_ps, model.delay_max_ps):
            snapshot = model.snapshot(time, (actual_delay,) * 3)

            for architecture in ARCHITECTURES:
                result = model.correct(snapshot, architecture)

                assert expected in result.candidates

                if result.accepted:
                    assert result.coarse == expected

# T6 - Nominal ambiguity coverage.
def test_ambiguity_coverage():
    model = BoundaryCorrection()

    assert model.ambiguous_phases("phase_based") == (1,)
    assert model.ambiguous_phases("dual_edge") == ()
    assert model.ambiguous_phases("redundant") == ()

    for index in range(1800):
        time = (index + 0.5) * 0.5
        snapshot = model.snapshot(time)
        expected, _ = reference_state(time, 50)

        phase_result = model.correct(snapshot, "phase_based")
        dual_result = model.correct(snapshot, "dual_edge")
        redundant_result = model.correct(snapshot, "redundant")

        assert phase_result.accepted == (snapshot.phase != 1)
        assert dual_result.accepted
        assert redundant_result.accepted
        assert dual_result.coarse == expected
        assert redundant_result.coarse == expected

# T7 - Coarse counter rollover.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_rollover(pvt, architecture):
    model = BoundaryCorrection(stage_delay_ps=pvt.stage_delay_ps())

    for cycle in (1, 4095, 4096, 8192):
        for index in range(-36, 37):
            time = cycle * model.period_ps + (index + 0.371) * model.bin_width_ps / 4
            expected, phase = reference_state(time, model.bin_width_ps)
            snapshot = model.snapshot(time)
            result = model.correct(snapshot, architecture)

            assert snapshot.phase == phase
            assert expected in result.candidates

            if result.accepted:
                assert result.coarse == expected

# T8 - Exact nominal transition boundaries.
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_exact_boundaries(architecture):
    model = BoundaryCorrection()

    for cycle in (0, 1, 4095, 4096):
        for offset in (0, 50, 70, 80, 90, 100, 450, 530, 899):
            time = cycle * 900 + offset
            expected, phase = reference_state(time, 50)

            for delays in model.bounded_delay_cases():
                snapshot = model.snapshot(time, delays)
                result = model.correct(snapshot, architecture)

                assert snapshot.phase == phase
                assert expected in result.candidates

# T9 - Independent counter-path fault detection.
@pytest.mark.parametrize("fault", [-2, -1, 1, 2])
def test_counter_fault_detection(fault):
    model = BoundaryCorrection()
    time = 5800
    expected, _ = reference_state(time, 50)
    snapshot = model.snapshot(time, faults=(fault, 0, 0))

    assert model.correct(snapshot, "phase_based").coarse != expected
    assert model.correct(snapshot, "dual_edge").status == "inconsistent"
    assert model.correct(snapshot, "redundant").status == "inconsistent"

# T10 - Common-mode fault limitation.
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_common_mode_fault(architecture):
    model = BoundaryCorrection()
    snapshot = model.snapshot(5800, faults=(1, 1, 1))
    expected, _ = reference_state(5800, 50)
    result = model.correct(snapshot, architecture)

    assert result.accepted
    assert model.coarse_error_cycles(result.coarse, expected) == 1

# T11 - Unused counter paths must not affect correction.
def test_independent_paths():
    model = BoundaryCorrection()
    snapshot = model.snapshot(5800)
    primary_only = BoundarySnapshot(snapshot.phase, snapshot.primary_gray, -1, -1)
    dual_only = BoundarySnapshot(snapshot.phase, snapshot.primary_gray, snapshot.secondary_gray, -1)

    assert model.correct(primary_only, "phase_based").coarse == 6
    assert model.correct(dual_only, "dual_edge").coarse == 6

# T12 - Modular coarse error.
def test_modular_error():
    model = BoundaryCorrection()

    assert model.coarse_error_cycles(0, 4095) == 1
    assert model.coarse_error_cycles(4095, 0) == -1
    assert model.timestamp_error_ps(0, 4095) == 900
    assert model.timestamp_error_ps(4095, 0) == -900

# T13 - Invalid parameters and observations.
@pytest.mark.parametrize("kwargs", [
    {"stages": 2}, {"stages": 4}, {"bits": 0},
    {"stage_delay_ps": 0}, {"stage_delay_ps": float("nan")},
    {"update_delay_ps": -1}, {"update_delay_ps": 900},
    {"uncertainty_ps": -1}, {"uncertainty_ps": float("inf")},
])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        BoundaryCorrection(**kwargs)

def test_invalid_observation():
    model = BoundaryCorrection()

    with pytest.raises(ValueError):
        model.snapshot(-1)
    with pytest.raises(ValueError):
        model.snapshot(0, delays_ps=(0, 0, 900))
    with pytest.raises(ValueError):
        model.candidates(18, 0)
    with pytest.raises(ValueError):
        model.candidates(0, -1)
    with pytest.raises(ValueError):
        model.correct(model.snapshot(0), "unknown")
