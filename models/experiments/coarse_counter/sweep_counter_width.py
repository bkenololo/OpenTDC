"""2.5 - Counter width validation and characterization."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS, RO_STAGES, TARGET_RANGE_PS
from models.pvt import PVT_CASES
from models.coarse_counter.counter_width import CounterWidth

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results/coarse_counter/2.5_counter_width"
WIDTHS = list(range(8, 17))
TARGET_US = TARGET_RANGE_PS / 1e6
FREQUENCIES_GHZ = np.linspace(0.5, 5.0, 451)


def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / filename, dpi=200, bbox_inches="tight")
    plt.close(fig)


# E1 - Nominal counter width characterization.
def sweep_width():
    rows = []

    for bits in WIDTHS:
        model = CounterWidth(bits)

        rows.append({
            "bits": bits,
            "states": model.modulus,
            "maximum_count": model.modulus - 1,
            "ro_period_ps": model.ro_period_ps,
            "rollover_period_ps": model.rollover_period_ps(),
            "rollover_period_us": model.rollover_period_ps() / 1e6,
            "minimum_required_bits": model.minimum_required_bits(),
            "width_margin_bits": model.width_margin_bits(),
            "range_pass": model.range_pass(),
            "range_safety_factor": model.range_safety_factor(),
            "range_headroom_pct": model.range_headroom_pct(),
            "frequency_limit_ghz": model.frequency_limit_hz() / 1e9,
            "clock_activity": model.clock_activity(),
            "relative_clock_activity_pct": model.relative_clock_activity_pct(),
        })

    return pd.DataFrame(rows)


def plot_width_comparison(data):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    colors = ["tab:blue" if b == COARSE_COUNTER_BITS else "gray" for b in data["bits"]]

    axes[0, 0].bar(data["bits"], data["states"], color=colors)
    axes[0, 0].set_yscale("log", base=2)
    axes[0, 0].set_title("Counter State Capacity")
    axes[0, 0].set_ylabel("Unique states")

    axes[0, 1].bar(data["bits"], data["rollover_period_us"], color=colors)
    axes[0, 1].axhline(TARGET_US, color="red", linestyle="--", label="Target range")
    axes[0, 1].set_yscale("log")
    axes[0, 1].set_title("Nominal Rollover Period")
    axes[0, 1].set_ylabel("Rollover period (us)")
    axes[0, 1].legend()

    axes[1, 0].bar(data["bits"], data["range_safety_factor"], color=colors)
    axes[1, 0].axhline(1, color="red", linestyle="--")
    axes[1, 0].set_yscale("log")
    axes[1, 0].set_title("Range Safety Factor")
    axes[1, 0].set_ylabel("Safety factor")

    axes[1, 1].bar(data["bits"], data["width_margin_bits"], color=colors)
    axes[1, 1].axhline(0, color="black", linewidth=0.8)
    axes[1, 1].set_title("Margin Above Minimum Required Width")
    axes[1, 1].set_ylabel("Additional bits")

    for ax in axes.flat:
        ax.set_xlabel("Counter width (bits)")
        ax.set_xticks(WIDTHS)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle("2.5 - Nominal Counter Width Characterization")
    save_figure(fig, "width_comparison.png")


# E2 - Range compliance across all modeled RO operating conditions.
def sweep_pvt():
    rows = []

    for case in PVT_CASES:
        period = 2 * RO_STAGES * case.stage_delay_ps()

        for bits in WIDTHS:
            model = CounterWidth(bits, period)

            rows.append({
                "case": case.name,
                "process": case.process,
                "voltage_v": case.voltage_v,
                "temperature_c": case.temperature_c,
                "bits": bits,
                "ro_period_ps": period,
                "ro_frequency_ghz": 1000 / period,
                "rollover_period_us": model.rollover_period_ps() / 1e6,
                "minimum_required_bits": model.minimum_required_bits(),
                "width_margin_bits": model.width_margin_bits(),
                "range_pass": model.range_pass(),
                "range_safety_factor": model.range_safety_factor(),
                "range_headroom_pct": model.range_headroom_pct(),
            })

    return pd.DataFrame(rows)


def plot_pvt_sensitivity(data):
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    cases = [case.name for case in PVT_CASES]

    for bits in [10, 11, 12, 13]:
        subset = data[data["bits"] == bits]
        axes[0, 0].plot(subset["case"], subset["rollover_period_us"], marker="o", label=f"{bits}-bit")

    axes[0, 0].axhline(TARGET_US, color="red", linestyle="--", label="Target")
    axes[0, 0].set_title("Rollover Period Across PVT")
    axes[0, 0].set_ylabel("Rollover period (us)")
    axes[0, 0].legend()

    required = data[data["bits"] == COARSE_COUNTER_BITS]
    axes[0, 1].bar(required["case"], required["minimum_required_bits"], color="tab:blue")
    axes[0, 1].axhline(COARSE_COUNTER_BITS, color="green", linestyle="--", label="Selected width")
    axes[0, 1].set_ylim(0, COARSE_COUNTER_BITS + 1)
    axes[0, 1].set_title("Minimum Required Counter Width")
    axes[0, 1].set_ylabel("Required bits")
    axes[0, 1].legend()

    matrix = data.pivot(index="bits", columns="case", values="range_pass").reindex(index=WIDTHS, columns=cases)
    image = axes[1, 0].imshow(matrix.astype(int), aspect="auto", cmap="RdYlGn", vmin=0, vmax=1)
    axes[1, 0].set_xticks(range(len(cases)), cases, rotation=45)
    axes[1, 0].set_yticks(range(len(WIDTHS)), WIDTHS)
    axes[1, 0].set_ylabel("Counter width (bits)")
    axes[1, 0].set_title("PVT Range Compliance")

    for i in range(len(WIDTHS)):
        for j in range(len(cases)):
            axes[1, 0].text(j, i, "P" if matrix.iloc[i, j] else "F", ha="center", va="center", fontsize=8)

    colorbar = fig.colorbar(image, ax=axes[1, 0], ticks=[0, 1])
    colorbar.ax.set_yticklabels(["FAIL", "PASS"])

    for bits in [10, 11, 12]:
        subset = data[data["bits"] == bits]
        axes[1, 1].plot(subset["case"], subset["range_headroom_pct"], marker="o", label=f"{bits}-bit")

    axes[1, 1].axhline(0, color="red", linestyle="--")
    axes[1, 1].set_title("Range Headroom Across PVT")
    axes[1, 1].set_ylabel("Headroom (%)")
    axes[1, 1].legend()

    for ax in [axes[0, 0], axes[0, 1], axes[1, 1]]:
        ax.tick_params(axis="x", rotation=45)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle("2.5 - PVT Counter Width Validation")
    save_figure(fig, "pvt_sensitivity.png")


# E3 - Range sensitivity to RO frequency.
def sweep_frequency():
    rows = []

    for bits in WIDTHS:
        for frequency in FREQUENCIES_GHZ:
            period = 1000 / frequency
            model = CounterWidth(bits, period)

            rows.append({
                "bits": bits,
                "ro_frequency_ghz": frequency,
                "ro_period_ps": period,
                "rollover_period_us": model.rollover_period_ps() / 1e6,
                "minimum_required_bits": model.minimum_required_bits(),
                "range_pass": model.range_pass(),
                "range_headroom_pct": model.range_headroom_pct(),
            })

    return pd.DataFrame(rows)


def plot_frequency_sensitivity(data, pvt_data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    f_min = pvt_data["ro_frequency_ghz"].min()
    f_max = pvt_data["ro_frequency_ghz"].max()

    for bits in [10, 11, 12, 13]:
        subset = data[data["bits"] == bits]
        axes[0].plot(subset["ro_frequency_ghz"], subset["rollover_period_us"], label=f"{bits}-bit")

    axes[0].axhline(TARGET_US, color="red", linestyle="--", label="Target")
    axes[0].axvspan(f_min, f_max, color="gray", alpha=0.15, label="Modeled PVT range")
    axes[0].set_yscale("log")
    axes[0].set_title("Measurement Range vs RO Frequency")
    axes[0].set_ylabel("Rollover period (us)")
    axes[0].legend()

    subset = data[data["bits"] == COARSE_COUNTER_BITS]
    axes[1].step(subset["ro_frequency_ghz"], subset["minimum_required_bits"], where="post", label="Minimum required width")
    axes[1].axhline(COARSE_COUNTER_BITS, color="green", linestyle="--", label="Selected width")
    axes[1].axvline(CounterWidth().frequency_limit_hz() / 1e9, color="red", linestyle=":", label="12-bit range limit")
    axes[1].axvspan(f_min, f_max, color="gray", alpha=0.15)
    axes[1].set_title("Required Width vs RO Frequency")
    axes[1].set_ylabel("Counter width (bits)")
    axes[1].legend()

    for ax in axes:
        ax.set_xlabel("RO frequency (GHz)")
        ax.grid(alpha=0.3)

    fig.suptitle("2.5 - Range-Based Frequency Sensitivity")
    save_figure(fig, "frequency_sensitivity.png")


# E4 - Modular reconstruction over one and multiple rollover periods.
def sweep_rollover():
    rows = []

    for bits in [10, 11, 12, 13]:
        for case in PVT_CASES:
            period = 2 * RO_STAGES * case.stage_delay_ps()
            model = CounterWidth(bits, period)
            modulus = model.modulus

            starts = [0, 1, modulus // 2, modulus - 3, modulus - 1]
            elapsed_counts = [0, 1, 2, 5, modulus // 2, modulus - 1, modulus, modulus + 1, 2 * modulus, 2 * modulus + 5]

            for start in starts:
                for elapsed in elapsed_counts:
                    stop = model.count_at(start + elapsed)

                    start_phase = 0.25 * period
                    stop_phase = 0.75 * period

                    true_interval = elapsed * period + stop_phase - start_phase
                    coarse_result = model.modular_count_difference(start, stop)
                    timestamp_result = model.modular_timestamp_difference_ps(start, stop, start_phase, stop_phase)

                    expected_modular = (elapsed % modulus) * period + stop_phase - start_phase
                    modular_error = timestamp_result - expected_modular
                    absolute_error = timestamp_result - true_interval

                    rows.append({
                        "bits": bits,
                        "case": case.name,
                        "ro_period_ps": period,
                        "start_count": start,
                        "stop_count": stop,
                        "elapsed_cycles": elapsed,
                        "start_phase_ps": start_phase,
                        "stop_phase_ps": stop_phase,
                        "counter_boundary_crossings": (start + elapsed) // modulus,
                        "full_rollover_periods_elapsed": elapsed // modulus,
                        "ordinary_count_difference": stop - start,
                        "modular_count_difference": coarse_result,
                        "true_interval_ps": true_interval,
                        "expected_modular_interval_ps": expected_modular,
                        "reconstructed_interval_ps": timestamp_result,
                        "modular_error_ps": modular_error,
                        "absolute_error_ps": absolute_error,
                        "unambiguous": model.interval_is_unambiguous(true_interval),
                        "modular_pass": coarse_result == elapsed % modulus and abs(modular_error) <= 1e-7,
                    })

    return pd.DataFrame(rows)


def plot_rollover_reconstruction():
    model = CounterWidth()
    modulus = model.modulus
    period = model.ro_period_ps
    start = modulus - 5

    elapsed = np.arange(16)
    counts = np.array([model.count_at(start + int(n)) for n in elapsed])
    ordinary = counts - start
    modular = np.array([model.modular_count_difference(start, int(stop)) for stop in counts])

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))

    axes[0, 0].step(elapsed, counts, where="post", marker="o")
    axes[0, 0].axvline(5, color="red", linestyle="--", label="Rollover")
    axes[0, 0].set_title("12-bit Counter Rollover")
    axes[0, 0].set_ylabel("Counter state")
    axes[0, 0].legend()

    axes[0, 1].plot(elapsed, ordinary, marker="o", label="Ordinary subtraction")
    axes[0, 1].plot(elapsed, modular, marker="o", label="Modular subtraction")
    axes[0, 1].set_title("Coarse Count Difference")
    axes[0, 1].set_ylabel("Elapsed count")
    axes[0, 1].legend()

    for ax in axes[0]:
        ax.set_xlabel("Elapsed RO cycles")
        ax.grid(alpha=0.3)

    cycles = np.arange(0, 2 * modulus + 1)
    true_interval = cycles * period / 1e6
    reconstructed = np.array([model.modular_timestamp_difference_ps(start, model.count_at(start + int(n))) for n in cycles]) / 1e6

    axes[1, 0].plot(true_interval, true_interval, linestyle="--", label="True interval")
    axes[1, 0].plot(true_interval, reconstructed, label="Modular reconstruction")
    axes[1, 0].axvline(model.rollover_period_ps() / 1e6, color="red", linestyle=":", label="Unambiguous limit")
    axes[1, 0].set_title("Multiple Rollover Ambiguity")
    axes[1, 0].set_xlabel("True interval (us)")
    axes[1, 0].set_ylabel("Reconstructed interval (us)")
    axes[1, 0].legend()

    axes[1, 1].plot(true_interval, reconstructed - true_interval)
    axes[1, 1].axvline(model.rollover_period_ps() / 1e6, color="red", linestyle=":")
    axes[1, 1].set_title("Error Beyond Unambiguous Range")
    axes[1, 1].set_xlabel("True interval (us)")
    axes[1, 1].set_ylabel("Reconstruction error (us)")

    for ax in axes[1]:
        ax.grid(alpha=0.3)

    fig.suptitle("2.5 - Modular Rollover Reconstruction")
    save_figure(fig, "rollover_reconstruction.png")


# E5 - Range margin versus normalized hardware activity.
def plot_hardware_tradeoff(width_data, pvt_data):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    worst_range = pvt_data.groupby("bits")["rollover_period_us"].min().reindex(WIDTHS)
    activity = width_data["relative_clock_activity_pct"]

    axes[0].plot(activity, worst_range.values, marker="o")
    axes[0].axhline(TARGET_US, color="red", linestyle="--", label="Target")

    for bits, x, y in zip(WIDTHS, activity, worst_range.values):
        axes[0].annotate(f"{bits}b", (x, y), xytext=(4, 5), textcoords="offset points")

    selected = width_data[width_data["bits"] == COARSE_COUNTER_BITS].iloc[0]
    axes[0].scatter(selected["relative_clock_activity_pct"], worst_range.loc[COARSE_COUNTER_BITS], color="green", s=100, zorder=5, label="Selected 12-bit")
    axes[0].set_yscale("log")
    axes[0].set_title("Worst-Case Range vs Clock Activity")
    axes[0].set_xlabel("Relative clock activity (%)")
    axes[0].set_ylabel("Minimum rollover period (us)")
    axes[0].legend()

    comparison = width_data[width_data["bits"].isin([10, 11, 12, 13, 14])]
    x = np.arange(len(comparison))

    range_relative = np.array([worst_range.loc[b] / worst_range.loc[12] * 100 for b in comparison["bits"]])

    axes[1].bar(x - 0.18, range_relative, width=0.36, label="Worst-case range")
    axes[1].bar(x + 0.18, comparison["relative_clock_activity_pct"], width=0.36, label="Clock activity")
    axes[1].axhline(100, color="black", linestyle="--", linewidth=0.8)
    axes[1].set_xticks(x, [f"{b}-bit" for b in comparison["bits"]])
    axes[1].set_ylabel("Relative to 12-bit (%)")
    axes[1].set_title("Range and Clock Activity Trade-off")
    axes[1].legend()

    for ax in axes:
        ax.grid(alpha=0.3)

    fig.suptitle("2.5 - Counter Width Hardware Trade-off")
    save_figure(fig, "hardware_tradeoff.png")


def generate_summary(width_data, pvt_data, frequency_data, rollover_data):
    selected = pvt_data[pvt_data["bits"] == COARSE_COUNTER_BITS]
    worst = selected.loc[selected["rollover_period_us"].idxmin()]
    best = selected.loc[selected["rollover_period_us"].idxmax()]

    minimum_bits = int(selected["minimum_required_bits"].max())
    minimum_width = pvt_data[pvt_data["bits"] == minimum_bits]
    minimum_range = minimum_width["rollover_period_us"].min()

    unambiguous = rollover_data[rollover_data["unambiguous"]]
    ambiguous = rollover_data[~rollover_data["unambiguous"]]

    lines = [
        "2.5 - Counter Width Validation Summary",
        "",
        "Architecture: Fixed 12-bit synchronous full-rate counter",
        f"Target range: {TARGET_US:.6f} us",
        f"Nominal RO period: {RO_NOMINAL_PERIOD_PS:.6f} ps",
        f"Selected counter states: {2 ** COARSE_COUNTER_BITS}",
        "",
        "Nominal width characterization",
    ]

    for row in width_data.itertuples():
        lines.append(f"{row.bits:2d}-bit: states={row.states:6d}, rollover={row.rollover_period_us:.6f} us, headroom={row.range_headroom_pct:.6f}%, pass={row.range_pass}")

    lines.extend(["", "PVT range compliance"])

    for bits in WIDTHS:
        subset = pvt_data[pvt_data["bits"] == bits]
        lines.append(f"{bits:2d}-bit: pass={subset['range_pass'].sum()}/{len(subset)}, min={subset['rollover_period_us'].min():.6f} us, max={subset['rollover_period_us'].max():.6f} us")

    lines.extend([
        "",
        "Selected 12-bit architecture",
        f"PVT compliance: {selected['range_pass'].sum()}/{len(selected)}",
        f"Worst-case PVT: {worst['case']}",
        f"Worst-case RO period: {worst['ro_period_ps']:.6f} ps",
        f"Minimum rollover period: {worst['rollover_period_us']:.6f} us",
        f"Maximum rollover period: {best['rollover_period_us']:.6f} us",
        f"Worst-case safety factor: {worst['range_safety_factor']:.6f}",
        f"Worst-case headroom: {worst['range_headroom_pct']:.6f}%",
        f"Minimum required width across PVT: {minimum_bits} bits",
        f"Selected width margin: {COARSE_COUNTER_BITS - minimum_bits} bits",
        f"Minimum-width worst-case range: {minimum_range:.6f} us",
        f"Selected-width range increase: {(worst['rollover_period_us'] / minimum_range - 1) * 100:.6f}%",
        f"Selected-width clock activity increase: {(COARSE_COUNTER_BITS / minimum_bits - 1) * 100:.6f}%",
        f"Exclusive range-based frequency limit: {CounterWidth().frequency_limit_hz() / 1e9:.6f} GHz",
        "",
        "Modular rollover validation",
        f"Total test combinations: {len(rollover_data)}",
        f"Modular reconstruction PASS: {rollover_data['modular_pass'].sum()}/{len(rollover_data)}",
        f"Unambiguous intervals: {len(unambiguous)}",
        f"Ambiguous intervals: {len(ambiguous)}",
        f"Maximum modular numerical error: {rollover_data['modular_error_ps'].abs().max():.12e} ps",
        f"Maximum unambiguous reconstruction error: {unambiguous['absolute_error_ps'].abs().max():.12e} ps",
        "",
        "Dataset coverage",
        f"Width combinations: {len(width_data)}",
        f"PVT combinations: {len(pvt_data)}",
        f"Frequency combinations: {len(frequency_data)}",
        f"Rollover combinations: {len(rollover_data)}",
        "",
        "Limitations",
        "Ideal coherent coarse-fine timestamps and constant RO period.",
        "PVT results use normalized RO operating conditions.",
        "Frequency limits represent range constraints, not hardware timing limits.",
        "Clock activity is a normalized proxy, not actual power or area.",
        "Multiple rollover periods cannot be recovered from modular timestamps alone.",
        "Actual hardware validation remains pending.",
    ])

    summary = "\n".join(lines)
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    width_data = sweep_width()
    pvt_data = sweep_pvt()
    frequency_data = sweep_frequency()
    rollover_data = sweep_rollover()

    width_data.to_csv(RESULTS_DIR / "width_results.csv", index=False)
    pvt_data.to_csv(RESULTS_DIR / "pvt_results.csv", index=False)
    frequency_data.to_csv(RESULTS_DIR / "frequency_results.csv", index=False)
    rollover_data.to_csv(RESULTS_DIR / "rollover_results.csv", index=False)

    plot_width_comparison(width_data)
    plot_pvt_sensitivity(pvt_data)
    plot_frequency_sensitivity(frequency_data, pvt_data)
    plot_rollover_reconstruction()
    plot_hardware_tradeoff(width_data, pvt_data)

    generate_summary(width_data, pvt_data, frequency_data, rollover_data)

    print(f"\nResults saved to: {RESULTS_DIR}")


if __name__ == "__main__":
    main()