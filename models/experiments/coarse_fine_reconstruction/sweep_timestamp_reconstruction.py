"""5.2 - Reconstruct-then-subtract timestamp characterization."""
from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED, TARGET_PRECISION_PS, TARGET_RESOLUTION_PS
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.timestamp_reconstruction import TimestampReconstruction

OUTPUT = Path("models/results/coarse_fine_reconstruction/5.2_timestamp_reconstruction")
MC_SAMPLES = 100000
BLUE = "#58a6ff"
GREEN = "#3fb950"
ORANGE = "#d29922"
RED = "#f85149"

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

def make_model(pvt):
    return TimestampReconstruction(period_ps=18 * pvt.stage_delay_ps())

# E1 - Absolute timestamp reconstruction across PVT.
def sweep_timestamps():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)

        for coarse in (0, 1, 5, 127, 1023, 2047, 4095):
            for phase in range(18):
                result = model.reconstruct(coarse, phase)
                expected = (coarse * 18 + phase + 0.5) * model.period_ps / 18
                error = result.timestamp_ps - expected

                rows.append({
                    "pvt": pvt.name,
                    "coarse": coarse,
                    "phase": phase,
                    "coarse_time_ps": result.coarse_time_ps,
                    "fine_time_ps": result.fine_time_ps,
                    "timestamp_ps": result.timestamp_ps,
                    "expected_ps": expected,
                    "error_ps": error,
                    "validation_pass": abs(error) <= 1e-8,
                })

    return pd.DataFrame(rows)

# E2 - Complete START-STOP fine-phase combinations.
def sweep_intervals():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)
        q = model.period_ps / 18

        for coarse_difference in (0, 1, 2, 10, 100):
            for start_phase in range(18):
                for stop_phase in range(18):
                    if coarse_difference == 0 and stop_phase < start_phase:
                        continue

                    result = model.measure(5, start_phase, 5 + coarse_difference, stop_phase)
                    expected = (coarse_difference * 18 + stop_phase - start_phase) * q
                    error = result.interval_ps - expected

                    rows.append({
                        "pvt": pvt.name,
                        "coarse_difference": coarse_difference,
                        "start_phase": start_phase,
                        "stop_phase": stop_phase,
                        "start_timestamp_ps": result.start.timestamp_ps,
                        "stop_timestamp_ps": result.stop.timestamp_ps,
                        "interval_ps": result.interval_ps,
                        "expected_ps": expected,
                        "error_ps": error,
                        "validation_pass": abs(error) <= 1e-8,
                    })

    return pd.DataFrame(rows)

# E3 - Gray-coded coarse input equivalence.
def sweep_gray():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)

        for coarse in range(4096):
            gray = coarse ^ (coarse >> 1)

            for phase in (0, 8, 17):
                binary_result = model.reconstruct(coarse, phase)
                gray_result = model.reconstruct_gray(gray, phase)

                rows.append({
                    "pvt": pvt.name,
                    "coarse": coarse,
                    "gray_word": gray,
                    "phase": phase,
                    "binary_timestamp_ps": binary_result.timestamp_ps,
                    "gray_timestamp_ps": gray_result.timestamp_ps,
                    "error_ps": gray_result.timestamp_ps - binary_result.timestamp_ps,
                    "validation_pass": gray_result == binary_result,
                })

    return pd.DataFrame(rows)

# E4 - Nonuniform fine-bin calibration compatibility.
def sweep_calibration():
    rows = []

    for pvt in PVT_CASES:
        period = 18 * pvt.stage_delay_ps()
        q = period / 18
        uniform = TimestampReconstruction(period_ps=period)

        for mismatch in (0, 0.05, 0.1, 0.2, 0.3, 0.5):
            widths = np.tile([1 - mismatch, 1 + mismatch], 9) * q
            calibrated = TimestampReconstruction(period_ps=period, bin_widths_ps=widths)
            boundaries = np.concatenate(([0], np.cumsum(widths)))
            centers = (boundaries[:-1] + boundaries[1:]) / 2
            probabilities = widths / period
            raw_centers = (np.arange(18) + 0.5) * q
            raw_bias = np.sum(probabilities * (raw_centers - centers))
            raw_variance = np.sum(probabilities * (widths ** 2 / 12 + (raw_centers - centers) ** 2)) - raw_bias ** 2
            calibrated_rms = math.sqrt(np.sum(widths ** 3) / (6 * period))
            raw_rms = math.sqrt(2 * max(0, raw_variance))
            center_error = max(abs(calibrated.fine_time_ps(i) - centers[i]) for i in range(18))

            rows.append({
                "pvt": pvt.name,
                "mismatch_fraction": mismatch,
                "mean_bin_ps": q,
                "minimum_bin_ps": min(widths),
                "maximum_bin_ps": max(widths),
                "raw_event_bias_ps": raw_bias,
                "raw_interval_rms_ps": raw_rms,
                "calibrated_interval_rms_ps": calibrated.interval_rms_ps(),
                "ideal_uniform_rms_ps": uniform.interval_rms_ps(),
                "maximum_lut_error_ps": center_error,
                "validation_pass": center_error <= 1e-8 and abs(calibrated.interval_rms_ps() - calibrated_rms) <= 1e-8 and calibrated_rms <= raw_rms + 1e-8,
            })

    return pd.DataFrame(rows)

# E5 - Channel offset compensation.
def sweep_offsets():
    rows = []
    offsets = (-100, -50, -25, 0, 25, 50, 100)

    for start_offset in offsets:
        for stop_offset in offsets:
            model = TimestampReconstruction(start_offset_ps=start_offset, stop_offset_ps=stop_offset)
            true_interval = 10000.0
            start = 1000.0 + start_offset
            stop = 1000.0 + true_interval + stop_offset
            result = model.measure_events(start, stop)
            raw_error = result.interval_ps - true_interval
            corrected_error = result.corrected_interval_ps - true_interval
            expected = result.interval_ps - (stop_offset - start_offset)

            rows.append({
                "start_offset_ps": start_offset,
                "stop_offset_ps": stop_offset,
                "differential_offset_ps": stop_offset - start_offset,
                "true_interval_ps": true_interval,
                "raw_interval_ps": result.interval_ps,
                "corrected_interval_ps": result.corrected_interval_ps,
                "raw_error_ps": raw_error,
                "corrected_error_ps": corrected_error,
                "validation_pass": abs(result.corrected_interval_ps - expected) <= 1e-8 and abs(corrected_error) <= model.maximum_interval_error_ps() + 1e-8,
            })

    return pd.DataFrame(rows)

# E6 - Numerical precision and timestamp width requirements.
def sweep_numeric_precision():
    rows = []
    rng = np.random.default_rng(RANDOM_SEED)

    for pvt in PVT_CASES:
        model = make_model(pvt)
        starts = rng.uniform(0, model.timestamp_modulus_ps / 2, 10000)
        intervals = rng.uniform(100, 1000000, 10000)
        stops = starts + intervals
        q = model.period_ps / 18
        start_bins = np.floor(starts / q).astype(np.int64)
        stop_bins = np.floor(stops / q).astype(np.int64)
        start_timestamps = (start_bins + 0.5) * q
        stop_timestamps = (stop_bins + 0.5) * q
        reference = stop_timestamps - start_timestamps

        for fractional_bits in (0, 2, 4, 8, 12, 16):
            scale = 2 ** fractional_bits
            fixed_start = np.rint(start_timestamps * scale).astype(np.int64)
            fixed_stop = np.rint(stop_timestamps * scale).astype(np.int64)
            reconstructed = (fixed_stop - fixed_start) / scale
            errors = reconstructed - reference
            maximum_error = np.max(np.abs(errors))
            bound = 1 / scale

            rows.append({
                "pvt": pvt.name,
                "fractional_bits": fractional_bits,
                "integer_timestamp_bits": model.minimum_integer_timestamp_bits(),
                "total_timestamp_bits": model.minimum_fixed_point_bits(fractional_bits),
                "numeric_lsb_ps": bound,
                "numeric_bias_ps": np.mean(errors),
                "numeric_rms_ps": np.sqrt(np.mean(errors ** 2)),
                "maximum_numeric_error_ps": maximum_error,
                "error_bound_ps": bound,
                "validation_pass": maximum_error <= bound + 1e-8,
            })

    return pd.DataFrame(rows)

# E7 - Monte Carlo interval precision.
def sweep_monte_carlo():
    rows = []
    rng = np.random.default_rng(RANDOM_SEED)

    for pvt in PVT_CASES:
        model = make_model(pvt)
        starts = rng.uniform(0, model.timestamp_modulus_ps, MC_SAMPLES)
        intervals = rng.uniform(100, 1000000, MC_SAMPLES)
        stops = starts + intervals
        errors = np.empty(MC_SAMPLES)
        oracle_errors = np.empty(MC_SAMPLES)
        q = model.period_ps / 18
        modulus_bins = model.modulus * model.num_phases

        for index in range(MC_SAMPLES):
            start = float(starts[index])
            stop = float(stops[index])
            result = model.measure_events(start, stop)
            expected = ((math.floor(stop / q) - math.floor(start / q)) % modulus_bins) * q
            errors[index] = result.interval_ps - intervals[index]
            oracle_errors[index] = result.interval_ps - expected

        rms = np.sqrt(np.mean(errors ** 2))
        theoretical = model.interval_rms_ps()
        deviation = 100 * abs(rms - theoretical) / theoretical

        rows.append({
            "pvt": pvt.name,
            "samples": MC_SAMPLES,
            "period_ps": model.period_ps,
            "mean_bin_ps": q,
            "bias_ps": np.mean(errors),
            "empirical_rms_ps": rms,
            "theoretical_rms_ps": theoretical,
            "rms_deviation_pct": deviation,
            "maximum_interval_error_ps": np.max(np.abs(errors)),
            "maximum_oracle_error_ps": np.max(np.abs(oracle_errors)),
            "resolution_pass": model.resolution_pass(TARGET_RESOLUTION_PS),
            "precision_pass": rms <= TARGET_PRECISION_PS,
            "validation_pass": deviation <= 1 and np.max(np.abs(errors)) <= q + 1e-7 and np.max(np.abs(oracle_errors)) <= 1e-7,
        })

    return pd.DataFrame(rows)

# E8 - PVT performance and arithmetic requirements.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)

        rows.append({
            "pvt": pvt.name,
            "period_ps": model.period_ps,
            "mean_bin_ps": model.period_ps / 18,
            "event_rms_ps": model.event_rms_ps(),
            "interval_rms_ps": model.interval_rms_ps(),
            "maximum_event_error_ps": model.maximum_event_error_ps(),
            "maximum_interval_error_ps": model.maximum_interval_error_ps(),
            "timestamp_modulus_ps": model.timestamp_modulus_ps,
            "integer_timestamp_bits": model.minimum_integer_timestamp_bits(),
            "timestamp_bits_with_8_fractional": model.minimum_fixed_point_bits(8),
            "resolution_pass": model.resolution_pass(TARGET_RESOLUTION_PS),
            "precision_pass": model.precision_pass(TARGET_PRECISION_PS),
            "validation_pass": model.timestamp_modulus_ps > 1000000 and abs(model.interval_rms_ps() - model.period_ps / (18 * math.sqrt(6))) <= 1e-8,
        })

    return pd.DataFrame(rows)

def plot_timestamps(data):
    selected = data[(data["pvt"] == PVT_CASES[0].name) & (data["coarse"] <= 5)]
    fig, ax = plt.subplots(figsize=(11, 5))

    for coarse, group in selected.groupby("coarse"):
        ax.plot(group["phase"], group["timestamp_ps"], "o-", label=f"Coarse {coarse}")

    ax.set_xlabel("Fine phase")
    ax.set_ylabel("Reconstructed timestamp (ps)")
    ax.set_title("Absolute Timestamp Reconstruction")
    ax.legend()
    save_figure(fig, "timestamp_reconstruction")

def plot_intervals(data):
    selected = data[(data["pvt"] == PVT_CASES[0].name) & (data["coarse_difference"] == 1)]
    matrix = selected.pivot(index="start_phase", columns="stop_phase", values="interval_ps")
    fig, ax = plt.subplots(figsize=(9, 7))
    image = ax.imshow(matrix.values, origin="lower", aspect="auto", cmap="viridis")
    ax.set_xlabel("STOP fine phase")
    ax.set_ylabel("START fine phase")
    ax.set_title("START-STOP Interval Reconstruction")
    fig.colorbar(image, ax=ax, label="Interval (ps)")
    save_figure(fig, "interval_reconstruction")

def plot_gray(data):
    summary = data.groupby("pvt")["error_ps"].apply(lambda values: np.max(np.abs(values)))
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(summary.index, summary.values, color=GREEN)
    ax.set_ylabel("Maximum timestamp difference (ps)")
    ax.set_title("Gray and Binary Reconstruction Equivalence")
    ax.tick_params(axis="x", rotation=45)
    save_figure(fig, "gray_equivalence")

def plot_calibration(data):
    selected = data[data["pvt"] == PVT_CASES[0].name]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(selected["mismatch_fraction"] * 100, selected["raw_interval_rms_ps"], "o-", color=ORANGE, label="Uniform LUT")
    ax.plot(selected["mismatch_fraction"] * 100, selected["calibrated_interval_rms_ps"], "o-", color=GREEN, label="Calibrated LUT")
    ax.plot(selected["mismatch_fraction"] * 100, selected["ideal_uniform_rms_ps"], "--", color=BLUE, label="Ideal uniform bins")
    ax.set_xlabel("Alternating bin mismatch (%)")
    ax.set_ylabel("Interval RMS (ps)")
    ax.set_title("Nonuniform Fine-bin Calibration Compatibility")
    ax.legend()
    save_figure(fig, "calibration_compatibility")

def plot_offsets(data):
    selected = data[data["start_offset_ps"] == 0]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(selected["differential_offset_ps"], selected["raw_error_ps"], "o-", color=ORANGE, label="Raw")
    ax.plot(selected["differential_offset_ps"], selected["corrected_error_ps"], "o-", color=GREEN, label="Offset compensated")
    ax.set_xlabel("Differential channel offset (ps)")
    ax.set_ylabel("Interval error (ps)")
    ax.set_title("Channel Offset Compensation")
    ax.legend()
    save_figure(fig, "offset_compensation")

def plot_numeric(data):
    fig, ax = plt.subplots(figsize=(11, 5))

    for pvt, group in data.groupby("pvt"):
        ax.semilogy(group["fractional_bits"], np.maximum(group["maximum_numeric_error_ps"], 1e-12), "o-", label=pvt)

    selected = data[data["pvt"] == PVT_CASES[0].name]
    ax.semilogy(selected["fractional_bits"], selected["error_bound_ps"], "--", color=RED, label="Rounding error bound")
    ax.set_xlabel("Fractional bits")
    ax.set_ylabel("Maximum numerical error (ps)")
    ax.set_title("Timestamp Rounding Sensitivity")
    ax.legend(ncol=3)
    save_figure(fig, "numeric_precision")

def plot_monte_carlo(data):
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(data["pvt"], data["empirical_rms_ps"], "o-", color=GREEN, label="Monte Carlo")
    ax.plot(data["pvt"], data["theoretical_rms_ps"], "--", color=BLUE, label="Analytical")
    ax.axhline(TARGET_PRECISION_PS, linestyle="--", color=RED, label="Precision target")
    ax.set_ylabel("Interval RMS (ps)")
    ax.set_title("Monte Carlo Timestamp Precision")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    save_figure(fig, "monte_carlo_precision")

def plot_pvt(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    colors = [GREEN if value else RED for value in data["precision_pass"]]
    axes[0].bar(data["pvt"], data["interval_rms_ps"], color=colors)
    axes[0].axhline(TARGET_PRECISION_PS, color=RED, linestyle="--")
    axes[0].set_ylabel("Interval RMS (ps)")
    axes[0].set_title("Precision across PVT")
    axes[1].bar(data["pvt"], data["integer_timestamp_bits"], color=BLUE)
    axes[1].set_ylabel("Integer timestamp bits")
    axes[1].set_title("Internal Timestamp Width")

    for ax in axes:
        ax.tick_params(axis="x", rotation=45)

    save_figure(fig, "pvt_requirements")

def write_summary(datasets):
    lines = [
        "5.2 - TIMESTAMP RECONSTRUCTION",
        "Architecture: Reconstruct Then Subtract",
        "Architecture status: Fixed",
        "",
        "VALIDATION RESULTS",
    ]

    overall = True

    for name, data in datasets.items():
        passed = data["validation_pass"]
        overall &= bool(passed.all())
        lines.append(f"{name}: {passed.sum()}/{len(data)} PASS")

    mc = datasets["E7_monte_carlo"]
    pvt = datasets["E8_pvt"]
    nominal = pvt[pvt["pvt"] == PVT_CASES[0].name].iloc[0]
    numeric = datasets["E6_numeric_precision"]
    numeric_q8 = numeric[numeric["fractional_bits"] == 8]

    lines.extend([
        "",
        f"Overall validation: {'PASS' if overall else 'FAIL'}",
        f"Monte Carlo event pairs: {int(mc['samples'].sum())}",
        "",
        "NOMINAL PERFORMANCE",
        f"RO period: {nominal['period_ps']:.6f} ps",
        f"Mean bin width: {nominal['mean_bin_ps']:.6f} ps",
        f"Event RMS: {nominal['event_rms_ps']:.6f} ps",
        f"Interval RMS: {nominal['interval_rms_ps']:.6f} ps",
        f"Timestamp modulus: {nominal['timestamp_modulus_ps']:.6f} ps",
        f"Integer timestamp bits: {nominal['integer_timestamp_bits']}",
        "",
        "PVT PERFORMANCE",
        f"Resolution pass: {pvt['resolution_pass'].sum()}/{len(pvt)}",
        f"Precision pass: {pvt['precision_pass'].sum()}/{len(pvt)}",
        f"Worst interval RMS: {pvt['interval_rms_ps'].max():.6f} ps",
        f"Maximum Monte Carlo RMS deviation: {mc['rms_deviation_pct'].max():.6f}%",
        f"Maximum internal integer timestamp bits: {pvt['integer_timestamp_bits'].max()}",
        f"Maximum internal timestamp bits with 8 fractional bits: {pvt['timestamp_bits_with_8_fractional'].max()}",
        f"Maximum Q8 timestamp rounding error: {numeric_q8['maximum_numeric_error_ps'].max():.9f} ps",
        "",
        "MODEL LIMITATIONS",
        "Coarse input is assumed corrected by the boundary correction stage.",
        "Fine phase is assumed valid and correctly decoded.",
        "Bin-center reconstruction is used.",
        "Nonuniform bin widths are synthetic calibration inputs.",
        "A shared fine-bin LUT is used for START and STOP.",
        "Channel offsets are assumed known and constant.",
        "Offset compensation is applied after modular subtraction.",
        "Numerical precision sweep models final timestamp rounding only.",
        "Fixed-point multiplication and calibrated LUT coefficient rounding are excluded.",
        "Detailed rollover verification is deferred to 5.3.",
        "No physical timing, power, or area characterization.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    datasets = {
        "E1_timestamps": sweep_timestamps(),
        "E2_intervals": sweep_intervals(),
        "E3_gray_equivalence": sweep_gray(),
        "E4_calibration": sweep_calibration(),
        "E5_offsets": sweep_offsets(),
        "E6_numeric_precision": sweep_numeric_precision(),
        "E7_monte_carlo": sweep_monte_carlo(),
        "E8_pvt": sweep_pvt(),
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_timestamps(datasets["E1_timestamps"])
    plot_intervals(datasets["E2_intervals"])
    plot_gray(datasets["E3_gray_equivalence"])
    plot_calibration(datasets["E4_calibration"])
    plot_offsets(datasets["E5_offsets"])
    plot_numeric(datasets["E6_numeric_precision"])
    plot_monte_carlo(datasets["E7_monte_carlo"])
    plot_pvt(datasets["E8_pvt"])
    write_summary(datasets)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
