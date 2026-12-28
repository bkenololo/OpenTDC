import random
import cocotb
from cocotb.triggers import Timer

MOD = 4096


def counters(k, p):
    """A naik saat Q0 rising (fase 1), B saat Q0 falling (fase 10)."""
    return (k + (p >= 1)) % MOD, (k + (p >= 10)) % MOD


async def run(dut, a, b, p, v=1):
    dut.coarse_a.value = a
    dut.coarse_b.value = b
    dut.fine_phase.value = p
    dut.fine_valid.value = v
    await Timer(1, "ns")
    return int(dut.coarse.value), int(dut.valid.value)


async def check(dut, a, b, p, v, exp):
    got = await run(dut, a, b, p, v)
    assert got == exp, f"a={a} b={b} phase={p} valid={v}: expected {exp}, got {got}"


@cocotb.test()
async def test_exhaustive_ideal(dut):
    """4096 x 18 = 73728 kombinasi ideal."""
    n = 0
    for k in range(MOD):
        for p in range(18):
            await check(dut, *counters(k, p), p, 1, (k, 1))
            n += 1
    assert n == 73728


@cocotb.test()
async def test_boundaries_and_decrement(dut):
    """Batas 5/6 dan 14/15, serta 0 - 1 = 4095."""
    for k in [0, 4094, 4095]:
        for p in [5, 6, 14, 15, 17]:
            await check(dut, *counters(k, p), p, 1, (k, 1))


@cocotb.test()
async def test_unselected_corruption(dut):
    """Counter yang tidak dipilih dirusak; hasil harus tetap benar."""
    rng = random.Random(12345)
    for k in [0, 1, 2047, 4095] + [rng.randrange(MOD) for _ in range(500)]:
        for p in range(18):
            a, b = counters(k, p)
            for _ in range(3):
                junk = rng.randrange(MOD)
                if 6 <= p <= 14:  # A dipilih (spesifikasi Issue #9)
                    await check(dut, a, junk, p, 1, (k, 1))
                else:             # B dipilih
                    await check(dut, junk, b, p, 1, (k, 1))


@cocotb.test()
async def test_invalid(dut):
    """Fase 18-31 atau fine_valid=0 menghasilkan coarse=0, valid=0."""
    rng = random.Random(54321)
    for _ in range(200):
        for p in range(32):
            a, b = rng.randrange(MOD), rng.randrange(MOD)
            await check(dut, a, b, p, 0, (0, 0))
            if p >= 18:
                await check(dut, a, b, p, 1, (0, 0))
