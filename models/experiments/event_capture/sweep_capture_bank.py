
"""4.1 - Shared capture bank characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_bank import SharedCaptureBank

OUTPUT = Path("models/results/event_capture/4.1_capture_bank")
BUSY_TIMES = [0, 20, 50, 80, 100, 120, 150, 200, 300]
SPACINGS = sorted(set(range(0, 301, 5)) | {busy + offset for busy in BUSY_TIMES for offset in (-1, 0, 1) if 0 <= busy + offset <= 300})
BLUE = "#58a6ff"
GREEN = "#3fb950"
RED = "#f85149"
ORANGE = "#d29922"
GRAY = "#8b949e"

plt.style.use("dark_background")
plt.rcParams.update({
    "figure.facecolor": "#0d1117",
    "axes.facecolor": "#161b22",
    "savefig.facecolor": "#0d1117",
    "axes.edgecolor": "#30363d",
    "grid.color": "#30363d",
    "axes.grid": True,
    "axes.axisbelow": True,
    "font.size": 10,
})

def save_figure(fig, name):
    fig.tight_layout()
    fig.savefig(OUTPUT / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

# Independent reference state for samples away from transition boundaries.
def reference_state(time_ps, delay_ps, stages=9, bits=12, initial_phase=0):
    transitions = math.floor(time_ps / delay_ps)
    cycles, phase = divmod(initial_phase + transitions, 2 * stages)
    coarse = cycles % (2 ** bits)
    gray = coarse ^ (coarse >> 1)
    half, position = divmod(phase, stages)
    pattern = tuple((i % 2) ^ half ^ int(i < position) for i in range(stages))

    return coarse, gray, phase, pattern

def snapshot_matches(snapshot, delay_ps, initial_phase=0):
    expected = reference_state(snapshot.time_ps, delay_ps, initial_phase=initial_phase)
    actual = (snapshot.coarse_binary, snapshot.coarse_gray, snapshot.fine_phase, snapshot.fine_pattern)
    return actual == expected

# E1 - Nominal snapshot correctness.
def sweep_snapshots():
    bank = SharedCaptureBank()
    rows = []

    for transition in range(72):
        time = (transition + 0.5) * 50
        snapshot = bank.snapshot_at("START", time)
        coarse, gray, phase, pattern = reference_state(time, 50)

        rows.append({
            "transition": transition,
            "time_ps": time,
            "coarse_binary": snapshot.coarse_binary,
            "expected_coarse": coarse,
            "coarse_gray": snapshot.coarse_gray,
            "expected_gray": gray,
            "fine_phase": snapshot.fine_phase,
            "expected_phase": phase,
            "fine_pattern": "".join(map(str, snapshot.fine_pattern)),
            "expected_pattern": "".join(map(str, pattern)),
            "decoded_phase": bank.decoder.decode(snapshot.fine_pattern),
            "snapshot_pass": snapshot_matches(snapshot, 50),
            "decoder_pass": bank.decoder.decode(snapshot.fine_pattern) == phase,
        })

    return pd.DataFrame(rows)

# E2 - Continuous operation with and without acquisition.
def sweep_continuous_operation():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        bank = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay), busy_time_ps=80)
        control = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay))

        for index in range(100):
            start_time = index * 2000 + 12.5
            stop_time = start_time + 1000
            start = bank.capture("START", start_time)
            stop = bank.capture("STOP", stop_time)
            pair = bank.consume(stop_time + 80)

            for result in (start, stop):
                snapshot = result.snapshot
                expected = control.snapshot_at(snapshot.event, snapshot.time_ps)

                rows.append({
                    "pvt": pvt.name,
                    "pair_index": index,
                    "event": snapshot.event,
                    "time_ps": snapshot.time_ps,
                    "coarse_binary": snapshot.coarse_binary,
                    "control_coarse": expected.coarse_binary,
                    "fine_phase": snapshot.fine_phase,
                    "control_phase": expected.fine_phase,
                    "continuous_pass": snapshot == expected,
                    "oracle_pass": snapshot_matches(snapshot, delay),
                    "pair_consumed": pair == (start.snapshot, stop.snapshot),
                })

    return pd.DataFrame(rows)

# E3 - Storage integrity and invalid sequence handling.
def sweep_storage_integrity():
    rows = []

    for busy in BUSY_TIMES:
        bank = SharedCaptureBank(busy_time_ps=busy)
        start_time = 5237
        stop_time = 7357
        start = bank.capture("START", start_time)
        bank.advance(start_time + busy)

        start_saved = bank.start_snapshot == start.snapshot
        duplicate = bank.capture("START", start_time + busy)
        duplicate_rejected = duplicate.status == "invalid_sequence"
        start_preserved = bank.start_snapshot == start.snapshot

        stop = bank.capture("STOP", stop_time)
        preserved_during_stop = bank.start_snapshot == start.snapshot
        bank.advance(stop_time + busy)

        pair_ready = bank.measurement_ready(stop_time + busy)
        preserved_after_stop = bank.start_snapshot == start.snapshot
        stop_saved = bank.stop_snapshot == stop.snapshot
        blocked = bank.capture("START", stop_time + busy)
        blocked_before_consume = blocked.status == "invalid_sequence"

        pair = bank.consume(stop_time + busy)
        pair_correct = pair == (start.snapshot, stop.snapshot)
        storage_cleared = bank.start_snapshot is None and bank.stop_snapshot is None and bank.pending is None
        state_reset = bank.state == "waiting_start"

        checks = [start_saved, duplicate_rejected, start_preserved, preserved_during_stop, pair_ready, preserved_after_stop, stop_saved, blocked_before_consume, pair_correct, storage_cleared, state_reset]

        rows.append({
            "busy_time_ps": busy,
            "start_saved": start_saved,
            "duplicate_start_rejected": duplicate_rejected,
            "start_preserved": start_preserved,
            "start_preserved_during_stop": preserved_during_stop,
            "pair_ready": pair_ready,
            "start_preserved_after_stop": preserved_after_stop,
            "stop_saved": stop_saved,
            "new_start_blocked_before_consume": blocked_before_consume,
            "pair_correct": pair_correct,
            "storage_cleared": storage_cleared,
            "state_reset": state_reset,
            "integrity_pass": all(checks),
        })

    return pd.DataFrame(rows)

# E4 - Busy-time and event-spacing sensitivity.
def sweep_busy_time():
    rows = []

    for busy in BUSY_TIMES:
        for spacing in SPACINGS:
            bank = SharedCaptureBank(busy_time_ps=busy)
            start = bank.capture("START", 1000)
            stop = bank.capture("STOP", 1000 + spacing)
            expected = spacing >= busy

            if stop.accepted:
                pair = bank.consume(1000 + spacing + busy)
                storage_pass = pair == (start.snapshot, stop.snapshot)
            else:
                storage_pass = bank.pending == start.snapshot and bank.stop_snapshot is None

            rows.append({
                "busy_time_ps": busy,
                "spacing_ps": spacing,
                "timing_margin_ps": spacing - busy,
                "expected_acceptance": expected,
                "actual_acceptance": stop.accepted,
                "capture_status": stop.status,
                "storage_pass": storage_pass,
                "acceptance_pass": stop.accepted == expected and start.accepted,
                "target_100ps_pass": busy <= 100,
            })

    return pd.DataFrame(rows)

# E5 - Fine and coarse rollover capture.
def sweep_rollover():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()

        for cycle in (1, 4095, 4096, 4097, 8192):
            bank = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay), busy_time_ps=0)
            boundary = cycle * 18 * delay
            start = bank.capture("START", boundary - delay / 2).snapshot
            stop = bank.capture("STOP", boundary + delay / 2).snapshot
            pair = bank.consume(stop.time_ps)

            coarse_pass = start.coarse_binary == (cycle - 1) % 4096 and stop.coarse_binary == cycle % 4096
            phase_pass = start.fine_phase == 17 and stop.fine_phase == 0
            gray_distance = (start.coarse_gray ^ stop.coarse_gray).bit_count()

            rows.append({
                "pvt": pvt.name,
                "absolute_cycle": cycle,
                "boundary_ps": boundary,
                "start_time_ps": start.time_ps,
                "stop_time_ps": stop.time_ps,
                "start_coarse": start.coarse_binary,
                "stop_coarse": stop.coarse_binary,
                "start_phase": start.fine_phase,
                "stop_phase": stop.fine_phase,
                "gray_hamming_distance": gray_distance,
                "counter_rollover": cycle % 4096 == 0,
                "coarse_pass": coarse_pass,
                "phase_pass": phase_pass,
                "gray_pass": gray_distance == 1,
                "pair_pass": pair == (start, stop),
                "rollover_pass": coarse_pass and phase_pass and gray_distance == 1 and pair == (start, stop),
            })

    return pd.DataFrame(rows)

# E6 - Snapshot compatibility across PVT and initial phases.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()

        for initial_phase in range(18):
            bank = SharedCaptureBank(FreeRunningRO(stage_delay_ps=delay, initial_phase=initial_phase))

            for transition in range(72):
                time = (transition + 0.5) * delay
                snapshot = bank.snapshot_at("START", time)

                rows.append({
                    "pvt": pvt.name,
                    "process": pvt.process,
                    "voltage_v": pvt.voltage_v,
                    "temperature_c": pvt.temperature_c,
                    "scale": pvt.scale,
                    "stage_delay_ps": delay,
                    "initial_phase": initial_phase,
                    "transition": transition,
                    "time_ps": time,
                    "coarse_binary": snapshot.coarse_binary,
                    "coarse_gray": snapshot.coarse_gray,
                    "fine_phase": snapshot.fine_phase,
                    "snapshot_pass": snapshot_matches(snapshot, delay, initial_phase),
                    "decoder_pass": bank.decoder.decode(snapshot.fine_pattern) == snapshot.fine_phase,
                })

    return pd.DataFrame(rows)

# E7 - Repeated acquisition without timebase reset.
def sweep_repeated_acquisition():
    bank = SharedCaptureBank(busy_time_ps=80)
    rows = []

    for index in range(5000):
        start_time = index * 1000 + 12.5
        stop_time = start_time + 100
        start = bank.capture("START", start_time)
        stop = bank.capture("STOP", stop_time)
        pair = bank.consume(stop_time + 80)

        rows.append({
            "pair_index": index,
            "start_time_ps": start_time,
            "stop_time_ps": stop_time,
            "start_coarse": start.snapshot.coarse_binary,
            "stop_coarse": stop.snapshot.coarse_binary,
            "start_phase": start.snapshot.fine_phase,
            "stop_phase": stop.snapshot.fine_phase,
            "start_accepted": start.accepted,
            "stop_accepted": stop.accepted,
            "start_snapshot_pass": snapshot_matches(start.snapshot, 50),
            "stop_snapshot_pass": snapshot_matches(stop.snapshot, 50),
            "pair_pass": pair == (start.snapshot, stop.snapshot),
            "ready_for_next_pair": bank.state == "waiting_start",
        })

    return pd.DataFrame(rows)

def plot_snapshots(data):
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    time = data["time_ps"] / 1000

    axes[0].step(time, data["coarse_binary"], where="mid", color=BLUE, label="Captured")
    axes[0].scatter(time, data["expected_coarse"], color=GREEN, s=8, label="Expected")
    axes[0].set_ylabel("Coarse count")
    axes[0].legend()

    axes[1].step(time, data["fine_phase"], where="mid", color=ORANGE)
    axes[1].set_ylabel("Fine phase")

    patterns = np.array([[int(bit) for bit in pattern] for pattern in data["fine_pattern"]]).T
    axes[2].imshow(patterns, aspect="auto", interpolation="nearest", cmap="Blues", extent=[0, 3.6, 8.5, -0.5])
    axes[2].set_yticks(range(9), labels=[f"Q{i}" for i in range(9)])
    axes[2].set_xlabel("Event time (ns)")
    axes[2].set_ylabel("Raw phase taps")

    fig.suptitle("Nominal Capture Snapshot Correctness", fontsize=14)
    save_figure(fig, "snapshot_correctness")

def plot_continuous(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    selected = data[(data["pvt"] == "PVT01") & (data["pair_index"] < 10)]
    time = selected["time_ps"] / 1000

    axes[0].plot(time, selected["control_coarse"], color=BLUE, label="Control")
    axes[0].scatter(time, selected["coarse_binary"], color=GREEN, s=20, label="With acquisition")
    axes[0].set_xlabel("Time (ns)")
    axes[0].set_ylabel("Coarse count")
    axes[0].set_title("Continuous counter operation")
    axes[0].legend()

    errors = data.groupby("pvt")["continuous_pass"].apply(lambda values: (~values).sum())
    axes[1].bar(errors.index, errors.values, color=RED)
    axes[1].set_ylim(0, 1)
    axes[1].set_ylabel("Snapshot mismatches")
    axes[1].set_title("Acquisition-induced errors")
    axes[1].tick_params(axis="x", rotation=45)

    fig.suptitle("Timebase Continuity During Event Acquisition", fontsize=14)
    save_figure(fig, "continuous_operation")

def plot_storage(data):
    columns = ["start_saved", "duplicate_start_rejected", "start_preserved", "start_preserved_during_stop", "pair_ready", "start_preserved_after_stop", "stop_saved", "new_start_blocked_before_consume", "pair_correct", "storage_cleared", "state_reset"]
    matrix = data[columns].to_numpy(dtype=int).T
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.imshow(matrix, aspect="auto", cmap="RdYlGn", vmin=0, vmax=1)
    ax.set_xticks(range(len(data)), labels=data["busy_time_ps"])
    ax.set_yticks(range(len(columns)), labels=[column.replace("_", " ") for column in columns])
    ax.set_xlabel("Capture busy time (ps)")
    ax.grid(False)

    for row in range(matrix.shape[0]):
        for col in range(matrix.shape[1]):
            ax.text(col, row, "PASS" if matrix[row, col] else "FAIL", ha="center", va="center", fontsize=8, color="black")

    ax.set_title("Persistent Storage Integrity")
    save_figure(fig, "storage_integrity")

def plot_busy_time(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    matrix = data.pivot(index="busy_time_ps", columns="spacing_ps", values="actual_acceptance").astype(int)
    axes[0].pcolormesh(matrix.columns, matrix.index, matrix.values, cmap="RdYlGn", vmin=0, vmax=1, shading="nearest")
    axes[0].plot([0, 300], [0, 300], "--", color=GRAY, label="Spacing = busy time")
    axes[0].axvline(100, color=BLUE, linestyle=":", label="100 ps target")
    axes[0].set_xlabel("START-STOP spacing (ps)")
    axes[0].set_ylabel("Capture busy time (ps)")
    axes[0].set_title("Acceptance region")
    axes[0].legend()

    selected = data[data["spacing_ps"] == 100]
    colors = [GREEN if value else RED for value in selected["actual_acceptance"]]
    axes[1].bar(selected["busy_time_ps"].astype(str), selected["timing_margin_ps"], color=colors)
    axes[1].axhline(0, color=GRAY)
    axes[1].set_xlabel("Capture busy time (ps)")
    axes[1].set_ylabel("Timing margin (ps)")
    axes[1].set_title("Margin at minimum target spacing")

    fig.suptitle("Shared Capture Resource Availability", fontsize=14)
    save_figure(fig, "busy_time_sensitivity")

def plot_rollover(data):
    fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    bank = SharedCaptureBank(busy_time_ps=0)
    boundary = 4096 * 900
    times = boundary + np.arange(-4, 4) * 50 + 25
    snapshots = [bank.snapshot_at("START", time) for time in times]
    relative = times - boundary

    axes[0].step(relative, [snapshot.coarse_binary for snapshot in snapshots], where="mid", color=BLUE)
    axes[0].set_ylabel("Coarse count")
    axes[0].set_title("12-bit counter rollover")

    axes[1].step(relative, [snapshot.fine_phase for snapshot in snapshots], where="mid", color=ORANGE)
    axes[1].set_ylabel("Fine phase")
    axes[1].set_xlabel("Time relative to rollover (ps)")

    for ax in axes:
        ax.axvline(0, color=GRAY, linestyle="--")

    fig.suptitle(f"Rollover Capture Validation: {data['rollover_pass'].sum()}/{len(data)} PASS", fontsize=14)
    save_figure(fig, "rollover_capture")

def plot_pvt(data):
    fig, ax = plt.subplots(figsize=(11, 5))
    grouped = data.groupby("pvt").agg(total=("snapshot_pass", "size"), passed=("snapshot_pass", "sum"))
    bars = ax.bar(grouped.index, grouped["passed"], color=GREEN)
    ax.bar_label(bars, padding=3, fontsize=9)
    ax.set_ylim(0, grouped["total"].max() * 1.15)
    ax.set_ylabel("Correct snapshots")
    ax.set_xlabel("PVT condition")
    ax.set_title("Capture Compatibility Across PVT and Initial Phases")
    save_figure(fig, "pvt_compatibility")

def plot_repeated(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(data["pair_index"], data["start_coarse"], color=BLUE)
    axes[0].set_xlabel("Measurement pair index")
    axes[0].set_ylabel("START coarse count")
    axes[0].set_title("Repeated acquisition across rollover")

    valid = data[["start_snapshot_pass", "stop_snapshot_pass", "pair_pass", "ready_for_next_pair"]].all(axis=1)
    axes[1].plot(data["pair_index"], valid.astype(int).cumsum(), color=GREEN, label="Successful pairs")
    axes[1].plot(data["pair_index"], data["pair_index"] + 1, "--", color=GRAY, label="Expected")
    axes[1].set_xlabel("Measurement pair index")
    axes[1].set_ylabel("Cumulative successful pairs")
    axes[1].set_title("Acquisition reliability")
    axes[1].legend()

    fig.suptitle("Repeated Measurement Pair Validation", fontsize=14)
    save_figure(fig, "repeated_acquisition")

def write_summary(snapshots, continuous, storage, busy, rollover, pvt, repeated):
    snapshot_pass = snapshots[["snapshot_pass", "decoder_pass"]].all(axis=1)
    continuous_pass = continuous[["continuous_pass", "oracle_pass", "pair_consumed"]].all(axis=1)
    busy_pass = busy[["storage_pass", "acceptance_pass"]].all(axis=1)
    pvt_pass = pvt[["snapshot_pass", "decoder_pass"]].all(axis=1)
    repeated_pass = repeated[["start_accepted", "stop_accepted", "start_snapshot_pass", "stop_snapshot_pass", "pair_pass", "ready_for_next_pair"]].all(axis=1)

    checks = [
        ("E1 - Snapshot correctness", snapshot_pass),
        ("E2 - Continuous operation", continuous_pass),
        ("E3 - Storage integrity", storage["integrity_pass"]),
        ("E4 - Busy-time sensitivity", busy_pass),
        ("E5 - Rollover capture", rollover["rollover_pass"]),
        ("E6 - PVT compatibility", pvt_pass),
        ("E7 - Repeated acquisition", repeated_pass),
    ]

    lines = [
        "4.1 - SHARED CAPTURE BANK ARCHITECTURE",
        "Architecture: Fixed Shared Capture Bank",
        "Raw snapshot width: 21 bits",
        "Nominal assumed busy time: 80 ps",
        "Minimum target event spacing: 100 ps",
        "Nominal assumed timing margin: 20 ps",
        "",
    ]

    for name, values in checks:
        lines.append(f"{name}: {values.sum()}/{len(values)} PASS")

    lines.extend([
        "",
        f"Overall validation: {'PASS' if all(values.all() for _, values in checks) else 'FAIL'}",
        f"Snapshot mismatches: {(~snapshot_pass).sum()}",
        f"Acquisition-induced mismatches: {(~continuous_pass).sum()}",
        f"Storage integrity failures: {(~storage['integrity_pass']).sum()}",
        f"Busy-time classification failures: {(~busy_pass).sum()}",
        f"Rollover failures: {(~rollover['rollover_pass']).sum()}",
        f"Repeated acquisition failures: {(~repeated_pass).sum()}",
        "",
        "BUSY-TIME SENSITIVITY AT 100 PS SPACING",
    ])

    for _, row in busy[busy["spacing_ps"] == 100].iterrows():
        lines.append(f"Busy time {row['busy_time_ps']:.0f} ps: margin {row['timing_margin_ps']:.0f} ps, {'PASS' if row['actual_acceptance'] else 'FAIL'}")

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "Atomic ideal snapshots; metastability and sampling skew excluded.",
        "Busy time is an assumed parameter, not measured hardware timing.",
        "Coarse counter increments at fine-phase rollover.",
        "Persistent START and STOP storage is a proposed functional implementation.",
        "Only one outstanding measurement pair is supported.",
        "PVT scales the RO stage delay but not capture-bank busy time.",
        "No physical area, power, timing, or throughput claim.",
        "Repeated acquisition uses deterministic event spacing.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    snapshots = sweep_snapshots()
    continuous = sweep_continuous_operation()
    storage = sweep_storage_integrity()
    busy = sweep_busy_time()
    rollover = sweep_rollover()
    pvt = sweep_pvt()
    repeated = sweep_repeated_acquisition()

    datasets = {
        "snapshot_results": snapshots,
        "continuous_operation_results": continuous,
        "storage_integrity_results": storage,
        "busy_time_results": busy,
        "rollover_results": rollover,
        "pvt_compatibility_results": pvt,
        "repeated_acquisition_results": repeated,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_snapshots(snapshots)
    plot_continuous(continuous)
    plot_storage(storage)
    plot_busy_time(busy)
    plot_rollover(rollover)
    plot_pvt(pvt)
    plot_repeated(repeated)
    write_summary(snapshots, continuous, storage, busy, rollover, pvt, repeated)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
