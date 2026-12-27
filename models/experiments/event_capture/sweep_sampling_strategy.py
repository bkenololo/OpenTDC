"""4.3 - Direct asynchronous sampling characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.sampling_strategy import DirectAsyncCapture

OUTPUT = Path("models/results/event_capture/4.3_sampling_strategy")
OFFSETS = [-100, -75, -50, -40, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 40, 50, 75, 100]
PAIR_OFFSETS = [(0, 0), (5, 5), (10, 10), (20, 20), (25, 25), (50, 50), (0, 5), (0, 10), (0, 25), (-10, 10), (-25, 25)]
MC_SAMPLES = 100_000
BLUE = "#58a6ff"
GREEN = "#3fb950"
ORANGE = "#d29922"
RED = "#f85149"
GRAY = "#8b949e"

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

def reference_state(time_ps, delay_ps, initial_phase=0):
    transitions = math.floor(time_ps / delay_ps)
    coarse, phase = divmod(initial_phase + transitions, 18)
    coarse %= 4096
    half, position = divmod(phase, 9)
    pattern = tuple((i % 2) ^ half ^ int(i < position) for i in range(9))

    return coarse, coarse ^ (coarse >> 1), phase, pattern

# E1 - Ideal asynchronous sampling correctness.
def sweep_direct_capture():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()

        for initial_phase in range(18):
            model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay, initial_phase=initial_phase))

            for transition in range(72):
                time = (transition + 0.371) * delay
                result = model.capture(time)
                expected = reference_state(time, delay, initial_phase)
                actual = (result.captured_coarse, result.captured_gray, result.captured_phase, result.captured_pattern)

                rows.append({
                    "pvt": pvt.name,
                    "initial_phase": initial_phase,
                    "transition": transition,
                    "event_time_ps": time,
                    "sample_time_ps": result.sample_time_ps,
                    "captured_coarse": result.captured_coarse,
                    "captured_gray": result.captured_gray,
                    "captured_phase": result.captured_phase,
                    "captured_pattern": "".join(map(str, result.captured_pattern)),
                    "error_ps": result.error_ps,
                    "aperture_risk": result.aperture_risk,
                    "snapshot_pass": actual == expected,
                    "direct_sampling_pass": result.sample_time_ps == time and result.correct,
                })

    return pd.DataFrame(rows)

# E2 - Deterministic sampling offset sensitivity.
def sweep_offsets():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay))
        times = (100 + (np.arange(2000) + 0.5) / 2000) * delay

        for offset in OFFSETS:
            results = [model.capture(float(time), offset) for time in times]
            errors = np.array([result.error_ps for result in results])
            expected_bins = np.floor((times + offset) / delay) - np.floor(times / delay)
            actual_bins = np.array([result.error_bins for result in results])

            probability = np.mean(errors != 0)
            bias = np.mean(errors)
            rms = np.sqrt(np.mean(errors ** 2))
            expected_probability = model.analytical_displacement_probability(offset)
            expected_bias = model.analytical_bias_ps(offset)
            expected_rms = model.analytical_rms_ps(offset)

            rows.append({
                "pvt": pvt.name,
                "bin_width_ps": delay,
                "offset_ps": offset,
                "samples": len(times),
                "empirical_displacement_pct": probability * 100,
                "theoretical_displacement_pct": expected_probability * 100,
                "empirical_bias_ps": bias,
                "theoretical_bias_ps": expected_bias,
                "empirical_rms_ps": rms,
                "theoretical_rms_ps": expected_rms,
                "minimum_error_ps": np.min(errors),
                "maximum_error_ps": np.max(errors),
                "oracle_pass": np.array_equal(actual_bins, expected_bins),
                "statistics_pass": abs(probability - expected_probability) <= 0.001 and abs(bias - expected_bias) <= delay / 1000 and abs(rms - expected_rms) <= 0.5,
            })

    return pd.DataFrame(rows)

# E3 - Setup-hold aperture exposure.
def sweep_aperture():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        times = (np.arange(2000) + 0.5) * delay / 2000

        for aperture in [0, 5, 10, 15, 20, 30, 40, 50, 60, 80]:
            model = DirectAsyncCapture(ro, setup_ps=aperture * 2 / 3, hold_ps=aperture / 3)
            empirical = np.mean([model.aperture_risk(float(time)) for time in times])
            expected = model.analytical_aperture_probability()

            rows.append({
                "pvt": pvt.name,
                "bin_width_ps": delay,
                "aperture_width_ps": aperture,
                "setup_ps": model.setup_ps,
                "hold_ps": model.hold_ps,
                "empirical_risk_pct": empirical * 100,
                "theoretical_risk_pct": expected * 100,
                "deviation_pp": abs(empirical - expected) * 100,
                "validation_pass": abs(empirical - expected) <= 0.001,
            })

    return pd.DataFrame(rows)

# E4 - Bidirectional capture across counter rollover.
def sweep_rollover():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        model = DirectAsyncCapture(ro)

        for cycle in [1, 4095, 4096, 4097, 8192]:
            boundary = cycle * ro.period_ps()

            for direction in [-1, 1]:
                time = boundary - direction * delay / 2
                result = model.capture(time, direction * delay)
                expected = reference_state(result.sample_time_ps, delay)
                actual = (result.captured_coarse, result.captured_gray, result.captured_phase, result.captured_pattern)

                rows.append({
                    "pvt": pvt.name,
                    "absolute_cycle": cycle,
                    "direction": direction,
                    "event_time_ps": time,
                    "sample_time_ps": result.sample_time_ps,
                    "expected_coarse": result.expected_coarse,
                    "captured_coarse": result.captured_coarse,
                    "expected_phase": result.expected_phase,
                    "captured_phase": result.captured_phase,
                    "error_bins": result.error_bins,
                    "error_ps": result.error_ps,
                    "rollover_pass": actual == expected and result.error_bins == direction,
                })

    return pd.DataFrame(rows)

# E5 - START-STOP offset cancellation and differential bias.
def sweep_interval_offsets():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=delay))
        times = (100 + (np.arange(1000) + 0.5) / 1000) * delay

        for start_offset, stop_offset in PAIR_OFFSETS:
            start_errors = np.array([model.capture(float(time), start_offset).error_ps for time in times])
            stop_errors = np.array([model.capture(float(time + 18 * delay), stop_offset).error_ps for time in times])
            errors = stop_errors[:, None] - start_errors[None, :]

            bias = np.mean(errors)
            rms = np.sqrt(np.mean(errors ** 2))
            expected_bias = model.analytical_interval_bias_ps(start_offset, stop_offset)
            expected_rms = model.analytical_interval_rms_ps(start_offset, stop_offset)

            rows.append({
                "pvt": pvt.name,
                "bin_width_ps": delay,
                "start_offset_ps": start_offset,
                "stop_offset_ps": stop_offset,
                "phase_combinations": errors.size,
                "empirical_bias_ps": bias,
                "theoretical_bias_ps": expected_bias,
                "empirical_rms_ps": rms,
                "theoretical_rms_ps": expected_rms,
                "maximum_absolute_error_ps": np.max(np.abs(errors)),
                "validation_pass": abs(bias - expected_bias) <= 2 * delay / 1000 and abs(rms - expected_rms) <= 1.0,
            })

    return pd.DataFrame(rows)

# E6 - Monte Carlo validation using actual capture model.
def sweep_monte_carlo():
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        model = DirectAsyncCapture(ro)
        times = rng.uniform(2 * ro.period_ps(), 3 * ro.period_ps(), MC_SAMPLES)

        for offset in [-25, -10, 0, 10, 25]:
            results = [model.capture(float(time), offset) for time in times]
            errors = np.array([result.error_ps for result in results])
            risks = np.array([result.aperture_risk for result in results])
            probability = np.mean(errors != 0)
            risk = np.mean(risks)
            bias = np.mean(errors)
            rms = np.sqrt(np.mean(errors ** 2))

            expected_probability = model.analytical_displacement_probability(offset)
            expected_risk = model.analytical_aperture_probability()
            expected_bias = model.analytical_bias_ps(offset)
            expected_rms = model.analytical_rms_ps(offset)

            probability_tolerance = 5 * math.sqrt(expected_probability * (1 - expected_probability) / MC_SAMPLES) + 5 / MC_SAMPLES
            risk_tolerance = 5 * math.sqrt(expected_risk * (1 - expected_risk) / MC_SAMPLES) + 5 / MC_SAMPLES
            bias_tolerance = 5 * math.sqrt(max(0, expected_rms ** 2 - expected_bias ** 2) / MC_SAMPLES) + 1e-9
            rms_tolerance = 5 * delay * math.sqrt(expected_probability * (1 - expected_probability) / MC_SAMPLES) / max(math.sqrt(expected_probability), 1e-12) + 1e-9

            rows.append({
                "pvt": pvt.name,
                "offset_ps": offset,
                "samples": MC_SAMPLES,
                "empirical_displacement_pct": probability * 100,
                "theoretical_displacement_pct": expected_probability * 100,
                "empirical_aperture_pct": risk * 100,
                "theoretical_aperture_pct": expected_risk * 100,
                "empirical_bias_ps": bias,
                "theoretical_bias_ps": expected_bias,
                "empirical_rms_ps": rms,
                "theoretical_rms_ps": expected_rms,
                "displacement_pass": abs(probability - expected_probability) <= probability_tolerance,
                "aperture_pass": abs(risk - expected_risk) <= risk_tolerance,
                "bias_pass": abs(bias - expected_bias) <= bias_tolerance,
                "rms_pass": abs(rms - expected_rms) <= rms_tolerance,
            })

    return pd.DataFrame(rows)

# E7 - Nominal timing sensitivity across PVT.
def sweep_pvt_summary():
    rows = []

    for pvt in PVT_CASES:
        model = DirectAsyncCapture(FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps()))

        rows.append({
            "pvt": pvt.name,
            "bin_width_ps": model.bin_width_ps,
            "aperture_width_ps": model.setup_ps + model.hold_ps,
            "aperture_risk_pct": model.analytical_aperture_probability() * 100,
            "ideal_sampling_error_ps": model.analytical_rms_ps(0),
            "displacement_at_5ps_pct": model.analytical_displacement_probability(5) * 100,
            "displacement_at_10ps_pct": model.analytical_displacement_probability(10) * 100,
            "displacement_at_25ps_pct": model.analytical_displacement_probability(25) * 100,
            "rms_at_10ps_ps": model.analytical_rms_ps(10),
            "interval_rms_equal_10ps_ps": model.analytical_interval_rms_ps(10, 10),
            "ideal_sampling_pass": model.analytical_rms_ps(0) == 0,
        })

    return pd.DataFrame(rows)

def plot_direct_capture(data):
    selected = data[(data["pvt"] == "PVT01") & (data["initial_phase"] == 0)]
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True)

    axes[0].step(selected["event_time_ps"], selected["captured_phase"], where="mid", color=BLUE)
    axes[0].set_ylabel("Captured fine phase")

    axes[1].plot(selected["event_time_ps"], selected["error_ps"], color=GREEN)
    axes[1].set_ylabel("Sampling error (ps)")
    axes[1].set_xlabel("Event time (ps)")

    fig.suptitle("Ideal Direct Asynchronous Sampling")
    save_figure(fig, "direct_capture")

def plot_offsets(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    for pvt in ["PVT01", "PVT10", "PVT11"]:
        selected = data[data["pvt"] == pvt]
        axes[0].plot(selected["offset_ps"], selected["theoretical_displacement_pct"], "o-", label=pvt)
        axes[1].plot(selected["offset_ps"], selected["theoretical_rms_ps"], "o-", label=pvt)

    axes[0].set_ylabel("Displacement probability (%)")
    axes[1].set_ylabel("Sampling displacement RMS (ps)")

    for ax in axes:
        ax.set_xlabel("Event-path offset (ps)")
        ax.legend()

    fig.suptitle("Sampling Offset Sensitivity")
    save_figure(fig, "offset_sensitivity")

def plot_aperture(data):
    fig, ax = plt.subplots(figsize=(10, 5))

    for pvt in ["PVT01", "PVT10", "PVT11"]:
        selected = data[data["pvt"] == pvt]
        ax.plot(selected["aperture_width_ps"], selected["theoretical_risk_pct"], "o-", label=pvt)

    ax.set_xlabel("Setup-hold aperture (ps)")
    ax.set_ylabel("Transition exposure probability (%)")
    ax.set_title("Asynchronous Capture Aperture Exposure")
    ax.legend()
    save_figure(fig, "aperture_sensitivity")

def plot_rollover(data):
    selected = data[(data["pvt"] == "PVT01") & (data["absolute_cycle"] == 4096)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    names = ["Backward", "Forward"]
    x = np.arange(2)

    axes[0].bar(x - 0.18, selected["expected_phase"], width=0.36, color=BLUE, label="Expected")
    axes[0].bar(x + 0.18, selected["captured_phase"], width=0.36, color=ORANGE, label="Captured")
    axes[0].set_xticks(x, names)
    axes[0].set_ylabel("Fine phase")
    axes[0].legend()

    axes[1].bar(names, selected["error_ps"], color=[ORANGE, BLUE])
    axes[1].set_ylabel("Signed sampling displacement (ps)")
    axes[1].axhline(0, color=GRAY)

    fig.suptitle("Bidirectional Counter Rollover")
    save_figure(fig, "rollover_capture")

def plot_interval(data):
    selected = data[data["pvt"] == "PVT01"]
    labels = [f"{a}/{b}" for a, b in zip(selected["start_offset_ps"], selected["stop_offset_ps"])]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(13, 6))

    ax.bar(x - 0.18, selected["theoretical_bias_ps"], width=0.36, color=BLUE, label="Interval bias")
    ax.bar(x + 0.18, selected["theoretical_rms_ps"], width=0.36, color=ORANGE, label="Interval displacement RMS")
    ax.set_xticks(x, labels, rotation=45)
    ax.set_xlabel("START / STOP offsets (ps)")
    ax.set_ylabel("Interval displacement (ps)")
    ax.set_title("Common and Differential Event-Path Offsets")
    ax.legend()
    save_figure(fig, "interval_offset_sensitivity")

def plot_monte_carlo(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    metrics = [
        ("theoretical_displacement_pct", "empirical_displacement_pct", "Displacement probability"),
        ("theoretical_aperture_pct", "empirical_aperture_pct", "Aperture exposure"),
    ]

    for ax, (theory, empirical, title) in zip(axes, metrics):
        ax.scatter(data[theory], data[empirical], color=BLUE)
        ax.plot([0, 100], [0, 100], "--", color=GRAY)
        ax.set_xlabel("Theoretical probability (%)")
        ax.set_ylabel("Empirical probability (%)")
        ax.set_title(title)

    fig.suptitle("Monte Carlo Sampling Validation")
    save_figure(fig, "monte_carlo_validation")

def plot_pvt(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    axes[0].bar(data["pvt"], data["aperture_risk_pct"], color=ORANGE)
    axes[0].set_ylabel("Aperture exposure (%)")
    axes[0].set_title("Assumed 15 ps aperture")

    axes[1].plot(data["pvt"], data["displacement_at_5ps_pct"], "o-", label="5 ps offset")
    axes[1].plot(data["pvt"], data["displacement_at_10ps_pct"], "o-", label="10 ps offset")
    axes[1].plot(data["pvt"], data["displacement_at_25ps_pct"], "o-", label="25 ps offset")
    axes[1].set_ylabel("Displacement probability (%)")
    axes[1].set_title("Offset sensitivity")
    axes[1].legend()

    for ax in axes:
        ax.tick_params(axis="x", rotation=45)

    fig.suptitle("Direct Asynchronous Sampling Across PVT")
    save_figure(fig, "pvt_sensitivity")

def write_summary(direct, offsets, aperture, rollover, interval, mc, pvt):
    checks = [
        ("E1 - Direct capture", direct[["snapshot_pass", "direct_sampling_pass"]].all(axis=1)),
        ("E2 - Sampling offsets", offsets[["oracle_pass", "statistics_pass"]].all(axis=1)),
        ("E3 - Aperture exposure", aperture["validation_pass"]),
        ("E4 - Rollover capture", rollover["rollover_pass"]),
        ("E5 - Interval offsets", interval["validation_pass"]),
        ("E6 - Monte Carlo validation", mc[["displacement_pass", "aperture_pass", "bias_pass", "rms_pass"]].all(axis=1)),
        ("E7 - PVT compatibility", pvt["ideal_sampling_pass"]),
    ]

    lines = [
        "4.3 - DIRECT ASYNCHRONOUS SAMPLING",
        "Architecture status: Fixed",
        "No event synchronization or clock-edge waiting.",
        "",
    ]

    for name, values in checks:
        lines.append(f"{name}: {values.sum()}/{len(values)} PASS")

    lines.extend([
        "",
        f"Overall validation: {'PASS' if all(values.all() for _, values in checks) else 'FAIL'}",
        f"Monte Carlo captures: {int(mc['samples'].sum())}",
        f"Interval phase combinations: {int(interval['phase_combinations'].sum())}",
        f"Ideal sampling errors: {(direct['error_ps'] != 0).sum()}",
        "",
        "NOMINAL SAMPLING SENSITIVITY",
    ])

    nominal = offsets[offsets["pvt"] == "PVT01"]

    for _, row in nominal.iterrows():
        lines.append(f"Offset {row['offset_ps']:+.0f} ps: displacement {row['theoretical_displacement_pct']:.6f}%, bias {row['theoretical_bias_ps']:.6f} ps, RMS {row['theoretical_rms_ps']:.6f} ps")

    lines.extend([
        "",
        "PVT APERTURE EXPOSURE",
        f"Minimum: {pvt['aperture_risk_pct'].min():.6f}%",
        f"Maximum: {pvt['aperture_risk_pct'].max():.6f}%",
        "",
        "MODEL LIMITATIONS",
        "Ideal atomic coarse and fine capture.",
        "Sampling offsets represent common event-path displacement.",
        "Independent per-bit skew and metastability are excluded.",
        "Aperture exposure is not a physical failure probability.",
        "Setup and hold parameters are assumed, not characterized.",
        "Interval statistics assume independent uniform event phases.",
        "Sampling displacement is measured relative to the ideal quantized timestamp.",
        "Total TDC precision and quantization error are not evaluated here.",
        "Shared-bank recovery and validation are handled separately.",
        "PVT scales RO delay only.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    direct = sweep_direct_capture()
    offsets = sweep_offsets()
    aperture = sweep_aperture()
    rollover = sweep_rollover()
    interval = sweep_interval_offsets()
    mc = sweep_monte_carlo()
    pvt = sweep_pvt_summary()

    datasets = {
        "direct_capture_results": direct,
        "sampling_offset_results": offsets,
        "aperture_results": aperture,
        "rollover_results": rollover,
        "interval_offset_results": interval,
        "monte_carlo_results": mc,
        "pvt_summary_results": pvt,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_direct_capture(direct)
    plot_offsets(offsets)
    plot_aperture(aperture)
    plot_rollover(rollover)
    plot_interval(interval)
    plot_monte_carlo(mc)
    plot_pvt(pvt)
    write_summary(direct, offsets, aperture, rollover, interval, mc, pvt)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
