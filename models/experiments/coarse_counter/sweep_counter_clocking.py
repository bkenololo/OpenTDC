"""2.4 - Full-rate and prescaled counter clocking experiments."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from models.config import RO_NOMINAL_PERIOD_PS, RO_STAGES, TARGET_RANGE_PS
from models.pvt import PVT_CASES
from models.coarse_counter.counter_clocking import CounterClocking

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results/coarse_counter/2.4_counter_clocking"
PRESCALERS = [1, 2, 4, 8, 16]


def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")
    print(f"Saved: {filename}", flush=True)


def export_csv(results, filename):
    with open(RESULTS_DIR / filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)


# Compare main counter and divider state evolution.
def sweep_counter_evolution():
    results = []

    for factor in PRESCALERS:
        model = CounterClocking(factor)

        for n in range(65):
            results.append({
                "prescaler": factor,
                "ro_cycles": n,
                "main_count": model.count_at(n),
                "gray_count": model.gray_at(n),
                "divider_state": model.divider_state_at(n),
                "equivalent_count": model.equivalent_count_at(n),
            })

    return results


def plot_counter_evolution(results):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))

    for factor in PRESCALERS:
        rows = [r for r in results if r["prescaler"] == factor]
        cycles = [r["ro_cycles"] for r in rows]
        label = "Full-rate" if factor == 1 else f"Divide by {factor}"

        axes[0, 0].step(cycles, [r["main_count"] for r in rows], where="post", label=label)
        axes[0, 1].step(cycles, [r["divider_state"] for r in rows], where="post", label=label)
        axes[1, 0].plot(cycles, [r["equivalent_count"] for r in rows], label=label)

        if factor == 4:
            axes[1, 1].step(cycles[:17], [r["main_count"] for r in rows[:17]], where="post", label="Main count")
            axes[1, 1].step(cycles[:17], [r["divider_state"] for r in rows[:17]], where="post", label="Divider state")
            axes[1, 1].step(cycles[:17], [r["equivalent_count"] for r in rows[:17]], where="post", label="Equivalent count")

    titles = ["Main Counter Evolution", "Divider State Evolution", "Reconstructed Equivalent Count", "Divide-by-4 State Reconstruction"]

    for ax, title in zip(axes.flat, titles):
        ax.set_title(title)
        ax.set_xlabel("Elapsed RO cycles")
        ax.set_ylabel("State value")
        ax.legend()
        ax.grid(alpha=0.2)

    save_figure(fig, "counter_evolution.png")


# Exhaustive timestamp reconstruction over each effective modulus.
def sweep_timestamp_reconstruction():
    results = []
    distributions = {}

    for factor in PRESCALERS:
        model = CounterClocking(factor)
        phase = 0.25 * model.ro_period_ps
        cycles = np.arange(model.effective_modulus)

        actual = cycles * model.ro_period_ps + phase
        uncorrected = np.fromiter((model.timestamp_at(int(n), phase, False) for n in cycles), dtype=float)
        corrected = np.fromiter((model.timestamp_at(int(n), phase, True) for n in cycles), dtype=float)

        raw_error = uncorrected - actual
        corrected_error = corrected - actual
        distributions[factor] = raw_error

        results.append({
            "prescaler": factor,
            "tested_states": model.effective_modulus,
            "uncorrected_mean_error_ps": float(raw_error.mean()),
            "uncorrected_rms_error_ps": float(np.sqrt(np.mean(raw_error ** 2))),
            "uncorrected_max_abs_error_ps": float(np.max(np.abs(raw_error))),
            "uncorrected_exact_pct": float(100 * np.mean(raw_error == 0)),
            "corrected_mean_error_ps": float(corrected_error.mean()),
            "corrected_rms_error_ps": float(np.sqrt(np.mean(corrected_error ** 2))),
            "corrected_max_abs_error_ps": float(np.max(np.abs(corrected_error))),
            "corrected_exact_pct": float(100 * np.mean(corrected_error == 0)),
            "additional_state_bits": model.additional_state_bits(),
        })

    return results, distributions


def plot_timestamp_reconstruction(results, distributions):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    labels = [str(r["prescaler"]) for r in results]
    x = np.arange(len(labels))

    model = CounterClocking(4)
    cycles = np.arange(16)
    phase = 200.0
    actual = cycles * model.ro_period_ps + phase
    uncorrected = [model.timestamp_at(int(n), phase, False) for n in cycles]
    corrected = [model.timestamp_at(int(n), phase, True) for n in cycles]

    axes[0, 0].plot(cycles, actual, color="black", linewidth=3, alpha=0.35, label="Actual")
    axes[0, 0].step(cycles, uncorrected, where="post", label="Without divider state")
    axes[0, 0].plot(cycles, corrected, linestyle="--", marker=".", label="With divider state")
    axes[0, 0].set_title("Timestamp Reconstruction: Divide by 4")
    axes[0, 0].set_xlabel("RO cycles")
    axes[0, 0].set_ylabel("Timestamp (ps)")
    axes[0, 0].legend()

    axes[0, 1].bar(x - 0.2, [r["uncorrected_rms_error_ps"] for r in results], width=0.4, label="Without divider state")
    axes[0, 1].bar(x + 0.2, [r["corrected_rms_error_ps"] for r in results], width=0.4, label="With divider state")
    axes[0, 1].set_title("Missing-cycle RMS Error")
    axes[0, 1].set_ylabel("RMS error (ps)")
    axes[0, 1].legend()

    axes[1, 0].bar(x - 0.2, [r["uncorrected_max_abs_error_ps"] for r in results], width=0.4, label="Without divider state")
    axes[1, 0].bar(x + 0.2, [r["corrected_max_abs_error_ps"] for r in results], width=0.4, label="With divider state")
    axes[1, 0].set_title("Maximum Absolute Missing-cycle Error")
    axes[1, 0].set_ylabel("Absolute error (ps)")
    axes[1, 0].legend()

    max_error = max(np.max(np.abs(errors)) for errors in distributions.values())

    for factor, errors in distributions.items():
        values, counts = np.unique(np.abs(errors), return_counts=True)
        cumulative = np.cumsum(counts) / len(errors)
        x_cdf = np.r_[0, values, max_error]
        y_cdf = np.r_[0, cumulative, 1.0]
        axes[1, 1].step(x_cdf, y_cdf, where="post", label=f"M={factor}")

    axes[1, 1].set_title("Uncorrected Absolute Error CDF")
    axes[1, 1].set_xlabel("Absolute error (ps)")
    axes[1, 1].set_ylabel("Cumulative probability")
    axes[1, 1].set_xlim(left=-0.02 * max_error)
    axes[1, 1].set_ylim(0, 1.05)
    axes[1, 1].legend()

    for ax in [axes[0, 1], axes[1, 0]]:
        ax.set_xticks(x, labels)
        ax.set_xlabel("Prescaler factor")

    for ax in axes.flat:
        ax.grid(alpha=0.2)

    save_figure(fig, "timestamp_reconstruction.png")


# Evaluate main counter timing and range across RO operating conditions.
def sweep_pvt():
    results = []

    for case in PVT_CASES:
        period = 2 * RO_STAGES * case.stage_delay_ps()

        for factor in PRESCALERS:
            model = CounterClocking(factor, ro_period_ps=period)
            fixed_delay = model.counter.clock_to_q_ps + model.counter.setup_ps + model.counter.margin_ps

            results.append({
                "case": case.name,
                "process": case.process,
                "voltage_v": case.voltage_v,
                "temperature_c": case.temperature_c,
                "prescaler": factor,
                "ro_period_ps": period,
                "counter_period_ps": model.counter_period_ps(),
                "counter_frequency_ghz": model.counter_frequency_hz() / 1e9,
                "minimum_counter_period_ps": model.counter.minimum_clock_period_ps(),
                "setup_slack_ps": model.setup_slack_ps(),
                "setup_pass": model.setup_pass(),
                "max_logic_delay_ps": model.counter_period_ps() - fixed_delay,
                "rollover_period_ps": model.rollover_period_ps(),
                "rollover_exceeds_target_range": model.rollover_period_ps() > TARGET_RANGE_PS,
                "maximum_ambiguity_ps": model.maximum_ambiguity_ps(),
            })

    return results


def plot_pvt(results):
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    labels = [case.name for case in PVT_CASES]
    x = np.arange(len(labels))

    for factor in PRESCALERS:
        rows = [r for r in results if r["prescaler"] == factor]
        label = "Full-rate" if factor == 1 else f"Divide by {factor}"

        axes[0, 0].plot(x, [r["counter_frequency_ghz"] for r in rows], marker="o", label=label)
        axes[0, 1].plot(x, [r["setup_slack_ps"] for r in rows], marker="o", label=label)
        axes[1, 0].plot(x, [r["max_logic_delay_ps"] for r in rows], marker="o", label=label)
        axes[1, 1].plot(x, [r["maximum_ambiguity_ps"] for r in rows], marker="o", label=label)

    axes[0, 0].set_title("Main Counter Frequency")
    axes[0, 0].set_ylabel("Frequency (GHz)")
    axes[0, 1].set_title("Main Counter Setup Slack")
    axes[0, 1].set_ylabel("Slack (ps)")
    axes[0, 1].axhline(0, color="red", linestyle="--")
    axes[1, 0].set_title("Maximum Allowable Logic Delay")
    axes[1, 0].set_ylabel("Logic delay (ps)")
    axes[1, 1].set_title("Maximum Missing-cycle Ambiguity")
    axes[1, 1].set_ylabel("Absolute error (ps)")

    for ax in axes.flat:
        ax.set_xticks(x, labels, rotation=45)
        ax.legend()
        ax.grid(alpha=0.2)

    fig.suptitle("RO-period Sensitivity with Fixed Illustrative Digital Delays")
    save_figure(fig, "pvt_sensitivity.png")


# Compare effective rollover period and additional state width.
def plot_dynamic_range(results):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    labels = [str(factor) for factor in PRESCALERS]
    x = np.arange(len(labels))

    nominal = [CounterClocking(factor) for factor in PRESCALERS]
    nominal_range = [model.rollover_period_ps() / 1e6 for model in nominal]
    minimum_range = []
    maximum_range = []

    for factor in PRESCALERS:
        rows = [r for r in results if r["prescaler"] == factor]
        minimum_range.append(min(r["rollover_period_ps"] for r in rows) / 1e6)
        maximum_range.append(max(r["rollover_period_ps"] for r in rows) / 1e6)

    axes[0, 0].bar(x, nominal_range)
    axes[0, 0].axhline(TARGET_RANGE_PS / 1e6, color="red", linestyle="--", label="Target range")
    axes[0, 0].set_title("Nominal Rollover Period")
    axes[0, 0].set_ylabel("Rollover period (us)")
    axes[0, 0].legend()

    axes[0, 1].bar(x - 0.2, minimum_range, width=0.4, label="Minimum across PVT")
    axes[0, 1].bar(x + 0.2, maximum_range, width=0.4, label="Maximum across PVT")
    axes[0, 1].axhline(TARGET_RANGE_PS / 1e6, color="red", linestyle="--", label="Target range")
    axes[0, 1].set_title("Rollover Period Across PVT")
    axes[0, 1].set_ylabel("Rollover period (us)")
    axes[0, 1].legend()

    axes[1, 0].bar(x, [model.bits for model in nominal], label="Main counter bits")
    axes[1, 0].bar(x, [model.additional_state_bits() for model in nominal], bottom=[model.bits for model in nominal], label="Divider state bits")
    axes[1, 0].set_title("Total Logical State Width")
    axes[1, 0].set_ylabel("Bits")
    axes[1, 0].legend()

    axes[1, 1].bar(x, [model.effective_modulus for model in nominal])
    axes[1, 1].set_title("Effective Counter Modulus")
    axes[1, 1].set_ylabel("RO cycles per rollover")

    for ax in axes.flat:
        ax.set_xticks(x, labels)
        ax.set_xlabel("Prescaler factor")
        ax.grid(alpha=0.2)

    save_figure(fig, "dynamic_range.png")


# Estimate normalized clock activity including ripple divider overhead.
def sweep_clock_activity():
    results = []

    for factor in PRESCALERS:
        model = CounterClocking(factor)

        results.append({
            "prescaler": factor,
            "main_clock_activity": model.main_clock_activity(),
            "divider_clock_activity": model.divider_clock_activity(),
            "total_clock_activity": model.clock_activity(),
            "main_activity_reduction_pct": 100 * (1 - 1 / factor),
            "total_activity_reduction_pct": model.clock_activity_reduction_pct(),
            "additional_state_bits": model.additional_state_bits(),
            "total_state_bits": model.total_state_bits(),
        })

    return results


def plot_clock_activity(results):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    labels = [str(r["prescaler"]) for r in results]
    x = np.arange(len(labels))
    main = np.array([r["main_clock_activity"] for r in results])
    divider = np.array([r["divider_clock_activity"] for r in results])

    axes[0, 0].bar(x, main, label="Main counter")
    axes[0, 0].bar(x, divider, bottom=main, label="Ripple divider")
    axes[0, 0].set_title("Normalized Aggregate Clock Activity")
    axes[0, 0].set_ylabel("Normalized to RO frequency")
    axes[0, 0].legend()

    axes[0, 1].bar(x - 0.2, [r["main_activity_reduction_pct"] for r in results], width=0.4, label="Main counter only")
    axes[0, 1].bar(x + 0.2, [r["total_activity_reduction_pct"] for r in results], width=0.4, label="Including divider")
    axes[0, 1].set_title("Clock Activity Reduction")
    axes[0, 1].set_ylabel("Reduction (%)")
    axes[0, 1].legend()

    axes[1, 0].plot(x, main, marker="o", label="Main counter")
    axes[1, 0].plot(x, divider, marker="o", label="Divider overhead")
    axes[1, 0].plot(x, main + divider, marker="o", label="Total")
    axes[1, 0].set_title("Clock Activity Trade-off")
    axes[1, 0].set_ylabel("Normalized clock activity")
    axes[1, 0].legend()

    axes[1, 1].bar(x, [r["additional_state_bits"] for r in results])
    axes[1, 1].set_title("Additional Divider State Bits")
    axes[1, 1].set_ylabel("Bits")

    for ax in axes.flat:
        ax.set_xticks(x, labels)
        ax.set_xlabel("Prescaler factor")
        ax.grid(alpha=0.2)

    save_figure(fig, "clock_activity.png")


def generate_summary(reconstruction, pvt, activity):
    lines = [
        "2.4 - COARSE COUNTER CLOCKING",
        "Architecture status: PROVISIONAL",
        "Compared prescalers: 1, 2, 4, 8, 16",
        f"Nominal RO period: {RO_NOMINAL_PERIOD_PS:.3f} ps",
        "Main counter width: 12 bits",
        "",
        "NOMINAL CLOCKING AND TIMING",
        "M    Frequency(GHz)    Period(ps)    Setup slack(ps)",
    ]

    for factor in PRESCALERS:
        model = CounterClocking(factor)
        lines.append(f"{factor:<5}{model.counter_frequency_hz()/1e9:>14.6f}{model.counter_period_ps():>14.3f}{model.setup_slack_ps():>19.3f}")

    lines.extend([
        "",
        "EXHAUSTIVE TIMESTAMP RECONSTRUCTION",
        f"Total tested states: {sum(r['tested_states'] for r in reconstruction)}",
        "M    States    Raw RMS(ps)    Raw max(ps)    Corrected max(ps)",
    ])

    for r in reconstruction:
        lines.append(f"{r['prescaler']:<5}{r['tested_states']:>7}{r['uncorrected_rms_error_ps']:>15.3f}{r['uncorrected_max_abs_error_ps']:>15.3f}{r['corrected_max_abs_error_ps']:>21.6f}")

    lines.extend([
        "",
        "PVT TIMING AND ROLLOVER",
        "M    Setup pass    Min slack(ps)    Min rollover(us)    Range pass",
    ])

    for factor in PRESCALERS:
        rows = [r for r in pvt if r["prescaler"] == factor]
        setup_passes = sum(r["setup_pass"] for r in rows)
        range_passes = sum(r["rollover_exceeds_target_range"] for r in rows)
        min_slack = min(r["setup_slack_ps"] for r in rows)
        min_range = min(r["rollover_period_ps"] for r in rows) / 1e6
        lines.append(f"{factor:<5}{setup_passes:>2}/{len(rows):<9}{min_slack:>14.3f}{min_range:>20.6f}{range_passes:>12}/{len(rows)}")

    lines.extend([
        "",
        "CLOCK ACTIVITY",
        "M    Main activity    Divider activity    Total activity    Reduction(%)",
    ])

    for r in activity:
        lines.append(f"{r['prescaler']:<5}{r['main_clock_activity']:>13.6f}{r['divider_clock_activity']:>20.6f}{r['total_clock_activity']:>18.6f}{r['total_activity_reduction_pct']:>16.6f}")

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "Digital timing parameters are illustrative.",
        "PVT sweep varies RO period only.",
        "Setup slack applies to the main counter, not the divider.",
        "Divider state and main counter are assumed coherent.",
        "Timestamp reconstruction uses exact fine phase and RO period.",
        "Missing-cycle error excludes fine quantization and timebase error.",
        "Rollover period is not independently verified usable measurement range.",
        "Clock activity assumes a conventional ripple divider.",
        "Clock activity reduction is not total power reduction.",
        "Final architecture selection requires hardware validation.",
    ])

    summary = "\n".join(lines)
    print(summary, flush=True)
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print("Evaluating counter evolution...", flush=True)
    evolution = sweep_counter_evolution()
    plot_counter_evolution(evolution)
    export_csv(evolution, "counter_evolution_results.csv")

    print("Evaluating timestamp reconstruction...", flush=True)
    reconstruction, distributions = sweep_timestamp_reconstruction()
    plot_timestamp_reconstruction(reconstruction, distributions)
    export_csv(reconstruction, "timestamp_reconstruction_results.csv")

    print("Evaluating PVT sensitivity...", flush=True)
    pvt = sweep_pvt()
    plot_pvt(pvt)
    plot_dynamic_range(pvt)
    export_csv(pvt, "pvt_results.csv")

    print("Evaluating clock activity...", flush=True)
    activity = sweep_clock_activity()
    plot_clock_activity(activity)
    export_csv(activity, "clock_activity_results.csv")

    generate_summary(reconstruction, pvt, activity)
    print("\nExperiment completed.", flush=True)
    plt.show()


if __name__ == "__main__":
    main()