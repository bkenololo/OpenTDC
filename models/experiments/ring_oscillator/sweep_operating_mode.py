"""1.1 - Characterization of the free-running RO behavioral model."""
import csv
import io
from pathlib import Path
from contextlib import redirect_stdout
import numpy as np
import matplotlib.pyplot as plt
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.pvt import PVT_CASES, NOMINAL_PVT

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

    # Mark the baseline configuration.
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

# PVT sensitivity
def sweep_pvt(ro):
    """Evaluate the ideal RO model across shared PVT conditions."""

    results = []

    nominal_period = ro.period_ps()
    nominal_frequency = ro.frequency_hz()

    print("\nPVT CHARACTERIZATION")
    print("Specification-based ideal model with normalized PVT variation.")
    print("PVT factors are preliminary timing sensitivity estimates.")

    print(
        f"{'Case':<8} "
        f"{'Process':<8} "
        f"{'VDD (V)':>8} "
        f"{'Temp (C)':>9} "
        f"{'Scale':>9} "
        f"{'Delay (ps)':>12} "
        f"{'Period (ps)':>13} "
        f"{'Freq (GHz)':>12}"
    )

    # Apply relative PVT variation without changing the RO topology.
    for pvt in PVT_CASES:
        model = FreeRunningRO(
            stages=ro.stages,
            stage_delay_ps=pvt.stage_delay_ps(),
            initial_phase=ro.initial_phase
        )

        delay = model.stage_delay_ps
        period = model.period_ps()
        frequency = model.frequency_hz()

        period_deviation = (
            (period / nominal_period) - 1
        ) * 100

        frequency_deviation = (
            (frequency / nominal_frequency) - 1
        ) * 100

        results.append({
            "case": pvt.name,
            "process": pvt.process,
            "voltage_v": pvt.voltage_v,
            "temperature_c": pvt.temperature_c,
            "scale": pvt.scale,
            "stage_delay_ps": delay,
            "period_ps": period,
            "frequency_hz": frequency,
            "frequency_ghz": frequency / 1e9,
            "period_deviation_pct": period_deviation,
            "frequency_deviation_pct": frequency_deviation,
            "physical_phases": model.num_phases
        })

        print(
            f"{pvt.name:<8} "
            f"{pvt.process:<8} "
            f"{pvt.voltage_v:>8.2f} "
            f"{pvt.temperature_c:>9.0f} "
            f"{pvt.scale:>9.4f} "
            f"{delay:>12.2f} "
            f"{period:>13.2f} "
            f"{frequency / 1e9:>12.4f}"
        )

    # Export numerical results for downstream analysis.
    with (RESULTS_DIR / "pvt_results.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(results[0].keys())
        )
        writer.writeheader()
        writer.writerows(results)

    labels = [r["case"] for r in results]
    delays = [r["stage_delay_ps"] for r in results]
    periods = [r["period_ps"] for r in results]
    frequencies = [r["frequency_ghz"] for r in results]
    period_deviations = [
        r["period_deviation_pct"] for r in results
    ]
    frequency_deviations = [
        r["frequency_deviation_pct"] for r in results
    ]

    # Distinguish nominal, faster, and slower operating conditions.
    colors = [
        "tab:green" if r["case"] == NOMINAL_PVT.name
        else "tab:blue" if r["scale"] < 1
        else "tab:orange"
        for r in results
    ]

    fig, axes = plt.subplots(2, 2, figsize=(15, 9))

    fig.suptitle(
        "Free-running RO: PVT Sensitivity",
        fontsize=16
    )

    # Stage delay comparison
    axes[0, 0].bar(labels, delays, color=colors)
    axes[0, 0].axhline(
        ro.stage_delay_ps,
        color="black",
        linestyle="--",
        label="Nominal"
    )
    axes[0, 0].set_ylabel("Stage delay (ps)")
    axes[0, 0].set_title("Stage Delay Across PVT")

    # Oscillation period comparison
    axes[0, 1].bar(labels, periods, color=colors)
    axes[0, 1].axhline(
        nominal_period,
        color="black",
        linestyle="--",
        label="Nominal"
    )
    axes[0, 1].set_ylabel("Period (ps)")
    axes[0, 1].set_title("RO Period Across PVT")

    # Oscillation frequency comparison
    axes[1, 0].bar(labels, frequencies, color=colors)
    axes[1, 0].axhline(
        nominal_frequency / 1e9,
        color="black",
        linestyle="--",
        label="Nominal"
    )
    axes[1, 0].set_ylabel("Frequency (GHz)")
    axes[1, 0].set_title("RO Frequency Across PVT")

    # Relative timing deviation
    x = np.arange(len(labels))
    width = 0.38

    axes[1, 1].bar(
        x - width / 2,
        period_deviations,
        width,
        label="Period"
    )
    axes[1, 1].bar(
        x + width / 2,
        frequency_deviations,
        width,
        label="Frequency"
    )
    axes[1, 1].axhline(0, color="black", linewidth=0.8)
    axes[1, 1].set_xticks(x, labels)
    axes[1, 1].set_ylabel("Deviation (%)")
    axes[1, 1].set_title("Deviation from Nominal")

    for ax in axes.flat:
        ax.tick_params(axis="x", labelrotation=45)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
        ax.legend()

    fig.tight_layout()
    save_figure(fig, "pvt_comparison.png")

    # Compare the extreme operating conditions.
    fastest = min(results, key=lambda r: r["period_ps"])
    slowest = max(results, key=lambda r: r["period_ps"])

    print("\nPVT SUMMARY")
    print(f"Total operating conditions: {len(results)}")

    print(
        f"Fastest condition: {fastest['case']} "
        f"({fastest['process']}, "
        f"{fastest['voltage_v']:.2f} V, "
        f"{fastest['temperature_c']:.0f} C)"
    )

    print(
        f"Slowest condition: {slowest['case']} "
        f"({slowest['process']}, "
        f"{slowest['voltage_v']:.2f} V, "
        f"{slowest['temperature_c']:.0f} C)"
    )

    print(
        f"Stage delay range: "
        f"{fastest['stage_delay_ps']:.2f} - "
        f"{slowest['stage_delay_ps']:.2f} ps"
    )

    print(
        f"Period range: "
        f"{fastest['period_ps']:.2f} - "
        f"{slowest['period_ps']:.2f} ps"
    )

    print(
        f"Frequency range: "
        f"{slowest['frequency_ghz']:.4f} - "
        f"{fastest['frequency_ghz']:.4f} GHz"
    )

    print(
        f"Period deviation: "
        f"{fastest['period_deviation_pct']:+.2f}% to "
        f"{slowest['period_deviation_pct']:+.2f}%"
    )

    print(
        f"Frequency deviation: "
        f"{slowest['frequency_deviation_pct']:+.2f}% to "
        f"{fastest['frequency_deviation_pct']:+.2f}%"
    )

    print(
        "Physical phase count remains constant: "
        f"{ro.num_phases}"
    )

    print(
        "Limitations: uniform delay scaling only; "
        "jitter, mismatch, loading, and power are not modeled."
    )


# Experiment execution
def main():
    ro = FreeRunningRO()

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

        # Run nominal characterization experiments.
        plot_waveform(ro)
        plot_phase_evolution(ro)
        sweep_stage_count(ro)
        sweep_stage_delay(ro)

        # Run characterization across all PVT conditions.
        sweep_pvt(ro)

    # Display and save the same numerical results.
    summary = output.getvalue()
    print(summary, end="")

    (RESULTS_DIR / "summary.txt").write_text(
        summary,
        encoding="utf-8"
    )

    print(f"\nResults saved to: {RESULTS_DIR}")
    plt.show()


if __name__ == "__main__":
    main()