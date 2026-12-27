"""3.3 - Invalid phase handling characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.fine_measurement.invalid_phase_handling import InvalidPhaseHandling

OUTPUT = Path("models/results/fine_measurement/3.3_invalid_phase_handling")
PROBABILITIES = np.unique(np.concatenate(([0, 0.0001, 0.001, 0.005], np.linspace(0.01, 0.20, 20), [0.5, 1.0])))
MC_PROBABILITIES = [0, 0.001, 0.01, 0.05, 0.1, 0.2, 0.5, 1]
MC_PAIRS = 100_000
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

# Independent oracle based on the physical phase sequence.
def reference_word(phase, stages):
    half, position = divmod(phase, stages)
    return sum(((i % 2) ^ half ^ int(i < position)) << i for i in range(stages))

def reference_decode(word, stages):
    pattern = tuple((word >> i) & 1 for i in range(stages))
    edges = [i for i in range(stages) if pattern[i] == pattern[(i + 1) % stages]]

    if len(edges) != 1:
        return None

    edge = edges[0]
    position = (edge + 1) % stages
    return position + stages * (pattern[edge] ^ (position % 2))

# E1 - Exhaustive fault injection.
def sweep_exhaustive(model):
    rows = []

    for result in model.exhaustive_faults():
        expected_word = reference_word(result.true_phase, model.stages) ^ result.fault_mask
        expected_phase = reference_decode(expected_word, model.stages)
        expected_class = "rejected" if expected_phase is None else "correct" if expected_phase == result.true_phase else "undetected"

        if expected_phase is None:
            error_pass = result.phase_error_bins is None and result.phase_error_ps is None
        else:
            candidates = [expected_phase - result.true_phase + offset * model.num_phases for offset in (-1, 0, 1)]
            expected_error = min(candidates, key=lambda value: (abs(value), value))
            error_pass = result.phase_error_bins == expected_error and math.isclose(result.phase_error_ps, expected_error * model.bin_width_ps)

        rows.append({
            "true_phase": result.true_phase,
            "original_word": reference_word(result.true_phase, model.stages),
            "fault_mask": result.fault_mask,
            "flipped_bits": result.flipped_bits,
            "captured_word": result.captured_word,
            "expected_phase": expected_phase if expected_phase is not None else -1,
            "decoded_phase": result.decoded_phase if result.accepted else -1,
            "expected_class": expected_class,
            "classification": result.classification,
            "accepted": result.accepted,
            "phase_error_bins": result.phase_error_bins,
            "phase_error_ps": result.phase_error_ps,
            "error_pass": error_pass,
            "classification_pass": result.classification == expected_class and result.decoded_phase == expected_phase and result.captured_word == expected_word,
        })

    return pd.DataFrame(rows)

# E2 - Detection coverage per number of flipped bits.
def sweep_coverage(model, exhaustive):
    rows = []

    for k in range(model.stages + 1):
        group = exhaustive[exhaustive["flipped_bits"] == k]
        counts = {key: int((group["classification"] == key).sum()) for key in ("correct", "rejected", "undetected")}
        expected = model.analytical_fault_counts(k)
        total = len(group)

        rows.append({
            "flipped_bits": k,
            "total_configurations": total,
            "correct": counts["correct"],
            "rejected": counts["rejected"],
            "undetected": counts["undetected"],
            "expected_rejected": expected["rejected"],
            "expected_undetected": expected["undetected"],
            "rejection_pct": counts["rejected"] / total * 100,
            "undetected_pct": counts["undetected"] / total * 100,
            "detection_coverage_pct": counts["rejected"] / total * 100 if k > 0 else None,
            "analytical_pass": counts == expected,
        })

    return pd.DataFrame(rows)

# E3 - Residual phase errors among accepted corrupted captures.
def sweep_residual_errors(model, exhaustive):
    rows = []
    undetected = exhaustive[exhaustive["classification"] == "undetected"]

    for k in range(1, model.stages + 1):
        group = undetected[undetected["flipped_bits"] == k]
        errors = group["phase_error_ps"].to_numpy()

        for error_bins, subgroup in group.groupby("phase_error_bins"):
            rows.append({
                "flipped_bits": k,
                "phase_error_bins": int(error_bins),
                "phase_error_ps": error_bins * model.bin_width_ps,
                "occurrences": len(subgroup),
                "conditional_frequency_pct": len(subgroup) / len(group) * 100,
                "conditional_rms_ps": math.sqrt(np.mean(errors ** 2)),
                "maximum_absolute_error_ps": np.max(np.abs(errors)),
            })

    return pd.DataFrame(rows)

# E4 - Independent bit-error probability sensitivity.
def sweep_probability(model, coverage):
    rows = []

    for p in PROBABILITIES:
        event = model.event_probabilities(p)
        expected = {key: math.fsum(float(row[key]) / model.num_phases * p ** int(row["flipped_bits"]) * (1 - p) ** (model.stages - int(row["flipped_bits"])) for _, row in coverage.iterrows()) for key in ("correct", "rejected", "undetected")}
        detection = model.conditional_detection_probability(p)

        rows.append({
            "bit_error_probability": p,
            "correct_probability": event["correct"],
            "rejected_probability": event["rejected"],
            "undetected_probability": event["undetected"],
            "accepted_probability": event["accepted"],
            "conditional_detection_probability": detection,
            "accepted_error_probability": model.accepted_error_probability(p),
            "accepted_phase_error_rms_ps": model.accepted_phase_error_rms_ps(p),
            "probability_sum": event["correct"] + event["rejected"] + event["undetected"],
            "maximum_analytical_deviation": max(abs(event[key] - expected[key]) for key in expected),
            "analytical_pass": all(math.isclose(event[key], expected[key], rel_tol=1e-9, abs_tol=1e-12) for key in expected),
        })

    return pd.DataFrame(rows)

# E5 - Monte Carlo simulation using the reference decoder.
def sweep_monte_carlo(model):
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []
    encoded_words = np.array([model.decoder.encode_word(phase) for phase in range(model.num_phases)])
    weights = 1 << np.arange(model.stages)

    for p in MC_PROBABILITIES:
        true_phases = rng.integers(0, model.num_phases, size=(MC_PAIRS, 2))
        faults = rng.random((MC_PAIRS, 2, model.stages)) < p
        masks = faults.astype(np.int64) @ weights
        captured = encoded_words[true_phases] ^ masks

        decoded = np.fromiter(
            (value if (value := model.decoder.decode_word(int(word))) is not None else -1 for word in captured.ravel()),
            dtype=np.int64,
            count=2 * MC_PAIRS,
        ).reshape(MC_PAIRS, 2)

        valid = decoded >= 0
        correct = valid & (decoded == true_phases)
        undetected = valid & ~correct
        pair_accepted = valid.all(axis=1)
        pair_correct = correct.all(axis=1)

        event = model.event_probabilities(p)
        pair = model.pair_probabilities(p)

        scenarios = [
            ("event", "correct", correct.mean(), event["correct"], 2 * MC_PAIRS),
            ("event", "rejected", (~valid).mean(), event["rejected"], 2 * MC_PAIRS),
            ("event", "undetected", undetected.mean(), event["undetected"], 2 * MC_PAIRS),
            ("pair", "correct", pair_correct.mean(), pair["correct"], MC_PAIRS),
            ("pair", "rejected", (~pair_accepted).mean(), pair["rejected"], MC_PAIRS),
            ("pair", "corrupted_accepted", (pair_accepted & ~pair_correct).mean(), pair["corrupted_accepted"], MC_PAIRS),
        ]

        for scope, outcome, empirical, theoretical, samples in scenarios:
            deviation = abs(empirical - theoretical)
            standard_error = math.sqrt(max(0, theoretical * (1 - theoretical)) / samples)
            tolerance = 5 * standard_error + 5 / samples

            rows.append({
                "bit_error_probability": p,
                "scope": scope,
                "outcome": outcome,
                "samples": samples,
                "theoretical_probability": theoretical,
                "empirical_probability": empirical,
                "absolute_deviation": deviation,
                "standard_error": standard_error,
                "tolerance": tolerance,
                "validation_pass": deviation <= tolerance,
            })

    return pd.DataFrame(rows)

# E6 - Pair acceptance and normalized throughput.
def sweep_pair_acceptance(model):
    rows = []

    for p in PROBABILITIES:
        pair = model.pair_probabilities(p)
        event = model.event_probabilities(p)

        rows.append({
            "bit_error_probability": p,
            "event_acceptance_pct": event["accepted"] * 100,
            "pair_acceptance_pct": pair["accepted"] * 100,
            "correct_pair_pct": pair["correct"] * 100,
            "corrupted_accepted_pair_pct": pair["corrupted_accepted"] * 100,
            "rejected_pair_pct": pair["rejected"] * 100,
            "accepted_pairs_per_million_attempts": pair["accepted"] * 1e6,
            "correct_pairs_per_million_attempts": pair["correct"] * 1e6,
            "normalized_throughput_loss_pct": pair["rejected"] * 100,
            "accepted_pair_corruption_pct": pair["corrupted_accepted"] / pair["accepted"] * 100,
            "probability_pass": math.isclose(pair["correct"] + pair["corrupted_accepted"] + pair["rejected"], 1, abs_tol=1e-12),
        })

    return pd.DataFrame(rows)

# E7 - Timing-error scaling across normalized PVT conditions.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        model = InvalidPhaseHandling(bin_width_ps=pvt.stage_delay_ps())

        for k in range(1, model.stages + 1):
            errors = [result.phase_error_ps for phase in range(model.num_phases) for mask in model.fault_masks(k) if (result := model.inject_fault(phase, mask)).classification == "undetected"]

            rows.append({
                "pvt": pvt.name,
                "process": pvt.process,
                "voltage_v": pvt.voltage_v,
                "temperature_c": pvt.temperature_c,
                "scale": pvt.scale,
                "bin_width_ps": model.bin_width_ps,
                "flipped_bits": k,
                "undetected_configurations": len(errors),
                "minimum_error_ps": min(errors),
                "maximum_error_ps": max(errors),
                "maximum_absolute_error_ps": max(abs(error) for error in errors),
                "conditional_rms_ps": math.sqrt(np.mean(np.square(errors))),
                "scaling_pass": all(math.isclose(abs(error), k * model.bin_width_ps, rel_tol=1e-12) for error in errors),
            })

    return pd.DataFrame(rows)

def plot_coverage(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    k = data["flipped_bits"]
    axes[0].bar(k, data["correct"], color=GREEN, label="Correct")
    axes[0].bar(k, data["rejected"], bottom=data["correct"], color=RED, label="Rejected")
    axes[0].bar(k, data["undetected"], bottom=data["correct"] + data["rejected"], color=ORANGE, label="Undetected")
    axes[0].set_ylabel("Fault configurations")
    axes[0].set_title("Exhaustive fault classification")

    corrupted = data[data["flipped_bits"] > 0]
    axes[1].bar(corrupted["flipped_bits"], corrupted["rejection_pct"], color=GREEN, label="Detected")
    axes[1].bar(corrupted["flipped_bits"], corrupted["undetected_pct"], bottom=corrupted["rejection_pct"], color=ORANGE, label="Undetected")
    axes[1].set_ylabel("Corrupted configurations (%)")
    axes[1].set_ylim(0, 110)
    axes[1].set_title("Error detection coverage")

    for ax in axes:
        ax.set_xlabel("Number of flipped bits")
        ax.set_xticks(range(10))
        ax.legend()

    fig.suptitle("Invalid Pattern Rejection Coverage", fontsize=14)
    save_figure(fig, "fault_detection_coverage")

def plot_residual(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    grouped = data.groupby("phase_error_bins")["occurrences"].sum()
    axes[0].bar(grouped.index, grouped.values, color=ORANGE)
    axes[0].set_xlabel("Signed cyclic phase error (bins)")
    axes[0].set_ylabel("Undetected configurations")
    axes[0].set_title("Residual error distribution")
    axes[0].set_xticks(range(-9, 10))

    grouped = data.groupby("flipped_bits")["conditional_rms_ps"].first()
    axes[1].plot(grouped.index, grouped.values, "o-", color=BLUE)
    axes[1].set_xlabel("Number of flipped bits")
    axes[1].set_ylabel("Conditional phase-error RMS (ps)")
    axes[1].set_title("Undetected error magnitude")
    axes[1].set_xticks(range(1, 10))

    fig.suptitle("Residual Fine Phase Errors", fontsize=14)
    save_figure(fig, "residual_phase_errors")

def plot_probability(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    selected = data[data["bit_error_probability"] <= 0.2]
    p = selected["bit_error_probability"] * 100

    axes[0].plot(p, selected["correct_probability"] * 100, color=GREEN, label="Correct")
    axes[0].plot(p, selected["rejected_probability"] * 100, color=RED, label="Rejected")
    axes[0].plot(p, selected["undetected_probability"] * 100, color=ORANGE, label="Undetected")
    axes[0].set_ylabel("Event probability (%)")
    axes[0].set_title("Event classification probability")
    axes[0].legend()

    axes[1].plot(p, selected["accepted_phase_error_rms_ps"], color=BLUE)
    axes[1].set_ylabel("Accepted phase-error RMS (ps)")
    axes[1].set_title("Residual error among accepted events")

    for ax in axes:
        ax.set_xlabel("Independent bit-error probability (%)")

    fig.suptitle("Bit-Error Probability Sensitivity", fontsize=14)
    save_figure(fig, "probability_sensitivity")

def plot_monte_carlo(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    for ax, scope in zip(axes, ("event", "pair")):
        selected = data[data["scope"] == scope]

        for outcome, group in selected.groupby("outcome"):
            ax.scatter(group["theoretical_probability"] * 100, group["empirical_probability"] * 100, label=outcome)

        ax.plot([0, 100], [0, 100], "--", color=GRAY)
        ax.set_xlabel("Theoretical probability (%)")
        ax.set_ylabel("Empirical probability (%)")
        ax.set_title(f"{scope.capitalize()} probability validation")
        ax.legend()

    fig.suptitle("Monte Carlo vs Analytical Probability", fontsize=14)
    save_figure(fig, "monte_carlo_validation")

def plot_pair_acceptance(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    selected = data[data["bit_error_probability"] <= 0.2]
    p = selected["bit_error_probability"] * 100

    axes[0].plot(p, selected["event_acceptance_pct"], color=BLUE, label="Event acceptance")
    axes[0].plot(p, selected["pair_acceptance_pct"], color=GREEN, label="Pair acceptance")
    axes[0].plot(p, selected["correct_pair_pct"], "--", color=ORANGE, label="Correct pairs")
    axes[0].set_ylabel("Acceptance (%)")
    axes[0].set_title("Measurement acceptance")
    axes[0].legend()

    axes[1].plot(p, selected["normalized_throughput_loss_pct"], color=RED, label="Rejected pairs")
    axes[1].plot(p, selected["accepted_pair_corruption_pct"], color=ORANGE, label="Corruption among accepted pairs")
    axes[1].set_ylabel("Percentage (%)")
    axes[1].set_title("Integrity and throughput trade-off")
    axes[1].legend()

    for ax in axes:
        ax.set_xlabel("Independent bit-error probability (%)")

    fig.suptitle("START-STOP Measurement Pair Acceptance", fontsize=14)
    save_figure(fig, "pair_acceptance")

def plot_pvt(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    single = data[data["flipped_bits"] == 1]
    bars = axes[0].bar(single["pvt"], single["conditional_rms_ps"], color=BLUE)
    axes[0].bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
    axes[0].set_ylim(0, single["conditional_rms_ps"].max() * 1.2)
    axes[0].set_ylabel("Single-bit residual error (ps)")
    axes[0].set_title("Single-bit undetected error across PVT")
    axes[0].tick_params(axis="x", rotation=45)

    for name in ("PVT01", "PVT10", "PVT11"):
        selected = data[data["pvt"] == name]
        axes[1].plot(selected["flipped_bits"], selected["conditional_rms_ps"], "o-", label=name)

    axes[1].set_xlabel("Number of flipped bits")
    axes[1].set_ylabel("Conditional phase-error RMS (ps)")
    axes[1].set_title("Nominal and extreme PVT conditions")
    axes[1].legend()

    fig.suptitle("PVT Scaling of Undetected Phase Errors", fontsize=14)
    save_figure(fig, "pvt_error_scaling")

def write_summary(exhaustive, coverage, residual, probability, monte_carlo, pair, pvt):
    single = coverage[coverage["flipped_bits"] == 1].iloc[0]
    no_fault = coverage[coverage["flipped_bits"] == 0].iloc[0]
    single_pvt = pvt[pvt["flipped_bits"] == 1]
    corrupted = exhaustive[exhaustive["flipped_bits"] > 0]
    rejected = int((corrupted["classification"] == "rejected").sum())
    undetected = int((corrupted["classification"] == "undetected").sum())

    lines = [
        "3.3 - INVALID PHASE PATTERN HANDLING",
        "Architecture: Fixed Reject Invalid Pattern",
        "Reference model: Ideal LUT decoder with digital fault injection",
        "",
        "E1 - Exhaustive fault injection",
        f"Total configurations: {len(exhaustive)}",
        f"Classification PASS: {exhaustive['classification_pass'].sum()}/{len(exhaustive)}",
        f"Phase error PASS: {exhaustive['error_pass'].sum()}/{len(exhaustive)}",
        f"No-fault acceptance: {int(no_fault['correct'])}/18",
        f"Corrupted configurations: {len(corrupted)}",
        f"Rejected corrupted configurations: {rejected}",
        f"Undetected corrupted configurations: {undetected}",
        f"Uniform nonzero-mask detection coverage: {rejected / len(corrupted) * 100:.6f}%",
        "",
        "E2 - Single-bit detection coverage",
        f"Detected: {int(single['rejected'])}/{int(single['total_configurations'])}",
        f"Undetected: {int(single['undetected'])}/{int(single['total_configurations'])}",
        f"Detection coverage: {single['detection_coverage_pct']:.6f}%",
        f"Analytical fault-count PASS: {coverage['analytical_pass'].sum()}/{len(coverage)}",
        "",
        "E3 - Residual phase error",
        f"Single-bit residual magnitude: {residual[residual['flipped_bits'] == 1]['maximum_absolute_error_ps'].max():.6f} ps",
        f"Maximum residual magnitude: {residual['maximum_absolute_error_ps'].max():.6f} ps",
        "",
        "E4 - Probability sensitivity",
        f"Probability validation PASS: {probability['analytical_pass'].sum()}/{len(probability)}",
        f"Maximum analytical deviation: {probability['maximum_analytical_deviation'].max():.6e}",
        "",
        "E5 - Monte Carlo validation",
        f"Independent pair trials: {MC_PAIRS * len(MC_PROBABILITIES)}",
        f"Event captures: {2 * MC_PAIRS * len(MC_PROBABILITIES)}",
        f"Validation PASS: {monte_carlo['validation_pass'].sum()}/{len(monte_carlo)}",
        f"Maximum absolute probability deviation: {monte_carlo['absolute_deviation'].max() * 100:.6f} percentage points",
        "",
        "E6 - Measurement pair acceptance",
        f"Probability conservation PASS: {pair['probability_pass'].sum()}/{len(pair)}",
        "",
        "E7 - PVT timing-error scaling",
        f"Scaling PASS: {pvt['scaling_pass'].sum()}/{len(pvt)}",
        f"Minimum single-bit residual magnitude: {single_pvt['conditional_rms_ps'].min():.6f} ps",
        f"Maximum single-bit residual magnitude: {single_pvt['conditional_rms_ps'].max():.6f} ps",
        "",
        "MODEL LIMITATIONS",
        "Fault masks are abstract digital bit flips, not physical metastability.",
        "Bit-error probability assumes independent identical tap error probabilities.",
        "START and STOP capture errors are assumed independent.",
        "Valid but corrupted patterns cannot be detected by rejection alone.",
        "Phase error uses the shortest cyclic distance with negative half-cycle ties.",
        "Residual phase errors exclude quantization, jitter, and coarse reconstruction.",
        "Corrupted accepted pairs may have canceling phase errors.",
        "Throughput is normalized to attempted pairs, not measured hardware throughput.",
        "PVT scaling uses ideal normalized uniform bin widths.",
        "Additional interpolation and physical timing are excluded.",
        "Blank CSV error fields indicate rejected measurements or undefined coverage.",
    ]

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    model = InvalidPhaseHandling()

    exhaustive = sweep_exhaustive(model)
    coverage = sweep_coverage(model, exhaustive)
    residual = sweep_residual_errors(model, exhaustive)
    probability = sweep_probability(model, coverage)
    monte_carlo = sweep_monte_carlo(model)
    pair = sweep_pair_acceptance(model)
    pvt = sweep_pvt()

    datasets = {
        "exhaustive_fault_results": exhaustive,
        "detection_coverage_results": coverage,
        "residual_error_results": residual,
        "probability_results": probability,
        "monte_carlo_results": monte_carlo,
        "pair_acceptance_results": pair,
        "pvt_error_results": pvt,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_coverage(coverage)
    plot_residual(residual)
    plot_probability(probability)
    plot_monte_carlo(monte_carlo)
    plot_pair_acceptance(pair)
    plot_pvt(pvt)
    write_summary(exhaustive, coverage, residual, probability, monte_carlo, pair, pvt)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
