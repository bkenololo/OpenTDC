"""4.2 - Capture element architecture characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.event_capture.capture_element import DFFCapture, LatchCapture

OUTPUT = Path("models/results/event_capture/4.2_capture_element")
WINDOWS = [0, 5, 10, 20, 25, 40, 50, 75, 100, 150]
MC_SAMPLES = 100_000
BLUE = "#58a6ff"
GREEN = "#3fb950"
RED = "#f85149"
ORANGE = "#d29922"
GRAY = "#8b949e"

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

def reference_error(time, window, delay):
    return math.floor((time + window) / delay) - math.floor(time / delay)

# E1 - Nominal capture correctness.
def sweep_capture():
    rows = []

    for name, model, window in [
        ("DFF", DFFCapture(), 0),
        ("Latch", LatchCapture(), 50),
    ]:
        for index in range(360):
            time = (index + 0.5) * 5
            result = model.capture(time)
            expected = reference_error(time, window, 50)

            rows.append({
                "architecture": name,
                "event_time_ps": time,
                "sample_time_ps": result.sample_time_ps,
                "output_ready_ps": result.output_ready_ps,
                "expected_phase": result.expected_phase,
                "captured_phase": result.captured_phase,
                "expected_coarse": result.expected_coarse,
                "captured_coarse": result.captured_coarse,
                "expected_error_bins": expected,
                "timestamp_error_bins": result.timestamp_error_bins,
                "timestamp_error_ps": result.timestamp_error_ps,
                "aperture_risk": result.aperture_risk,
                "capture_correct": result.correct,
                "oracle_pass": result.timestamp_error_bins == expected,
            })

    return pd.DataFrame(rows)

# E2 - Transparency duration sensitivity.
def sweep_transparency():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        times = (np.arange(2000) + 0.5) * delay / 2000

        for window in WINDOWS:
            model = LatchCapture(ro, transparency_ps=window)
            errors = np.array([model.capture(float(time)).timestamp_error_ps for time in times])
            overwrite = np.mean(errors != 0)
            bias = np.mean(errors)
            rms = np.sqrt(np.mean(errors ** 2))
            expected_overwrite = model.analytical_overwrite_probability()
            expected_bias = model.analytical_timestamp_bias_ps()
            expected_rms = model.analytical_timestamp_rms_ps()

            rows.append({
                "pvt": pvt.name,
                "bin_width_ps": delay,
                "transparency_ps": window,
                "samples": len(times),
                "empirical_overwrite_pct": overwrite * 100,
                "theoretical_overwrite_pct": expected_overwrite * 100,
                "empirical_bias_ps": bias,
                "theoretical_bias_ps": expected_bias,
                "empirical_rms_ps": rms,
                "theoretical_rms_ps": expected_rms,
                "maximum_error_ps": np.max(errors),
                "validation_pass": abs(overwrite - expected_overwrite) <= 0.001 and abs(bias - expected_bias) <= delay / 1000 and abs(rms - expected_rms) <= 0.5,
            })

    return pd.DataFrame(rows)

# E3 - Setup-hold aperture sensitivity.
def sweep_aperture():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        times = (np.arange(2000) + 0.5) * delay / 2000

        for name, element in [("DFF", DFFCapture), ("Latch", LatchCapture)]:
            for aperture in [0, 5, 10, 15, 20, 30, 40, 50, 60, 80]:
                model = element(ro, setup_ps=aperture * 2 / 3, hold_ps=aperture / 3)
                empirical = np.mean([model.aperture_risk(float(time)) for time in times])
                theoretical = model.analytical_aperture_risk()

                rows.append({
                    "pvt": pvt.name,
                    "architecture": name,
                    "bin_width_ps": delay,
                    "setup_ps": model.setup_ps,
                    "hold_ps": model.hold_ps,
                    "aperture_width_ps": aperture,
                    "empirical_risk_pct": empirical * 100,
                    "theoretical_risk_pct": theoretical * 100,
                    "deviation_pp": abs(empirical - theoretical) * 100,
                    "validation_pass": abs(empirical - theoretical) <= 0.001,
                })

    return pd.DataFrame(rows)

# E4 - Capture output availability and spacing margin.
def sweep_timing():
    rows = []

    for name, element in [("DFF", DFFCapture), ("Latch", LatchCapture)]:
        windows = [0] if name == "DFF" else WINDOWS

        for window in windows:
            for propagation in [10, 20, 30, 40, 50, 80]:
                model = element(propagation_ps=propagation) if name == "DFF" else element(propagation_ps=propagation, transparency_ps=window)

                for spacing in range(0, 201, 5):
                    expected_latency = propagation + window
                    expected_margin = spacing - expected_latency

                    rows.append({
                        "architecture": name,
                        "transparency_ps": window,
                        "propagation_ps": propagation,
                        "spacing_ps": spacing,
                        "acquisition_latency_ps": model.acquisition_latency_ps(),
                        "timing_margin_ps": model.timing_margin_ps(spacing),
                        "spacing_pass": model.spacing_pass(spacing),
                        "validation_pass": model.acquisition_latency_ps() == expected_latency and model.timing_margin_ps(spacing) == expected_margin and model.spacing_pass(spacing) == (expected_margin >= 0),
                    })

    return pd.DataFrame(rows)

# E5 - Capture error across fine and coarse rollover.
def sweep_rollover():
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)

        for cycle in [1, 4095, 4096, 4097, 8192]:
            time = cycle * ro.period_ps() - delay / 2

            for name, model, expected_error in [
                ("DFF", DFFCapture(ro), 0),
                ("Latch", LatchCapture(ro, transparency_ps=delay), 1),
            ]:
                result = model.capture(time)
                expected_phase = 17 if name == "DFF" else 0
                expected_coarse = (cycle - 1) % 4096 if name == "DFF" else cycle % 4096

                rows.append({
                    "pvt": pvt.name,
                    "architecture": name,
                    "absolute_cycle": cycle,
                    "event_time_ps": time,
                    "sample_time_ps": result.sample_time_ps,
                    "captured_coarse": result.captured_coarse,
                    "expected_coarse": expected_coarse,
                    "captured_phase": result.captured_phase,
                    "expected_phase": expected_phase,
                    "timestamp_error_bins": result.timestamp_error_bins,
                    "timestamp_error_ps": result.timestamp_error_ps,
                    "rollover_pass": result.captured_coarse == expected_coarse and result.captured_phase == expected_phase and result.timestamp_error_bins == expected_error,
                })

    return pd.DataFrame(rows)

# E6 - Monte Carlo validation using the actual capture models.
def sweep_monte_carlo():
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for pvt in PVT_CASES:
        delay = pvt.stage_delay_ps()
        ro = FreeRunningRO(stage_delay_ps=delay)
        times = rng.uniform(0, ro.period_ps(), MC_SAMPLES)

        for name, model in [("DFF", DFFCapture(ro)), ("Latch", LatchCapture(ro))]:
            results = [model.capture(float(time)) for time in times]
            errors = np.array([result.timestamp_error_ps for result in results])
            risks = np.array([result.aperture_risk for result in results])
            overwrite = np.mean(errors != 0)
            risk = np.mean(risks)
            bias = np.mean(errors)
            rms = np.sqrt(np.mean(errors ** 2))

            expected_overwrite = 0 if name == "DFF" else model.analytical_overwrite_probability()
            expected_bias = 0 if name == "DFF" else model.analytical_timestamp_bias_ps()
            expected_rms = 0 if name == "DFF" else model.analytical_timestamp_rms_ps()
            expected_risk = model.analytical_aperture_risk()

            overwrite_tolerance = 5 * math.sqrt(expected_overwrite * (1 - expected_overwrite) / MC_SAMPLES) + 5 / MC_SAMPLES
            risk_tolerance = 5 * math.sqrt(expected_risk * (1 - expected_risk) / MC_SAMPLES) + 5 / MC_SAMPLES
            bias_tolerance = 5 * math.sqrt(max(0, expected_rms ** 2 - expected_bias ** 2) / MC_SAMPLES) + 1e-9
            rms_tolerance = 0.01 * expected_rms + 1e-9

            rows.append({
                "pvt": pvt.name,
                "architecture": name,
                "samples": MC_SAMPLES,
                "empirical_overwrite_pct": overwrite * 100,
                "theoretical_overwrite_pct": expected_overwrite * 100,
                "empirical_aperture_risk_pct": risk * 100,
                "theoretical_aperture_risk_pct": expected_risk * 100,
                "empirical_bias_ps": bias,
                "theoretical_bias_ps": expected_bias,
                "empirical_rms_ps": rms,
                "theoretical_rms_ps": expected_rms,
                "overwrite_pass": abs(overwrite - expected_overwrite) <= overwrite_tolerance,
                "aperture_pass": abs(risk - expected_risk) <= risk_tolerance,
                "bias_pass": abs(bias - expected_bias) <= bias_tolerance,
                "rms_pass": abs(rms - expected_rms) <= rms_tolerance,
            })

    return pd.DataFrame(rows)

# E7 - Architecture comparison under assumed nominal timing.
def sweep_comparison():
    rows = []

    for pvt in PVT_CASES:
        ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps())

        for name, model in [("DFF", DFFCapture(ro)), ("Latch", LatchCapture(ro))]:
            overwrite = 0 if name == "DFF" else model.analytical_overwrite_probability()
            bias = 0 if name == "DFF" else model.analytical_timestamp_bias_ps()
            rms = 0 if name == "DFF" else model.analytical_timestamp_rms_ps()

            rows.append({
                "pvt": pvt.name,
                "architecture": name,
                "bin_width_ps": pvt.stage_delay_ps(),
                "setup_ps": model.setup_ps,
                "hold_ps": model.hold_ps,
                "propagation_ps": model.propagation_ps,
                "transparency_ps": 0 if name == "DFF" else model.transparency_ps,
                "acquisition_latency_ps": model.acquisition_latency_ps(),
                "aperture_risk_pct": model.analytical_aperture_risk() * 100,
                "overwrite_pct": overwrite * 100,
                "timestamp_bias_ps": bias,
                "timestamp_rms_ps": rms,
                "margin_at_100ps": model.timing_margin_ps(100),
                "spacing_pass": model.spacing_pass(100),
                "ideal_event_fidelity_pass": overwrite == 0,
            })

    return pd.DataFrame(rows)

def plot_capture(data):
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True)

    for ax, name in zip(axes, ["DFF", "Latch"]):
        selected = data[data["architecture"] == name]
        ax.step(selected["event_time_ps"], selected["expected_phase"], where="mid", color=GREEN, label="Event phase")
        ax.step(selected["event_time_ps"], selected["captured_phase"], where="mid", color=ORANGE, linestyle="--", label="Captured phase")
        ax.set_ylabel("Fine phase")
        ax.set_title(f"{name} capture")
        ax.legend()

    axes[1].set_xlabel("Event time (ps)")
    fig.suptitle("Capture Element Event Fidelity", fontsize=14)
    save_figure(fig, "capture_correctness")

def plot_transparency(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    for pvt in ["PVT01", "PVT10", "PVT11"]:
        selected = data[data["pvt"] == pvt]
        axes[0].plot(selected["transparency_ps"], selected["theoretical_overwrite_pct"], "o-", label=pvt)
        axes[1].plot(selected["transparency_ps"], selected["theoretical_rms_ps"], "o-", label=pvt)

    axes[0].set_ylabel("Overwrite probability (%)")
    axes[0].set_title("Event fidelity degradation")
    axes[1].set_ylabel("Timestamp displacement RMS (ps)")
    axes[1].set_title("Residual timestamp displacement")

    for ax in axes:
        ax.set_xlabel("Transparency duration (ps)")
        ax.legend()

    fig.suptitle("Latch Transparency Sensitivity", fontsize=14)
    save_figure(fig, "transparency_sensitivity")

def plot_aperture(data):
    fig, ax = plt.subplots(figsize=(10, 5))

    for pvt in ["PVT01", "PVT10", "PVT11"]:
        selected = data[(data["pvt"] == pvt) & (data["architecture"] == "DFF")]
        ax.plot(selected["aperture_width_ps"], selected["theoretical_risk_pct"], "o-", label=pvt)

    ax.set_xlabel("Setup + hold aperture (ps)")
    ax.set_ylabel("Transition exposure probability (%)")
    ax.set_title("Capture Aperture Sensitivity")
    ax.legend()
    save_figure(fig, "aperture_sensitivity")

def plot_timing(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    dff = data[(data["architecture"] == "DFF") & (data["spacing_ps"] == 100)]
    latch = data[(data["architecture"] == "Latch") & (data["spacing_ps"] == 100)]

    axes[0].plot(dff["propagation_ps"], dff["timing_margin_ps"], "o-", color=BLUE, label="DFF")

    for window in [0, 20, 50, 100]:
        selected = latch[latch["transparency_ps"] == window]
        axes[0].plot(selected["propagation_ps"], selected["timing_margin_ps"], "o-", label=f"Latch {window} ps")

    axes[0].axhline(0, color=GRAY, linestyle="--")
    axes[0].set_xlabel("Propagation delay (ps)")
    axes[0].set_ylabel("Margin at 100 ps spacing (ps)")
    axes[0].set_title("Output availability margin")
    axes[0].legend()

    matrix = latch.pivot(index="transparency_ps", columns="propagation_ps", values="spacing_pass").astype(int)
    axes[1].pcolormesh(matrix.columns, matrix.index, matrix.values, cmap="RdYlGn", vmin=0, vmax=1, shading="nearest")
    axes[1].set_xlabel("Propagation delay (ps)")
    axes[1].set_ylabel("Transparency duration (ps)")
    axes[1].set_title("Latch availability at 100 ps spacing")

    fig.suptitle("Capture Element Timing Sensitivity", fontsize=14)
    save_figure(fig, "timing_sensitivity")

def plot_rollover(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    selected = data[(data["pvt"] == "PVT01") & (data["absolute_cycle"] == 4096)]
    names = selected["architecture"]

    axes[0].bar(names, selected["captured_phase"], color=[BLUE, ORANGE])
    axes[0].set_ylabel("Captured fine phase")
    axes[0].set_title("Fine phase at rollover")

    axes[1].bar(names, selected["timestamp_error_ps"], color=[BLUE, ORANGE])
    axes[1].set_ylabel("Timestamp displacement (ps)")
    axes[1].set_title("Capture displacement across rollover")

    fig.suptitle("Coarse-Fine Rollover Behavior", fontsize=14)
    save_figure(fig, "rollover_capture")

def plot_monte_carlo(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    for name, color in [("DFF", BLUE), ("Latch", ORANGE)]:
        selected = data[data["architecture"] == name]
        axes[0].scatter(selected["theoretical_overwrite_pct"], selected["empirical_overwrite_pct"], color=color, label=name)
        axes[1].scatter(selected["theoretical_aperture_risk_pct"], selected["empirical_aperture_risk_pct"], color=color, label=name)

    for ax, title in zip(axes, ["Overwrite probability", "Aperture exposure probability"]):
        ax.plot([0, 100], [0, 100], "--", color=GRAY)
        ax.set_xlabel("Theoretical probability (%)")
        ax.set_ylabel("Empirical probability (%)")
        ax.set_title(title)
        ax.legend()

    fig.suptitle("Monte Carlo Capture Validation", fontsize=14)
    save_figure(fig, "monte_carlo_validation")

def plot_comparison(data):
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    metrics = [
        ("overwrite_pct", "Overwrite probability (%)"),
        ("aperture_risk_pct", "Aperture exposure (%)"),
        ("timestamp_rms_ps", "Timestamp displacement RMS (ps)"),
        ("margin_at_100ps", "Output availability margin (ps)"),
    ]

    for ax, (column, label) in zip(axes.ravel(), metrics):
        for name, color in [("DFF", BLUE), ("Latch", ORANGE)]:
            selected = data[data["architecture"] == name]
            ax.plot(selected["pvt"], selected[column], "o-", color=color, label=name)

        ax.set_ylabel(label)
        ax.tick_params(axis="x", rotation=45)
        ax.legend()

    fig.suptitle("DFF vs Latch Across PVT Conditions", fontsize=14)
    save_figure(fig, "architecture_comparison")

def write_summary(capture, transparency, aperture, timing, rollover, mc, comparison):
    mc_pass = mc[["overwrite_pass", "aperture_pass", "bias_pass", "rms_pass"]].all(axis=1)
    checks = [
        ("E1 - Capture oracle", capture["oracle_pass"]),
        ("E2 - Transparency statistics", transparency["validation_pass"]),
        ("E3 - Aperture probability", aperture["validation_pass"]),
        ("E4 - Timing sensitivity", timing["validation_pass"]),
        ("E5 - Rollover capture", rollover["rollover_pass"]),
        ("E6 - Monte Carlo validation", mc_pass),
    ]

    lines = [
        "4.2 - CAPTURE ELEMENT ARCHITECTURE",
        "Architecture status: Provisional",
        "Comparison: Edge-triggered DFF vs event-opened latch",
        "",
    ]

    for name, values in checks:
        lines.append(f"{name}: {values.sum()}/{len(values)} PASS")

    lines.extend([
        f"Overall validation: {'PASS' if all(values.all() for _, values in checks) else 'FAIL'}",
        f"Monte Carlo captures: {int(mc['samples'].sum())}",
        "",
        "E7 - NOMINAL ARCHITECTURE COMPARISON",
    ])

    nominal = comparison[comparison["pvt"] == "PVT01"]

    for _, row in nominal.iterrows():
        lines.extend([
            f"Architecture: {row['architecture']}",
            f"Overwrite probability: {row['overwrite_pct']:.6f}%",
            f"Aperture exposure probability: {row['aperture_risk_pct']:.6f}%",
            f"Timestamp displacement bias: {row['timestamp_bias_ps']:.6f} ps",
            f"Timestamp displacement RMS: {row['timestamp_rms_ps']:.6f} ps",
            f"Output availability latency: {row['acquisition_latency_ps']:.6f} ps",
            f"Margin at 100 ps spacing: {row['margin_at_100ps']:.6f} ps",
            "",
        ])

    lines.append("PVT COMPLIANCE UNDER ASSUMED TIMING")

    for name, group in comparison.groupby("architecture"):
        lines.append(f"{name} ideal event fidelity: {group['ideal_event_fidelity_pass'].sum()}/{len(group)}")
        lines.append(f"{name} output availability: {group['spacing_pass'].sum()}/{len(group)}")

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "DFF captures at the event edge; latch opens at the event and retains at closing.",
        "Alternative event-closing latch architectures are not evaluated.",
        "Setup, hold, propagation, and transparency durations are assumed parameters.",
        "Aperture exposure is not a physical metastability probability.",
        "Aperture risk is flagged separately and does not corrupt the ideal snapshot.",
        "Timestamp displacement excludes quantization error and coarse capture incoherence.",
        "Latch delay compensation is not implemented.",
        "Output availability latency is not the full capture-bank recovery time.",
        "PVT scales RO timing only, not physical capture-cell delays.",
        "No actual area, power, or hardware timing comparison.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    capture = sweep_capture()
    transparency = sweep_transparency()
    aperture = sweep_aperture()
    timing = sweep_timing()
    rollover = sweep_rollover()
    mc = sweep_monte_carlo()
    comparison = sweep_comparison()

    datasets = {
        "capture_results": capture,
        "transparency_results": transparency,
        "aperture_results": aperture,
        "timing_results": timing,
        "rollover_results": rollover,
        "monte_carlo_results": mc,
        "comparison_results": comparison,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_capture(capture)
    plot_transparency(transparency)
    plot_aperture(aperture)
    plot_timing(timing)
    plot_rollover(rollover)
    plot_monte_carlo(mc)
    plot_comparison(comparison)
    write_summary(capture, transparency, aperture, timing, rollover, mc, comparison)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
