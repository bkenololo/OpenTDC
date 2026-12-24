"""1.1 - Characterization of the free-running RO behavioral model."""
import io
from pathlib import Path
from contextlib import redirect_stdout
import numpy as np
import matplotlib.pyplot as plt
from models.ring_oscillator.operating_mode import FreeRunningRO

# Output directory relative to the models folder.
RESULTS_DIR = (
    Path(__file__).resolve().parents[2]
    / "results"
    / "ring_oscillator"
    / "1.1_operating_mode"
)

# Save figures without closing the plot window.
def save_figure(fig, filename):
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")

# RO tap waveform
def plot_waveform(ro):
    """Visualize raw tap states during continuous operation."""

    # Sample all taps over three oscillation periods.
    times = np.arange(0, 3 * ro.period_ps() + 1, 1)
    taps = np.array([ro.tap_states(t) for t in times])

    # Example measurement window, independent of RO operation.
    start_ps = 350
    stop_ps = 1550
    fig, ax = plt.subplots(figsize=(12, 6))

    # Apply vertical offsets to separate individual tap waveforms.
    for i in range(ro.stages):
        offset = 2 * (ro.stages - 1 - i)
        ax.step(times, taps[:, i] + offset, where="post", linewidth=1.2)

    # Highlight the measurement window without gating the RO.
    ax.axvspan(start_ps, stop_ps, color="green", alpha=0.08)
    ax.axvline(start_ps, color="green", linestyle="--", label="START")
    ax.axvline(stop_ps, color="red", linestyle="--", label="STOP")
    ax.set_yticks(
        [2 * (ro.stages - 1 - i) + 0.5 for i in range(ro.stages)],
        [f"Q{i}" for i in range(ro.stages)]
    )
    ax.set_xlabel("Time (ps)")
    ax.set_title("Free-running RO Tap Waveforms")
    ax.legend()
    ax.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    save_figure(fig, "ro_tap_waveform.png")

# Phase and cycle evolution
def plot_phase_evolution(ro):
    """Observe phase wrapping and completed oscillation cycles."""

    # Collect phase indices and elapsed full cycles.
    times = np.arange(0, 3 * ro.period_ps() + 1, 1)
    phases = [ro.phase_index(t) for t in times]
    cycles = [ro.completed_cycles(t) for t in times]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)

    # Phase index wraps after every complete oscillation.
    axes[0].step(times, phases, where="post")
    axes[0].set_ylabel("Phase index")
    axes[0].set_title("RO Phase Evolution")
    axes[0].grid(alpha=0.3)

    # Completed cycles increase once per oscillation period.
    axes[1].step(times, cycles, where="post")
    axes[1].set_ylabel("Completed cycles")
    axes[1].set_xlabel("Time (ps)")
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    save_figure(fig, "phase_cycle_evolution.png")

# Stage count sensitivity
def sweep_stage_count(ro):
    """Evaluate stage count sensitivity at constant stage delay."""

    # Sweep odd stage counts from 3 to 15.
    stages = np.arange(3, 16, 2)
    periods = []
    frequencies = []

    print("\nSTAGE COUNT SWEEP")
    print(f"{'Stages':>8} {'Period (ps)':>15} {'Freq (GHz)':>15}")

    # Vary stage count while keeping propagation delay constant.
    for n in stages:
        model = FreeRunningRO(
            stages=int(n),
            stage_delay_ps=ro.stage_delay_ps
        )
        period = model.period_ps()
        frequency = model.frequency_hz() / 1e9
        periods.append(period)
        frequencies.append(frequency)
        print(f"{n:>8} {period:>15.2f} {frequency:>15.4f}")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(stages, periods, marker="o")
    axes[0].set_xlabel("Number of stages")
    axes[0].set_ylabel("Period (ps)")
    axes[0].set_title("Stage Count vs Period")

    axes[1].plot(stages, frequencies, marker="o")
    axes[1].set_xlabel("Number of stages")
    axes[1].set_ylabel("Frequency (GHz)")
    axes[1].set_title("Stage Count vs Frequency")

    # Mark the baseline configuration on both plots.
    for ax in axes:
        ax.set_xticks(stages)
        ax.axvline(ro.stages, linestyle="--", label="Baseline")
        ax.grid(alpha=0.3)
        ax.legend()

    fig.tight_layout()
    save_figure(fig, "stage_count_sweep.png")

# Stage delay sensitivity
def sweep_stage_delay(ro):
    """Evaluate frequency sensitivity to uniform stage delay."""

    # Sweep propagation delays from 20 to 100 ps.
    delays = np.arange(20, 101, 10)
    periods = []
    frequencies = []

    print("\nSTAGE DELAY SWEEP")
    print(f"{'Delay (ps)':>12} {'Period (ps)':>15} {'Freq (GHz)':>15}")

    # Vary propagation delay while keeping stage count constant.
    for delay in delays:
        model = FreeRunningRO(
            stages=ro.stages,
            stage_delay_ps=float(delay)
        )
        period = model.period_ps()
        frequency = model.frequency_hz() / 1e9
        periods.append(period)
        frequencies.append(frequency)
        print(f"{delay:>12.2f} {period:>15.2f} {frequency:>15.4f}")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot(delays, periods, marker="o")
    axes[0].set_xlabel("Stage delay (ps)")
    axes[0].set_ylabel("Period (ps)")
    axes[0].set_title("Stage Delay vs Period")

    axes[1].plot(delays, frequencies, marker="o")
    axes[1].set_xlabel("Stage delay (ps)")
    axes[1].set_ylabel("Frequency (GHz)")
    axes[1].set_title("Stage Delay vs Frequency")

    # Mark the nominal propagation delay.
    for ax in axes:
        ax.axvline(ro.stage_delay_ps, linestyle="--", label="Baseline")
        ax.grid(alpha=0.3)
        ax.legend()

    fig.tight_layout()
    save_figure(fig, "stage_delay_sweep.png")

# Experiment execution
def main():
    ro = FreeRunningRO()

    # Create the output directory if it does not exist.
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Capture numerical results for automatic summary export.
    output = io.StringIO()

    with redirect_stdout(output):
        print("FREE-RUNNING RO CHARACTERIZATION")
        print("Architecture ID: 1.1")
        print(f"Stages:          {ro.stages}")
        print(f"Stage delay:     {ro.stage_delay_ps:.2f} ps")
        print(f"Period:          {ro.period_ps():.2f} ps")
        print(f"Frequency:       {ro.frequency_hz() / 1e9:.4f} GHz")
        print(f"Physical phases: {ro.num_phases}")

        # Run all characterization experiments.
        plot_waveform(ro)
        plot_phase_evolution(ro)
        sweep_stage_count(ro)
        sweep_stage_delay(ro)

    # Display and save the same numerical results.
    summary = output.getvalue()
    print(summary, end="")
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")

    print(f"\nResults saved to: {RESULTS_DIR}")
    plt.show()

# Prevent automatic execution when imported.
if __name__ == "__main__":
    main()