
"""3.1 - Fine measurement architecture characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import TARGET_RESOLUTION_PS, TARGET_PRECISION_PS, RANDOM_SEED
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.fine_measurement.measurement_architecture import FineMeasurement

OUTPUT = Path("models/results/fine_measurement/3.1_measurement_architecture")
FACTORS = [1, 2, 3, 4]
MISMATCH_VALUES = [0.0, 0.05, 0.1, 0.2, 0.3]
JITTER_VALUES = np.arange(0, 31, 1)
SAMPLES = 100_000
COLORS = ["#58a6ff", "#3fb950", "#d29922", "#bc8cff"]

plt.style.use("dark_background")
plt.rcParams.update({
    "figure.facecolor": "#0d1117",
    "axes.facecolor": "#161b22",
    "savefig.facecolor": "#0d1117",
    "axes.edgecolor": "#30363d",
    "grid.color": "#30363d",
    "font.size": 10,
    "axes.grid": True,
    "axes.axisbelow": True,
})

def save_figure(fig, name):
    fig.tight_layout()
    fig.savefig(OUTPUT / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

# E1 - Nominal architecture comparison.
def sweep_architecture():
    rows = []

    for factor in FACTORS:
        model = FineMeasurement(FreeRunningRO(), factor)
        rows.append({
            "architecture": model.architecture_name(),
            "factor": factor,
            "bins": model.num_bins,
            "period_ps": model.period_ps,
            "resolution_ps": model.mean_bin_width_ps(),
            "event_rms_ps": model.event_quantization_rms_ps(),
            "interval_rms_ps": model.interval_quantization_rms_ps(),
            "maximum_event_error_ps": model.maximum_event_error_ps(),
            "maximum_jitter_ps": model.maximum_tolerable_jitter_ps(),
            "resolution_pass": model.resolution_pass(),
            "precision_pass": model.precision_pass(),
            "specification_pass": model.specification_pass(),
        })

    return pd.DataFrame(rows)

# E2 - Shared random phases for fair architecture comparison.
def sweep_monte_carlo():
    rows = []
    rng = np.random.default_rng(RANDOM_SEED)
    start_fraction = rng.uniform(0, 1, SAMPLES)
    stop_fraction = rng.uniform(0, 1, SAMPLES)
    start_noise = rng.standard_normal(SAMPLES)
    stop_noise = rng.standard_normal(SAMPLES)

    scenarios = [
        (0.0, 0.0),
        (0.2, 0.0),
        (0.0, 10.0),
        (0.2, 10.0),
    ]

    for factor in FACTORS:
        for mismatch, jitter in scenarios:
            model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=mismatch, jitter_ps=jitter)
            start = start_fraction * model.period_ps
            stop = stop_fraction * model.period_ps

            start_codes = np.array([model.fine_code(t) for t in start])
            stop_codes = np.array([model.fine_code(t) for t in stop])

            for calibrated in [False, True]:
                centers = np.array([model.reconstruct_phase_ps(code, calibrated) for code in range(model.num_bins)])
                start_error = centers[start_codes] - start + jitter * start_noise
                stop_error = centers[stop_codes] - stop + jitter * stop_noise
                errors = stop_error - start_error

                empirical_rms = float(np.sqrt(np.mean(errors ** 2)))
                analytical_rms = model.interval_total_rms_ps(calibrated)
                deviation = abs(empirical_rms - analytical_rms) / analytical_rms * 100

                rows.append({
                    "factor": factor,
                    "mismatch_cv": mismatch,
                    "jitter_ps": jitter,
                    "calibrated": calibrated,
                    "samples": SAMPLES,
                    "analytical_rms_ps": analytical_rms,
                    "empirical_rms_ps": empirical_rms,
                    "mean_error_ps": float(errors.mean()),
                    "maximum_absolute_error_ps": float(np.abs(errors).max()),
                    "deviation_pct": deviation,
                    "validation_pass": deviation <= 1.0,
                })

    return pd.DataFrame(rows)

# E3 - Normalized RO period variation across PVT conditions.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())

        for factor in FACTORS:
            model = FineMeasurement(ro, factor)
            rows.append({
                "pvt": pvt.name,
                "process": pvt.process,
                "voltage_v": pvt.voltage_v,
                "temperature_c": pvt.temperature_c,
                "scale": pvt.scale,
                "factor": factor,
                "period_ps": model.period_ps,
                "resolution_ps": model.mean_bin_width_ps(),
                "event_rms_ps": model.event_quantization_rms_ps(),
                "interval_rms_ps": model.interval_quantization_rms_ps(),
                "maximum_jitter_ps": model.maximum_tolerable_jitter_ps(),
                "resolution_pass": model.resolution_pass(),
                "precision_pass": model.precision_pass(),
                "specification_pass": model.specification_pass(),
            })

    return pd.DataFrame(rows)

# E4 - Multiple mismatch realizations with ideal bin-center calibration.
def sweep_mismatch():
    rows = []

    for factor in FACTORS:
        for mismatch in MISMATCH_VALUES:
            for realization in range(100):
                model = FineMeasurement(FreeRunningRO(), factor, mismatch_cv=mismatch, seed=RANDOM_SEED + realization)
                raw_rms = model.interval_quantization_rms_ps(False)
                calibrated_rms = model.interval_quantization_rms_ps(True)

                rows.append({
                    "factor": factor,
                    "requested_cv": mismatch,
                    "actual_cv": model.actual_mismatch_cv(),
                    "realization": realization,
                    "seed": RANDOM_SEED + realization,
                    "minimum_bin_ps": model.minimum_bin_width_ps(),
                    "maximum_bin_ps": model.maximum_bin_width_ps(),
                    "mean_bin_ps": model.mean_bin_width_ps(),
                    "uncalibrated_bias_ps": model.event_error_bias_ps(False),
                    "uncalibrated_rms_ps": raw_rms,
                    "calibrated_rms_ps": calibrated_rms,
                    "improvement_pct": (raw_rms - calibrated_rms) / raw_rms * 100,
                    "uncalibrated_pass": model.specification_pass(False),
                    "calibrated_pass": model.specification_pass(True),
                })

    return pd.DataFrame(rows)

# E5 - Independent additive timing uncertainty per event.
def sweep_jitter():
    rows = []

    for factor in FACTORS:
        for jitter in JITTER_VALUES:
            model = FineMeasurement(FreeRunningRO(), factor, jitter_ps=float(jitter))
            rows.append({
                "factor": factor,
                "jitter_ps": jitter,
                "quantization_rms_ps": model.interval_quantization_rms_ps(),
                "event_total_rms_ps": model.event_total_rms_ps(),
                "interval_total_rms_ps": model.interval_total_rms_ps(),
                "maximum_jitter_ps": model.maximum_tolerable_jitter_ps(),
                "precision_pass": model.precision_pass(),
                "specification_pass": model.specification_pass(),
            })

    return pd.DataFrame(rows)

# E6 - Logical complexity proxies, not physical area or power estimates.
def sweep_complexity():
    rows = []

    for factor in FACTORS:
        model = FineMeasurement(FreeRunningRO(), factor)
        rows.append({
            "factor": factor,
            "base_bins": model.base_bins,
            "total_bins": model.num_bins,
            "additional_bins": model.additional_bins(),
            "fine_code_bits": model.fine_code_bits(),
            "bin_count_overhead_pct": model.additional_bins() / model.base_bins * 100,
            "resolution_improvement_factor": model.resolution_improvement_factor(),
        })

    return pd.DataFrame(rows)

# E7 - Minimum ideal interpolation requirement at each PVT condition.
def sweep_minimum_factor():
    rows = []

    for pvt in PVT_CASES:
        ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
        baseline = FineMeasurement(ro)
        required = baseline.minimum_required_factor()
        selected = FineMeasurement(ro, required)

        rows.append({
            "pvt": pvt.name,
            "period_ps": baseline.period_ps,
            "baseline_resolution_ps": baseline.mean_bin_width_ps(),
            "baseline_interval_rms_ps": baseline.interval_quantization_rms_ps(),
            "minimum_resolution_factor": baseline.minimum_resolution_factor(),
            "minimum_precision_factor": baseline.minimum_precision_factor(),
            "minimum_required_factor": required,
            "selected_resolution_ps": selected.mean_bin_width_ps(),
            "selected_interval_rms_ps": selected.interval_quantization_rms_ps(),
            "specification_pass": selected.specification_pass(),
        })

    return pd.DataFrame(rows)

def plot_architecture(data):
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    labels = [f"K={k}" for k in FACTORS]

    metrics = [
        ("resolution_ps", "Mean bin width", TARGET_RESOLUTION_PS),
        ("event_rms_ps", "Single-event quantization RMS", None),
        ("interval_rms_ps", "Interval quantization RMS", TARGET_PRECISION_PS),
    ]

    for ax, (column, title, target) in zip(axes, metrics):
        bars = ax.bar(labels, data[column], color=COLORS)
        ax.bar_label(bars, fmt="%.2f", padding=4)
        ax.set_title(title)
        ax.set_ylabel("Time (ps)")
        ax.set_ylim(0, max(data[column].max(), target or 0) * 1.25)

        if target is not None:
            ax.axhline(target, color="#f85149", linestyle="--", label=f"Target: {target:g} ps")
            ax.legend()

    fig.suptitle("Fine Measurement Architecture - Nominal Comparison", fontsize=14)
    save_figure(fig, "architecture_comparison")

def plot_monte_carlo(data):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for factor, color in zip(FACTORS, COLORS):
        subset = data[data["factor"] == factor]
        axes[0].scatter(subset["analytical_rms_ps"], subset["empirical_rms_ps"], color=color, label=f"K={factor}", alpha=0.8)
        axes[1].scatter(subset.index, subset["deviation_pct"], color=color, label=f"K={factor}")

    limit = max(data["analytical_rms_ps"].max(), data["empirical_rms_ps"].max()) * 1.1
    axes[0].plot([0, limit], [0, limit], "--", color="#8b949e", label="Ideal agreement")
    axes[0].set_xlabel("Analytical RMS (ps)")
    axes[0].set_ylabel("Empirical RMS (ps)")
    axes[0].set_title("Analytical vs Monte Carlo")
    axes[0].legend()

    axes[1].axhline(1, color="#f85149", linestyle="--", label="1% tolerance")
    axes[1].set_xlabel("Experiment index")
    axes[1].set_ylabel("Absolute deviation (%)")
    axes[1].set_title("Validation deviation")
    axes[1].legend()

    fig.suptitle(f"Monte Carlo Validation - {SAMPLES:,} Event Pairs per Scenario", fontsize=14)
    save_figure(fig, "monte_carlo_validation")

def plot_pvt(data):
    fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)

    for factor, color in zip(FACTORS, COLORS):
        subset = data[data["factor"] == factor]
        axes[0].plot(subset["pvt"], subset["resolution_ps"], marker="o", color=color, label=f"K={factor}")
        axes[1].plot(subset["pvt"], subset["interval_rms_ps"], marker="o", color=color, label=f"K={factor}")

    axes[0].axhline(TARGET_RESOLUTION_PS, color="#f85149", linestyle="--", label="Resolution target")
    axes[1].axhline(TARGET_PRECISION_PS, color="#f85149", linestyle="--", label="Precision target")
    axes[0].set_ylabel("Mean bin width (ps)")
    axes[1].set_ylabel("Interval RMS (ps)")
    axes[1].set_xlabel("PVT condition")
    axes[0].set_title("Resolution sensitivity")
    axes[1].set_title("Quantization precision sensitivity")

    for ax in axes:
        ax.legend(ncol=5)

    fig.suptitle("Fine Measurement - Normalized PVT Sensitivity", fontsize=14)
    save_figure(fig, "pvt_sensitivity")

def plot_mismatch(data):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    for factor, color in zip(FACTORS, COLORS):
        subset = data[data["factor"] == factor]
        grouped = subset.groupby("requested_cv")
        x = np.array(list(grouped.groups.keys())) * 100

        for column, linestyle, label in [
            ("uncalibrated_rms_ps", "--", "Raw"),
            ("calibrated_rms_ps", "-", "Calibrated"),
        ]:
            mean = grouped[column].mean().to_numpy()
            axes[0].plot(x, mean, linestyle=linestyle, marker="o", color=color, label=f"K={factor} {label}")

        mean = grouped["improvement_pct"].mean().to_numpy()
        lower = grouped["improvement_pct"].quantile(0.05).to_numpy()
        upper = grouped["improvement_pct"].quantile(0.95).to_numpy()
        axes[1].plot(x, mean, marker="o", color=color, label=f"K={factor}")
        axes[1].fill_between(x, lower, upper, color=color, alpha=0.12)

    axes[0].axhline(TARGET_PRECISION_PS, color="#f85149", linestyle=":", label="Precision target")
    axes[0].set_xlabel("Requested mismatch CV (%)")
    axes[0].set_ylabel("Mean interval RMS (ps)")
    axes[0].set_title("Raw vs ideal calibrated precision")
    axes[0].legend(fontsize=8, ncol=2)

    axes[1].set_xlabel("Requested mismatch CV (%)")
    axes[1].set_ylabel("RMS improvement (%)")
    axes[1].set_title("Calibration improvement (5th-95th percentile)")
    axes[1].legend()

    fig.suptitle("Mismatch Sensitivity - 100 Realizations per Configuration", fontsize=14)
    save_figure(fig, "mismatch_sensitivity")

def plot_jitter(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    budgets = []

    for factor, color in zip(FACTORS, COLORS):
        subset = data[data["factor"] == factor]
        axes[0].plot(subset["jitter_ps"], subset["interval_total_rms_ps"], color=color, label=f"K={factor}")
        budgets.append(subset["maximum_jitter_ps"].iloc[0])

    axes[0].axhline(TARGET_PRECISION_PS, color="#f85149", linestyle="--", label="Precision target")
    axes[0].set_xlabel("Independent event jitter RMS (ps)")
    axes[0].set_ylabel("Total interval RMS (ps)")
    axes[0].set_title("Precision degradation")
    axes[0].legend()

    bars = axes[1].bar([f"K={k}" for k in FACTORS], budgets, color=COLORS)
    axes[1].bar_label(bars, fmt="%.2f", padding=4)
    axes[1].set_ylim(0, max(budgets) * 1.2)
    axes[1].set_ylabel("Maximum event jitter RMS (ps)")
    axes[1].set_title("Available jitter budget")

    fig.suptitle("Fine Measurement - Jitter Sensitivity", fontsize=14)
    save_figure(fig, "jitter_sensitivity")

def plot_complexity(data):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    labels = [f"K={k}" for k in FACTORS]

    axes[0].bar(labels, data["base_bins"], color="#58a6ff", label="Baseline bins")
    axes[0].bar(labels, data["additional_bins"], bottom=data["base_bins"], color="#d29922", label="Additional logical bins")
    axes[0].set_ylabel("Logical fine bins")
    axes[0].set_title("Bin count overhead")
    axes[0].legend()

    bars = axes[1].bar(labels, data["fine_code_bits"], color=COLORS)
    axes[1].bar_label(bars, padding=4)
    axes[1].set_ylim(0, 9)
    axes[1].set_ylabel("Bits")
    axes[1].set_title("Minimum fine code width")

    fig.suptitle("Interpolation - Logical Complexity Trade-off", fontsize=14)
    save_figure(fig, "logical_complexity")

def plot_minimum_factor(data):
    fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True)
    x = np.arange(len(data))
    colors = [COLORS[0] if k == 1 else COLORS[1] for k in data["minimum_required_factor"]]

    bars = axes[0].bar(x, data["minimum_required_factor"], color=colors)
    axes[0].bar_label(bars, padding=3)
    axes[0].set_ylabel("Interpolation factor")
    axes[0].set_ylim(0, data["minimum_required_factor"].max() + 1)
    axes[0].set_title("Minimum ideal factor")

    axes[1].plot(x, data["baseline_resolution_ps"], marker="o", color=COLORS[0], label="Baseline")
    axes[1].plot(x, data["selected_resolution_ps"], marker="s", color=COLORS[1], label="Minimum compliant factor")
    axes[1].axhline(TARGET_RESOLUTION_PS, color="#f85149", linestyle="--", label="Resolution target")
    axes[1].set_ylabel("Mean bin width (ps)")
    axes[1].set_xticks(x, data["pvt"])
    axes[1].set_xlabel("PVT condition")
    axes[1].legend()

    fig.suptitle("Minimum Interpolation Requirement Across PVT", fontsize=14)
    save_figure(fig, "minimum_interpolation")

def write_summary(architecture, monte_carlo, pvt, mismatch, jitter, complexity, minimum):
    lines = [
        "3.1 - FINE MEASUREMENT ARCHITECTURE",
        "Architecture status: RO Phase Sampling provisional",
        "Additional interpolation evaluated as an ideal fallback",
        "",
        "E1 - Nominal architecture comparison",
    ]

    for row in architecture.itertuples():
        lines.append(f"K={row.factor}: bins={row.bins}, resolution={row.resolution_ps:.6f} ps, event RMS={row.event_rms_ps:.6f} ps, interval RMS={row.interval_rms_ps:.6f} ps, PASS={row.specification_pass}")

    lines.extend(["", "E2 - Monte Carlo validation"])
    lines.append(f"Event pairs per scenario: {SAMPLES}")
    lines.append(f"Scenarios: {len(monte_carlo)}")
    lines.append(f"Validation PASS: {monte_carlo['validation_pass'].sum()}/{len(monte_carlo)}")
    lines.append(f"Maximum analytical deviation: {monte_carlo['deviation_pct'].max():.6f}%")

    lines.extend(["", "E3 - PVT sensitivity"])

    for factor in FACTORS:
        subset = pvt[pvt["factor"] == factor]
        lines.append(f"K={factor}: resolution PASS={subset['resolution_pass'].sum()}/{len(subset)}, precision PASS={subset['precision_pass'].sum()}/{len(subset)}, combined PASS={subset['specification_pass'].sum()}/{len(subset)}")
        lines.append(f"  Worst resolution={subset['resolution_ps'].max():.6f} ps, worst interval RMS={subset['interval_rms_ps'].max():.6f} ps")

    lines.extend(["", "E4 - Mismatch sensitivity"])
    lines.append(f"Mismatch realizations: {len(mismatch)}")
    lines.append(f"Calibration non-degradation: {(mismatch['calibrated_rms_ps'] <= mismatch['uncalibrated_rms_ps'] + 1e-10).sum()}/{len(mismatch)}")

    for factor in FACTORS:
        subset = mismatch[(mismatch["factor"] == factor) & (mismatch["requested_cv"] == 0.3)]
        lines.append(f"K={factor}, CV=30%: mean raw RMS={subset['uncalibrated_rms_ps'].mean():.6f} ps, mean calibrated RMS={subset['calibrated_rms_ps'].mean():.6f} ps, mean improvement={subset['improvement_pct'].mean():.6f}%")

    lines.extend(["", "E5 - Jitter sensitivity"])

    for row in architecture.itertuples():
        lines.append(f"K={row.factor}: maximum independent event jitter={row.maximum_jitter_ps:.6f} ps")

    lines.extend(["", "E6 - Logical complexity"])

    for row in complexity.itertuples():
        lines.append(f"K={row.factor}: bins={row.total_bins}, additional bins={row.additional_bins}, code bits={row.fine_code_bits}, bin overhead={row.bin_count_overhead_pct:.2f}%")

    lines.extend(["", "E7 - Minimum interpolation requirement"])

    for row in minimum.itertuples():
        lines.append(f"{row.pvt}: minimum factor={row.minimum_required_factor}, resolution={row.selected_resolution_ps:.6f} ps, interval RMS={row.selected_interval_rms_ps:.6f} ps, PASS={row.specification_pass}")

    lines.append(f"Worst-case minimum ideal factor: {minimum['minimum_required_factor'].max()}")
    lines.append(f"Selected factor compliance: {minimum['specification_pass'].sum()}/{len(minimum)}")

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "PVT cases represent normalized RO period variation.",
        "Interpolation is modeled as ideal subdivision, not a physical circuit.",
        "Mismatch is modeled using normalized independent lognormal bin widths.",
        "Calibration assumes exact knowledge of physical bin boundaries.",
        "Jitter represents independent additive event timing errors.",
        "Logical bin counts do not represent physical delay cells, area, or power.",
        "Capture errors, metastability, correlated jitter, and physical timing are excluded.",
        "",
        "ENGINEERING INTERPRETATION",
        "Retain baseline RO phase sampling if analog optimization satisfies the specification.",
        "Evaluate additional interpolation if the physical baseline fails resolution or precision.",
        "The minimum ideal factor is not a hardware architecture sign-off.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    architecture = sweep_architecture()
    monte_carlo = sweep_monte_carlo()
    pvt = sweep_pvt()
    mismatch = sweep_mismatch()
    jitter = sweep_jitter()
    complexity = sweep_complexity()
    minimum = sweep_minimum_factor()

    datasets = {
        "architecture_results": architecture,
        "monte_carlo_results": monte_carlo,
        "pvt_results": pvt,
        "mismatch_results": mismatch,
        "jitter_results": jitter,
        "complexity_results": complexity,
        "minimum_factor_results": minimum,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_architecture(architecture)
    plot_monte_carlo(monte_carlo)
    plot_pvt(pvt)
    plot_mismatch(mismatch)
    plot_jitter(jitter)
    plot_complexity(complexity)
    plot_minimum_factor(minimum)
    write_summary(architecture, monte_carlo, pvt, mismatch, jitter, complexity, minimum)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
