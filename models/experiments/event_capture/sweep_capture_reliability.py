"""4.4 - Settling and validation characterization."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.event_capture.capture_reliability import CaptureReliability

OUTPUT = Path("models/results/event_capture/4.4_capture_reliability")
PROBABILITIES = [0, 0.0001, 0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1]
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

# E1 - Read availability and premature data suppression.
def sweep_settling():
    model = CaptureReliability()
    rows = []

    for phase in range(18):
        for elapsed in range(151):
            result = model.validate(1000, 1000 + elapsed, model.decoder.encode_word(phase), 7)
            expected = elapsed >= 70

            rows.append({
                "phase": phase,
                "elapsed_ps": elapsed,
                "ready_time_ps": result.ready_time_ps,
                "status": result.status,
                "accepted": result.accepted,
                "validation_pass": result.accepted == expected and (result.decoded_phase == phase if expected else result.decoded_phase is None),
            })

    return pd.DataFrame(rows)

# E2 - Exhaustive fine-pattern validation.
def sweep_patterns():
    model = CaptureReliability()
    rows = []

    for word in range(512):
        pattern = tuple((word >> i) & 1 for i in range(9))
        equal_pairs = sum(pattern[i] == pattern[(i + 1) % 9] for i in range(9))
        expected = equal_pairs == 1
        result = model.validate(0, 70, word, 0)

        rows.append({
            "word": word,
            "pattern": "".join(map(str, pattern)),
            "equal_adjacent_pairs": equal_pairs,
            "expected_valid": expected,
            "accepted": result.accepted,
            "decoded_phase": -1 if result.decoded_phase is None else result.decoded_phase,
            "validation_pass": result.accepted == expected,
        })

    return pd.DataFrame(rows)

# E3 - Settling and validation latency sensitivity.
def sweep_latency():
    rows = []

    for settling in range(0, 151, 5):
        for validation in range(0, 51, 5):
            model = CaptureReliability(settling_ps=settling, validation_ps=validation)

            for elapsed in range(0, 201, 5):
                result = model.validate(0, elapsed, model.decoder.encode_word(0), 0)
                expected = elapsed >= settling + validation

                rows.append({
                    "settling_ps": settling,
                    "validation_ps": validation,
                    "elapsed_ps": elapsed,
                    "total_latency_ps": model.total_latency_ps(),
                    "accepted": result.accepted,
                    "validation_pass": result.accepted == expected,
                })

    return pd.DataFrame(rows)

# E4 - Exhaustive residual fine-bit fault injection.
def sweep_faults():
    model = CaptureReliability()
    rows = []

    for phase in range(18):
        original = model.decoder.encode_word(phase)

        for mask in range(512):
            word = original ^ mask
            result = model.validate(0, 70, word, 0)
            pattern = tuple((word >> i) & 1 for i in range(9))
            expected_valid = sum(pattern[i] == pattern[(i + 1) % 9] for i in range(9)) == 1

            if not result.accepted:
                classification = "rejected"
            elif result.decoded_phase == phase:
                classification = "correct"
            else:
                classification = "undetected"

            rows.append({
                "true_phase": phase,
                "fault_mask": mask,
                "flipped_bits": mask.bit_count(),
                "captured_word": word,
                "classification": classification,
                "validation_pass": result.accepted == expected_valid and (classification == "correct") == (mask == 0),
            })

    return pd.DataFrame(rows)

# E5 - Hypothetical PVT timing scaling, not characterized cell delays.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        for nominal_settling in [20, 30, 40, 50, 60, 70, 80, 100]:
            settling = nominal_settling * pvt.scale
            validation = 20 * pvt.scale
            model = CaptureReliability(settling_ps=settling, validation_ps=validation)
            expected_latency = (nominal_settling + 20) * pvt.scale

            rows.append({
                "pvt": pvt.name,
                "scale": pvt.scale,
                "nominal_settling_ps": nominal_settling,
                "scaled_settling_ps": settling,
                "scaled_validation_ps": validation,
                "total_latency_ps": model.total_latency_ps(),
                "margin_at_100ps": model.timing_margin_ps(100),
                "budget_pass": model.timing_pass(100),
                "validation_pass": np.isclose(model.total_latency_ps(), expected_latency),
            })

    return pd.DataFrame(rows)

# E6 - Monte Carlo residual independent bit errors.
def sweep_monte_carlo():
    model = CaptureReliability()
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for probability in PROBABILITIES:
        phases = rng.integers(0, 18, MC_SAMPLES)
        flips = rng.random((MC_SAMPLES, 9)) < probability
        masks = np.sum(flips * (1 << np.arange(9)), axis=1)
        counts = np.zeros(3, dtype=int)

        for phase, mask in zip(phases, masks):
            original = model.decoder.encode_word(int(phase))
            result = model.validate(0, 70, original ^ int(mask), 0)

            if not result.accepted:
                counts[2] += 1
            elif result.decoded_phase == phase:
                counts[0] += 1
            else:
                counts[1] += 1

        empirical = counts / MC_SAMPLES
        expected = np.array(model.fault_probabilities(probability))
        tolerance = 5 * np.sqrt(expected * (1 - expected) / MC_SAMPLES) + 5 / MC_SAMPLES
        passed = np.abs(empirical - expected) <= tolerance

        rows.append({
            "bit_error_probability": probability,
            "samples": MC_SAMPLES,
            "empirical_correct_pct": empirical[0] * 100,
            "theoretical_correct_pct": expected[0] * 100,
            "empirical_undetected_pct": empirical[1] * 100,
            "theoretical_undetected_pct": expected[1] * 100,
            "empirical_rejected_pct": empirical[2] * 100,
            "theoretical_rejected_pct": expected[2] * 100,
            "correct_pass": passed[0],
            "undetected_pass": passed[1],
            "rejected_pass": passed[2],
        })

    return pd.DataFrame(rows)

# E7 - Available processing time sensitivity.
def sweep_timing_budget():
    rows = []

    for settling in range(0, 151, 5):
        for validation in [0, 10, 20, 30, 40, 50]:
            model = CaptureReliability(settling_ps=settling, validation_ps=validation)

            for budget in range(0, 201, 5):
                expected_margin = budget - settling - validation

                rows.append({
                    "settling_ps": settling,
                    "validation_ps": validation,
                    "budget_ps": budget,
                    "total_latency_ps": model.total_latency_ps(),
                    "margin_ps": model.timing_margin_ps(budget),
                    "budget_pass": model.timing_pass(budget),
                    "validation_pass": model.timing_margin_ps(budget) == expected_margin and model.timing_pass(budget) == (expected_margin >= 0),
                })

    return pd.DataFrame(rows)

def plot_settling(data):
    selected = data[data["phase"] == 0]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.step(selected["elapsed_ps"], selected["accepted"].astype(int), where="post", color=GREEN)
    ax.axvline(50, color=ORANGE, linestyle="--", label="Settling complete")
    ax.axvline(70, color=BLUE, linestyle="--", label="Validation complete")
    ax.set_yticks([0, 1], ["Pending", "Accepted"])
    ax.set_xlabel("Elapsed time after capture (ps)")
    ax.set_title("Captured Data Availability")
    ax.legend()
    save_figure(fig, "settling_correctness")

def plot_patterns(data):
    fig, ax = plt.subplots(figsize=(8, 5))
    counts = [data["accepted"].sum(), (~data["accepted"]).sum()]
    bars = ax.bar(["Valid", "Invalid"], counts, color=[GREEN, RED])
    ax.bar_label(bars)
    ax.set_ylabel("Pattern count")
    ax.set_title("Exhaustive Fine Pattern Validation")
    save_figure(fig, "pattern_validation")

def plot_latency(data):
    selected = data[data["elapsed_ps"] == 100]
    matrix = selected.pivot(index="settling_ps", columns="validation_ps", values="total_latency_ps")
    fig, ax = plt.subplots(figsize=(10, 6))
    image = ax.imshow(matrix.values, origin="lower", aspect="auto", cmap="viridis", extent=[-2.5, 52.5, -2.5, 152.5])
    ax.contour(matrix.columns, matrix.index, matrix.values, levels=[100], colors=[RED])
    fig.colorbar(image, ax=ax, label="Total latency (ps)")
    ax.set_xlabel("Validation time (ps)")
    ax.set_ylabel("Settling time (ps)")
    ax.set_title("Settling and Validation Latency")
    save_figure(fig, "settling_sensitivity")

def plot_faults(data):
    counts = pd.crosstab(data["flipped_bits"], data["classification"], normalize="index") * 100
    fig, ax = plt.subplots(figsize=(11, 5))
    counts[["correct", "undetected", "rejected"]].plot(kind="bar", stacked=True, color=[GREEN, ORANGE, RED], ax=ax)
    ax.set_xlabel("Number of flipped fine bits")
    ax.set_ylabel("Classification probability (%)")
    ax.set_title("Residual Fault Detection Coverage")
    save_figure(fig, "fault_detection")

def plot_pvt(data):
    selected = data[data["nominal_settling_ps"] == 50]
    fig, ax = plt.subplots(figsize=(11, 5))
    colors = [GREEN if value >= 0 else RED for value in selected["margin_at_100ps"]]
    ax.bar(selected["pvt"], selected["margin_at_100ps"], color=colors)
    ax.axhline(0, color=GRAY)
    ax.set_ylabel("Timing margin (ps)")
    ax.set_title("Hypothetical PVT Timing Sensitivity")
    ax.tick_params(axis="x", rotation=45)
    save_figure(fig, "pvt_sensitivity")

def plot_monte_carlo(data):
    fig, ax = plt.subplots(figsize=(11, 6))

    for metric, color in [("correct", GREEN), ("undetected", ORANGE), ("rejected", RED)]:
        ax.plot(data["bit_error_probability"], data[f"theoretical_{metric}_pct"], color=color, label=f"{metric} theory")
        ax.scatter(data["bit_error_probability"], data[f"empirical_{metric}_pct"], color=color, marker="x")

    ax.set_xlabel("Residual bit error probability")
    ax.set_ylabel("Outcome probability (%)")
    ax.set_title("Monte Carlo Reliability Validation")
    ax.legend()
    save_figure(fig, "monte_carlo_validation")

def plot_budget(data):
    selected = data[data["validation_ps"] == 20]
    fig, ax = plt.subplots(figsize=(11, 5))

    for budget in [50, 70, 100, 150, 200]:
        subset = selected[selected["budget_ps"] == budget]
        ax.plot(subset["settling_ps"], subset["margin_ps"], label=f"{budget} ps budget")

    ax.axhline(0, color=RED, linestyle="--")
    ax.set_xlabel("Settling time (ps)")
    ax.set_ylabel("Available timing margin (ps)")
    ax.set_title("Processing Timing Budget")
    ax.legend()
    save_figure(fig, "timing_budget")

def write_summary(settling, patterns, latency, faults, pvt, mc, budget):
    checks = [
        ("E1 - Settling correctness", settling["validation_pass"]),
        ("E2 - Pattern validation", patterns["validation_pass"]),
        ("E3 - Latency sensitivity", latency["validation_pass"]),
        ("E4 - Fault injection", faults["validation_pass"]),
        ("E5 - PVT sensitivity", pvt["validation_pass"]),
        ("E6 - Monte Carlo", mc[["correct_pass", "undetected_pass", "rejected_pass"]].all(axis=1)),
        ("E7 - Timing budget", budget["validation_pass"]),
    ]

    nominal = pvt[pvt["nominal_settling_ps"] == 50]
    corrupted = faults[faults["fault_mask"] != 0]
    rejected = (corrupted["classification"] == "rejected").sum()
    undetected = (corrupted["classification"] == "undetected").sum()

    lines = [
        "4.4 - CAPTURE RELIABILITY",
        "Architecture: Settling + Validation (Fixed)",
        "",
    ]

    for name, values in checks:
        lines.append(f"{name}: {values.sum()}/{len(values)} PASS")

    lines.extend([
        "",
        f"Overall validation: {'PASS' if all(values.all() for _, values in checks) else 'FAIL'}",
        f"Monte Carlo captures: {int(mc['samples'].sum())}",
        "",
        "NOMINAL TIMING",
        "Settling time: 50 ps",
        "Validation time: 20 ps",
        "Total latency: 70 ps",
        "Margin against 100 ps budget: 30 ps",
        "",
        "FAULT DETECTION",
        f"Valid patterns: {patterns['accepted'].sum()}",
        f"Invalid patterns: {(~patterns['accepted']).sum()}",
        f"Corrupted captures: {len(corrupted)}",
        f"Rejected corrupted captures: {rejected}",
        f"Undetected corrupted captures: {undetected}",
        f"Uniform nonzero-mask detection coverage: {100 * rejected / len(corrupted):.6f}%",
        "",
        "HYPOTHETICAL PVT TIMING",
        f"Nominal configuration budget pass: {nominal['budget_pass'].sum()}/{len(nominal)}",
        f"Minimum margin: {nominal['margin_at_100ps'].min():.6f} ps",
        f"Maximum margin: {nominal['margin_at_100ps'].max():.6f} ps",
        "",
        "MODEL LIMITATIONS",
        "Settling and validation delays are assumed.",
        "PVT timing scaling is hypothetical, not characterized digital cell timing.",
        "Captured data represents the settled register state.",
        "No physical metastability resolution or MTBF model.",
        "Residual fine-bit errors are independent.",
        "Fine pattern validation cannot detect all corrupted valid patterns.",
        "Coarse Gray range validation cannot detect in-range bit corruption.",
        "Coarse-fine coherence is not guaranteed by pattern validation.",
        "Processing latency is not necessarily shared-bank recovery time.",
        "The 100 ps budget is a conditional serial-processing assumption.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    settling = sweep_settling()
    patterns = sweep_patterns()
    latency = sweep_latency()
    faults = sweep_faults()
    pvt = sweep_pvt()
    mc = sweep_monte_carlo()
    budget = sweep_timing_budget()

    datasets = {
        "settling_results": settling,
        "pattern_validation_results": patterns,
        "latency_results": latency,
        "fault_injection_results": faults,
        "pvt_results": pvt,
        "monte_carlo_results": mc,
        "timing_budget_results": budget,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_settling(settling)
    plot_patterns(patterns)
    plot_latency(latency)
    plot_faults(faults)
    plot_pvt(pvt)
    plot_monte_carlo(mc)
    plot_budget(budget)
    write_summary(settling, patterns, latency, faults, pvt, mc, budget)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
