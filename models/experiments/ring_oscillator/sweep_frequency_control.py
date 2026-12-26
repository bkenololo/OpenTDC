"""Characterization of 1.2 - PLL-free frequency control."""

import csv
import io
from contextlib import redirect_stdout
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from models.config import RO_NOMINAL_PERIOD_PS, RO_NOMINAL_FREQUENCY_HZ, TARGET_RANGE_PS
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.frequency_control import PLLFreeRO

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results" / "ring_oscillator" / "1.2_frequency_control"


def save_figure(fig, filename):
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")


# Construct PLL-free models for all PVT conditions.
def build_models():
    return [
        (pvt, PLLFreeRO(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())))
        for pvt in PVT_CASES
    ]


# Frequency characterization across PVT conditions.
def sweep_frequency(models):
    results = []

    print("\nFREQUENCY CHARACTERIZATION")
    print(f"{'Case':<8}{'Period (ps)':>15}{'Freq (GHz)':>15}{'Freq error (%)':>18}")

    for pvt, model in models:
        period = model.ro.period_ps()
        frequency = model.ro.frequency_hz()
        frequency_error = model.frequency_error_pct()

        results.append({
            "case": pvt.name,
            "process": pvt.process,
            "voltage_v": pvt.voltage_v,
            "temperature_c": pvt.temperature_c,
            "scale": pvt.scale,
            "period_ps": period,
            "frequency_ghz": frequency / 1e9,
            "frequency_error_pct": frequency_error,
            "true_interval_ps": TARGET_RANGE_PS,
            "uncalibrated_interval_ps": model.uncalibrated_interval_ps(TARGET_RANGE_PS),
            "timebase_error_ps": model.timebase_error_ps(TARGET_RANGE_PS),
            "ideal_corrected_interval_ps": model.corrected_interval_ps(TARGET_RANGE_PS, period),
        })

        print(f"{pvt.name:<8}{period:>15.2f}{frequency / 1e9:>15.4f}{frequency_error:>18.2f}")

    names = [r["case"] for r in results]
    frequencies = [r["frequency_ghz"] for r in results]
    errors = [r["frequency_error_pct"] for r in results]
    colors = [
        "tab:green" if r["case"] == "PVT01" else "tab:blue" if r["scale"] < 1 else "tab:orange"
        for r in results
    ]

    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    axes[0].bar(names, frequencies, color=colors)
    axes[0].axhline(RO_NOMINAL_FREQUENCY_HZ / 1e9, color="black", linestyle="--", label="Nominal frequency")
    axes[0].set_title("RO Frequency Across PVT")
    axes[0].set_ylabel("Frequency (GHz)")
    axes[0].legend()

    axes[1].bar(names, errors, color=colors)
    axes[1].axhline(0, color="black", linestyle="--")
    axes[1].set_title("Relative Frequency Deviation")
    axes[1].set_ylabel("Frequency deviation (%)")

    for ax in axes:
        ax.tick_params(axis="x", rotation=45)
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle("PLL-free RO: Static PVT Frequency Variation")
    fig.tight_layout()
    save_figure(fig, "frequency_stability.png")

    return results


# Timebase error and ideal period correction.
def sweep_timestamp_error(models):
    intervals_ps = np.linspace(0, TARGET_RANGE_PS, 201)
    intervals_ns = intervals_ps / 1e3
    fastest = min(models, key=lambda item: item[0].scale)
    slowest = max(models, key=lambda item: item[0].scale)

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # Timebase error accumulation.
    for pvt, model in models:
        errors_ps = np.array([model.timebase_error_ps(t) for t in intervals_ps])
        axes[0, 0].plot(intervals_ns, errors_ps / 1e3, label=pvt.name)

    axes[0, 0].set_title("Timebase Error Accumulation")
    axes[0, 0].set_xlabel("True interval (ns)")
    axes[0, 0].set_ylabel("Signed error (ns)")
    axes[0, 0].legend(ncol=2, fontsize=8)

    # Compare uncalibrated and ideal corrected intervals.
    for pvt, model in (fastest, slowest):
        uncalibrated = [model.uncalibrated_interval_ps(t) / 1e3 for t in intervals_ps]
        axes[0, 1].plot(intervals_ns, uncalibrated, label=f"{pvt.name} uncalibrated")

    axes[0, 1].plot(intervals_ns, intervals_ns, color="black", linestyle="--", label="Ideal corrected interval")
    axes[0, 1].set_title("True vs Reconstructed Interval")
    axes[0, 1].set_xlabel("True interval (ns)")
    axes[0, 1].set_ylabel("Reconstructed interval (ns)")
    axes[0, 1].legend()

    # Residual error after ideal period correction.
    for pvt, model in models:
        actual_period = model.ro.period_ps()
        residuals = [model.corrected_interval_ps(t, actual_period) - t for t in intervals_ps]
        axes[1, 0].plot(intervals_ns, residuals, label=pvt.name)

    axes[1, 0].set_title("Ideal Correction Residual")
    axes[1, 0].set_xlabel("True interval (ns)")
    axes[1, 0].set_ylabel("Residual error (ps)")
    axes[1, 0].set_ylim(-1e-8, 1e-8)

    # Sensitivity to imperfect period estimation.
    _, nominal_model = models[0]
    actual_period = nominal_model.ro.period_ps()
    estimation_errors_ppm = (1, 10, 30, 100, 1000)

    for ppm in estimation_errors_ppm:
        estimated_period = actual_period * (1 + ppm * 1e-6)
        residuals = [
            abs(nominal_model.corrected_interval_ps(t, estimated_period) - t)
            for t in intervals_ps
        ]
        axes[1, 1].plot(intervals_ns, residuals, label=f"{ppm} ppm")

    axes[1, 1].set_title("Period Estimation Error Sensitivity")
    axes[1, 1].set_xlabel("True interval (ns)")
    axes[1, 1].set_ylabel("Absolute residual error (ps)")
    axes[1, 1].set_yscale("symlog", linthresh=1)
    axes[1, 1].legend()

    for ax in axes.flat:
        ax.grid(alpha=0.3)

    fig.suptitle("PLL-free RO: Systematic Timebase Error")
    fig.tight_layout()
    save_figure(fig, "timestamp_error.png")


# Export numerical results.
def export_results(results):
    with open(RESULTS_DIR / "pvt_results.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)


def print_summary(results, models):
    print("\nTIMEBASE ERROR AT MAXIMUM MEASUREMENT RANGE")
    print(f"True interval: {TARGET_RANGE_PS / 1e3:.2f} ns")
    print(f"{'Case':<8}{'Measured (ns)':>18}{'Error (ns)':>18}{'Corrected (ns)':>18}")

    for row in results:
        print(
            f"{row['case']:<8}"
            f"{row['uncalibrated_interval_ps'] / 1e3:>18.4f}"
            f"{row['timebase_error_ps'] / 1e3:>18.4f}"
            f"{row['ideal_corrected_interval_ps'] / 1e3:>18.4f}"
        )

    worst = max(results, key=lambda row: abs(row["timebase_error_ps"]))
    max_residual = max(
        abs(model.corrected_interval_ps(TARGET_RANGE_PS, model.ro.period_ps()) - TARGET_RANGE_PS)
        for _, model in models
    )

    print("\nSUMMARY")
    print(f"Total PVT conditions: {len(results)}")
    print(f"Worst absolute timebase error: {worst['case']}")
    print(f"Maximum absolute error: {abs(worst['timebase_error_ps']) / 1e3:.4f} ns")
    print(f"Maximum ideal correction residual at full range: {max_residual:.3e} ps")

    print("\nPERIOD ESTIMATION ACCURACY")
    print(f"{'Estimation error (ppm)':<25}{'Residual (ps)':>18}")

    for ppm in (1, 10, 30, 100, 1000):
        residual = TARGET_RANGE_PS * ppm * 1e-6
        print(f"{ppm:<25}{residual:>18.4f}")

    print("\nLimitations: static PVT, continuous cycle count, no quantization, jitter, or dynamic frequency drift.")
    print("Ideal period correction assumes exact knowledge of the actual RO period.")


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    models = build_models()
    output = io.StringIO()

    with redirect_stdout(output):
        print("PLL-FREE RO FREQUENCY CHARACTERIZATION")
        print("Architecture ID: 1.2")
        print(f"Nominal period: {RO_NOMINAL_PERIOD_PS:.2f} ps")
        print(f"Nominal frequency: {RO_NOMINAL_FREQUENCY_HZ / 1e9:.4f} GHz")

        results = sweep_frequency(models)
        sweep_timestamp_error(models)
        export_results(results)
        print_summary(results, models)

    summary = output.getvalue()
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")

    print(summary)
    print(f"Results saved to: {RESULTS_DIR}")
    plt.show()


if __name__ == "__main__":
    main()