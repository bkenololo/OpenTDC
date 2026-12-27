"""2.2 - Synchronous and ripple counter architecture experiments."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from models.config import RO_NOMINAL_PERIOD_PS, RO_STAGES
from models.pvt import PVT_CASES
from models.coarse_counter.counter_architecture import SynchronousCounter, RippleCounter

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results/coarse_counter/2.2_counter_architecture"

def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")
    print(f"Saved: {filename}", flush=True)

def export_csv(results, filename):
    with open(RESULTS_DIR / filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

# Compare intermediate states during isolated counter transitions.
def plot_transition_behaviour(sync, ripple):
    transitions = [1, 7, 255, 2047]
    times = np.linspace(0, 1100, 2201)
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))

    for ax, old_count in zip(axes.flat, transitions):
        sync_states = [sync.state_at(old_count, t) for t in times]
        ripple_states = [ripple.state_at(old_count, t) for t in times]
        new_count = sync.count_at(old_count + 1)

        ax.step(times, sync_states, where="post", label="Synchronous")
        ax.step(times, ripple_states, where="post", label="Ripple")
        ax.axhline(new_count, linestyle=":", color="gray", label="Target state")
        ax.axvline(RO_NOMINAL_PERIOD_PS, linestyle="--", color="red", label="Next nominal RO edge")
        ax.set_title(f"Transition {old_count} → {new_count}")
        ax.set_xlabel("Time after clock edge (ps)")
        ax.set_ylabel("Binary counter state")
        ax.legend()
        ax.grid(alpha=0.2)

    save_figure(fig, "transition_behaviour.png")

# Evaluate settling time for every counter increment.
def sweep_settling(sync, ripple):
    results = []

    for n in range(sync.modulus):
        sync_time = sync.settling_time_ps()
        ripple_time = ripple.settling_time_ps(n)

        results.append({
            "old_count": n,
            "new_count": sync.count_at(n + 1),
            "toggling_bits": ripple.toggling_bits(n),
            "sync_settling_ps": sync_time,
            "ripple_settling_ps": ripple_time,
            "sync_settled_before_next_edge": sync_time <= RO_NOMINAL_PERIOD_PS,
            "ripple_settled_before_next_edge": ripple_time <= RO_NOMINAL_PERIOD_PS,
        })

    return results

def plot_settling(sync, ripple, results):
    sync_times = np.array([r["sync_settling_ps"] for r in results])
    ripple_times = np.array([r["ripple_settling_ps"] for r in results])
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))

    axes[0, 0].step(range(64), sync_times[:64], where="mid", label="Synchronous")
    axes[0, 0].step(range(64), ripple_times[:64], where="mid", label="Ripple")
    axes[0, 0].set_title("Settling Time: First 64 Increments")
    axes[0, 0].set_xlabel("Counter value")
    axes[0, 0].set_ylabel("Settling time (ps)")
    axes[0, 0].legend()

    values, counts = np.unique(ripple_times, return_counts=True)
    axes[0, 1].bar(values, counts, width=ripple.stage_delay_ps * 0.65)
    axes[0, 1].set_yscale("log")
    axes[0, 1].set_title("Ripple Settling Time Distribution")
    axes[0, 1].set_xlabel("Settling time (ps)")
    axes[0, 1].set_ylabel("Occurrences")

    x = np.arange(3)
    axes[1, 0].bar(x - 0.2, [sync_times.min(), sync_times.mean(), sync_times.max()], width=0.4, label="Synchronous")
    axes[1, 0].bar(x + 0.2, [ripple_times.min(), ripple_times.mean(), ripple_times.max()], width=0.4, label="Ripple")
    axes[1, 0].set_xticks(x, ["Minimum", "Mean", "Maximum"])
    axes[1, 0].set_title("Settling Time Comparison")
    axes[1, 0].set_ylabel("Settling time (ps)")
    axes[1, 0].legend()

    for mode, times in [("Synchronous", sync_times), ("Ripple", ripple_times)]:
        values, counts = np.unique(times, return_counts=True)
        x_cdf = np.r_[0, values, max(sync_times.max(), ripple_times.max()) + 80]
        y_cdf = np.r_[0, np.cumsum(counts) / len(times), 1]
        axes[1, 1].step(x_cdf, y_cdf, where="post", label=mode)

    axes[1, 1].axvline(RO_NOMINAL_PERIOD_PS, linestyle="--", color="red", label="Nominal RO period")
    axes[1, 1].set_title("Settling Time CDF")
    axes[1, 1].set_xlabel("Settling time (ps)")
    axes[1, 1].set_ylabel("Cumulative probability")
    axes[1, 1].legend()

    for ax in axes.flat:
        ax.grid(alpha=0.2)

    save_figure(fig, "settling_comparison.png")

# Sweep illustrative digital delays independently of RO PVT scaling.
def sweep_timing(sync, ripple):
    results = []

    for delay in np.arange(0, 1201, 20):
        model = SynchronousCounter(bits=sync.bits, clock_to_q_ps=sync.clock_to_q_ps, logic_delay_ps=float(delay), setup_ps=sync.setup_ps, margin_ps=sync.margin_ps)

        results.append({
            "mode": "Synchronous",
            "swept_parameter": "logic_delay_ps",
            "delay_ps": float(delay),
            "required_period_ps": model.minimum_clock_period_ps(),
            "nominal_slack_ps": model.setup_slack_ps(RO_NOMINAL_PERIOD_PS),
        })

    for delay in np.arange(20, 161, 5):
        model = RippleCounter(bits=ripple.bits, stage_delay_ps=float(delay))

        results.append({
            "mode": "Ripple",
            "swept_parameter": "stage_delay_ps",
            "delay_ps": float(delay),
            "required_period_ps": model.worst_case_settling_ps(),
            "nominal_slack_ps": RO_NOMINAL_PERIOD_PS - model.worst_case_settling_ps(),
        })

    return results

def plot_timing_sweep(sync, ripple, results):
    sync_rows = [r for r in results if r["mode"] == "Synchronous"]
    ripple_rows = [r for r in results if r["mode"] == "Ripple"]
    periods = [2 * RO_STAGES * case.stage_delay_ps() for case in PVT_CASES]
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))

    axes[0, 0].plot([r["delay_ps"] for r in sync_rows], [r["required_period_ps"] for r in sync_rows])
    axes[0, 0].set_title("Synchronous Setup Requirement")
    axes[0, 0].set_xlabel("Next-state logic delay (ps)")
    axes[0, 0].set_ylabel("Minimum clock period (ps)")

    axes[0, 1].plot([r["delay_ps"] for r in ripple_rows], [r["required_period_ps"] for r in ripple_rows])
    axes[0, 1].set_title("Ripple Worst-case Settling Requirement")
    axes[0, 1].set_xlabel("Stage delay (ps)")
    axes[0, 1].set_ylabel("Worst-case settling time (ps)")

    for ax in axes[0]:
        ax.axhline(min(periods), linestyle=":", label="Fastest RO")
        ax.axhline(RO_NOMINAL_PERIOD_PS, linestyle="--", label="Nominal RO")
        ax.axhline(max(periods), linestyle="-.", label="Slowest RO")
        ax.legend()

    axes[1, 0].plot([r["delay_ps"] for r in sync_rows], [r["nominal_slack_ps"] for r in sync_rows])
    axes[1, 0].set_title("Synchronous Nominal Setup Slack")
    axes[1, 0].set_xlabel("Next-state logic delay (ps)")
    axes[1, 0].set_ylabel("Setup slack (ps)")

    axes[1, 1].plot([r["delay_ps"] for r in ripple_rows], [r["nominal_slack_ps"] for r in ripple_rows])
    axes[1, 1].set_title("Ripple Nominal Worst-case Settling Slack")
    axes[1, 1].set_xlabel("Stage delay (ps)")
    axes[1, 1].set_ylabel("Settling slack (ps)")

    for ax in axes[1]:
        ax.axhline(0, color="red", linestyle="--")

    for ax in axes.flat:
        ax.grid(alpha=0.2)

    save_figure(fig, "timing_sensitivity.png")

# Vary RO period while keeping illustrative digital delays fixed.
def sweep_pvt(sync, ripple, settling):
    results = []
    ripple_times = np.array([r["ripple_settling_ps"] for r in settling])

    for case in PVT_CASES:
        period = 2 * RO_STAGES * case.stage_delay_ps()
        fixed_sync_delay = sync.clock_to_q_ps + sync.setup_ps + sync.margin_ps
        unsettled = int(np.count_nonzero(ripple_times > period))

        results.append({
            "case": case.name,
            "process": case.process,
            "voltage_v": case.voltage_v,
            "temperature_c": case.temperature_c,
            "ro_period_ps": period,
            "ro_frequency_ghz": 1000 / period,
            "sync_minimum_period_ps": sync.minimum_clock_period_ps(),
            "sync_setup_slack_ps": sync.setup_slack_ps(period),
            "sync_setup_pass": sync.setup_pass(period),
            "sync_max_logic_delay_ps": period - fixed_sync_delay,
            "ripple_worst_settling_ps": ripple.worst_case_settling_ps(),
            "ripple_worst_settling_slack_ps": period - ripple.worst_case_settling_ps(),
            "ripple_max_stage_delay_ps": period / ripple.bits,
            "ripple_unsettled_transitions": unsettled,
            "ripple_unsettled_pct": 100 * unsettled / ripple.modulus,
            "ripple_all_transitions_settled": unsettled == 0,
        })

    return results

def plot_pvt(sync, ripple, results):
    labels = [r["case"] for r in results]
    x = np.arange(len(labels))
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    axes[0, 0].plot(x, [r["ro_period_ps"] for r in results], marker="o", label="RO period")
    axes[0, 0].axhline(sync.minimum_clock_period_ps(), linestyle="--", label="Sync setup requirement")
    axes[0, 0].axhline(ripple.worst_case_settling_ps(), linestyle="--", label="Ripple worst settling")
    axes[0, 0].set_title("RO Period vs Timing Requirements")
    axes[0, 0].set_ylabel("Time (ps)")
    axes[0, 0].legend()

    axes[0, 1].bar(x - 0.2, [r["sync_setup_slack_ps"] for r in results], width=0.4, label="Sync setup slack")
    axes[0, 1].bar(x + 0.2, [r["ripple_worst_settling_slack_ps"] for r in results], width=0.4, label="Ripple settling slack")
    axes[0, 1].axhline(0, color="red", linestyle="--")
    axes[0, 1].set_title("Timing Slack Comparison")
    axes[0, 1].set_ylabel("Slack (ps)")
    axes[0, 1].legend()

    axes[1, 0].bar(x, [r["ripple_unsettled_transitions"] for r in results])
    axes[1, 0].set_title("Ripple Transitions Exceeding One RO Period")
    axes[1, 0].set_ylabel("Transitions per rollover")

    axes[1, 1].plot(x, [r["ripple_max_stage_delay_ps"] for r in results], marker="o", label="Maximum stage delay")
    axes[1, 1].axhline(ripple.stage_delay_ps, linestyle="--", label="Assumed stage delay")
    axes[1, 1].set_title("Ripple Stage Delay Budget")
    axes[1, 1].set_ylabel("Delay (ps)")
    axes[1, 1].legend()

    for ax in axes.flat:
        ax.set_xticks(x, labels, rotation=45)
        ax.grid(alpha=0.2)

    fig.suptitle("RO-period Sensitivity with Fixed Illustrative Digital Delays")
    save_figure(fig, "pvt_sensitivity.png")

# Compare aggregate flip-flop clock activity.
def sweep_clock_activity(sync, ripple):
    results = []

    for bit in range(sync.bits):
        results.append({
            "bit": bit,
            "sync_normalized_clock_frequency": 1.0,
            "ripple_normalized_clock_frequency": 2.0 ** -bit,
        })

    return results

def plot_clock_activity(sync, ripple, results):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    bits = np.arange(sync.bits)

    axes[0, 0].bar(bits - 0.2, [r["sync_normalized_clock_frequency"] for r in results], width=0.4, label="Synchronous")
    axes[0, 0].bar(bits + 0.2, [r["ripple_normalized_clock_frequency"] for r in results], width=0.4, label="Ripple")
    axes[0, 0].set_yscale("log")
    axes[0, 0].set_xticks(bits)
    axes[0, 0].set_title("Clock Frequency per Flip-flop")
    axes[0, 0].set_xlabel("Counter bit")
    axes[0, 0].set_ylabel("Normalized clock frequency")
    axes[0, 0].legend()

    axes[0, 1].bar(["Synchronous", "Ripple"], [sync.clock_activity(), ripple.clock_activity()])
    axes[0, 1].set_title("Aggregate Clock Activity")
    axes[0, 1].set_ylabel("Normalized to RO frequency")

    widths = np.arange(1, 17)
    sync_activity = [SynchronousCounter(bits=int(w)).clock_activity() for w in widths]
    ripple_activity = [RippleCounter(bits=int(w)).clock_activity() for w in widths]

    axes[1, 0].plot(widths, sync_activity, marker="o", label="Synchronous")
    axes[1, 0].plot(widths, ripple_activity, marker="o", label="Ripple")
    axes[1, 0].set_title("Clock Activity vs Counter Width")
    axes[1, 0].set_xlabel("Counter width (bits)")
    axes[1, 0].set_ylabel("Normalized clock activity")
    axes[1, 0].legend()

    reduction = 100 * (1 - np.array(ripple_activity) / np.array(sync_activity))
    axes[1, 1].plot(widths, reduction, marker="o")
    axes[1, 1].axvline(sync.bits, linestyle="--", color="gray")
    axes[1, 1].set_title("Aggregate Clock Activity Reduction")
    axes[1, 1].set_xlabel("Counter width (bits)")
    axes[1, 1].set_ylabel("Reduction (%)")

    for ax in axes.flat:
        ax.grid(alpha=0.2)

    save_figure(fig, "clock_activity.png")

def generate_summary(sync, ripple, settling, pvt):
    ripple_times = np.array([r["ripple_settling_ps"] for r in settling])
    sync_passes = sum(r["sync_setup_pass"] for r in pvt)
    ripple_passes = sum(r["ripple_all_transitions_settled"] for r in pvt)
    reduction = 100 * (1 - ripple.clock_activity() / sync.clock_activity())

    lines = [
        "2.2 - COARSE COUNTER ARCHITECTURE",
        "Architecture status: PROVISIONAL",
        f"Counter width: {sync.bits} bits",
        f"Nominal RO period: {RO_NOMINAL_PERIOD_PS:.3f} ps",
        "",
        "ILLUSTRATIVE TIMING ASSUMPTIONS",
        f"Clock-to-Q delay: {sync.clock_to_q_ps:.3f} ps",
        f"Logic delay: {sync.logic_delay_ps:.3f} ps",
        f"Setup time: {sync.setup_ps:.3f} ps",
        f"Timing margin: {sync.margin_ps:.3f} ps",
        f"Ripple stage delay: {ripple.stage_delay_ps:.3f} ps",
        "",
        "SYNCHRONOUS TIMING",
        f"Minimum clock period: {sync.minimum_clock_period_ps():.3f} ps",
        f"Maximum theoretical frequency: {sync.maximum_frequency_hz()/1e9:.6f} GHz",
        f"Nominal setup slack: {sync.setup_slack_ps(RO_NOMINAL_PERIOD_PS):.3f} ps",
        f"Output settling time: {sync.settling_time_ps():.3f} ps",
        "",
        "RIPPLE SETTLING",
        f"Minimum settling time: {ripple_times.min():.3f} ps",
        f"Mean settling time: {ripple_times.mean():.3f} ps",
        f"Maximum settling time: {ripple_times.max():.3f} ps",
        f"Nominal unsettled transitions: {np.count_nonzero(ripple_times > RO_NOMINAL_PERIOD_PS)}/{ripple.modulus}",
        f"Nominal worst-case settling slack: {RO_NOMINAL_PERIOD_PS-ripple.worst_case_settling_ps():.3f} ps",
        "",
        "RO-PERIOD SENSITIVITY",
        f"Synchronous setup pass: {sync_passes}/{len(pvt)}",
        f"Ripple all transitions settled within period: {ripple_passes}/{len(pvt)}",
        "Case     RO period    Sync slack    Ripple slack    Unsettled",
    ]

    for r in pvt:
        lines.append(f'{r["case"]:<9}{r["ro_period_ps"]:>9.3f}{r["sync_setup_slack_ps"]:>14.3f}{r["ripple_worst_settling_slack_ps"]:>16.3f}{r["ripple_unsettled_transitions"]:>13}')

    lines.extend([
        "",
        "CLOCK ACTIVITY",
        f"Synchronous normalized activity: {sync.clock_activity():.6f}",
        f"Ripple normalized activity: {ripple.clock_activity():.6f}",
        f"Aggregate clock activity reduction: {reduction:.6f}%",
        "",
        "MODEL LIMITATIONS",
        "Digital delays are illustrative, not characterized hardware data.",
        "PVT sweep varies RO period only.",
        "Synchronous output skew and hold timing are excluded.",
        "Ripple transitions are isolated; overlapping transitions are excluded.",
        "Ripple settling requirement is not a maximum input frequency model.",
        "Clock activity reduction is not total power reduction.",
        "Actual Gray implementation and segmented carry logic are excluded.",
        "Final architecture selection requires hardware timing and power data.",
    ])

    summary = "\n".join(lines)
    print(summary, flush=True)
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")

def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    sync = SynchronousCounter()
    ripple = RippleCounter()

    print("Evaluating transition behaviour...", flush=True)
    plot_transition_behaviour(sync, ripple)

    print("Sweeping settling time...", flush=True)
    settling = sweep_settling(sync, ripple)
    plot_settling(sync, ripple, settling)
    export_csv(settling, "settling_results.csv")

    print("Sweeping timing parameters...", flush=True)
    timing = sweep_timing(sync, ripple)
    plot_timing_sweep(sync, ripple, timing)
    export_csv(timing, "timing_results.csv")

    print("Evaluating RO-period sensitivity...", flush=True)
    pvt = sweep_pvt(sync, ripple, settling)
    plot_pvt(sync, ripple, pvt)
    export_csv(pvt, "pvt_results.csv")

    print("Evaluating clock activity...", flush=True)
    activity = sweep_clock_activity(sync, ripple)
    plot_clock_activity(sync, ripple, activity)
    export_csv(activity, "clock_activity_results.csv")

    generate_summary(sync, ripple, settling, pvt)
    print("\nExperiment completed.", flush=True)
    plt.show()

if __name__ == "__main__":
    main()