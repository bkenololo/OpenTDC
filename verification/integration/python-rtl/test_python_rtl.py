"""Issue #12: Python ideal model vs OpenTDC RTL core."""
import csv
import random
from collections import Counter

import cocotb
from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

from models import config
from models.coarse_fine_reconstruction.timestamp_reconstruction import (
    TimestampReconstruction,
)

SEED = config.RANDOM_SEED
BIN = 50
PERIOD = 900
WRAP = 4096 * PERIOD
N_SHORT = 10_000
N_LONG = 200
PULSE = 5


def off_edge(t):
    """Events exactly on a RO transition are excluded (race in simulation)."""
    return t + 1 if t % BIN == 0 else t


def make_dataset():
    """Return (kind, start_ps, stop_ps) in increasing time order."""
    rng = random.Random(SEED)
    cases = []
    now = 2000

    def add(kind, start, interval):
        nonlocal now
        start = off_edge(start)
        stop = off_edge(start + interval)
        assert start > now and 10 <= stop - start < WRAP
        cases.append((kind, start, stop))
        now = stop + PULSE

    def next_cycle():
        return (now // PERIOD + 2) * PERIOD

    # Every START phase against every STOP phase, near both bin edges
    for p in range(18):
        for q in range(18):
            base = next_cycle()
            off = 1 if (p + q) % 2 else BIN - 1
            add("phase", base + p * BIN + off, 2 * PERIOD + (q - p) * BIN)
    # Coarse-cycle boundary
    for a in (-49, -1, 1, 49):
        for b in (-49, -1, 1, 49):
            add("cycle", next_cycle() + a, 3 * PERIOD + b - a)
    # Counter rollover: START before the wrap, STOP after it
    for k, d in enumerate((1, 49, 51, 451, 899, 1801), start=1):
        add("rollover", k * WRAP - d, d + 1 + 137 * k)
    # Long intervals up to near full range
    for interval in (999_983, 1_000_017, WRAP - 1_801, WRAP - 901):
        add("range", now + 1013, interval)
    for _ in range(N_SHORT):
        add("random_short", now + rng.randint(10, 3000), rng.randint(10, 20_000))
    for _ in range(N_LONG):
        add("random_long", now + rng.randint(10, 3000), rng.randint(20_000, 1_000_000))
    return cases


async def wait_until(t):
    delta = t - int(get_sim_time(unit="ps"))
    assert delta > 0
    await Timer(delta, unit="ps")


async def pulse(signal, t):
    await wait_until(t)
    signal.value = 1
    await Timer(PULSE, unit="ps")
    signal.value = 0


def read(signal):
    value = signal.value
    return int(value) if value.is_resolvable else -1


@cocotb.test()
async def python_rtl_agreement(dut):
    model = TimestampReconstruction()
    assert (model.stages, model.num_phases, model.bits) == (9, 18, 12)
    assert model.period_ps == PERIOD and model.timestamp_modulus_ps == WRAP

    dut.start_event.value = 0
    dut.stop_event.value = 0
    dut.reset_n.value = 0
    await Timer(10, unit="ps")  # release while Q0 = 0 (before 50 ps)
    dut.reset_n.value = 1

    fields = ["kind", "start_ps", "stop_ps", "true_ps",
              "py_start_coarse", "py_start_phase", "py_stop_coarse",
              "py_stop_phase", "py_interval_ps",
              "rtl_start_coarse", "rtl_start_phase", "rtl_stop_coarse",
              "rtl_stop_phase", "rtl_interval_ps",
              "start_valid", "stop_valid", "match", "quant_error_ps"]
    rows = []
    core = dut.core
    for kind, start, stop in make_dataset():
        await pulse(dut.start_event, start)
        await pulse(dut.stop_event, stop)
        await ReadOnly()

        ref = model.measure_events(start, stop)
        py = (ref.start.coarse, ref.start.fine_phase, ref.stop.coarse,
              ref.stop.fine_phase, round(ref.interval_ps))
        rtl = (read(core.start_coarse), read(core.start_phase),
               read(core.stop_coarse), read(core.stop_phase),
               read(dut.interval_ps))
        valid = (read(dut.start_valid), read(dut.stop_valid))
        match = py == rtl and valid == (1, 1)
        error = rtl[4] - (stop - start) if match else ""
        rows.append([kind, start, stop, stop - start, *py, *rtl, *valid,
                     int(match), error])

    with open("results.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)

    bad = [r for r in rows if not r[-2]]
    errors = [r[-1] for r in rows if r[-2]]
    random_errors = [r[-1] for r in rows if r[-2] and r[0].startswith("random")]
    hist = Counter((e + BIN) // 5 * 5 - BIN for e in random_errors)
    with open("error_histogram.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["error_bin_low_ps", "count"])
        writer.writerows(sorted(hist.items()))

    lines = [f"seed={SEED} cases={len(rows)} mismatches={len(bad)}"]
    for kind in dict.fromkeys(r[0] for r in rows):
        group = [r for r in rows if r[0] == kind]
        lines.append(f"  {kind}: {len(group)} cases, "
                     f"{sum(not r[-2] for r in group)} mismatches")
    if errors:
        n = len(random_errors)
        if n:
            mean = sum(random_errors) / n
            rms = (sum(e * e for e in random_errors) / n) ** 0.5
            lines.append(f"random quantization error: n={n} mean={mean:.2f} ps "
                         f"rms={rms:.2f} ps (ideal 20.41)")
        lines.append(f"error range (matched): {min(errors)} .. {max(errors)} ps")
    summary = "\n".join(lines)
    with open("summary.txt", "w") as f:
        f.write(summary + "\n")
    dut._log.info("\n%s", summary)
    for row in bad[:10]:
        dut._log.info("MISMATCH %s", dict(zip(fields, row)))

    assert not bad, f"{len(bad)} mismatches, see results.csv"
