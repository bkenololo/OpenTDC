"""Unit tests for 4.5 event capacity."""
import pytest
from models.event_capture.event_capacity import EventCapacity, SingleHitCapture, MultiHitCapture

DEPTHS = [1, 2, 4, 8, 16]

def submit_pair(model, start, interval=100):
    status = model.capture("START", start)

    if status == "accepted":
        assert model.capture("STOP", start + interval) == "accepted"

    return status

# T1 - Architecture configuration.
@pytest.mark.parametrize("depth", DEPTHS)
def test_configuration(depth):
    model = EventCapacity(depth)

    assert model.depth == depth
    assert model.storage_bits() == depth * 24
    assert model.additional_storage_bits() == (depth - 1) * 24
    assert model.maximum_readout_rate_hz() == 1e6
    assert model.occupancy() == 0

def test_architecture_classes():
    assert SingleHitCapture().depth == 1
    assert MultiHitCapture().depth == 4

# T2 - Shared capture-bank recovery.
@pytest.mark.parametrize("depth", DEPTHS)
def test_capture_recovery(depth):
    model = EventCapacity(depth)

    assert model.capture("START", 0) == "accepted"
    assert model.capture("STOP", 79) == "busy"
    assert model.capture("STOP", 80) == "accepted"
    assert model.capture("START", 159) == "busy"

    model.advance(160)
    assert model.completed == 1
    assert model.busy_rejections == 2

# T3 - Burst capacity and overflow protection.
@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("burst_size", [1, 2, 4, 8, 16, 32])
def test_burst_capacity(depth, burst_size):
    model = EventCapacity(depth)
    statuses = [submit_pair(model, index * 200) for index in range(burst_size)]
    expected = min(depth, burst_size)

    assert statuses.count("accepted") == expected
    assert statuses.count("full") == burst_size - expected
    assert model.peak_occupancy == expected

    delivered = model.drain()

    assert len(delivered) == expected
    assert model.completed == expected
    assert model.delivered == expected
    assert model.occupancy() == 0

# T4 - FIFO order and timestamp preservation.
@pytest.mark.parametrize("depth", DEPTHS)
def test_fifo_order(depth):
    model = EventCapacity(depth)
    expected = []

    for index in range(depth):
        start = index * 500
        interval = 100 + index

        assert submit_pair(model, start, interval) == "accepted"
        expected.append((start, start + interval, interval))

    actual = [(m.start_ps, m.stop_ps, m.interval_ps) for m in model.drain()]

    assert actual == expected

# T5 - Readout boundary.
@pytest.mark.parametrize("depth", DEPTHS)
def test_readout_boundary(depth):
    model = EventCapacity(depth, service_ps=1000)
    assert submit_pair(model, 0) == "accepted"

    assert model.advance(179) == []
    assert model.completed == 0
    assert model.advance(180) == []
    assert model.completed == 1
    assert model.advance(1179) == []

    delivered = model.advance(1180)

    assert len(delivered) == 1
    assert delivered[0].interval_ps == 100
    assert model.occupancy() == 0

# T6 - Reuse after full queue.
@pytest.mark.parametrize("depth", DEPTHS)
def test_capacity_recovery(depth):
    model = EventCapacity(depth, service_ps=10000)

    for index in range(depth):
        assert submit_pair(model, index * 200) == "accepted"

    assert model.capture("START", depth * 200) == "full"
    model.advance(10180)

    assert model.capture("START", 10180) == "accepted"
    assert model.capture("STOP", 10280) == "accepted"

    model.drain()
    assert model.delivered == depth + 1

# T7 - Sustained operation below readout capacity.
@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("service", [1000, 10000, 100000, 1000000])
def test_sustained_operation(depth, service):
    model = EventCapacity(depth, service_ps=service)

    for index in range(1000):
        assert submit_pair(model, index * (service + 180)) == "accepted"

    model.drain()

    assert model.delivered == 1000
    assert model.capacity_rejections == 0

# T8 - Long-term overload and conservation.
@pytest.mark.parametrize("depth", DEPTHS)
def test_overload(depth):
    model = EventCapacity(depth, service_ps=1000)
    accepted = 0

    for index in range(10000):
        accepted += submit_pair(model, index * 500) == "accepted"
        assert model.occupancy() <= depth

    model.drain()

    assert model.capacity_rejections > 0
    assert model.accepted_starts == accepted
    assert model.completed == accepted
    assert model.delivered == accepted
    assert accepted + model.capacity_rejections == 10000

# T9 - Invalid event sequence.
def test_invalid_sequence():
    model = SingleHitCapture()

    assert model.capture("STOP", 0) == "invalid_sequence"
    assert model.capture("START", 100) == "accepted"
    assert model.capture("START", 200) == "invalid_sequence"
    assert model.capture("STOP", 300) == "accepted"
    assert model.capture("STOP", 400) == "invalid_sequence"
    assert model.sequence_rejections == 3

# T10 - Zero recovery.
def test_zero_recovery():
    model = MultiHitCapture(2, recovery_ps=0)

    assert submit_pair(model, 0, 0) == "accepted"
    assert submit_pair(model, 0, 0) == "accepted"
    assert submit_pair(model, 0, 0) == "full"
    assert len(model.drain()) == 2

# T11 - Reset and incomplete measurements.
def test_reset():
    model = MultiHitCapture()
    submit_pair(model, 0)
    model.reset()

    assert model.occupancy() == 0
    assert model.accepted_starts == 0
    assert model.completed == 0
    assert model.delivered == 0
    assert model.peak_occupancy == 0

def test_incomplete_measurement():
    model = SingleHitCapture()
    model.capture("START", 0)

    with pytest.raises(RuntimeError):
        model.drain()

# T12 - Invalid inputs.
@pytest.mark.parametrize("depth", [0, -1, 1.5, True])
def test_invalid_depth(depth):
    with pytest.raises(ValueError):
        EventCapacity(depth)

@pytest.mark.parametrize("value", [-1, float("inf"), float("nan")])
def test_invalid_recovery(value):
    with pytest.raises(ValueError):
        EventCapacity(recovery_ps=value)

@pytest.mark.parametrize("value", [0, -1, float("inf"), float("nan")])
def test_invalid_service(value):
    with pytest.raises(ValueError):
        EventCapacity(service_ps=value)

def test_invalid_time_and_event():
    model = SingleHitCapture()
    model.advance(100)

    with pytest.raises(ValueError):
        model.advance(99)

    with pytest.raises(ValueError):
        model.capture("RESET", 100)

    with pytest.raises(ValueError):
        model.advance(float("inf"))

def test_invalid_multi_hit():
    with pytest.raises(ValueError):
        MultiHitCapture(1)
