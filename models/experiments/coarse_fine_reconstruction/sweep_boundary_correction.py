
"""5.1 - Boundary correction architecture characterization."""
from pathlib import Path
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.coarse_fine_reconstruction.boundary_correction import BoundaryCorrection

OUTPUT = Path("models/results/coarse_fine_reconstruction/5.1_boundary_correction")
ARCHITECTURES = BoundaryCorrection.ARCHITECTURES
DELAYS = [0, 20, 50, 80, 100, 150, 200, 300]
UNCERTAINTIES = [0, 5, 10, 25, 50]
MC_SAMPLES = 100000
LABELS = {"phase_based": "Phase-based", "dual_edge": "Dual-edge", "redundant": "Redundant"}
COLORS = {"phase_based": "#58a6ff", "dual_edge": "#3fb950", "redundant": "#d29922"}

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

# Independent ground truth based on unwrapped phase transitions.
def reference_state(time_ps, model):
    transitions = math.floor(time_ps / model.bin_width_ps)
    coarse, phase = divmod(transitions, model.num_phases)
    return coarse % model.modulus, phase

def modular_error(estimated, expected, modulus):
    return (estimated - expected + modulus // 2) % modulus - modulus // 2

def evaluate_snapshot(model, time, delays=None, faults=(0, 0, 0)):
    expected, phase = reference_state(time, model)
    snapshot = model.snapshot(time, delays, faults)
    raw = model.raw_coarse(snapshot)
    rows = []

    for architecture in ARCHITECTURES:
        result = model.correct(snapshot, architecture)
        error = modular_error(result.coarse, expected, model.modulus) if result.accepted else None

        rows.append({
            "architecture": architecture,
            "time_ps": time,
            "phase": phase,
            "expected_coarse": expected,
            "raw_coarse": raw,
            "raw_error_cycles": modular_error(raw, expected, model.modulus),
            "status": result.status,
            "corrected_coarse": result.coarse,
            "candidate_count": len(result.candidates),
            "corrected_error_cycles": error,
            "corrected_error_ps": error * model.period_ps if error is not None else None,
            "accepted": result.accepted,
            "correct": result.accepted and error == 0,
            "undetected_error": result.accepted and error != 0,
            "phase_pass": snapshot.phase == phase,
            "candidate_contains_truth": expected in result.candidates,
        })

    return rows

# E1 - Raw boundary mismatch and corrected states.
def sweep_boundary():
    model = BoundaryCorrection()
    rows = []

    for index in range(1800):
        time = 5 * model.period_ps + (index + 0.5) * model.period_ps / 1800

        for row in evaluate_snapshot(model, time):
            row["relative_phase_ps"] = time - 5 * model.period_ps
            row["validation_pass"] = row["phase_pass"] and row["candidate_contains_truth"] and not row["undetected_error"]
            rows.append(row)

    return pd.DataFrame(rows)

# E2 - Phase-based ambiguity and analytical coverage.
def sweep_phase_based():
    rows = []

    for delay in DELAYS:
        for uncertainty in UNCERTAINTIES:
            model = BoundaryCorrection(update_delay_ps=delay, uncertainty_ps=uncertainty)
            ambiguous = model.ambiguous_phases("phase_based")

            for phase in range(model.num_phases):
                time = 5 * model.period_ps + (phase + 0.5) * model.bin_width_ps
                row = evaluate_snapshot(model, time)[0]
                expected_ambiguous = phase in ambiguous

                rows.append({
                    "delay_ps": delay,
                    "uncertainty_ps": uncertainty,
                    **row,
                    "expected_ambiguous": expected_ambiguous,
                    "validation_pass": row["candidate_contains_truth"] and not row["undetected_error"] and (row["status"] == "ambiguous") == expected_ambiguous,
                })

    return pd.DataFrame(rows)

# E3 - Dual-edge safe selection across bounded delays.
def sweep_dual_edge():
    rows = []

    for pvt in PVT_CASES:
        model = BoundaryCorrection(stage_delay_ps=pvt.stage_delay_ps())

        for index in range(180):
            time = 5 * model.period_ps + (index + 0.371) * model.period_ps / 180

            for delays in model.bounded_delay_cases():
                row = evaluate_snapshot(model, time, delays)[1]

                rows.append({
                    "pvt": pvt.name,
                    "primary_delay_ps": delays[0],
                    "secondary_delay_ps": delays[1],
                    "redundant_delay_ps": delays[2],
                    **row,
                    "validation_pass": row["phase_pass"] and row["candidate_contains_truth"] and not row["undetected_error"],
                })

    return pd.DataFrame(rows)

# E4 - Independent and common-mode counter faults.
def sweep_faults():
    model = BoundaryCorrection()
    fault_cases = {"no_fault": (0, 0, 0)}

    for fault in (-2, -1, 1, 2):
        fault_cases[f"primary_{fault}"] = (fault, 0, 0)
        fault_cases[f"secondary_{fault}"] = (0, fault, 0)
        fault_cases[f"redundant_{fault}"] = (0, 0, fault)
        fault_cases[f"common_{fault}"] = (fault, fault, fault)

    rows = []

    for name, faults in fault_cases.items():
        for phase in range(model.num_phases):
            time = 5 * model.period_ps + (phase + 0.5) * model.bin_width_ps

            for row in evaluate_snapshot(model, time, faults=faults):
                result_class = "correct" if row["correct"] else "undetected" if row["undetected_error"] else "rejected"

                rows.append({
                    "fault_case": name,
                    "primary_fault_cycles": faults[0],
                    "secondary_fault_cycles": faults[1],
                    "redundant_fault_cycles": faults[2],
                    **row,
                    "classification": result_class,
                    "validation_pass": row["phase_pass"] and (name != "no_fault" or (row["candidate_contains_truth"] and not row["undetected_error"])),
                })

    return pd.DataFrame(rows)

# E5 - Timing uncertainty and capture-path skew.
def sweep_timing():
    rows = []

    for delay in DELAYS:
        for uncertainty in UNCERTAINTIES:
            model = BoundaryCorrection(update_delay_ps=delay, uncertainty_ps=uncertainty)
            times = (np.arange(360) + 0.371) * model.period_ps / 360
            observations = []

            for time in times:
                for delays in ((model.delay_min_ps,) * 3, (model.delay_max_ps,) * 3, (model.delay_min_ps, model.delay_max_ps, model.delay_min_ps), (model.delay_max_ps, model.delay_min_ps, model.delay_max_ps)):
                    observations.extend(evaluate_snapshot(model, float(time), delays))

            data = pd.DataFrame(observations)

            for architecture in ARCHITECTURES:
                selected = data[data["architecture"] == architecture]

                rows.append({
                    "delay_ps": delay,
                    "uncertainty_ps": uncertainty,
                    "architecture": architecture,
                    "samples": len(selected),
                    "accepted": int(selected["accepted"].sum()),
                    "rejected": int((~selected["accepted"]).sum()),
                    "undetected_errors": int(selected["undetected_error"].sum()),
                    "acceptance_pct": 100 * selected["accepted"].mean(),
                    "ambiguous_phases": len(model.ambiguous_phases(architecture)),
                    "validation_pass": selected["candidate_contains_truth"].all() and not selected["undetected_error"].any(),
                })

    return pd.DataFrame(rows)

# E6 - PVT sensitivity and modular rollover.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        model = BoundaryCorrection(stage_delay_ps=pvt.stage_delay_ps(), update_delay_ps=80 * pvt.scale, uncertainty_ps=10 * pvt.scale)

        for cycle in (1, 4095, 4096, 8192):
            for index in range(-36, 37):
                time = cycle * model.period_ps + (index + 0.371) * model.bin_width_ps / 4

                for row in evaluate_snapshot(model, time):
                    rows.append({
                        "pvt": pvt.name,
                        "cycle": cycle,
                        "period_ps": model.period_ps,
                        "bin_width_ps": model.bin_width_ps,
                        "scaled_delay_ps": model.update_delay_ps,
                        **row,
                        "validation_pass": row["phase_pass"] and row["candidate_contains_truth"] and not row["undetected_error"],
                    })

    return pd.DataFrame(rows)

# E7 - Random event pairs and independent bounded capture delays.
def sweep_monte_carlo():
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for pvt in PVT_CASES:
        model = BoundaryCorrection(stage_delay_ps=pvt.stage_delay_ps(), update_delay_ps=80 * pvt.scale, uncertainty_ps=10 * pvt.scale)
        starts = rng.uniform(0, model.modulus * model.period_ps, MC_SAMPLES)
        intervals = rng.uniform(100, 1_000_000, MC_SAMPLES)
        stops = starts + intervals
        start_delays = rng.uniform(model.delay_min_ps, model.delay_max_ps, (MC_SAMPLES, 3))
        stop_delays = rng.uniform(model.delay_min_ps, model.delay_max_ps, (MC_SAMPLES, 3))
        stats = {architecture: {"accepted": 0, "coarse_errors": 0, "squared_error": 0.0} for architecture in ARCHITECTURES}

        for index in range(MC_SAMPLES):
            start = float(starts[index])
            stop = float(stops[index])
            start_snapshot = model.snapshot(start, start_delays[index])
            stop_snapshot = model.snapshot(stop, stop_delays[index])
            expected_start, _ = reference_state(start, model)
            expected_stop, _ = reference_state(stop, model)

            for architecture in ARCHITECTURES:
                first = model.correct(start_snapshot, architecture)
                last = model.correct(stop_snapshot, architecture)

                if not first.accepted or not last.accepted:
                    continue

                state = stats[architecture]
                state["accepted"] += 1
                coarse_correct = first.coarse == expected_start and last.coarse == expected_stop
                state["coarse_errors"] += int(not coarse_correct)

                start_bin = first.coarse * model.num_phases + start_snapshot.phase
                stop_bin = last.coarse * model.num_phases + stop_snapshot.phase
                modulus_bins = model.modulus * model.num_phases
                measured = ((stop_bin - start_bin) % modulus_bins) * model.bin_width_ps
                error = measured - intervals[index]
                state["squared_error"] += error ** 2

        for architecture in ARCHITECTURES:
            state = stats[architecture]
            accepted = state["accepted"]
            rms = math.sqrt(state["squared_error"] / accepted) if accepted else float("nan")
            theoretical_acceptance = (1 - len(model.ambiguous_phases(architecture)) / model.num_phases) ** 2
            empirical_acceptance = accepted / MC_SAMPLES
            standard_error = math.sqrt(theoretical_acceptance * (1 - theoretical_acceptance) / MC_SAMPLES)

            rows.append({
                "pvt": pvt.name,
                "architecture": architecture,
                "offered_pairs": MC_SAMPLES,
                "accepted_pairs": accepted,
                "rejected_pairs": MC_SAMPLES - accepted,
                "accepted_coarse_errors": state["coarse_errors"],
                "acceptance_pct": 100 * empirical_acceptance,
                "theoretical_acceptance_pct": 100 * theoretical_acceptance,
                "interval_rms_ps": rms,
                "precision_pass": rms <= 30,
                "acceptance_model_pass": abs(empirical_acceptance - theoretical_acceptance) <= 5 * standard_error + 5 / MC_SAMPLES,
                "validation_pass": state["coarse_errors"] == 0 and accepted > 0,
            })

    return pd.DataFrame(rows)

# E8 - Nominal architecture comparison.
def compare_architectures(boundary, faults, mc):
    model = BoundaryCorrection()
    rows = []

    for architecture in ARCHITECTURES:
        selected = boundary[boundary["architecture"] == architecture]
        random = mc[(mc["pvt"] == PVT_CASES[0].name) & (mc["architecture"] == architecture)].iloc[0]
        fault = faults[(faults["architecture"] == architecture) & (faults["fault_case"] != "no_fault")]
        primary_fault = fault[fault["fault_case"].str.startswith("primary_")]
        common_fault = fault[fault["fault_case"].str.startswith("common_")]

        rows.append({
            "architecture": architecture,
            "coarse_storage_bits": model.storage_bits(architecture),
            "additional_storage_bits": model.storage_bits(architecture) - model.bits,
            "ambiguous_phases": len(model.ambiguous_phases(architecture)),
            "nominal_event_acceptance_pct": 100 * selected["accepted"].mean(),
            "nominal_pair_acceptance_pct": random["acceptance_pct"],
            "nominal_interval_rms_ps": random["interval_rms_ps"],
            "accepted_coarse_errors": int(selected["undetected_error"].sum()),
            "primary_fault_undetected_pct": 100 * primary_fault["undetected_error"].mean(),
            "common_fault_undetected_pct": 100 * common_fault["undetected_error"].mean(),
            "validation_pass": selected["validation_pass"].all() and random["validation_pass"] and random["acceptance_model_pass"],
        })

    return pd.DataFrame(rows)

def plot_boundary(data):
    fig, ax = plt.subplots(figsize=(11, 5))
    primary = data[data["architecture"] == "phase_based"]
    ax.step(primary["relative_phase_ps"], primary["raw_error_cycles"] * 900, where="mid", color="#f85149", label="Raw coarse error")

    for architecture in ARCHITECTURES:
        selected = data[data["architecture"] == architecture]
        ax.plot(selected["relative_phase_ps"], selected["corrected_error_ps"], color=COLORS[architecture], label=LABELS[architecture])

    ax.axvspan(50, 100, color="#d29922", alpha=0.15, label="Primary ambiguous bin")
    ax.set_xlabel("Position within RO period (ps)")
    ax.set_ylabel("Coarse-induced timestamp error (ps)")
    ax.set_title("Boundary Correction Error")
    ax.legend()
    save_figure(fig, "boundary_error")

def plot_phase_based(data):
    summary = data.groupby(["delay_ps", "uncertainty_ps"])["accepted"].mean().unstack() * 100
    fig, ax = plt.subplots(figsize=(10, 5))
    image = ax.imshow(summary.values, origin="lower", aspect="auto", cmap="viridis", vmin=0, vmax=100)
    ax.set_xticks(range(len(summary.columns)), summary.columns)
    ax.set_yticks(range(len(summary.index)), summary.index)
    ax.set_xlabel("Timing uncertainty (ps)")
    ax.set_ylabel("Update delay (ps)")
    ax.set_title("Phase-based Acceptance")
    fig.colorbar(image, ax=ax, label="Acceptance (%)")
    save_figure(fig, "phase_based_acceptance")

def plot_dual_edge(data):
    summary = data.groupby("pvt")["accepted"].mean() * 100
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(summary.index, summary.values, color="#3fb950")
    ax.set_ylim(0, 105)
    ax.set_ylabel("Acceptance (%)")
    ax.set_title("Dual-edge Bounded-delay Acceptance")
    ax.tick_params(axis="x", rotation=45)
    save_figure(fig, "dual_edge_acceptance")

def plot_faults(data):
    summary = data.groupby(["fault_case", "architecture"])["undetected_error"].mean().unstack() * 100
    fig, ax = plt.subplots(figsize=(14, 6))
    x = np.arange(len(summary))

    for index, architecture in enumerate(ARCHITECTURES):
        ax.bar(x + (index - 1) * 0.25, summary[architecture], width=0.25, color=COLORS[architecture], label=LABELS[architecture])

    ax.set_xticks(x, summary.index, rotation=45, ha="right")
    ax.set_ylabel("Undetected errors (%)")
    ax.set_title("Independent and Common-mode Counter Faults")
    ax.legend()
    save_figure(fig, "fault_sensitivity")

def plot_timing(data):
    selected = data[data["delay_ps"] == 80]
    fig, ax = plt.subplots(figsize=(10, 5))

    for architecture in ARCHITECTURES:
        subset = selected[selected["architecture"] == architecture]
        ax.plot(subset["uncertainty_ps"], subset["acceptance_pct"], "o-", color=COLORS[architecture], label=LABELS[architecture])

    ax.set_xlabel("Timing uncertainty (ps)")
    ax.set_ylabel("Acceptance (%)")
    ax.set_title("Timing Uncertainty Sensitivity")
    ax.legend()
    save_figure(fig, "timing_sensitivity")

def plot_pvt(data):
    summary = data.groupby(["pvt", "architecture"])["accepted"].mean().unstack() * 100
    fig, ax = plt.subplots(figsize=(11, 5))

    for architecture in ARCHITECTURES:
        ax.plot(summary.index, summary[architecture], "o-", color=COLORS[architecture], label=LABELS[architecture])

    ax.set_ylabel("Acceptance (%)")
    ax.set_title("PVT and Rollover Validation")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    save_figure(fig, "pvt_sensitivity")

def plot_monte_carlo(data):
    fig, ax = plt.subplots(figsize=(11, 5))

    for architecture in ARCHITECTURES:
        selected = data[data["architecture"] == architecture]
        ax.plot(selected["pvt"], selected["interval_rms_ps"], "o-", color=COLORS[architecture], label=LABELS[architecture])

    ax.axhline(30, color="#f85149", linestyle="--", label="Precision target")
    ax.set_ylabel("Accepted interval RMS (ps)")
    ax.set_title("Monte Carlo Interval Precision")
    ax.tick_params(axis="x", rotation=45)
    ax.legend()
    save_figure(fig, "monte_carlo_precision")

def plot_comparison(data):
    fig, ax = plt.subplots(figsize=(9, 5))

    for _, row in data.iterrows():
        architecture = row["architecture"]
        ax.scatter(row["coarse_storage_bits"], row["nominal_pair_acceptance_pct"], s=100, color=COLORS[architecture], label=LABELS[architecture])

    ax.set_xlabel("Coarse-state payload storage (bits)")
    ax.set_ylabel("Nominal pair acceptance (%)")
    ax.set_title("Storage and Measurement Availability")
    ax.set_ylim(80, 102)
    ax.legend()
    save_figure(fig, "architecture_comparison")

def write_summary(datasets):
    lines = [
        "5.1 - COARSE-FINE BOUNDARY CORRECTION",
        "Architecture status: Provisional",
        "",
        "VALIDATION RESULTS",
    ]

    overall = True

    for name, data in datasets.items():
        passed = data["validation_pass"].copy()

        if "acceptance_model_pass" in data:
            passed &= data["acceptance_model_pass"]

        overall &= bool(passed.all())
        lines.append(f"{name}: {passed.sum()}/{len(data)} PASS")

    mc = datasets["E7_monte_carlo"]
    comparison = datasets["E8_architecture_comparison"]

    lines.extend([
        "",
        f"Overall validation: {'PASS' if overall else 'FAIL'}",
        f"Unique Monte Carlo event pairs: {MC_SAMPLES * len(PVT_CASES)}",
        f"Architecture-pair evaluations: {int(mc['offered_pairs'].sum())}",
        "",
        "NOMINAL ARCHITECTURE COMPARISON",
    ])

    for _, row in comparison.iterrows():
        lines.extend([
            row["architecture"],
            f"  Storage: {row['coarse_storage_bits']} bits",
            f"  Ambiguous phases: {row['ambiguous_phases']}",
            f"  Event acceptance: {row['nominal_event_acceptance_pct']:.6f}%",
            f"  Pair acceptance: {row['nominal_pair_acceptance_pct']:.6f}%",
            f"  Interval RMS: {row['nominal_interval_rms_ps']:.6f} ps",
            f"  Accepted coarse errors: {row['accepted_coarse_errors']}",
            f"  Primary fault undetected: {row['primary_fault_undetected_pct']:.6f}%",
            f"  Common fault undetected: {row['common_fault_undetected_pct']:.6f}%",
        ])

    lines.extend(["", "PVT PRECISION AND ACCEPTANCE"])

    for architecture in ARCHITECTURES:
        selected = mc[mc["architecture"] == architecture]
        lines.append(f"{architecture}: precision {selected['precision_pass'].sum()}/{len(selected)}, worst RMS {selected['interval_rms_ps'].max():.6f} ps, minimum pair acceptance {selected['acceptance_pct'].min():.6f}%")

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "Fine phase is assumed correct.",
        "Counter observations are ideal delayed Gray states.",
        "Correction uses bounded timing uncertainty, not true event time.",
        "Redundant architecture uses three observed states with controlled offsets.",
        "Candidate intersection detects disagreement but does not perform majority voting.",
        "Common-mode counter faults may remain undetected.",
        "Faults are injected count offsets, not physical metastability probabilities.",
        "PVT scaling of counter delay is hypothetical.",
        "Storage estimates exclude counter-generation and selection logic.",
        "Physical area, power, setup and hold timing are not characterized.",
        "No final architecture decision is made automatically.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    boundary = sweep_boundary()
    phase_based = sweep_phase_based()
    dual_edge = sweep_dual_edge()
    faults = sweep_faults()
    timing = sweep_timing()
    pvt = sweep_pvt()
    mc = sweep_monte_carlo()
    comparison = compare_architectures(boundary, faults, mc)

    datasets = {
        "E1_boundary": boundary,
        "E2_phase_based": phase_based,
        "E3_dual_edge": dual_edge,
        "E4_faults": faults,
        "E5_timing": timing,
        "E6_pvt": pvt,
        "E7_monte_carlo": mc,
        "E8_architecture_comparison": comparison,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_boundary(boundary)
    plot_phase_based(phase_based)
    plot_dual_edge(dual_edge)
    plot_faults(faults)
    plot_timing(timing)
    plot_pvt(pvt)
    plot_monte_carlo(mc)
    plot_comparison(comparison)
    write_summary(datasets)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()