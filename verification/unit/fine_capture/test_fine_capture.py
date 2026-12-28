import random
import cocotb
from cocotb.triggers import Timer


class Model:
    """Reference model independen: dua register snapshot."""
    def __init__(self):
        self.start = 0
        self.stop = 0


async def tick():
    await Timer(1, "ns")


def check(dut, m, label):
    got = (int(dut.start_taps.value), int(dut.stop_taps.value))
    assert got == (m.start, m.stop), f"{label}: expected {(m.start, m.stop)}, got {got}"


async def init(dut):
    dut.start_event.value = 0
    dut.stop_event.value = 0
    dut.ro_taps.value = 0
    dut.reset_n.value = 0
    await tick()
    dut.reset_n.value = 1
    await tick()
    return Model()


async def pulse(dut, m, pattern, start=False, stop=False):
    dut.ro_taps.value = pattern
    await tick()
    if start:
        dut.start_event.value = 1
        m.start = pattern
    if stop:
        dut.stop_event.value = 1
        m.stop = pattern
    await tick()
    check(dut, m, "rising edge")
    dut.ro_taps.value = pattern ^ 0x1FF
    await tick()
    check(dut, m, "input RO berubah")
    dut.start_event.value = 0
    dut.stop_event.value = 0
    await tick()
    check(dut, m, "falling edge")


async def do_reset(dut, m):
    dut.reset_n.value = 0
    await tick()
    m.start = m.stop = 0
    check(dut, m, "reset asinkron")
    dut.reset_n.value = 1
    await tick()
    check(dut, m, "reset dilepas")


@cocotb.test()
async def test_reset(dut):
    """Reset kedua bank, termasuk setelah capture."""
    m = await init(dut)
    check(dut, m, "reset awal")
    await pulse(dut, m, 0x1AB, start=True, stop=True)
    await do_reset(dut, m)

    dut.reset_n.value = 0
    dut.ro_taps.value = 0x1FF
    await tick()
    dut.start_event.value = 1
    dut.stop_event.value = 1
    await tick()
    check(dut, m, "event saat reset")
    dut.reset_n.value = 1
    await tick()
    check(dut, m, "lepas reset saat event high")


@cocotb.test()
async def test_banks(dut):
    """START dan STOP independen dan simultan."""
    m = await init(dut)
    await pulse(dut, m, 0x055, start=True)
    await pulse(dut, m, 0x1AA, stop=True)
    await pulse(dut, m, 0x0F0, start=True)
    await pulse(dut, m, 0x10F, start=True, stop=True)


@cocotb.test()
async def test_all_patterns(dut):
    """Semua 512 pola pada kedua bank."""
    m = await init(dut)
    for p in range(512):
        await pulse(dut, m, p, start=True)
        await pulse(dut, m, p ^ 0x1FF, stop=True)
        await pulse(dut, m, p, start=True, stop=True)


@cocotb.test()
async def test_random_timing(dut):
    """Waktu dan jenis event acak, seed tetap."""
    rng = random.Random(12345)
    m = await init(dut)
    for _ in range(2000):
        await Timer(rng.randint(1, 50), "ns")
        start, stop = rng.choice([(True, False), (False, True), (True, True)])
        await pulse(dut, m, rng.randrange(512), start=start, stop=stop)
        if rng.random() < 0.05:
            await do_reset(dut, m)
