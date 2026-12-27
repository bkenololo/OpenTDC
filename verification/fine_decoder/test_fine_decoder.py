import random
import cocotb
from cocotb.triggers import Timer


def ring_sequence():
    """18 state ring ideal: stage 0..8 berbalik bergantian."""
    state, seq = 0b010101010, []
    for i in range(18):
        seq.append(state)
        state ^= 1 << (i % 9)
    assert state == seq[0] and len(set(seq)) == 18
    return seq


SEQ = ring_sequence()
PHASE = {pattern: i for i, pattern in enumerate(SEQ)}


def model(taps):
    return (PHASE[taps], 1) if taps in PHASE else (0, 0)


async def decode(dut, taps):
    dut.taps.value = taps
    await Timer(1, "ns")
    return int(dut.phase.value), int(dut.valid.value)


async def check(dut, taps):
    got = await decode(dut, taps)
    assert got == model(taps), f"taps={taps:09b}: expected {model(taps)}, got {got}"
    return got


@cocotb.test()
async def test_exhaustive(dut):
    """512 pola: 18 sah, 494 tidak sah."""
    valid = 0
    for taps in range(512):
        valid += (await check(dut, taps))[1]
    assert (valid, 512 - valid) == (18, 494)


@cocotb.test()
async def test_order_and_wrap(dut):
    """Urutan fase dan wraparound 17 ke 0."""
    for i in range(3 * 18 + 1):
        assert await decode(dut, SEQ[i % 18]) == (i % 18, 1), f"langkah {i}"


@cocotb.test()
async def test_history_independent(dut):
    """Output hanya bergantung pada input saat ini."""
    rng = random.Random(12345)
    for _ in range(5000):
        await check(dut, rng.choice(SEQ))
        await check(dut, rng.randrange(512))


@cocotb.test()
async def test_single_bit_faults(dut):
    """162 fault: 126 terdeteksi, 36 fase tetangga, 0 lainnya."""
    detected = adjacent = other = 0
    for k, pattern in enumerate(SEQ):
        for bit in range(9):
            phase, valid = await decode(dut, pattern ^ (1 << bit))
            if not valid:
                detected += 1
            elif (phase - k) % 18 in (1, 17):
                adjacent += 1
            else:
                other += 1
    dut._log.info(f"detected={detected} adjacent={adjacent} other={other}")
    assert (detected, adjacent, other) == (126, 36, 0)
