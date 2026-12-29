import random
import cocotb
from cocotb.triggers import Timer

PERIOD, BIN, PHASES = 900, 50, 18
WRAP = 4096 * PERIOD


def model(cs, fs, ct, ft):
    """Reference model: selisih timestamp absolut, modulo satu putaran counter."""
    return ((ct * PERIOD + ft * BIN) - (cs * PERIOD + fs * BIN)) % WRAP


async def check(dut, cs, fs, ct, ft):
    dut.coarse_start.value = cs
    dut.fine_start.value = fs
    dut.coarse_stop.value = ct
    dut.fine_stop.value = ft
    await Timer(1, "ns")
    got, exp = int(dut.interval_ps.value), model(cs, fs, ct, ft)
    assert got == exp, f"start=({cs},{fs}) stop=({ct},{ft}): expected {exp}, got {got}"
    return got


@cocotb.test()
async def test_directed(dut):
    """Nol, satu cycle, banyak cycle, fase negatif, rollover."""
    cases = [
        ((0, 0, 0, 0), 0),
        ((4095, 17, 4095, 17), 0),
        ((10, 2, 10, 15), 650),
        ((10, 0, 110, 0), 90000),
        ((10, 15, 11, 2), 250),
        ((4095, 0, 0, 0), 900),
        ((4095, 17, 0, 0), 50),
        ((4000, 3, 100, 3), 176400),
    ]
    for args, expected in cases:
        assert await check(dut, *args) == expected, f"{args}"


@cocotb.test()
async def test_all_fine_combinations(dut):
    """Semua 18x18 fase pada beberapa pasangan coarse."""
    pairs = [(0, 0), (0, 1), (7, 8), (511, 512), (100, 1100),
             (4095, 0), (4095, 4095), (1, 0), (0, 4095)]
    for cs, ct in pairs:
        for fs in range(PHASES):
            for ft in range(PHASES):
                await check(dut, cs, fs, ct, ft)


async def check_ticks(dut, s, d):
    """Start di tick s, stop d tick kemudian; hasil harus d*50 ps."""
    t = (s + d) % (4096 * PHASES)
    got = await check(dut, s // PHASES, s % PHASES, t // PHASES, t % PHASES)
    assert got == d * BIN, f"s={s} d={d}: got {got}"


@cocotb.test()
async def test_range_1us(dut):
    """Interval 0 sampai 1 us, termasuk melewati rollover."""
    total = 4096 * PHASES
    for s in [0, 17, total - 10000, total - 1]:
        for d in range(0, 20001, 7):
            await check_ticks(dut, s, d)
        await check_ticks(dut, s, 20000)


@cocotb.test()
async def test_random(dut):
    """20000 tes acak, seed tetap."""
    rng = random.Random(12345)
    for _ in range(10000):
        await check(dut, rng.randrange(4096), rng.randrange(PHASES),
                    rng.randrange(4096), rng.randrange(PHASES))
    for _ in range(10000):
        await check_ticks(dut, rng.randrange(4096 * PHASES), rng.randrange(20001))
