"""4.5 - Single-hit and multi-hit capacity characterization."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from models.config import RANDOM_SEED
from models.pvt import PVT_CASES
from models.event_capture.event_capacity import EventCapacity

OUTPUT = Path("models/results/event_capture/4.5_event_capacity")
DEPTHS = [1, 2, 4, 8, 16]
RATES = [0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 4]
SERVICES = [100000, 250000, 500000, 1000000, 2000000]
MC_SAMPLES = 100000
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

# Independent workload driver and measurement conservation check.
def run_workload(depth, arrivals, service=1000000, recovery=80, interval=100):
    model = EventCapacity(depth, recovery_ps=recovery, service_ps=service)
    accepted = 0
    busy = 0
    full = 0
    sequence = 0

    for time in arrivals:
        start = float(time)
        status = model.capture("START", start)

        if status == "accepted":
            stop_status = model.capture("STOP", start + interval)

            if stop_status != "accepted":
                raise RuntimeError("Workload violates START-STOP recovery")

            accepted += 1
        elif status == "full":
            full += 1
        elif status == "busy":
            busy += 1
        else:
            sequence += 1

    model.drain()
    offered = len(arrivals)

    return {
        "offered": offered,
        "accepted": accepted,
        "delivered": model.delivered,
        "capacity_rejections": full,
        "busy_rejections": busy,
        "sequence_rejections": sequence,
        "acceptance_pct": 100 * accepted / offered,
        "loss_pct": 100 * (offered - accepted) / offered,
        "peak_occupancy": model.peak_occupancy,
        "storage_bits": model.storage_bits(),
        "conservation_pass": accepted + full + busy + sequence == offered and model.delivered == accepted and model.completed == accepted,
        "capacity_pass": model.peak_occupancy <= depth and model.occupancy() == 0,
    }

# E1 - Isolated burst absorption without readout.
def sweep_bursts():
    rows = []

    for depth in DEPTHS:
        for burst in range(1, 65):
            arrivals = np.arange(burst) * 200
            result = run_workload(depth, arrivals)
            expected = min(depth, burst)

            rows.append({
                "depth": depth,
                "burst_size": burst,
                **result,
                "expected_accepted": expected,
                "oracle_pass": result["accepted"] == expected,
            })

    return pd.DataFrame(rows)

# E2 - Deterministic sustained arrival rate.
def sweep_throughput():
    rows = []

    for depth in DEPTHS:
        for rate in RATES:
            period = 1e6 / rate
            arrivals = np.arange(10000) * period
            result = run_workload(depth, arrivals)
            duration = arrivals[-1] + period
            expected_limit = min(1, rate)

            rows.append({
                "depth": depth,
                "offered_rate_mhz": rate,
                "readout_capacity_mhz": 1,
                **result,
                "accepted_rate_mhz": result["accepted"] * 1e6 / duration,
                "asymptotic_rate_limit_mhz": expected_limit,
                "rate_bound_pass": result["accepted"] <= min(len(arrivals), int(duration / 1e6) + depth + 1),
            })

    return pd.DataFrame(rows)

# E3 - Readout service sensitivity.
def sweep_service():
    rows = []

    for depth in DEPTHS:
        for service in SERVICES:
            for rate in [0.5, 1, 2, 4]:
                period = 1e6 / rate
                arrivals = np.arange(5000) * period
                result = run_workload(depth, arrivals, service=service)
                duration = len(arrivals) * period

                rows.append({
                    "depth": depth,
                    "service_ps": service,
                    "offered_rate_mhz": rate,
                    "readout_capacity_mhz": 1e6 / service,
                    **result,
                    "accepted_rate_mhz": result["accepted"] * 1e6 / duration,
                    "rate_bound_pass": result["accepted"] <= min(len(arrivals), int(duration / service) + depth + 1),
                })

    return pd.DataFrame(rows)

# E4 - Recovery sensitivity with nonoverlapping event pairs.
def sweep_recovery():
    rows = []

    for depth in DEPTHS:
        for recovery in [0, 20, 50, 80, 100]:
            for spacing in [100, 120, 150, 180, 200, 250, 500, 1000]:
                arrivals = np.arange(64) * spacing
                result = run_workload(depth, arrivals, recovery=recovery)
                expected = min(depth, 64)

                if spacing >= 100 + recovery:
                    oracle_pass = result["accepted"] == expected and result["busy_rejections"] == 0
                else:
                    oracle_pass = result["accepted"] <= expected and result["busy_rejections"] > 0

                rows.append({
                    "depth": depth,
                    "recovery_ps": recovery,
                    "pair_spacing_ps": spacing,
                    "start_stop_interval_ps": 100,
                    **result,
                    "oracle_pass": oracle_pass,
                })

    return pd.DataFrame(rows)

# E5 - Hypothetical capture recovery scaling across PVT.
def sweep_pvt():
    rows = []

    for pvt in PVT_CASES:
        recovery = 80 * pvt.scale

        for depth in DEPTHS:
            interval = max(100, recovery)
            arrivals = np.arange(32) * (interval + recovery + 1)
            result = run_workload(depth, arrivals, recovery=recovery, interval=interval)

            rows.append({
                "pvt": pvt.name,
                "depth": depth,
                "scaled_recovery_ps": recovery,
                "minimum_event_spacing_ps": recovery,
                "margin_at_100ps": 100 - recovery,
                "spacing_pass": recovery <= 100,
                **result,
                "oracle_pass": result["accepted"] == min(depth, 32),
            })

    return pd.DataFrame(rows)

# E6 - Random arrivals with a minimum pair separation.
def sweep_monte_carlo():
    rng = np.random.default_rng(RANDOM_SEED)
    rows = []

    for rate in [0.25, 0.5, 0.75, 1, 1.25, 2]:
        mean_period = 1e6 / rate
        gaps = 200 + rng.exponential(mean_period - 200, MC_SAMPLES)
        arrivals = np.cumsum(gaps)
        previous_accepted = 0

        for depth in DEPTHS:
            result = run_workload(depth, arrivals)

            rows.append({
                "depth": depth,
                "target_rate_mhz": rate,
                "actual_offered_rate_mhz": len(arrivals) * 1e6 / arrivals[-1],
                **result,
                "monotonic_capacity_pass": result["accepted"] >= previous_accepted,
                "rate_bound_pass": result["accepted"] <= min(len(arrivals), int(arrivals[-1] / 1e6) + depth + 1),
            })

            previous_accepted = result["accepted"]

    return pd.DataFrame(rows)

# E7 - Storage and burst-handling trade-off.
def sweep_architecture():
    rows = []

    for depth in DEPTHS:
        model = EventCapacity(depth)
        burst = run_workload(depth, np.arange(16) * 200)
        periodic = run_workload(depth, np.arange(10000) * 1000000)

        rows.append({
            "architecture": "single_hit" if depth == 1 else "multi_hit",
            "depth": depth,
            "payload_storage_bits": model.storage_bits(),
            "additional_storage_bits": model.additional_storage_bits(),
            "storage_overhead_pct": 100 * (depth - 1),
            "maximum_buffered_measurements": depth,
            "readout_capacity_mhz": model.maximum_readout_rate_hz() / 1e6,
            "burst_16_acceptance_pct": burst["acceptance_pct"],
            "periodic_1mhz_acceptance_pct": periodic["acceptance_pct"],
            "validation_pass": burst["accepted"] == min(depth, 16) and periodic["conservation_pass"] and periodic["capacity_pass"],
        })

    return pd.DataFrame(rows)

def plot_bursts(data):
    fig, ax = plt.subplots(figsize=(11, 5))

    for depth in DEPTHS:
        selected = data[data["depth"] == depth]
        ax.plot(selected["burst_size"], selected["accepted"], label=f"Depth {depth}")

    ax.set_xlabel("Offered burst size")
    ax.set_ylabel("Accepted measurements")
    ax.set_title("Burst Absorption Capacity")
    ax.legend()
    save_figure(fig, "burst_capacity")

def plot_throughput(data):
    fig, ax = plt.subplots(figsize=(11, 5))

    for depth in DEPTHS:
        selected = data[data["depth"] == depth]
        ax.plot(selected["offered_rate_mhz"], selected["accepted_rate_mhz"], "o-", label=f"Depth {depth}")

    ax.axhline(1, color=RED, linestyle="--", label="Readout limit")
    ax.set_xlabel("Offered measurement rate (MHz)")
    ax.set_ylabel("Accepted measurement rate (MHz)")
    ax.set_title("Sustained Throughput")
    ax.legend()
    save_figure(fig, "throughput_sensitivity")

def plot_service(data):
    selected = data[data["offered_rate_mhz"] == 1]
    fig, ax = plt.subplots(figsize=(11, 5))

    for depth in DEPTHS:
        subset = selected[selected["depth"] == depth]
        ax.plot(subset["service_ps"] / 1e6, subset["acceptance_pct"], "o-", label=f"Depth {depth}")

    ax.set_xlabel("Readout service time (us)")
    ax.set_ylabel("Accepted measurements (%)")
    ax.set_title("Readout Service Sensitivity at 1 MHz")
    ax.legend()
    save_figure(fig, "service_sensitivity")

def plot_recovery(data):
    selected = data[data["depth"] == 16]
    matrix = selected.pivot(index="recovery_ps", columns="pair_spacing_ps", values="busy_rejections")
    fig, ax = plt.subplots(figsize=(11, 5))
    image = ax.imshow(matrix.values, aspect="auto", origin="lower", cmap="viridis")
    ax.set_xticks(range(len(matrix.columns)), matrix.columns)
    ax.set_yticks(range(len(matrix.index)), matrix.index)
    ax.set_xlabel("Pair spacing (ps)")
    ax.set_ylabel("Recovery time (ps)")
    ax.set_title("Capture-Bank Busy Rejections")
    fig.colorbar(image, ax=ax, label="Busy rejections")
    save_figure(fig, "recovery_sensitivity")

def plot_pvt(data):
    selected = data[data["depth"] == 1]
    fig, ax = plt.subplots(figsize=(11, 5))
    colors = [GREEN if value >= 0 else RED for value in selected["margin_at_100ps"]]
    ax.bar(selected["pvt"], selected["margin_at_100ps"], color=colors)
    ax.axhline(0, color=GRAY)
    ax.set_ylabel("Event spacing margin (ps)")
    ax.set_title("Hypothetical PVT Recovery Margin")
    ax.tick_params(axis="x", rotation=45)
    save_figure(fig, "pvt_sensitivity")

def plot_monte_carlo(data):
    fig, ax = plt.subplots(figsize=(11, 6))

    for depth in DEPTHS:
        selected = data[data["depth"] == depth]
        ax.plot(selected["target_rate_mhz"], selected["loss_pct"], "o-", label=f"Depth {depth}")

    ax.set_xlabel("Target offered rate (MHz)")
    ax.set_ylabel("Rejected measurements (%)")
    ax.set_title("Random Arrival Loss Sensitivity")
    ax.legend()
    save_figure(fig, "monte_carlo_capacity")

def plot_architecture(data):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    labels = data["depth"].astype(str)

    axes[0].bar(labels, data["payload_storage_bits"], color=BLUE)
    axes[0].set_ylabel("Payload storage (bits)")

    axes[1].bar(labels, data["burst_16_acceptance_pct"], color=GREEN)
    axes[1].set_ylabel("16-pair burst acceptance (%)")

    for ax in axes:
        ax.set_xlabel("Buffer depth")

    fig.suptitle("Storage and Burst Capacity Trade-off")
    save_figure(fig, "architecture_comparison")

def write_summary(bursts, throughput, service, recovery, pvt, mc, architecture):
    checks = [
        ("E1 - Burst capacity", bursts[["conservation_pass", "capacity_pass", "oracle_pass"]].all(axis=1)),
        ("E2 - Sustained throughput", throughput[["conservation_pass", "capacity_pass", "rate_bound_pass"]].all(axis=1)),
        ("E3 - Service sensitivity", service[["conservation_pass", "capacity_pass", "rate_bound_pass"]].all(axis=1)),
        ("E4 - Recovery sensitivity", recovery[["conservation_pass", "capacity_pass", "oracle_pass"]].all(axis=1)),
        ("E5 - PVT sensitivity", pvt[["conservation_pass", "capacity_pass", "oracle_pass"]].all(axis=1)),
        ("E6 - Monte Carlo", mc[["conservation_pass", "capacity_pass", "monotonic_capacity_pass", "rate_bound_pass"]].all(axis=1)),
        ("E7 - Architecture comparison", architecture["validation_pass"]),
    ]

    lines = [
        "4.5 - EVENT CAPACITY",
        "Architecture status: Provisional",
        "Single-hit versus buffered multi-hit",
        "",
    ]

    for name, values in checks:
        lines.append(f"{name}: {values.sum()}/{len(values)} PASS")

    lines.extend([
        "",
        f"Overall validation: {'PASS' if all(values.all() for _, values in checks) else 'FAIL'}",
        f"Monte Carlo offered measurements: {int(mc['offered'].sum())}",
        "",
        "ARCHITECTURE COMPARISON",
    ])

    for _, row in architecture.iterrows():
        lines.append(f"Depth {row['depth']}: storage {row['payload_storage_bits']} bits, burst acceptance {row['burst_16_acceptance_pct']:.6f}%, periodic 1 MHz acceptance {row['periodic_1mhz_acceptance_pct']:.6f}%")

    lines.extend(["", "RANDOM ARRIVALS AT TARGET 1 MHz"])

    for _, row in mc[mc["target_rate_mhz"] == 1].iterrows():
        lines.append(f"Depth {row['depth']}: acceptance {row['acceptance_pct']:.6f}%, loss {row['loss_pct']:.6f}%")

    selected = pvt[pvt["depth"] == 1]

    lines.extend([
        "",
        "HYPOTHETICAL PVT RECOVERY",
        f"Spacing pass: {selected['spacing_pass'].sum()}/{len(selected)}",
        f"Worst margin: {selected['margin_at_100ps'].min():.6f} ps",
        "",
        "MODEL LIMITATIONS",
        "One active START-STOP pair at a time.",
        "Multi-hit represents buffered completed measurements.",
        "A storage slot is reserved at START.",
        "Readout service is deterministic and automatic.",
        "Random arrivals have a minimum 200 ps pair separation.",
        "Recovery and readout service times are assumed.",
        "PVT recovery scaling is hypothetical.",
        "Storage estimates include payload bits only.",
        "FIFO control, pointer, and physical implementation costs are excluded.",
        "No physical area, power, or timing characterization.",
        "Timestamp quantization and reconstruction are excluded.",
        "Overlapping START-STOP pairs are not supported.",
    ])

    summary = "\n".join(lines)
    (OUTPUT / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    bursts = sweep_bursts()
    throughput = sweep_throughput()
    service = sweep_service()
    recovery = sweep_recovery()
    pvt = sweep_pvt()
    mc = sweep_monte_carlo()
    architecture = sweep_architecture()

    datasets = {
        "burst_results": bursts,
        "throughput_results": throughput,
        "service_results": service,
        "recovery_results": recovery,
        "pvt_results": pvt,
        "monte_carlo_results": mc,
        "architecture_results": architecture,
    }

    for name, data in datasets.items():
        data.to_csv(OUTPUT / f"{name}.csv", index=False)

    plot_bursts(bursts)
    plot_throughput(throughput)
    plot_service(service)
    plot_recovery(recovery)
    plot_pvt(pvt)
    plot_monte_carlo(mc)
    plot_architecture(architecture)
    write_summary(bursts, throughput, service, recovery, pvt, mc, architecture)

    print(f"\nResults saved to {OUTPUT}")

if __name__ == "__main__":
    main()
