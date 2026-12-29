import csv
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

D, P, MOD = 50, 18, 4096
NAMES = ["phase", "coarse_a", "coarse_b", "coarse"]


def tick():
    """Nomor bin dari waktu simulasi (referensi independen)."""
    return int(get_sim_time(unit="ps")) // D


def read(dut):
    return {s: int(getattr(dut, s).value) for s in NAMES + ["fine_valid", "valid"]}


async def release(dut, p):
    """Tahan reset, lepas di tengah bin fase p. Hasil: nomor siklus coarse 0."""
    dut.reset_n.value = 0
    now = int(get_sim_time(unit="ps"))
    n = now // D + 1
    while n % P != p:
        n += 1
    await Timer(n * D + D // 2 - now, "ps")
    assert int(dut.coarse_a.value) == 0 and int(dut.coarse_b.value) == 0
    dut.reset_n.value = 1
    return n // P + (0 if p == 0 else 1)


def check(dut, k0):
    n = tick()
    p, k = n % P, (n // P - k0) % MOD
    exp = dict(phase=p, coarse_a=(k + (p >= 1)) % MOD,
               coarse_b=(k + (p >= 10)) % MOD, coarse=k, fine_valid=1, valid=1)
    got = read(dut)
    assert got == exp, f"tick {n}: expected {exp}, got {got}"
    return got


@cocotb.test()
async def test_startup_and_wrap(dut):
    """Startup, lalu 4100 periode termasuk rollover 12-bit."""
    dut.reset_n.value = 0
    await Timer(D // 2, "ps")
    dut.reset_n.value = 1
    prev, rows, seen, wraps = None, [], set(), 0
    for _ in range(4100 * P):
        await Timer(D, "ps")
        g = check(dut, 0)
        stamp = g["coarse"] * P + g["phase"]
        if prev is not None:
            assert (stamp - prev) % (MOD * P) == 1, f"loncat {prev} -> {stamp}"
            wraps += stamp < prev
        prev = stamp
        seen.add(g["phase"])
        if MOD - 1 <= tick() // P <= MOD:
            rows.append([tick() * D] + [g[s] for s in NAMES])
    assert len(seen) == P and wraps >= 1
    with open("waveform.csv", "w", newline="") as f:
        csv.writer(f).writerows([["time_ps"] + NAMES] + rows)


@cocotb.test()
async def test_release_while_q0_low(dut):
    """Lepas reset di fase 0, 10, 13, 17: tetap selaras."""
    for p in [0, 10, 13, 17]:
        k0 = await release(dut, p)
        for _ in range(5 * P):
            await Timer(D, "ps")
            check(dut, k0)


@cocotb.test()
async def test_release_while_q0_high(dut):
    """Lepas reset di fase 1, 5, 9: timebase diharapkan tidak selaras."""
    for p in [1, 5, 9]:
        await release(dut, p)
        stamps = []
        for _ in range(5 * P):
            await Timer(D, "ps")
            g = read(dut)
            stamps.append(g["coarse"] * P + g["phase"])
        bad = sum((b - a) % (MOD * P) != 1 for a, b in zip(stamps, stamps[1:]))
        dut._log.info(f"lepas reset di fase {p}: {bad} loncatan timestamp")
        assert bad > 0
