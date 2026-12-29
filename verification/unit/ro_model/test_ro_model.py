import os
import cocotb
from cocotb.triggers import ReadOnly, Timer, ValueChange
from cocotb.utils import get_sim_time
from models.ring_oscillator.operating_mode import FreeRunningRO

D = int(os.environ["EXPECTED_DELAY"])


def ring_sequence():
    """Model independen M4: 18 state ring ideal."""
    state, seq = 0b010101010, []
    for i in range(18):
        seq.append(state)
        state ^= 1 << (i % 9)
    return seq


SEQ = ring_sequence()


def now():
    return int(get_sim_time(unit="ps"))


async def next_edge(dut):
    await ValueChange(dut.ro_taps)
    return now(), int(dut.ro_taps.value)


@cocotb.test()
async def test_initial_pattern(dut):
    """Pola awal pada t = 0."""
    assert now() == 0
    await ReadOnly()
    assert int(dut.ro_taps.value) == 0b010101010
    await Timer(1, "ps")


@cocotb.test()
async def test_sequence_and_m3(dut):
    """Delay, periode, urutan tap, wrap, dan cocok dengan FreeRunningRO."""
    m3 = FreeRunningRO(stage_delay_ps=D, initial_phase=0)
    assert m3.stages == 9 and m3.period_ps() == 18 * D
    prev_t, prev_v = await next_edge(dut)
    assert prev_t % D == 0, f"transisi di {prev_t} ps, bukan kelipatan {D}"
    seen, wraps, zero_times = set(), 0, []
    for _ in range(18 * 120):
        t, v = await next_edge(dut)
        n = t // D
        assert t - prev_t == D, f"delay {t - prev_t} ps, seharusnya {D}"
        assert v ^ prev_v == 1 << ((n - 1) % 9), f"tap salah pada t={t}"
        assert v == SEQ[n % 18], f"beda dengan model M4 pada t={t}"
        m3_taps = sum(bit << i for i, bit in enumerate(m3.tap_states(t)))
        assert v == m3_taps and m3.phase_index(t) == n % 18, f"beda dengan M3 pada t={t}"
        seen.add(v)
        if n % 18 == 0:
            wraps += 1
            zero_times.append(t)
        prev_t, prev_v = t, v
    assert len(seen) == 18
    assert wraps >= 100
    assert all(b - a == 18 * D for a, b in zip(zero_times, zero_times[1:]))


@cocotb.test()
async def test_duty_cycle(dut):
    """Setiap tap high 50% selama 100 periode."""
    prev_t, prev_v = await next_edge(dut)
    start, high = prev_t, [0] * 9
    for _ in range(18 * 100):
        t, v = await next_edge(dut)
        for i in range(9):
            if (prev_v >> i) & 1:
                high[i] += t - prev_t
        prev_t, prev_v = t, v
    total = prev_t - start
    assert total == 100 * 18 * D
    assert all(2 * h == total for h in high), f"duty salah: {high}"
