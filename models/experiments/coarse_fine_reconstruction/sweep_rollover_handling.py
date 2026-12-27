"""5.3 - Modular rollover characterization and range validation."""
from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED, TARGET_RANGE_PS, TARGET_PRECISION_PS
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.rollover_handling import RolloverHandling

OUTPUT = Path("models/results/coarse_fine_reconstruction/5.3_rollover_handling")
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

def make_model(pvt, bits=12):
    return RolloverHandling(bits=bits, stage_delay_ps=pvt.stage_delay_ps())

# E1 - Detailed rollover boundary sweep.
def sweep_boundary():
    model = RolloverHandling()
    modulus = model.timestamp_modulus_bins
    rows = []

    for epoch in (1, 2, 10):
        for offset in range(-36, 37):
            start = epoch * modulus + offset

            for interval in (0, 1, 17, 18, 19, 36, 100, 1000):
                stop = start + interval
                result = model.measure_transitions(start, stop)
                start_coarse, start_phase = model.encode_transition(start)
                stop_coarse, stop_phase = model.encode_transition(stop)
                expected_wrap = start // modulus != stop // modulus

                rows.append({
                    "epoch": epoch,
                    "start_offset_bins": offset,
                    "start_transition": start,
                    "stop_transition": stop,
                    "start_coarse": start_coarse,
                    "start_phase": start_phase,
                    "stop_coarse": stop_coarse,
                    "stop_phase": stop_phase,
                    "expected_interval_bins": interval,
                    "raw_difference_bins": result.stop_bin - result.start_bin,
                    "measured_interval_bins": result.interval_bins,
                    "measured_interval_ps": result.interval_ps,
                    "wrapped": result.wrapped,
                    "validation_pass": result.interval_bins == interval and result.wrapped == expected_wrap,
                })

    return pd.DataFrame(rows)

# E2 - Complete fine-phase combinations across counter rollover.
def sweep_fine_phases():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)

        for start_phase in range(18):
            for stop_phase in range(18):
                result = model.measure(4095, start_phase, 0, stop_phase)
                expected = 18 + stop_phase - start_phase

                rows.append({
                    "pvt": pvt.name,
                    "start_phase": start_phase,
                    "stop_phase": stop_phase,
                    "expected_bins": expected,
                    "measured_bins": result.interval_bins,
                    "interval_ps": result.interval_ps,
                    "error_bins": result.interval_bins - expected,
                    "validation_pass": result.interval_bins == expected and result.wrapped,
                })

    return pd.DataFrame(rows)

# E3 - Exhaustive start-state coverage.
def sweep_start_states():
    model = RolloverHandling()
    modulus = model.timestamp_modulus_bins
    rows = []

    for interval in (0, 1, 17, 18, 19, 100, 20000, modulus - 1):
        errors = 0
        wraps = 0

        for start in range(modulus):
            result = model.measure_transitions(start, start + interval)
            errors += int(result.interval_bins != interval)
            wraps += int(result.wrapped)

        rows.append({
            "interval_bins": interval,
            "interval_ps": interval * model.bin_width_ps,
            "tested_start_states": modulus,
            "observed_wraps": wraps,
            "expected_wraps": interval,
            "incorrect_intervals": errors,
            "validation_pass": errors == 0 and wraps == interval,
        })

    return pd.DataFrame(rows)

# E4 - Counter width and guaranteed measurement range.
def sweep_width():
    rows = []

    for pvt in PVT_CASES:
        for bits in range(8, 17):
            model = make_model(pvt, bits)
            expected_modulus = 2 ** bits * 18
            expected_range = (expected_modulus - 1) * pvt.stage_delay_ps()
            result = model.measure(2 ** bits - 1, 17, 0, 0)

            rows.append({
                "pvt": pvt.name,
                "counter_bits": bits,
                "period_ps": model.period_ps,
                "timestamp_modulus_bins": model.timestamp_modulus_bins,
                "timestamp_modulus_ps": model.timestamp_modulus_ps,
                "guaranteed_range_ps": model.guaranteed_range_ps(),
                "range_headroom_ps": model.range_headroom_ps(TARGET_RANGE_PS),
                "timestamp_bin_bits": model.minimum_timestamp_bin_bits(),
                "minimum_required_counter_bits": model.minimum_required_counter_bits(TARGET_RANGE_PS),
                "range_pass": model.range_pass(TARGET_RANGE_PS),
                "validation_pass": model.timestamp_modulus_bins == expected_modulus and math.isclose(model.guaranteed_range_ps(), expected_range) and result.interval_bins == 1,
            })

    return pd.DataFrame(rows)

# E5 - Multi-wrap aliasing and fundamental range limitation.
def sweep_aliasing():
    model = RolloverHandling()
    modulus = model.timestamp_modulus_bins
    rows = []

    for start in (0, 17, 123, modulus - 1):
        for residual in (0, 1, 18, 100, modulus - 1):
            for extra_wraps in range(6):
                true_interval = residual + extra_wraps * modulus
                start_state = model.encode_transition(start)
                stop_state = model.encode_transition(start + true_interval)
                result = model.measure(*start_state, *stop_state)
                expected_alias = true_interval % modulus
                rejected = False

                try:
                    model.measure_transitions(start, start + true_interval)
                except ValueError:
                    rejected = True

                rows.append({
                    "start_transition": start,
                    "residual_bins": residual,
                    "extra_wraps": extra_wraps,
                    "true_interval_bins": true_interval,
                    "measured_interval_bins": result.interval_bins,
                    "alias_error_bins": result.interval_bins - true_interval,
                    "true_interval_unambiguous": true_interval < modulus,
                    "reference_guard_rejected": rejected,
                    "validation_pass": result.interval_bins == expected_alias and rejected == (extra_wraps > 0),
                })

    return pd.DataFrame(rows)

# E6 - Quantization near the maximum measurement range.
def sweep_range_boundary():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)
        q = model.bin_width_ps
        modulus = model.timestamp_modulus_bins

        for start_fraction in (0.1, 0.3, 0.5, 0.7, 0.9):
            for distance_bins in (-2, -1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 1, 2):
                start_position = 100 + start_fraction
                interval_position = modulus + distance_bins
                start = start_position * q
                stop = (start_position + interval_position) * q
                expected_bins = math.floor(round(start_position + interval_position, 9)) - math.floor(start_position)
                expected_rejected = distance_bins >= 0 or expected_bins >= modulus
                rejected = False
                measured = None

                try:
                    measured = model.measure_events(start, stop).interval_bins
                except ValueError:
                    rejected = True

                rows.append({
                    "pvt": pvt.name,
                    "start_fraction": start_fraction,
                    "distance_from_modulus_bins": distance_bins,
                    "true_interval_ps": interval_position * q,
                    "expected_quantized_bins": expected_bins,
                    "measured_bins": measured,
                    "expected_rejected": expected_rejected,
                    "rejected": rejected,
                    "validation_pass": rejected == expected_rejected and (rejected or measured == expected_bins),
                })

    return pd.DataFrame(rows)

# E7 - Random event pairs with independent integer-bin oracle.
def sweep_monte_carlo():
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)
        q = model.bin_width_ps
        modulus = model.timestamp_modulus_bins
        starts = rng.uniform(0, model.timestamp_modulus_ps * 2, MC_SAMPLES)
        intervals = rng.uniform(100, TARGET_RANGE_PS, MC_SAMPLES)
        errors = np.empty(MC_SAMPLES)
        wraps = 0
        oracle_errors = 0
        expected_wraps = 0

        for index in range(MC_SAMPLES):
            start = float(starts[index])
            stop = start + float(intervals[index])
            start_bin = math.floor(start / q)
            stop_bin = math.floor(stop / q)
            expected = stop_bin - start_bin
            result = model.measure_events(start, stop)

            errors[index] = result.interval_ps - intervals[index]
            oracle_errors += int(result.interval_bins != expected)
            wraps += int(result.wrapped)
            expected_wraps += int(start_bin // modulus != stop_bin // modulus)

        rms = float(np.sqrt(np.mean(errors ** 2)))
        theoretical = q / math.sqrt(6)
        deviation = 100 * abs(rms - theoretical) / theoretical

        rows.append({
            "pvt": pvt.name,
            "samples": MC_SAMPLES,
            "wrapped_pairs": wraps,
            "expected_wrapped_pairs": expected_wraps,
            "wrap_fraction_pct": 100 * wraps / MC_SAMPLES,
            "oracle_errors": oracle_errors,
            "bias_ps": np.mean(errors),
            "interval_rms_ps": rms,
            "theoretical_rms_ps": theoretical,
            "rms_deviation_pct": deviation,
            "maximum_error_ps": np.max(np.abs(errors)),
            "precision_pass": rms <= TARGET_PRECISION_PS,
            "validation_pass": oracle_errors == 0 and wraps == expected_wraps and deviation <= 1 and np.max(np.abs(errors)) <= q + 1e-7,
        })

    return pd.DataFrame(rows)

# E8 - Final 12-bit range and arithmetic requirements.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        model = make_model(pvt)
        minimum_bits = model.minimum_required_counter_bits(TARGET_RANGE_PS)
        minimum_model = make_model(pvt, minimum_bits)
        previous_model = make_model(pvt, minimum_bits - 1)

        rows.append({
            "pvt": pvt.name,
            "counter_bits": model.bits,
            "period_ps": model.period_ps,
            "bin_width_ps": model.bin_width_ps,
            "timestamp_modulus_bins": model.timestamp_modulus_bins,
            "rollover_period_ps": model.timestamp_modulus_ps,
            "guaranteed_range_ps": model.guaranteed_range_ps(),
            "range_headroom_ps": model.range_headroom_ps(TARGET_RANGE_PS),
            "range_safety_factor": model.guaranteed_range_ps() / TARGET_RANGE_PS,
            "minimum_required_counter_bits": minimum_bits,
            "timestamp_bin_bits": model.minimum_timestamp_bin_bits(),
            "range_pass": model.range_pass(TARGET_RANGE_PS),
            "validation_pass": model.range_pass(TARGET_RANGE_PS) and minimum_model.range_pass(TARGET_RANGE_PS) and not previous_model.range_pass(TARGET_RANGE_PS),
        })

    return pd.DataFrame(rows)

def plot_boundary(data):
    selected = data[(data["epoch"] == 1) & (data["expected_interval_bins"] == 18)]
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(selected["start_offset_bins"], selected["raw_difference_bins"], "o-", color=RED, label="Raw subtraction")
    ax.plot(selected["start_offset_bins"], selected["measured_interval_bins"], color=GREEN, linewidth=2, label="Modular subtraction")
    ax.set_xlabel("START position relative to rollover (bins)")
    ax.set_ylabel("Interval (bins)")
    ax.set_title("Full-timestamp Rollover Correction")
    ax.legend()
    save_figure(fig, "rollover_boundary")

def plot_fine_phases(data):
    selected = data[data["pvt"] == PVT_CASES[0].name]
    matrix = selected.pivot(index="start_phase", columns="stop_phase", values="interval_ps")
    fig, ax = plt.subplots(figsize=(9, 7))
    image = ax.imshow(matrix.values, origin="lower", aspect="auto", cmap="viridis")
    ax.set_xlabel("STOP fine phase")
    ax.set_ylabel("START fine phase")
    ax.set_title("Interval Reconstruction Across Counter Rollover")
    fig.colorbar(image, ax=ax, label="Interval (ps)")
    save_figure(fig, "rollover_fine_phases")

def plot_start_states(data):
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(data["interval_bins"], 100 * data["observed_wraps"] / data["tested_start_states"], "o-", color=BLUE)
    ax.set_xlabel("Interval (bins)")
    ax.set_ylabel("Wrapped start states (%)")
    ax.set_title("Exhaustive Rollover Coverage")
    save_figure(fig, "exhaustive_start_states")

def plot_width(data):
    fig, ax = plt.subplots(figsize=(11, 6))

    for pvt, group in data.groupby("pvt"):
        ax.semilogy(group["counter_bits"], group["guaranteed_range_ps"] / 1e6, "o-", label=pvt)

    ax.axhline(TARGET_RANGE_PS / 1e6, color=RED, linestyle="--", label="Range target")
    ax.axvline(12, color=GREEN, linestyle=":", label="Selected width")
    ax.set_xlabel("Coarse counter width (bits)")
    ax.set_ylabel("Guaranteed range (us)")
    ax.set_title("Counter Width and PVT Range")
    ax.legend(ncol=3)
    save_figure(fig, "counter_width_range")

def plot_aliasing(data):
    selected = data[data["start_transition"] == 0].sort_values("true_interval_bins")
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.scatter(selected["true_interval_bins"] / 73728, selected["measured_interval_bins"] / 73728, color=ORANGE, s=20)
    ax.axvline(1, color=RED, linestyle="--", label="Unambiguous range limit")
    ax.set_xlabel("True interval / modulus")
    ax.set_ylabel("Measured interval / modulus")
    ax.set_title("Fundamental Multi-wrap Aliasing")
    ax.legend()
    save_figure(fig, "multiwrap_aliasing")

def plot_range_boundary(data):
    selected = data[data["pvt"] == PVT_CASES[0].name]
    matrix = selected.pivot(index="start_fraction", columns="distance_from_modulus_bins", values="rejected")
    fig, ax = plt.subplots(figsize=(11, 5))
    image = ax.imshow(matrix.astype(int).values, origin="lower", aspect="auto", cmap="RdYlGn_r", vmin=0, vmax=1)
    ax.set_xticks(range(len(matrix.columns)), matrix.columns)
    ax.set_yticks(range(len(matrix.index)), matrix.index)
    ax.set_xlabel("Distance from modulus (bins)")
    ax.set_ylabel("START fractional bin position")
    ax.set_title("Reference Guard Near Maximum Range")
    colorbar = fig.colorbar(image, ax=ax, ticks=[0, 1])
    colorbar.ax.set_yticklabels(["Accepted", "Rejected"])
    save_figure(fig, "range_boundary")

def plot_monte_carlo(data):
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(data["pvt"], data["interval_rms_ps"], "o-", color=GREEN, label="Monte Carlo")
    ax.plot(data["pvt"], data["theoretical_rms_ps"], "--", color=BLUE, label="Analytical")
    ax.axhline(TARGET_PRECISION_PS, color=RED, linestyle="--", label="Precision target")
    ax.set_ylabel("Interval RMS (ps)")
    ax.set_title("Random Interval Precision with Rollover")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    save_figure(fig, "monte_carlo_precision")

def plot_pvt(data):
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(data["pvt"], data["guaranteed_range_ps"] / 1e6, color=BLUE)
    ax.axhline(TARGET_RANGE_PS / 1e6, color=RED, linestyle="--", label="Range target")
    ax.set_ylabel("Guaranteed range (us)")
    ax.set_title("12-bit Measurement Range Across PVT")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    save_figure(fig, "pvt_range")

def write_summary(datasets):
    lines = [
        "5.3 - COUNTER ROLLOVER HANDLING",
        "Architecture: Modular Arithmetic",
        "Architecture status: Fixed",
        "",
        "VALIDATION RESULTS",
    ]

    overall = True

    for name, data in datasets.items():
        passed = data["validation_pass"]
        overall &= bool(passed.all())
        lines.append(f"{name}: {passed.sum()}/{len(data)} PASS")

    model = RolloverHandling()
    exhaustive = datasets["E3_start_states"]
    mc = datasets["E7_monte_carlo"]
    pvt = datasets["E8_pvt"]

    lines.extend([
        "",
        f"Overall validation: {'PASS' if overall else 'FAIL'}",
        f"Exhaustive start-state evaluations: {exhaustive['tested_start_states'].sum()}",
        f"Monte Carlo event pairs: {mc['samples'].sum()}",
        f"Monte Carlo wrapped pairs: {mc['wrapped_pairs'].sum()}",
        f"Monte Carlo oracle errors: {mc['oracle_errors'].sum()}",
        "",
        "NOMINAL CONFIGURATION",
        f"Counter width: {model.bits} bits",
        f"Counter modulus: {model.counter_modulus}",
        f"Timestamp modulus: {model.timestamp_modulus_bins} bins",
        f"Timestamp bin width: {model.minimum_timestamp_bin_bits()} bits",
        f"Rollover period: {model.timestamp_modulus_ps:.6f} ps",
        f"Guaranteed range: {model.guaranteed_range_ps():.6f} ps",
        "",
        "PVT PERFORMANCE",
        f"Range pass: {pvt['range_pass'].sum()}/{len(pvt)}",
        f"Minimum rollover period: {pvt['rollover_period_ps'].min():.6f} ps",
        f"Maximum rollover period: {pvt['rollover_period_ps'].max():.6f} ps",
        f"Minimum guaranteed range: {pvt['guaranteed_range_ps'].min():.6f} ps",
        f"Minimum range safety factor: {pvt['range_safety_factor'].min():.6f}",
        f"Maximum required counter bits: {pvt['minimum_required_counter_bits'].max()}",
        f"Precision pass: {mc['precision_pass'].sum()}/{len(mc)}",
        f"Maximum Monte Carlo RMS deviation: {mc['rms_deviation_pct'].max():.6f}%",
        "",
        "MODEL LIMITATIONS",
        "Coarse counts are assumed corrected and fine phases valid.",
        "Integer-bin arithmetic assumes uniform fine-bin widths.",
        "The modulus is not a power of two.",
        "Multiple complete wraps cannot be recovered from two snapshots.",
        "Identical snapshots can represent zero or an aliased full-period interval.",
        "The reference range guard uses unwrapped event information.",
        "Hardware requires an external interval bound or timeout to prevent aliasing.",
        "No hardware timeout mechanism is implemented in this module.",
        "Nonuniform calibrated timestamps remain supported by the 5.2 model.",
        "Physical arithmetic latency, power, and area are not characterized.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    datasets = {
        "E1_boundary": sweep_boundary(),
        "E2_fine_phases": sweep_fine_phases(),
        "E3_start_states": sweep_start_states(),
        "E4_counter_width": sweep_width(),
        "E5_aliasing": sweep_aliasing(),
        "E6_range_boundary": sweep_range_boundary(),
        "E7_monte_carlo": sweep_monte_carlo(),
        "E8_pvt": sweep_pvt(),
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_boundary(datasets["E1_boundary"])
    plot_fine_phases(datasets["E2_fine_phases"])
    plot_start_states(datasets["E3_start_states"])
    plot_width(datasets["E4_counter_width"])
    plot_aliasing(datasets["E5_aliasing"])
    plot_range_boundary(datasets["E6_range_boundary"])
    plot_monte_carlo(datasets["E7_monte_carlo"])
    plot_pvt(datasets["E8_pvt"])
    write_summary(datasets)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
