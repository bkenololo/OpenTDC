"""2.6 - Carry architecture validation and analytical characterization."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from models.config import COARSE_COUNTER_BITS, RO_NOMINAL_PERIOD_PS
from models.pvt import PVT_CASES
from models.coarse_counter.carry_architecture import IdealCounter, NormalCarryCounter, SegmentedCarryCounter


RESULT_DIR = Path("models/results/coarse_counter/2.6_carry_architecture")
SEGMENT_WIDTHS = [2, 3, 4, 6, 12]
ROLLOVERS = 3
MODULUS = 2 ** COARSE_COUNTER_BITS


def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULT_DIR / filename, dpi=180, bbox_inches="tight")
    plt.close(fig)


# E1-E3 - Continuous counting and carry alignment

def sweep_counting():
    ideal = IdealCounter()
    normal = NormalCarryCounter()
    segmented = SegmentedCarryCounter()

    segmented.partial_registers = (0,) * (segmented.num_segments - 1)
    segmented.carry_registers = (0,) * (segmented.num_segments - 1)

    records = []

    for cycle in range(ROLLOVERS * MODULUS):
        expected = cycle % MODULUS
        segments = segmented.segment_values()
        required = segmented.required_carries()
        predicted = segmented.predicted_carries()
        partials = segmented.partial_registers
        future = segmented.future_carries()

        row = {
            "cycle": cycle,
            "expected_count": expected,
            "ideal_count": ideal.count,
            "normal_count": normal.count,
            "segmented_count": segmented.count,
            "count_error": segmented.count - expected,
            "carry_aligned": predicted == required,
            "state_pass": ideal.count == normal.count == segmented.count == expected,
        }

        for i, value in enumerate(segments):
            row[f"segment_{i}"] = value

        for i in range(len(required)):
            row[f"required_carry_{i+1}"] = required[i]
            row[f"predicted_carry_{i+1}"] = predicted[i]
            row[f"partial_register_{i}"] = partials[i]
            row[f"future_carry_{i+1}"] = future[i]

        next_expected = (cycle + 1) % MODULUS
        row["transition_pass"] = ideal.step() == normal.step() == segmented.step() == next_expected
        records.append(row)

    return pd.DataFrame(records)


def plot_counting_results(df):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8))

    axes[0, 0].plot(df["cycle"], df["ideal_count"], label="Ideal", linewidth=2)
    axes[0, 0].plot(df["cycle"], df["normal_count"], "--", label="Normal", linewidth=1.5)
    axes[0, 0].plot(df["cycle"], df["segmented_count"], ":", label="Segmented", linewidth=1.5)
    axes[0, 0].set(title="Continuous Counting Across Three Rollovers", xlabel="Clock cycle", ylabel="Counter value")
    axes[0, 0].legend()

    window = df[(df["cycle"] >= 4088) & (df["cycle"] <= 4104)]

    axes[0, 1].step(window["cycle"], window["expected_count"], where="post", label="Ideal")
    axes[0, 1].scatter(window["cycle"], window["segmented_count"], s=18, label="Segmented")
    axes[0, 1].axvline(4096, linestyle="--", color="gray", label="Rollover")
    axes[0, 1].set(title="Full Counter Rollover", xlabel="Clock cycle", ylabel="Counter value")
    axes[0, 1].legend()

    axes[1, 0].plot(df["cycle"], df["count_error"])
    axes[1, 0].set(title="Segmented Count Error", xlabel="Clock cycle", ylabel="Error (counts)")
    axes[1, 0].set_ylim(-1, 1)

    mismatch = (~df["carry_aligned"]).astype(int).cumsum()
    axes[1, 1].plot(df["cycle"], mismatch)
    axes[1, 1].set(title="Cumulative Carry Mismatches", xlabel="Clock cycle", ylabel="Mismatch count")
    axes[1, 1].set_ylim(-0.1, 1)

    for ax in axes.flat:
        ax.grid(alpha=0.25)

    save_figure(fig, "counting_correctness.png")


def plot_carry_prediction(df):
    fig, axes = plt.subplots(4, 1, figsize=(13, 10), sharex=True)
    window = df[(df["cycle"] >= 504) & (df["cycle"] <= 518)]
    cycles = window["cycle"]

    for i in range(4):
        axes[0].step(cycles, window[f"segment_{i}"], where="post", label=f"S{i}")

    axes[0].set(ylabel="Segment value", title="Carry Prediction Around 511 to 512")
    axes[0].legend(ncol=4)

    for i in range(3):
        axes[1].step(cycles, window[f"partial_register_{i}"] + 2*i, where="post", label=f"Q{i}")

    axes[1].set(ylabel="Partial registers")
    axes[1].set_yticks([0, 1, 2, 3, 4, 5], ["Q0=0", "Q0=1", "Q1=0", "Q1=1", "Q2=0", "Q2=1"])
    axes[1].legend(loc="upper left", ncol=3)

    for i in range(3):
        axes[2].step(cycles, window[f"future_carry_{i+1}"] + 2*i, where="post", label=f"P{i+1}")

    axes[2].set(ylabel="Future carry")
    axes[2].set_yticks([0, 1, 2, 3, 4, 5], ["P1=0", "P1=1", "P2=0", "P2=1", "P3=0", "P3=1"])
    axes[2].legend(loc="upper left", ncol=3)

    for i in range(3):
        axes[3].step(cycles, window[f"required_carry_{i+1}"] + 2*i, where="post", linewidth=3, alpha=0.45, label=f"Required D{i+1}")
        axes[3].step(cycles, window[f"predicted_carry_{i+1}"] + 2*i, where="post", linestyle="--", linewidth=1.5, label=f"Predicted D{i+1}")

    axes[3].set(xlabel="Clock cycle", ylabel="Registered carry")
    axes[3].set_yticks([0, 1, 2, 3, 4, 5], ["D1=0", "D1=1", "D2=0", "D2=1", "D3=0", "D3=1"])
    axes[3].legend(loc="upper left", ncol=3, fontsize=8)

    for ax in axes:
        ax.axvline(509, color="gray", linestyle=":", alpha=0.7)
        ax.axvline(511, color="gray", linestyle="--", alpha=0.7)
        ax.axvline(512, color="black", linestyle=":", alpha=0.7)
        ax.grid(alpha=0.2)

    axes[3].set_xticks(range(504, 519))
    save_figure(fig, "carry_prediction.png")


# E4 - Initialization and reset validation

def sweep_initialization():
    records = []

    for segment_bits in SEGMENT_WIDTHS:
        model = SegmentedCarryCounter(segment_bits=segment_bits)

        for initial_count in range(MODULUS):
            model.reset(initial_count)
            count_errors = 0
            carry_errors = 0

            for cycle in range(4):
                expected = (initial_count + cycle + 1) % MODULUS
                carry_errors += int(not model.prediction_aligned())
                count_errors += int(model.step() != expected)

            records.append({
                "segment_bits": segment_bits,
                "initial_count": initial_count,
                "initialization_mode": "consistent_history",
                "cycles_tested": 4,
                "count_errors": count_errors,
                "carry_errors": carry_errors,
                "pass": count_errors == carry_errors == 0,
            })

        model.reset()
        model.partial_registers = (0,) * (model.num_segments - 1)
        model.carry_registers = (0,) * (model.num_segments - 1)

        count_errors = 0
        carry_errors = 0

        for cycle in range(2 * MODULUS):
            carry_errors += int(not model.prediction_aligned())
            count_errors += int(model.step() != (cycle + 1) % MODULUS)

        records.append({
            "segment_bits": segment_bits,
            "initial_count": 0,
            "initialization_mode": "cleared_pipeline",
            "cycles_tested": 2 * MODULUS,
            "count_errors": count_errors,
            "carry_errors": carry_errors,
            "pass": count_errors == carry_errors == 0,
        })

    return pd.DataFrame(records)


# E5 - Independent logic delay sensitivity

def sweep_timing():
    records = []
    delays = np.arange(0, 701, 20)
    normal = NormalCarryCounter()

    for path in ["partial_comparison", "carry_combination", "local_increment"]:
        for delay in delays:
            parameters = {
                "compare_delay_ps": 100.0,
                "combine_delay_ps": 80.0,
                "increment_delay_ps": 150.0,
            }

            parameter_name = {
                "partial_comparison": "compare_delay_ps",
                "carry_combination": "combine_delay_ps",
                "local_increment": "increment_delay_ps",
            }[path]

            parameters[parameter_name] = float(delay)
            model = SegmentedCarryCounter(**parameters)

            records.append({
                "swept_path": path,
                "swept_delay_ps": delay,
                **parameters,
                "critical_logic_delay_ps": model.critical_logic_delay_ps(),
                "critical_paths": "|".join(model.critical_paths()),
                "minimum_period_ps": model.minimum_clock_period_ps(),
                "fmax_ghz": model.maximum_frequency_hz() / 1e9,
                "nominal_slack_ps": model.setup_slack_ps(RO_NOMINAL_PERIOD_PS),
                "nominal_pass": model.setup_pass(RO_NOMINAL_PERIOD_PS),
                "period_reduction_pct": 100 * (1 - model.minimum_clock_period_ps() / normal.minimum_clock_period_ps()),
            })

    return pd.DataFrame(records)


def plot_timing_results(df):
    normal = NormalCarryCounter()
    segmented = SegmentedCarryCounter()
    fastest_period = min(RO_NOMINAL_PERIOD_PS * p.scale for p in PVT_CASES)

    fig, axes = plt.subplots(2, 2, figsize=(13, 8))

    labels = ["Normal logic", "Partial compare", "Carry combine", "Local increment"]
    values = [400, 100, 80, 150]

    axes[0, 0].barh(labels, values)
    axes[0, 0].set(title="Assumed Logic Path Delays", xlabel="Delay (ps)")

    axes[0, 1].bar(["Normal", "Segmented"], [normal.minimum_clock_period_ps(), segmented.minimum_clock_period_ps()])
    axes[0, 1].axhline(RO_NOMINAL_PERIOD_PS, linestyle="--", label="Nominal RO")
    axes[0, 1].axhline(fastest_period, linestyle=":", label="Fastest RO")
    axes[0, 1].set(title="Analytical Minimum Clock Period", ylabel="Period (ps)")
    axes[0, 1].legend()

    for path, group in df.groupby("swept_path"):
        axes[1, 0].plot(group["swept_delay_ps"], group["minimum_period_ps"], label=path)
        axes[1, 1].plot(group["swept_delay_ps"], group["fmax_ghz"], label=path)

    axes[1, 0].axhline(normal.minimum_clock_period_ps(), linestyle="--", color="gray", label="Normal baseline")
    axes[1, 0].axhline(fastest_period, linestyle=":", color="black", label="Fastest RO")
    axes[1, 0].set(title="Logic Delay Sensitivity", xlabel="Swept path delay (ps)", ylabel="Minimum period (ps)")
    axes[1, 0].legend(fontsize=8)

    axes[1, 1].axhline(normal.maximum_frequency_hz()/1e9, linestyle="--", color="gray", label="Normal baseline")
    axes[1, 1].set(title="Analytical Fmax Sensitivity", xlabel="Swept path delay (ps)", ylabel="Fmax (GHz)")
    axes[1, 1].legend(fontsize=8)

    for ax in axes.flat:
        ax.grid(alpha=0.25)

    save_figure(fig, "timing_sensitivity.png")


# E6 - Timing compliance under RO period variation

def sweep_pvt():
    records = []

    architectures = {
        "Normal": NormalCarryCounter(),
        "Segmented": SegmentedCarryCounter(),
    }

    for pvt in PVT_CASES:
        period = RO_NOMINAL_PERIOD_PS * pvt.scale

        for name, model in architectures.items():
            records.append({
                "pvt": pvt.name,
                "process": pvt.process,
                "voltage_v": pvt.voltage_v,
                "temperature_c": pvt.temperature_c,
                "architecture": name,
                "ro_period_ps": period,
                "ro_frequency_ghz": 1000 / period,
                "minimum_period_ps": model.minimum_clock_period_ps(),
                "setup_slack_ps": model.setup_slack_ps(period),
                "setup_pass": model.setup_pass(period),
                "headroom_pct": 100 * model.setup_slack_ps(period) / period,
                "logic_budget_ps": period - 180,
            })

    return pd.DataFrame(records)


def plot_pvt_results(df):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8))

    normal = df[df["architecture"] == "Normal"]
    segmented = df[df["architecture"] == "Segmented"]
    x = np.arange(len(normal))
    width = 0.36

    axes[0, 0].bar(x, normal["ro_period_ps"])
    axes[0, 0].axhline(580, linestyle="--", label="Normal Tmin")
    axes[0, 0].axhline(330, linestyle=":", label="Segmented Tmin")
    axes[0, 0].set(title="RO Period and Counter Timing Requirements", ylabel="Period (ps)")
    axes[0, 0].legend()

    axes[0, 1].bar(x-width/2, normal["setup_slack_ps"], width, label="Normal")
    axes[0, 1].bar(x+width/2, segmented["setup_slack_ps"], width, label="Segmented")
    axes[0, 1].axhline(0, color="black", linewidth=1)
    axes[0, 1].set(title="Setup Slack Across PVT", ylabel="Slack (ps)")
    axes[0, 1].legend()

    axes[1, 0].bar(x-width/2, normal["headroom_pct"], width, label="Normal")
    axes[1, 0].bar(x+width/2, segmented["headroom_pct"], width, label="Segmented")
    axes[1, 0].set(title="Relative Timing Headroom", ylabel="Headroom (%)")
    axes[1, 0].legend()

    axes[1, 1].bar(x, normal["logic_budget_ps"])
    axes[1, 1].axhline(400, linestyle="--", label="Normal assumed logic")
    axes[1, 1].axhline(150, linestyle=":", label="Segmented assumed logic")
    axes[1, 1].set(title="Available Combinational Logic Budget", ylabel="Logic delay budget (ps)")
    axes[1, 1].legend()

    for ax in axes.flat:
        ax.set_xticks(x, normal["pvt"], rotation=45)
        ax.grid(axis="y", alpha=0.25)

    save_figure(fig, "pvt_sensitivity.png")


# E7 - Segment width and logical hardware overhead

def sweep_segment_width():
    records = []

    for segment_bits in SEGMENT_WIDTHS:
        model = SegmentedCarryCounter(segment_bits=segment_bits)
        ideal = IdealCounter()
        count_errors = 0
        carry_errors = 0
        counter_toggles = 0
        pipeline_toggles = 0

        for _ in range(MODULUS):
            old_count = model.count
            old_pipeline = model.partial_registers + model.carry_registers
            carry_errors += int(not model.prediction_aligned())
            count_errors += int(model.step() != ideal.step())
            new_pipeline = model.partial_registers + model.carry_registers

            counter_toggles += (old_count ^ model.count).bit_count()
            pipeline_toggles += sum(a != b for a, b in zip(old_pipeline, new_pipeline))

        records.append({
            "segment_bits": segment_bits,
            "num_segments": model.num_segments,
            "prediction_registers": model.num_segments - 1,
            "carry_registers": model.num_segments - 1,
            "additional_registers": model.additional_register_count(),
            "total_registers": model.register_count(),
            "register_overhead_pct": model.register_overhead_pct(),
            "normalized_clock_activity": model.clock_activity(),
            "counter_toggles": counter_toggles,
            "pipeline_toggles": pipeline_toggles,
            "total_data_toggles": counter_toggles + pipeline_toggles,
            "mean_data_toggles_per_cycle": (counter_toggles + pipeline_toggles) / MODULUS,
            "count_errors": count_errors,
            "carry_errors": carry_errors,
            "pass": count_errors == carry_errors == 0,
        })

    return pd.DataFrame(records)


def plot_hardware_tradeoff(df):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8))
    x = np.arange(len(df))
    labels = [f"{s}-bit" for s in df["segment_bits"]]

    axes[0, 0].bar(x, [12]*len(df), label="Counter storage")
    axes[0, 0].bar(x, df["prediction_registers"], bottom=12, label="Partial prediction")
    axes[0, 0].bar(x, df["carry_registers"], bottom=12+df["prediction_registers"], label="Carry registers")
    axes[0, 0].set(title="Logical Register Composition", ylabel="Register bits")
    axes[0, 0].legend()

    axes[0, 1].bar(x, df["register_overhead_pct"])
    axes[0, 1].set(title="Additional Register Overhead", ylabel="Overhead (%)")

    axes[1, 0].bar(x, df["counter_toggles"], label="Counter data")
    axes[1, 0].bar(x, df["pipeline_toggles"], bottom=df["counter_toggles"], label="Pipeline data")
    axes[1, 0].set(title="Register Data Transitions per Rollover", ylabel="Bit transitions")
    axes[1, 0].legend()

    axes[1, 1].bar(x, df["normalized_clock_activity"])
    axes[1, 1].axhline(12, linestyle="--", label="Normal baseline")
    axes[1, 1].set(title="Normalized Clock Activity", ylabel="Clocked register bits per cycle")
    axes[1, 1].legend()

    for ax in axes.flat:
        ax.set_xticks(x, labels)
        ax.set_xlabel("Segment width")
        ax.grid(axis="y", alpha=0.25)

    save_figure(fig, "hardware_tradeoff.png")


def generate_summary(counting, initialization, timing, pvt, hardware):
    normal = NormalCarryCounter()
    segmented = SegmentedCarryCounter()
    baseline = hardware[hardware["segment_bits"] == 3].iloc[0]

    lines = [
        "2.6 - PIPELINED SEGMENTED CARRY PREDICTION",
        "Architecture: Fixed 12-bit, four 3-bit segments, two-cycle prediction",
        "Reference: Independent mathematical modulo counter",
        "",
        "FUNCTIONAL VALIDATION",
        f"Continuous cycles tested: {len(counting)}",
        f"State checks passed: {counting['state_pass'].sum()}/{len(counting)}",
        f"Transition checks passed: {counting['transition_pass'].sum()}/{len(counting)}",
        f"Carry alignment passed: {counting['carry_aligned'].sum()}/{len(counting)}",
        f"Maximum absolute count error: {counting['count_error'].abs().max()}",
        f"Full rollovers tested: {ROLLOVERS}",
        "",
        "INITIALIZATION VALIDATION",
        f"Initialization cases: {len(initialization)}",
        f"Initialization cycles tested: {initialization['cycles_tested'].sum()}",
        f"Initialization passed: {initialization['pass'].sum()}/{len(initialization)}",
        f"Count errors: {initialization['count_errors'].sum()}",
        f"Carry errors: {initialization['carry_errors'].sum()}",
        "",
        "ANALYTICAL TIMING",
        f"Normal minimum period: {normal.minimum_clock_period_ps():.6f} ps",
        f"Segmented minimum period: {segmented.minimum_clock_period_ps():.6f} ps",
        f"Normal Fmax: {normal.maximum_frequency_hz()/1e9:.6f} GHz",
        f"Segmented Fmax: {segmented.maximum_frequency_hz()/1e9:.6f} GHz",
        f"Period reduction: {100*(1-segmented.minimum_clock_period_ps()/normal.minimum_clock_period_ps()):.6f}%",
        f"Fmax improvement: {100*(segmented.maximum_frequency_hz()/normal.maximum_frequency_hz()-1):.6f}%",
        f"Critical paths: {segmented.critical_paths()}",
        f"Timing sweep records: {len(timing)}",
        "",
        "PVT TIMING COMPLIANCE",
    ]

    for name, group in pvt.groupby("architecture"):
        lines.extend([
            f"{name}: {group['setup_pass'].sum()}/{len(group)} PASS",
            f"{name} worst setup slack: {group['setup_slack_ps'].min():.6f} ps",
        ])

    lines.extend([
        "",
        "BASELINE HARDWARE OVERHEAD",
        f"Counter bits: {COARSE_COUNTER_BITS}",
        f"Additional registers: {int(baseline['additional_registers'])}",
        f"Total logical registers: {int(baseline['total_registers'])}",
        f"Register overhead: {baseline['register_overhead_pct']:.6f}%",
        f"Counter data toggles per rollover: {int(baseline['counter_toggles'])}",
        f"Pipeline data toggles per rollover: {int(baseline['pipeline_toggles'])}",
        f"Total data toggles per rollover: {int(baseline['total_data_toggles'])}",
        f"Mean data toggles per cycle: {baseline['mean_data_toggles_per_cycle']:.6f}",
        f"Segment width configurations passed: {hardware['pass'].sum()}/{len(hardware)}",
        "",
        "LIMITATIONS",
        "Timing delays are illustrative assumptions, not measured hardware delays.",
        "PVT analysis varies RO period only, not digital cell delays.",
        "Register counts and activity exclude Gray encoding and synthesis optimization.",
        "Register transitions do not represent total circuit power.",
        "Arbitrary initialization is a reference-model feature.",
        "Actual RTL equivalence, timing, area and power validation remain pending.",
    ])

    summary = "\n".join(lines)
    (RESULT_DIR / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)


def main():
    RESULT_DIR.mkdir(parents=True, exist_ok=True)

    counting = sweep_counting()
    initialization = sweep_initialization()
    timing = sweep_timing()
    pvt = sweep_pvt()
    hardware = sweep_segment_width()

    counting.to_csv(RESULT_DIR / "counting_results.csv", index=False)
    initialization.to_csv(RESULT_DIR / "initialization_results.csv", index=False)
    timing.to_csv(RESULT_DIR / "timing_results.csv", index=False)
    pvt.to_csv(RESULT_DIR / "pvt_results.csv", index=False)
    hardware.to_csv(RESULT_DIR / "hardware_results.csv", index=False)

    plot_counting_results(counting)
    plot_carry_prediction(counting)
    plot_timing_results(timing)
    plot_pvt_results(pvt)
    plot_hardware_tradeoff(hardware)

    generate_summary(counting, initialization, timing, pvt, hardware)

    assert counting["state_pass"].all()
    assert counting["transition_pass"].all()
    assert counting["carry_aligned"].all()
    assert initialization["pass"].all()
    assert hardware["pass"].all()

    print(f"\nResults saved to: {RESULT_DIR}")
    print("FUNCTIONAL VALIDATION: PASS")


if __name__ == "__main__":
    main()