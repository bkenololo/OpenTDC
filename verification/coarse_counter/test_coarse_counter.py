import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer


def model_next(value):
    """Reference model: counter 12-bit ideal."""
    return (value + 1) % 4096


async def count_and_check(dut, cycles):
    expected = 0
    for i in range(cycles):
        await FallingEdge(dut.clk)
        expected = model_next(expected)
        got = int(dut.count.value)
        assert got == expected, f"clock {i+1}: expected {expected}, got {got}"


@cocotb.test()
async def test_async_reset(dut):
    """Reset asinkron, termasuk saat counter sedang menghitung."""
    cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
    dut.reset_n.value = 0
    await Timer(1, "ns")
    assert int(dut.count.value) == 0, "count bukan 0 saat reset awal"

    await FallingEdge(dut.clk)
    dut.reset_n.value = 1

    for n in [1, 5, 6, 7, 8, 62, 63, 64, 510, 511, 512]:
        await count_and_check(dut, n)

        # reset di antara dua rising edge
        await Timer(2, "ns")
        dut.reset_n.value = 0
        await Timer(1, "ns")
        assert int(dut.count.value) == 0, f"reset tidak asinkron (n={n})"

        # ditahan beberapa clock, harus tetap 0
        for _ in range(3):
            await FallingEdge(dut.clk)
            assert int(dut.count.value) == 0, f"count berubah saat reset (n={n})"
        dut.reset_n.value = 1

    await count_and_check(dut, 20)


async def start_and_release(dut):
    cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
    dut.reset_n.value = 0
    await FallingEdge(dut.clk)
    dut.reset_n.value = 1


@cocotb.test()
async def test_clock_edges(dut):
    """Naik di rising edge, diam di falling edge."""
    await start_and_release(dut)
    expected = 0
    for _ in range(100):
        await RisingEdge(dut.clk)
        await Timer(1, "ns")
        expected = model_next(expected)
        assert int(dut.count.value) == expected, "salah setelah rising edge"
        await FallingEdge(dut.clk)
        await Timer(1, "ns")
        assert int(dut.count.value) == expected, "berubah di falling edge"


@cocotb.test()
async def test_long_count(dut):
    """8192 increment, batas carry, dan rollover."""
    await start_and_release(dut)
    expected = 0
    seen = set()
    for i in range(8192):
        await FallingEdge(dut.clk)
        previous = expected
        expected = model_next(expected)
        got = int(dut.count.value)
        assert got == expected, f"clock {i+1}: expected {expected}, got {got}"
        seen.add((previous, got))
    for pair in [(7, 8), (63, 64), (511, 512), (4095, 0)]:
        assert pair in seen, f"transisi {pair} tidak terjadi"
