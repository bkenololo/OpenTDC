"""Unit tests for 4.1 shared capture bank."""
import math
import pytest
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_bank import SharedCaptureBank

# Independent expected state for samples away from phase boundaries.
def reference_state(time_ps, delay_ps, stages=9, bits=12, initial_phase=0):
    transitions = math.floor(time_ps / delay_ps)
    cycles, phase = divmod(initial_phase + transitions, 2 * stages)
    coarse = cycles % (2 ** bits)
    gray = coarse ^ (coarse >> 1)
    half, position = divmod(phase, stages)
    pattern = tuple((i % 2) ^ half ^ int(i < position) for i in range(stages))

    return coarse, gray, phase, pattern

# T1 - Configuration.
@pytest.mark.parametrize("busy", [0, 20, 50, 80, 100, 150, 300])
def test_configuration(busy):
    bank = SharedCaptureBank(busy_time_ps=busy)
    assert bank.raw_snapshot_bits() == 21
    assert bank.minimum_spacing_ps() == busy
    assert bank.state == "waiting_start"
    assert bank.pending is None

# T2 - Snapshot correctness across phases and PVT.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("initial_phase", range(18))
def test_snapshot_correctness(pvt, initial_phase):
    delay = pvt.stage_delay_ps()
    ro = FreeRunningRO(stage_delay_ps=delay, initial_phase=initial_phase)
    bank = SharedCaptureBank(ro)

    for transition in range(72):
        time = (transition + 0.5) * delay
        snapshot = bank.snapshot_at("START", time)
        expected = reference_state(time, delay, initial_phase=initial_phase)

        assert (snapshot.coarse_binary, snapshot.coarse_gray, snapshot.fine_phase, snapshot.fine_pattern) == expected
        assert bank.decoder.decode(snapshot.fine_pattern) == snapshot.fine_phase

# T3 - Known nominal snapshot.
def test_known_snapshot():
    bank = SharedCaptureBank()
    snapshot = bank.snapshot_at("START", 5237)

    assert snapshot.coarse_binary == 5
    assert snapshot.coarse_gray == 7
    assert snapshot.fine_phase == 14
    assert bank.decoder.decode(snapshot.fine_pattern) == 14

# T4 - Busy-time boundary behavior.
@pytest.mark.parametrize("busy", [0, 20, 50, 80, 100, 150, 300])
@pytest.mark.parametrize("spacing", [0, 10, 20, 50, 79, 80, 99, 100, 101, 150, 300])
def test_busy_boundary(busy, spacing):
    bank = SharedCaptureBank(busy_time_ps=busy)
    start = bank.capture("START", 1000)
    stop = bank.capture("STOP", 1000 + spacing)

    assert start.accepted
    assert stop.accepted == (spacing >= busy)
    assert bank.spacing_pass(spacing) == (spacing >= busy)

    if spacing < busy:
        assert stop.status == "busy"
        assert bank.pending == start.snapshot
        assert bank.stop_snapshot is None
    else:
        pair = bank.consume(1000 + spacing + busy)
        assert pair == (start.snapshot, stop.snapshot)

# T5 - Persistent storage integrity.
@pytest.mark.parametrize("busy", [0, 20, 80, 100])
def test_storage_integrity(busy):
    bank = SharedCaptureBank(busy_time_ps=busy)
    start = bank.capture("START", 5237)
    bank.advance(5237 + busy)

    assert bank.start_snapshot == start.snapshot

    stop = bank.capture("STOP", 7357)
    assert stop.accepted
    assert bank.start_snapshot == start.snapshot

    bank.advance(7357 + busy)
    assert bank.start_snapshot == start.snapshot
    assert bank.stop_snapshot == stop.snapshot

    pair = bank.consume(7357 + busy)
    assert pair == (start.snapshot, stop.snapshot)
    assert bank.start_snapshot is None
    assert bank.stop_snapshot is None

# T6 - Invalid event sequences and overwrite protection.
def test_invalid_sequence():
    bank = SharedCaptureBank(busy_time_ps=80)

    assert bank.capture("STOP", 0).status == "invalid_sequence"
    start = bank.capture("START", 100)
    assert bank.capture("START", 150).status == "busy"
    assert bank.capture("START", 180).status == "invalid_sequence"
    assert bank.start_snapshot == start.snapshot

    stop = bank.capture("STOP", 200)
    assert stop.accepted
    assert bank.capture("STOP", 250).status == "busy"
    assert bank.capture("START", 280).status == "invalid_sequence"
    assert bank.consume(280) == (start.snapshot, stop.snapshot)

def test_early_consumption():
    bank = SharedCaptureBank(busy_time_ps=80)
    bank.capture("START", 0)
    assert bank.consume(40) is None
    bank.capture("STOP", 100)
    assert not bank.measurement_ready(179)
    assert bank.measurement_ready(180)
    assert bank.consume(180) is not None

# T7 - Continuous operation during acquisition.
@pytest.mark.parametrize("pvt", PVT_CASES)
def test_continuous_operation(pvt):
    delay = pvt.stage_delay_ps()
    bank = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay), busy_time_ps=80)
    control = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay))

    for index in range(100):
        start_time = index * 2000 + 12.5
        stop_time = start_time + 1000

        start = bank.capture("START", start_time)
        stop = bank.capture("STOP", stop_time)

        assert start.snapshot == control.snapshot_at("START", start_time)
        assert stop.snapshot == control.snapshot_at("STOP", stop_time)
        assert bank.consume(stop_time + 80) == (start.snapshot, stop.snapshot)

# T8 - Fine and coarse rollover.
@pytest.mark.parametrize("pvt", PVT_CASES)
@pytest.mark.parametrize("cycle", [1, 4095, 4096, 4097, 8192])
def test_rollover(pvt, cycle):
    delay = pvt.stage_delay_ps()
    bank = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay), busy_time_ps=0)
    boundary = cycle * 18 * delay
    start = bank.capture("START", boundary - delay / 2)
    stop = bank.capture("STOP", boundary + delay / 2)

    assert start.snapshot.fine_phase == 17
    assert stop.snapshot.fine_phase == 0
    assert start.snapshot.coarse_binary == (cycle - 1) % 4096
    assert stop.snapshot.coarse_binary == cycle % 4096
    assert (start.snapshot.coarse_gray ^ stop.snapshot.coarse_gray).bit_count() == 1
    assert bank.consume(boundary + delay / 2) is not None

# T9 - Exact phase boundary convention.
@pytest.mark.parametrize("transition", range(37))
def test_exact_boundary(transition):
    bank = SharedCaptureBank()
    snapshot = bank.snapshot_at("START", transition * 50)
    assert snapshot.fine_phase == transition % 18
    assert snapshot.coarse_binary == transition // 18

# T10 - Repeated acquisitions across counter rollover.
def test_repeated_acquisition():
    bank = SharedCaptureBank(busy_time_ps=80)

    for index in range(5000):
        start_time = index * 1000 + 12.5
        stop_time = start_time + 100
        start = bank.capture("START", start_time)
        stop = bank.capture("STOP", stop_time)

        assert start.accepted and stop.accepted
        assert bank.consume(stop_time + 80) == (start.snapshot, stop.snapshot)

        for snapshot in (start.snapshot, stop.snapshot):
            expected = reference_state(snapshot.time_ps, 50)
            assert (snapshot.coarse_binary, snapshot.coarse_gray, snapshot.fine_phase, snapshot.fine_pattern) == expected

# T11 - Parameter scalability.
@pytest.mark.parametrize("stages", [3, 5, 7, 9, 11])
@pytest.mark.parametrize("bits", [4, 8, 12, 16])
def test_scalability(stages, bits):
    bank = SharedCaptureBank(FreeRunningRO(stages=stages), counter_bits=bits, busy_time_ps=0)
    assert bank.raw_snapshot_bits() == stages + bits

    for transition in range(4 * stages):
        time = (transition + 0.5) * 50
        snapshot = bank.snapshot_at("START", time)
        expected = reference_state(time, 50, stages, bits)
        assert (snapshot.coarse_binary, snapshot.coarse_gray, snapshot.fine_phase, snapshot.fine_pattern) == expected

# T12 - Invalid inputs.
@pytest.mark.parametrize("busy", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_busy_time(busy):
    with pytest.raises(ValueError):
        SharedCaptureBank(busy_time_ps=busy)

@pytest.mark.parametrize("time", [-1, float("inf"), float("-inf"), float("nan")])
def test_invalid_time(time):
    bank = SharedCaptureBank()

    with pytest.raises(ValueError):
        bank.capture("START", time)

    with pytest.raises(ValueError):
        bank.snapshot_at("START", time)

def test_nonmonotonic_time():
    bank = SharedCaptureBank()
    bank.capture("START", 100)

    with pytest.raises(ValueError):
        bank.capture("STOP", 99)

@pytest.mark.parametrize("event", ["RESET", "start", "", None])
def test_invalid_event(event):
    with pytest.raises(ValueError):
        SharedCaptureBank().capture(event, 0)

@pytest.mark.parametrize("spacing", [-1, float("inf"), float("nan")])
def test_invalid_spacing(spacing):
    with pytest.raises(ValueError):
        SharedCaptureBank().spacing_pass(spacing)
