"""Compare single-edge and dual-edge RO utilization."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from models.config import TARGET_RESOLUTION_PS, TARGET_PRECISION_PS, RANDOM_SEED
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.ring_oscillator.edge_utilization import EdgeUtilization

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results/ring_oscillator/1.4_edge_utilization"
NUM_SAMPLES = 100_000
RMS_TOLERANCE_PCT = 1.0
MODES = ("single", "dual")
COLORS = {"single": "tab:blue", "dual": "tab:green"}


def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")
    print(f"Saved {filename}", flush=True)


def rms(values):
    return float(np.sqrt(np.mean(values ** 2)))


def simulate_quantization(model, start_phases, stop_phases):
    # Use the functional model for every event.
    start_est = np.fromiter((model.quantized_phase_ps(float(t)) for t in start_phases), dtype=float, count=len(start_phases))
    stop_est = np.fromiter((model.quantized_phase_ps(float(t)) for t in stop_phases), dtype=float, count=len(stop_phases))
    start_errors = start_est - start_phases
    stop_errors = stop_est - stop_phases
    interval_errors = stop_errors - start_errors
    return start_errors, stop_errors, interval_errors


def sweep_pvt():
    rng = np.random.default_rng(RANDOM_SEED)
    results = []
    nominal_errors = {}

    for pvt in PVT_CASES:
        ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())
        period = ro.period_ps()

        # Share random event phases between both architectures.
        start_phases = rng.uniform(0, period, NUM_SAMPLES)
        stop_phases = rng.uniform(0, period, NUM_SAMPLES)

        for mode in MODES:
            model = EdgeUtilization(ro, mode)
            start_errors, stop_errors, interval_errors = simulate_quantization(model, start_phases, stop_phases)

            event_rms = rms(np.concatenate((start_errors, stop_errors)))
            interval_rms = rms(interval_errors)
            analytical_event = model.event_rms_ps()
            analytical_interval = model.interval_rms_ps()
            event_deviation = abs(event_rms / analytical_event - 1) * 100
            interval_deviation = abs(interval_rms / analytical_interval - 1) * 100

            results.append({
                "case": pvt.name,
                "process": pvt.process,
                "voltage_v": pvt.voltage_v,
                "temperature_c": pvt.temperature_c,
                "scale": pvt.scale,
                "mode": mode,
                "period_ps": period,
                "num_bins": model.num_bins(),
                "fine_code_bits": (model.num_bins() - 1).bit_length(),
                "bin_width_ps": model.bin_width_ps(),
                "analytical_event_rms_ps": analytical_event,
                "empirical_event_rms_ps": event_rms,
                "event_rms_deviation_pct": event_deviation,
                "analytical_interval_rms_ps": analytical_interval,
                "empirical_interval_rms_ps": interval_rms,
                "interval_rms_deviation_pct": interval_deviation,
                "interval_bias_ps": float(np.mean(interval_errors)),
                "max_abs_interval_error_ps": float(np.max(np.abs(interval_errors))),
                "resolution_pass": model.bin_width_ps() <= TARGET_RESOLUTION_PS,
                "precision_pass": analytical_interval <= TARGET_PRECISION_PS,
                "monte_carlo_pass": max(event_deviation, interval_deviation) <= RMS_TOLERANCE_PCT,
            })

            if pvt.name == "PVT01":
                nominal_errors[mode] = (np.concatenate((start_errors, stop_errors)), interval_errors)

            print(f"{pvt.name} | {mode:6s} | Bin: {model.bin_width_ps():7.2f} ps | RMS: {interval_rms:7.2f} ps | Deviation: {interval_deviation:.3f}%", flush=True)

    return results, nominal_errors


def plot_edge_comparison(results):
    nominal = [r for r in results if r["case"] == "PVT01"]
    labels = ["Single-edge", "Dual-edge"]
    colors = [COLORS[r["mode"]] for r in nominal]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))

    metrics = [
        ("num_bins", "Effective Fine Bins", "Bins", None),
        ("bin_width_ps", "Mean Bin Width", "Time (ps)", TARGET_RESOLUTION_PS),
        ("analytical_event_rms_ps", "Single-event Quantization RMS", "RMS (ps)", None),
        ("analytical_interval_rms_ps", "Interval Quantization RMS", "RMS (ps)", TARGET_PRECISION_PS),
    ]

    for ax, (key, title, ylabel, target) in zip(axes.flat, metrics):
        values = [r[key] for r in nominal]
        bars = ax.bar(labels, values, color=colors, width=0.55)
        ax.bar_label(bars, fmt="%.2f", padding=3)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, max(values + ([target] if target else [])) * 1.25)
        ax.grid(axis="y", alpha=0.25)

        if target is not None:
            ax.axhline(target, color="red", linestyle="--", label=f"Target: {target:g} ps")
            ax.legend()

    fig.suptitle("Nominal RO Edge Utilization Comparison")
    save_figure(fig, "edge_comparison.png")


def plot_quantization_error(nominal_errors):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))

    for row, mode in enumerate(MODES):
        model = EdgeUtilization(FreeRunningRO(), mode)
        q = model.bin_width_ps()
        event_errors, interval_errors = nominal_errors[mode]
        color = COLORS[mode]

        ax = axes[row, 0]
        ax.hist(event_errors, bins=80, range=(-q / 2, q / 2), density=True, color=color, alpha=0.6, label="Monte Carlo")
        ax.plot([-q / 2, -q / 2, q / 2, q / 2], [0, 1 / q, 1 / q, 0], "k--", label="Analytical")
        ax.set_title(f"{mode.capitalize()}-edge: Event Error")
        ax.set_xlabel("Quantization error (ps)")
        ax.set_ylabel("Probability density")
        ax.set_xlim(-110, 110)
        ax.set_ylim(0, 0.025)
        ax.legend()
        ax.grid(alpha=0.25)

        ax = axes[row, 1]
        ax.hist(interval_errors, bins=100, range=(-q, q), density=True, color=color, alpha=0.6, label="Monte Carlo")
        x = np.linspace(-q, q, 501)
        density = (q - np.abs(x)) / q ** 2
        ax.plot(x, density, "k--", label="Analytical")
        ax.set_title(f"{mode.capitalize()}-edge: Interval Error")
        ax.set_xlabel("Interval error (ps)")
        ax.set_ylabel("Probability density")
        ax.set_xlim(-110, 110)
        ax.set_ylim(0, 0.025)
        ax.legend()
        ax.grid(alpha=0.25)

    fig.suptitle("Analytical vs Monte Carlo Quantization Error")
    save_figure(fig, "quantization_error.png")


def plot_pvt_comparison(results):
    cases = [p.name for p in PVT_CASES]
    x = np.arange(len(cases))
    width = 0.36
    fig, axes = plt.subplots(2, 2, figsize=(15, 9))

    for i, mode in enumerate(MODES):
        data = [r for r in results if r["mode"] == mode]
        offset = (i - 0.5) * width
        color = COLORS[mode]

        axes[0, 0].bar(x + offset, [r["bin_width_ps"] for r in data], width, color=color, label=mode)
        axes[0, 1].bar(x + offset, [r["analytical_interval_rms_ps"] for r in data], width, color=color, label=mode)

        axes[1, 0].plot(x, [r["analytical_interval_rms_ps"] for r in data], color=color, linestyle="--", label=f"{mode} analytical")
        axes[1, 0].scatter(x, [r["empirical_interval_rms_ps"] for r in data], color=color, marker="o", label=f"{mode} Monte Carlo")

        axes[1, 1].bar(x + offset, [r["interval_rms_deviation_pct"] for r in data], width, color=color, label=mode)

    axes[0, 0].axhline(TARGET_RESOLUTION_PS, color="red", linestyle="--", label="Target")
    axes[0, 1].axhline(TARGET_PRECISION_PS, color="red", linestyle="--", label="Target")
    axes[1, 1].axhline(RMS_TOLERANCE_PCT, color="red", linestyle="--", label="Tolerance")

    settings = [
        ("Mean Bin Width Across PVT", "Time (ps)"),
        ("Interval Quantization RMS Across PVT", "RMS (ps)"),
        ("Analytical vs Monte Carlo RMS", "RMS (ps)"),
        ("Monte Carlo RMS Deviation", "Deviation (%)"),
    ]

    for ax, (title, ylabel) in zip(axes.flat, settings):
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xticks(x, cases, rotation=45)
        ax.legend()
        ax.grid(axis="y", alpha=0.25)

    fig.suptitle("RO Edge Utilization Under PVT Variation")
    save_figure(fig, "pvt_comparison.png")


def export_results(results):
    with (RESULTS_DIR / "pvt_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    print("Saved pvt_results.csv", flush=True)


def generate_summary(results):
    lines = [
        "OpenTDC - 1.4 RO Edge Utilization",
        "",
        f"Samples per architecture per PVT: {NUM_SAMPLES:,}",
        f"Total event pairs: {NUM_SAMPLES * len(results):,}",
        f"Random seed: {RANDOM_SEED}",
        f"Monte Carlo tolerance: {RMS_TOLERANCE_PCT}%",
        "",
        "Nominal architecture comparison:",
    ]

    for r in results:
        if r["case"] == "PVT01":
            lines.extend([
                f"  {r['mode'].capitalize()}-edge:",
                f"    Effective bins: {r['num_bins']}",
                f"    Fine code bits: {r['fine_code_bits']}",
                f"    Mean bin width: {r['bin_width_ps']:.4f} ps",
                f"    Analytical event RMS: {r['analytical_event_rms_ps']:.4f} ps",
                f"    Empirical event RMS: {r['empirical_event_rms_ps']:.4f} ps",
                f"    Analytical interval RMS: {r['analytical_interval_rms_ps']:.4f} ps",
                f"    Empirical interval RMS: {r['empirical_interval_rms_ps']:.4f} ps",
                f"    Interval RMS deviation: {r['interval_rms_deviation_pct']:.4f}%",
                f"    Interval bias: {r['interval_bias_ps']:.4f} ps",
            ])

    lines.extend(["", "PVT specification compliance:"])

    for mode in MODES:
        data = [r for r in results if r["mode"] == mode]
        resolution = sum(r["resolution_pass"] for r in data)
        precision = sum(r["precision_pass"] for r in data)
        both = sum(r["resolution_pass"] and r["precision_pass"] for r in data)
        mc_pass = sum(r["monte_carlo_pass"] for r in data)

        lines.extend([
            f"  {mode.capitalize()}-edge:",
            f"    Bin width range: {min(r['bin_width_ps'] for r in data):.4f} - {max(r['bin_width_ps'] for r in data):.4f} ps",
            f"    Interval RMS range: {min(r['analytical_interval_rms_ps'] for r in data):.4f} - {max(r['analytical_interval_rms_ps'] for r in data):.4f} ps",
            f"    Resolution target: {resolution}/{len(data)} PASS",
            f"    Precision target (quantization only): {precision}/{len(data)} PASS",
            f"    Both targets: {both}/{len(data)} PASS",
            f"    Monte Carlo agreement: {mc_pass}/{len(data)} PASS",
        ])

    total_pass = sum(r["monte_carlo_pass"] for r in results)
    max_event_dev = max(r["event_rms_deviation_pct"] for r in results)
    max_interval_dev = max(r["interval_rms_deviation_pct"] for r in results)

    lines.extend([
        "",
        "Overall Monte Carlo validation:",
        f"  Agreement: {total_pass}/{len(results)} PASS",
        f"  Maximum event RMS deviation: {max_event_dev:.4f}%",
        f"  Maximum interval RMS deviation: {max_interval_dev:.4f}%",
        "",
        "Model limitations:",
        "  Uniform bins and exact RO period knowledge.",
        "  Independent uniformly distributed START and STOP phases.",
        "  No jitter, metastability, mismatch, or capture loading.",
        "  PVT factors are preliminary normalized timing variations.",
        "  Quantization-only precision is not total TDC precision.",
        "  Architecture comparison is not hardware sign-off.",
    ])

    summary = "\n".join(lines)
    (RESULTS_DIR / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    print("\n" + summary, flush=True)


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    print("Starting RO edge utilization experiment...", flush=True)

    results, nominal_errors = sweep_pvt()
    plot_edge_comparison(results)
    plot_quantization_error(nominal_errors)
    plot_pvt_comparison(results)
    export_results(results)
    generate_summary(results)

    print("\nExperiment completed.", flush=True)
    plt.show()


if __name__ == "__main__":
    main()