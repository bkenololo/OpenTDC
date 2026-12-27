import os
import random
import cocotb
from cocotb.triggers import Timer

WIDTH = int(os.environ["WIDTH"])
ONES = (1 << WIDTH) - 1
ALT = int("10" * (WIDTH // 2), 2)


class Bench:
    """Driver + reference model independen."""
    def __init__(self, dut):
        self.dut = dut
        self.sig = dict(reset_n=0, coarse_data=0, start_event=0, stop_event=0)
        self.start = 0
        self.stop = 0

    async def drive(self, **changes):
        old = dict(self.sig)
        self.sig.update(changes)
        for name, value in changes.items():
            getattr(self.dut, name).value = value
        await Timer(1, "ns")
        if not self.sig["reset_n"]:
            self.start = self.stop = 0
        else:
            if self.sig["start_event"] and not old["start_event"]:
                self.start = self.sig["coarse_data"]
            if self.sig["stop_event"] and not old["stop_event"]:
                self.stop = self.sig["coarse_data"]
        got = (int(self.dut.start_coarse.value), int(self.dut.stop_coarse.value))
        exp = (self.start, self.stop)
        assert got == exp, f"{changes}: expected {exp}, got {got}"


async def init(dut):
    assert len(dut.coarse_data) == WIDTH, "WIDTH DUT tidak sesuai"
    b = Bench(dut)
    await b.drive(**b.sig)
    await b.drive(reset_n=1)
    return b


async def capture(b, value, start=False, stop=False):
    await b.drive(coarse_data=value)
    ev = {}
    if start:
        ev["start_event"] = 1
    if stop:
        ev["stop_event"] = 1
    await b.drive(**ev)
    await b.drive(coarse_data=value ^ ONES)
    await b.drive(start_event=0, stop_event=0)


@cocotb.test()
async def test_reset(dut):
    """Reset asinkron dan reset setelah capture."""
    b = await init(dut)
    await capture(b, ONES, start=True, stop=True)
    await b.drive(reset_n=0)
    await b.drive(coarse_data=ONES)
    await b.drive(start_event=1, stop_event=1)
    await b.drive(reset_n=1)


@cocotb.test()
async def test_banks_and_patterns(dut):
    """START/STOP independen, simultan, pola khusus."""
    b = await init(dut)
    for p in [0, ONES, ALT, ALT ^ ONES]:
        await capture(b, p, start=True)
        await capture(b, p ^ ONES, stop=True)
        await capture(b, p, start=True, stop=True)


@cocotb.test()
async def test_bit_order(dut):
    """Setiap bit tetap di posisinya; paruh atas/bawah tidak tertukar."""
    b = await init(dut)
    for i in range(WIDTH):
        await capture(b, 1 << i, start=True)
        await capture(b, ONES ^ (1 << i), stop=True)
    half = WIDTH // 2
    await capture(b, (0x5 << half) | 0x3, start=True, stop=True)


@cocotb.test()
async def test_random(dut):
    """Urutan sinyal dan data acak, seed tetap."""
    rng = random.Random(12345)
    b = await init(dut)
    for _ in range(20000):
        name = rng.choice(["coarse_data", "start_event", "stop_event", "reset_n"])
        if name == "coarse_data":
            value = rng.getrandbits(WIDTH)
        elif name == "reset_n":
            value = 0 if rng.random() < 0.05 else 1
        else:
            value = b.sig[name] ^ 1
        await b.drive(**{name: value})
