import csv
import random
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

BIN, P = 50, 18
TICKS = 4096 * P
WRAP = TICKS * BIN


def now():
    return int(get_sim_time(unit="ps"))


def at(tick, off):
    return tick * BIN + off


async def goto(t):
    await Timer(t - now(), "ps")


def outputs(dut):
    return (int(dut.interval_ps.value), int(dut.start_valid.value),
            int(dut.stop_valid.value))


async def reset(dut, p=0):
    """Reset, lepas di tengah bin fase p (Q0 = 0). Hasil: siklus coarse 0."""
    dut.reset_n.value = 0
    dut.start_event.value = 0
    dut.stop_event.value = 0
    dut.flip.value = 0
    n = now() // BIN + 2
    while n % P != p:
        n += 1
    await goto(at(n, 25))
    assert outputs(dut) == (0, 0, 0), f"saat reset: {outputs(dut)}"
    dut.reset_n.value = 1
    await Timer(1, "ps")
    return n // P + (0 if p == 0 else 1)


def captured(dut, name):
    coarse = int(getattr(dut.core, name + "_coarse").value)
    return coarse * P + int(getattr(dut.core, name + "_phase").value)


async def measure(dut, k0, t1, t2):
    await goto(t1)
    dut.start_event.value = 1
    if t2 == t1:
        dut.stop_event.value = 1
    else:
        await goto(t2)
        dut.stop_event.value = 1
    await Timer(1, "ps")
    exp = ((t2 // BIN - t1 // BIN) * BIN % WRAP, 1, 1)
    assert outputs(dut) == exp, f"t1={t1} t2={t2}: expected {exp}, got {outputs(dut)}"
    assert captured(dut, "start") == (t1 // BIN - k0 * P) % TICKS, f"timestamp START t={t1}"
    assert captured(dut, "stop") == (t2 // BIN - k0 * P) % TICKS, f"timestamp STOP t={t2}"
    dut.start_event.value = 0
    dut.stop_event.value = 0
    await Timer(1, "ps")


def base():
    return now() // BIN + 3


@cocotb.test()
async def test_startup_reset(dut):
    """Startup dan reset, dilepas saat Q0 = 0."""
    for p in [0, 10, 13, 17]:
        k0 = await reset(dut, p)
        n = base()
        await measure(dut, k0, at(n, 10), at(n + 100, 30))
    await reset(dut)


@cocotb.test()
async def test_acquisition_and_retention(dut):
    """START/STOP independen, rising edge saja, hasil ditahan."""
    k0 = await reset(dut)
    n = base()
    await goto(at(n, 20))
    dut.start_event.value = 1
    await Timer(1, "ps")
    assert outputs(dut)[1:] == (1, 0)
    s = captured(dut, "start")
    assert s == (n - k0 * P) % TICKS
    await goto(at(n + 500, 20))
    dut.start_event.value = 0
    await Timer(1, "ps")
    assert captured(dut, "start") == s and outputs(dut)[1:] == (1, 0)
    await goto(at(n + 600, 20))
    dut.stop_event.value = 1
    await Timer(1, "ps")
    held = outputs(dut)
    assert held == (600 * BIN, 1, 1) and captured(dut, "start") == s
    await goto(at(n + 900, 20))
    dut.stop_event.value = 0
    await goto(at(n + 2000, 20))
    assert outputs(dut) == held, "hasil berubah saat RO berjalan"


@cocotb.test()
async def test_directed(dut):
    """Nol, sub-bin, 1 bin, 1 periode, banyak cycle, 1 us, rollover."""
    k0 = await reset(dut)
    cases = [(0, 20, 20), (0, 10, 40), (1, 45, 5), (1, 20, 20), (18, 20, 20),
             (7, 20, 20), (180, 20, 20), (20000, 20, 20)]
    for d, o1, o2 in cases:
        n = base()
        await measure(dut, k0, at(n, o1), at(n + d, o2))
    for d in [1, 50, 200, 20000]:
        n = base()
        n += (TICKS - d // 2 - (n - k0 * P)) % TICKS
        await measure(dut, k0, at(n, 20), at(n + d, 20))


@cocotb.test()
async def test_range(dut):
    """Sweep 0 sampai 1 us."""
    k0 = await reset(dut)
    for d in list(range(0, 20001, 97)) + [20000]:
        n = base()
        await measure(dut, k0, at(n, 15), at(n + d, 35))


@cocotb.test()
async def test_invalid_capture(dut):
    """Pola tap rusak membuat valid = 0 hanya pada bank terkait."""
    seq, state = [], 0b010101010
    for i in range(P):
        seq.append(state)
        state ^= 1 << (i % 9)
    await reset(dut)
    for bad, expected in [("start", (0, 1)), ("stop", (1, 0))]:
        for name in ["start", "stop"]:
            n = base()
            while seq[n % P] ^ 0x10 in seq:
                n += 1
            await goto(at(n, 10))
            dut.flip.value = 0x10 if name == bad else 0
            await Timer(5, "ps")
            getattr(dut, name + "_event").value = 1
            await Timer(5, "ps")
            getattr(dut, name + "_event").value = 0
            dut.flip.value = 0
        await Timer(1, "ps")
        assert outputs(dut)[1:] == expected, f"rusak={bad}: {outputs(dut)}"


@cocotb.test()
async def test_random(dut):
    """10000 pengukuran berurutan acak, seed tetap."""
    rng = random.Random(12345)
    k0 = await reset(dut)
    for _ in range(10000):
        n = now() // BIN + rng.randint(2, 40)
        d = rng.randint(0, 20000)
        o1 = rng.randint(1, 49)
        o2 = rng.randint(o1, 49) if d == 0 else rng.randint(1, 49)
        await measure(dut, k0, at(n, o1), at(n + d, o2))


@cocotb.test()
async def test_waveform(dut):
    """Simpan contoh satu pengukuran ke waveform.csv."""
    await reset(dut)
    await goto(at(base(), 10))
    rows = []
    for i in range(160):
        if i in (20, 90):
            (dut.start_event if i == 20 else dut.stop_event).value = 1
        if i in (30, 100):
            (dut.start_event if i == 30 else dut.stop_event).value = 0
        await Timer(25, "ps")
        rows.append([i * 25, int(dut.ro_taps.value) & 1, int(dut.start_event.value),
                     int(dut.stop_event.value), outputs(dut)[0]])
    with open("waveform.csv", "w", newline="") as f:
        csv.writer(f).writerows(
            [["time_ps", "q0", "start", "stop", "interval_ps"]] + rows)
