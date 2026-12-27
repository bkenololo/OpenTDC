
"""3.2 - Fine phase decoder characterization."""
import math
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.pvt import PVT_CASES
from models.ring_oscillator.operating_mode import FreeRunningRO
from models.fine_measurement.phase_decoder import PhaseDecoder

OUTPUT = Path("models/results/fine_measurement/3.2_phase_decoder")
STAGES = [3, 5, 7, 9, 11, 15]
BLUE = "#58a6ff"
GREEN = "#3fb950"
RED = "#f85149"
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

# Independent structural oracle based on cyclic equal-adjacent taps.
def reference_decode(pattern):
    stages = len(pattern)
    equal_edges = [i for i in range(stages) if pattern[i] == pattern[(i + 1) % stages]]

    if len(equal_edges) != 1:
        return None

    edge = equal_edges[0]
    position = (edge + 1) % stages
    half_cycle = pattern[edge] ^ (position % 2)
    return position + stages * half_cycle

def pattern_string(pattern):
    return "".join(str(bit) for bit in pattern)

# E1 - Generate the complete nominal phase sequence.
def sweep_phase_sequence():
    decoder = PhaseDecoder()
    rows = []

    for phase in range(decoder.num_phases):
        pattern = decoder.encode(phase)
        expected = reference_decode(pattern)
        actual = decoder.decode(pattern)

        rows.append({
            "phase": phase,
            "tap_pattern_q0_to_q8": pattern_string(pattern),
            "raw_word": decoder.encode_word(phase),
            "fine_code": format(phase, "05b"),
            "expected_phase": expected,
            "decoded_phase": actual,
            "round_trip_pass": actual == phase,
            "oracle_pass": actual == expected,
        })

    return pd.DataFrame(rows)

# E2 - Exhaustively classify all 512 nominal raw patterns.
def sweep_exhaustive():
    decoder = PhaseDecoder()
    rows = []

    for word in range(decoder.num_patterns):
        pattern = tuple((word >> index) & 1 for index in range(decoder.stages))
        expected = reference_decode(pattern)
        actual = decoder.decode_word(word)
        equal_edges = sum(pattern[i] == pattern[(i + 1) % decoder.stages] for i in range(decoder.stages))

        rows.append({
            "raw_word": word,
            "tap_pattern_q0_to_q8": pattern_string(pattern),
            "equal_adjacent_pairs": equal_edges,
            "expected_valid": expected is not None,
            "actual_valid": actual is not None,
            "expected_phase": expected if expected is not None else -1,
            "decoded_phase": actual if actual is not None else -1,
            "classification_pass": (actual is not None) == (expected is not None),
            "decoding_pass": actual == expected,
        })

    return pd.DataFrame(rows)

# E3 - Verify round trips across supported stage configurations.
def sweep_round_trip():
    rows = []

    for stages in STAGES:
        decoder = PhaseDecoder(stages)

        for phase in range(decoder.num_phases):
            pattern = decoder.encode(phase)
            word = decoder.encode_word(phase)
            decoded = decoder.decode(pattern)
            decoded_word = decoder.decode_word(word)

            rows.append({
                "stages": stages,
                "phase": phase,
                "tap_pattern": pattern_string(pattern),
                "raw_word": word,
                "decoded_phase": decoded,
                "decoded_word_phase": decoded_word,
                "pattern_round_trip_pass": decoded == phase,
                "word_round_trip_pass": decoded_word == phase and decoder.word_to_pattern(word) == pattern,
            })

    return pd.DataFrame(rows)

# E4 - Check all cyclic transitions including rollover.
def sweep_transitions():
    rows = []

    for stages in STAGES:
        decoder = PhaseDecoder(stages)

        for phase in range(decoder.num_phases):
            next_phase = (phase + 1) % decoder.num_phases
            current = decoder.encode(phase)
            following = decoder.encode(next_phase)
            changed = [index for index in range(stages) if current[index] != following[index]]
            distance = decoder.transition_distance(phase)

            rows.append({
                "stages": stages,
                "phase": phase,
                "next_phase": next_phase,
                "hamming_distance": distance,
                "expected_changed_tap": phase % stages,
                "actual_changed_tap": changed[0] if len(changed) == 1 else -1,
                "rollover": next_phase == 0,
                "transition_pass": distance == 1 and changed == [phase % stages],
            })

    return pd.DataFrame(rows)

# E5 - Verify phase alignment against the ideal RO model.
def sweep_ro_compatibility():
    decoder = PhaseDecoder()
    rows = []

    for pvt in PVT_CASES:
        for initial_phase in range(decoder.num_phases):
            ro = FreeRunningRO(stage_delay_ps=pvt.stage_delay_ps(), initial_phase=initial_phase)

            for transition in range(2 * decoder.num_phases):
                time_ps = (transition + 0.5) * pvt.stage_delay_ps()
                pattern = ro.tap_states(time_ps)
                expected = (initial_phase + transition) % decoder.num_phases
                actual = decoder.decode(pattern)

                rows.append({
                    "pvt": pvt.name,
                    "initial_phase": initial_phase,
                    "transition": transition,
                    "time_ps": time_ps,
                    "tap_pattern_q0_to_q8": pattern_string(pattern),
                    "expected_phase": expected,
                    "decoded_phase": actual if actual is not None else -1,
                    "compatibility_pass": actual == expected,
                })

    return pd.DataFrame(rows)

# E6 - Exhaustive scalability analysis and logical storage proxies.
def sweep_scalability():
    rows = []

    for stages in STAGES:
        decoder = PhaseDecoder(stages)
        valid = 0
        invalid = 0
        correct = 0

        for word in range(decoder.num_patterns):
            pattern = tuple((word >> index) & 1 for index in range(stages))
            expected = reference_decode(pattern)
            actual = decoder.decode_word(word)
            correct += int(actual == expected)
            valid += int(actual is not None)
            invalid += int(actual is None)

        bits = decoder.fine_code_bits()

        rows.append({
            "stages": stages,
            "total_patterns": decoder.num_patterns,
            "expected_valid_patterns": 2 * stages,
            "actual_valid_patterns": valid,
            "invalid_patterns": invalid,
            "valid_pattern_pct": valid / decoder.num_patterns * 100,
            "fine_code_bits": bits,
            "correct_decodings": correct,
            "decoding_accuracy_pct": correct / decoder.num_patterns * 100,
            "dense_lut_bits": decoder.num_patterns * (bits + 1),
            "sparse_mapping_bits": valid * (stages + bits),
            "exhaustive_pass": correct == decoder.num_patterns and valid == 2 * stages,
        })

    return pd.DataFrame(rows)

def plot_phase_sequence(data):
    patterns = np.array([[int(bit) for bit in pattern] for pattern in data["tap_pattern_q0_to_q8"]])
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.imshow(patterns, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(9), [f"Q{i}" for i in range(9)])
    ax.set_yticks(range(18), [f"{i:02d} | {i:05b}" for i in range(18)])
    ax.set_xlabel("RO tap")
    ax.set_ylabel("Phase index | Fine code")
    ax.set_title("Complete 18-State RO Phase Sequence")
    ax.grid(False)

    for phase in range(18):
        for tap in range(9):
            bit = patterns[phase, tap]
            ax.text(tap, phase, str(bit), ha="center", va="center", color="white" if bit else "black")

    ax.axhline(8.5, color=RED, linestyle="--")
    save_figure(fig, "phase_sequence")

def plot_exhaustive(data):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    valid = int(data["actual_valid"].sum())
    invalid = len(data) - valid

    bars = axes[0].bar(["Valid", "Invalid"], [valid, invalid], color=[GREEN, GRAY])
    axes[0].bar_label(bars, padding=4)
    axes[0].set_ylim(0, invalid * 1.15)
    axes[0].set_ylabel("Raw patterns")
    axes[0].set_title("Input pattern classification")

    valid_data = data[data["actual_valid"]].sort_values("expected_phase")
    axes[1].scatter(valid_data["expected_phase"], valid_data["decoded_phase"], color=GREEN, s=40, label="Decoded phase")
    axes[1].plot([0, 17], [0, 17], "--", color=GRAY, label="Ideal mapping")
    axes[1].set_xlabel("Expected phase")
    axes[1].set_ylabel("Decoded phase")
    axes[1].set_title("Valid phase decoding")
    axes[1].legend()

    fig.suptitle("Exhaustive 9-bit Decoder Verification", fontsize=14)
    save_figure(fig, "exhaustive_decoding")

def plot_transitions(data):
    nominal = data[data["stages"] == 9]
    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=True)

    axes[0].step(nominal["phase"], nominal["hamming_distance"], where="mid", color=GREEN)
    axes[0].scatter(nominal["phase"], nominal["hamming_distance"], color=GREEN)
    axes[0].set_ylim(0, 2)
    axes[0].set_yticks([0, 1, 2])
    axes[0].set_ylabel("Hamming distance")
    axes[0].set_title("Single-bit transition correctness")

    axes[1].scatter(nominal["phase"], nominal["actual_changed_tap"], color=BLUE, s=40)
    axes[1].set_yticks(range(9))
    axes[1].set_xticks(range(18))
    axes[1].set_ylabel("Changed tap index")
    axes[1].set_xlabel("Current phase index")
    axes[1].set_title("Cyclic tap transition order")

    for ax in axes:
        ax.axvline(17, color=RED, linestyle="--", label="Rollover")
        ax.legend()

    fig.suptitle("RO Phase Transition Verification", fontsize=14)
    save_figure(fig, "cyclic_transitions")

def plot_compatibility(data):
    grouped = data.groupby("pvt")["compatibility_pass"].agg(["sum", "count"])
    fig, ax = plt.subplots(figsize=(12, 4.5))
    bars = ax.bar(grouped.index, grouped["sum"] / grouped["count"] * 100, color=GREEN)
    ax.bar_label(bars, labels=[f"{int(a)}/{int(b)}" for a, b in zip(grouped["sum"], grouped["count"])], padding=4, fontsize=9)
    ax.set_ylim(0, 115)
    ax.set_ylabel("Correct decoding (%)")
    ax.set_xlabel("PVT condition")
    ax.set_title("Ideal RO Compatibility Across Initial Phases and PVT")
    save_figure(fig, "ro_compatibility")

def plot_scalability(data):
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    stages = data["stages"]

    axes[0].semilogy(stages, data["total_patterns"], marker="o", color=BLUE, label="All patterns")
    axes[0].semilogy(stages, data["actual_valid_patterns"], marker="s", color=GREEN, label="Valid patterns")
    axes[0].set_ylabel("Pattern count (log scale)")
    axes[0].set_title("Input space growth")
    axes[0].legend()

    axes[1].semilogy(stages, data["valid_pattern_pct"], marker="o", color=BLUE)
    axes[1].set_ylabel("Valid pattern fraction (%)")
    axes[1].set_title("Valid input-space fraction")

    axes[2].semilogy(stages, data["dense_lut_bits"], marker="o", color=BLUE, label="Dense LUT")
    axes[2].semilogy(stages, data["sparse_mapping_bits"], marker="s", color=GREEN, label="Sparse mapping")
    axes[2].set_ylabel("Logical storage bits (log scale)")
    axes[2].set_title("Representation size proxy")
    axes[2].legend()

    for ax in axes:
        ax.set_xlabel("RO stages")
        ax.set_xticks(stages)

    fig.suptitle("Phase Decoder Scalability", fontsize=14)
    save_figure(fig, "decoder_scalability")

def write_summary(sequence, exhaustive, round_trip, transitions, compatibility, scalability):
    nominal = scalability[scalability["stages"] == 9].iloc[0]
    valid = exhaustive[exhaustive["expected_valid"]]
    invalid = exhaustive[~exhaustive["expected_valid"]]
    rollover = transitions[transitions["rollover"]]

    lines = [
        "3.2 - FINE PHASE DECODER",
        "Architecture: Fixed LUT-based Decoder",
        "Reference model: Independent ideal phase sequence",
        "",
        "E1 - Phase sequence",
        f"Unique phase patterns: {sequence['tap_pattern_q0_to_q8'].nunique()}/{len(sequence)}",
        f"Phase sequence oracle PASS: {sequence['oracle_pass'].sum()}/{len(sequence)}",
        "",
        "E2 - Exhaustive nominal decoding",
        f"Total raw patterns: {len(exhaustive)}",
        f"Valid pattern decoding PASS: {valid['decoding_pass'].sum()}/{len(valid)}",
        f"Invalid pattern identification PASS: {invalid['decoding_pass'].sum()}/{len(invalid)}",
        f"Exhaustive decoding PASS: {exhaustive['decoding_pass'].sum()}/{len(exhaustive)}",
        "",
        "E3 - Round-trip validation",
        f"Pattern round-trip PASS: {round_trip['pattern_round_trip_pass'].sum()}/{len(round_trip)}",
        f"Word round-trip PASS: {round_trip['word_round_trip_pass'].sum()}/{len(round_trip)}",
        "",
        "E4 - Cyclic transition validation",
        f"Single-bit transition PASS: {transitions['transition_pass'].sum()}/{len(transitions)}",
        f"Rollover transition PASS: {rollover['transition_pass'].sum()}/{len(rollover)}",
        "",
        "E5 - Ideal RO compatibility",
        f"Compatibility PASS: {compatibility['compatibility_pass'].sum()}/{len(compatibility)}",
        "",
        "E6 - Scalability",
        f"Stage configurations: {len(scalability)}",
        f"Total exhaustive inputs: {scalability['total_patterns'].sum()}",
        f"Correct decodings: {scalability['correct_decodings'].sum()}",
        f"Configuration PASS: {scalability['exhaustive_pass'].sum()}/{len(scalability)}",
        f"Nominal fine code width: {int(nominal['fine_code_bits'])} bits",
        f"Nominal dense LUT storage proxy: {int(nominal['dense_lut_bits'])} bits",
        f"Nominal sparse mapping storage proxy: {int(nominal['sparse_mapping_bits'])} bits",
        "",
        "MODEL LIMITATIONS",
        "The decoder represents ideal logical phase states.",
        "Q0 is defined as the least significant bit in packed words.",
        "Physical tap ordering and reference-edge alignment require validation.",
        "Invalid patterns are identified but not corrected.",
        "Additional interpolation is excluded from the current baseline.",
        "Storage proxies are not synthesized area, timing, or power estimates.",
        "Sparse mapping excludes lookup and validity-detection logic.",
        "PVT compatibility checks phase mapping, not physical decoder timing.",
    ]

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    sequence = sweep_phase_sequence()
    exhaustive = sweep_exhaustive()
    round_trip = sweep_round_trip()
    transitions = sweep_transitions()
    compatibility = sweep_ro_compatibility()
    scalability = sweep_scalability()

    datasets = {
        "phase_sequence_results": sequence,
        "exhaustive_results": exhaustive,
        "round_trip_results": round_trip,
        "transition_results": transitions,
        "ro_compatibility_results": compatibility,
        "scalability_results": scalability,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_phase_sequence(sequence)
    plot_exhaustive(exhaustive)
    plot_transitions(transitions)
    plot_compatibility(compatibility)
    plot_scalability(scalability)
    write_summary(sequence, exhaustive, round_trip, transitions, compatibility, scalability)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
