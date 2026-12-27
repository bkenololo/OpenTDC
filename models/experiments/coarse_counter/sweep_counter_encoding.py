"""2.1 - Gray counter encoding experiments."""
import csv
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from models.config import RANDOM_SEED
from models.coarse_counter.counter_encoding import GrayCounter

RESULTS_DIR = Path(__file__).resolve().parents[2] / "results/coarse_counter/2.1_counter_encoding"
CAPTURE_SAMPLES = 100_000

def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / filename, dpi=300, bbox_inches="tight")
    print(f"Saved: {filename}", flush=True)

# Generate the complete cyclic counter sequence.
def sweep_encoding(counter):
    results = []
    for n in range(counter.modulus):
        binary = counter.count_at(n)
        gray = counter.gray_at(n)
        results.append({
            "count": n,
            "binary": binary,
            "gray": gray,
            "decoded_gray": counter.gray_to_binary(gray),
            "binary_toggles": counter.hamming_distance(binary, counter.count_at(n + 1)),
            "gray_toggles": counter.hamming_distance(gray, counter.gray_at(n + 1)),
        })
    return results

# Visualize the first 16 encoded states.
def plot_encoding_sequence(counter):
    counts = np.arange(16)
    fig, axes = plt.subplots(2, 1, figsize=(12, 7))
    for ax, mode in zip(axes, ["Binary", "Gray"]):
        codes = [counter.count_at(int(n)) if mode == "Binary" else counter.gray_at(int(n)) for n in counts]
        bits = np.array([[(code >> b) & 1 for code in codes] for b in range(3, -1, -1)])

        ax.imshow(bits, cmap="Blues", aspect="auto", vmin=0, vmax=1)
        ax.set_xticks(counts)
        ax.set_yticks(range(4), ["Bit 3", "Bit 2", "Bit 1", "Bit 0"])
        ax.set_xlabel("Counter value")
        ax.set_title(f"{mode} Encoding Sequence")

        for i in range(4):
            for j in range(16):
                ax.text(j, i, str(bits[i, j]), ha="center", va="center", color="white" if bits[i, j] else "black")

    save_figure(fig, "encoding_sequence.png")

# Compare switching activity over one complete rollover.
def plot_switching_activity(counter, results):
    binary = np.array([r["binary_toggles"] for r in results])
    gray = np.array([r["gray_toggles"] for r in results])
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))

    axes[0, 0].step(range(64), binary[:64], where="mid", label="Binary")
    axes[0, 0].step(range(64), gray[:64], where="mid", label="Gray")
    axes[0, 0].set_title("Bit Transitions: First 64 Increments")
    axes[0, 0].set_xlabel("Counter value")
    axes[0, 0].set_ylabel("Bits toggled")
    axes[0, 0].legend()

    bins = np.arange(1, counter.bits + 1)
    axes[0, 1].bar(bins - 0.2, [(binary == b).sum() for b in bins], width=0.4, label="Binary")
    axes[0, 1].bar(bins + 0.2, [(gray == b).sum() for b in bins], width=0.4, label="Gray")
    axes[0, 1].set_yscale("log")
    axes[0, 1].set_xticks(bins)
    axes[0, 1].set_title("Hamming Distance Distribution")
    axes[0, 1].set_xlabel("Bits toggled")
    axes[0, 1].set_ylabel("Occurrences")
    axes[0, 1].legend()

    axes[1, 0].bar(["Binary", "Gray"], [binary.sum(), gray.sum()])
    axes[1, 0].set_title("Total Output Bit Transitions")
    axes[1, 0].set_ylabel("Transitions per rollover")

    axes[1, 1].bar(["Binary", "Gray"], [binary.mean(), gray.mean()])
    axes[1, 1].set_title("Average Switching Activity")
    axes[1, 1].set_ylabel("Bits toggled per increment")

    for ax in axes.flat:
        ax.grid(alpha=0.2, axis="y")

    save_figure(fig, "switching_activity.png")

# Model digital capture during one isolated counter transition.
def simulate_capture(counter, old_count, delays, capture_times, mode):
    new_count = counter.count_at(old_count + 1)
    old_code = old_count if mode == "Binary" else counter.binary_to_gray(old_count)
    new_code = new_count if mode == "Binary" else counter.binary_to_gray(new_count)

    captured = np.zeros(len(capture_times), dtype=np.int64)

    for bit in range(counter.bits):
        old_bit = (old_code >> bit) & 1
        new_bit = (new_code >> bit) & 1
        captured |= np.where(capture_times >= delays[:, bit], new_bit, old_bit) << bit

    if mode == "Gray":
        captured = np.fromiter((counter.gray_to_binary(int(v)) for v in captured), dtype=np.int64, count=len(captured))

    return captured

# Measure incoherent capture under illustrative normalized bit skew.
def sweep_capture(counter):
    rng = np.random.default_rng(RANDOM_SEED)
    results = []
    distributions = {}
    for old_count in [0, 1, 3, 7, 15, 255, 2047, 4095]:
        new_count = counter.count_at(old_count + 1)

        # Normalized delays and capture times are not physical timing data.
        delays = rng.uniform(0, 1, (CAPTURE_SAMPLES, counter.bits))
        capture_times = rng.uniform(0, 1, CAPTURE_SAMPLES)

        for mode in ["Binary", "Gray"]:
            captured = simulate_capture(counter, old_count, delays, capture_times, mode)
            invalid = (captured != old_count) & (captured != new_count)

            # Measure the shortest modular distance to either valid endpoint.
            old_distance = np.minimum((captured - old_count) % counter.modulus, (old_count - captured) % counter.modulus)
            new_distance = np.minimum((captured - new_count) % counter.modulus, (new_count - captured) % counter.modulus)
            errors = np.minimum(old_distance, new_distance)

            results.append({
                "old_count": old_count,
                "new_count": new_count,
                "mode": mode,
                "samples": CAPTURE_SAMPLES,
                "incoherent_samples": int(invalid.sum()),
                "incoherent_pct": 100 * invalid.mean(),
                "mean_endpoint_error_counts": float(errors.mean()),
                "max_endpoint_error_counts": int(errors.max()),
            })

            if old_count == 2047:
                distributions[mode] = errors

    return results, distributions

def plot_capture_results(results, distributions):
    binary = [r for r in results if r["mode"] == "Binary"]
    gray = [r for r in results if r["mode"] == "Gray"]
    labels = [f'{r["old_count"]}→{r["new_count"]}' for r in binary]
    x = np.arange(len(labels))
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    metrics = [
        ("incoherent_pct", "Incoherent Capture Rate", "Incoherent samples (%)"),
        ("max_endpoint_error_counts", "Maximum Endpoint Error", "Counter counts"),
        ("mean_endpoint_error_counts", "Mean Endpoint Error", "Counter counts"),
    ]

    for ax, (key, title, ylabel) in zip(axes.flat, metrics):
        ax.bar(x - 0.2, [r[key] for r in binary], width=0.4, label="Binary")
        ax.bar(x + 0.2, [r[key] for r in gray], width=0.4, label="Gray")
        ax.set_xticks(x, labels, rotation=30)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.legend()
        ax.grid(alpha=0.2, axis="y")

    for mode, errors in distributions.items():
        values, counts = np.unique(errors, return_counts=True)
        cumulative = np.cumsum(counts) / len(errors)
        axes[1, 1].step(values, cumulative, where="post", label=mode)

    axes[1, 1].set_title("Endpoint Error CDF: 2047 → 2048")
    axes[1, 1].set_xlabel("Counter counts")
    axes[1, 1].set_ylabel("Cumulative probability")
    axes[1, 1].legend()
    axes[1, 1].grid(alpha=0.2)

    save_figure(fig, "asynchronous_capture.png")

def export_csv(results, filename):
    with open(RESULTS_DIR / filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

def generate_summary(counter, encoding, capture):
    binary_toggles = sum(r["binary_toggles"] for r in encoding)
    gray_toggles = sum(r["gray_toggles"] for r in encoding)
    round_trip = sum(r["count"] == r["decoded_gray"] for r in encoding)
    adjacency = sum(r["gray_toggles"] == 1 for r in encoding)
    unique_states = len({r["gray"] for r in encoding})
    reduction = 100 * (1 - gray_toggles / binary_toggles)

    lines = [
        "2.1 - COARSE COUNTER ENCODING",
        f"Counter width: {counter.bits} bits",
        f"Counter modulus: {counter.modulus}",
        "",
        "FUNCTIONAL VERIFICATION",
        f"Round-trip correctness: {round_trip}/{counter.modulus}",
        f"Unique Gray states: {unique_states}/{counter.modulus}",
        f"Single-bit adjacency: {adjacency}/{counter.modulus}",
        "",
        "OUTPUT SWITCHING ACTIVITY",
        f"Binary total transitions: {binary_toggles}",
        f"Gray total transitions: {gray_toggles}",
        f"Binary mean toggles: {binary_toggles / counter.modulus:.6f}",
        f"Gray mean toggles: {gray_toggles / counter.modulus:.6f}",
        f"Output switching reduction: {reduction:.4f}%",
        "",
        "ASYNCHRONOUS CAPTURE EXPERIMENT",
        f"Samples per transition per encoding: {CAPTURE_SAMPLES}",
        f"Random seed: {RANDOM_SEED}",
        "Transition       Mode       Incoherent (%)    Max endpoint error",
    ]

    for r in capture:
        transition = f'{r["old_count"]}->{r["new_count"]}'
        lines.append(f'{transition:<17}{r["mode"]:<11}{r["incoherent_pct"]:>14.4f}{r["max_endpoint_error_counts"]:>22}')

    lines.extend([
        "",
        "MODEL LIMITATIONS",
        "Normalized illustrative bit delays, not physical timing.",
        "Only one isolated transition is considered.",
        "Metastability and overlapping transitions are excluded.",
        "Output switching activity is not total counter power.",
    ])

    summary = "\n".join(lines)
    print(summary, flush=True)
    (RESULTS_DIR / "summary.txt").write_text(summary, encoding="utf-8")

def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    counter = GrayCounter()

    print("Sweeping counter encoding...", flush=True)
    encoding = sweep_encoding(counter)
    plot_encoding_sequence(counter)
    plot_switching_activity(counter, encoding)

    print("Simulating asynchronous capture...", flush=True)
    capture, distributions = sweep_capture(counter)
    plot_capture_results(capture, distributions)

    export_csv(encoding, "encoding_results.csv")
    export_csv(capture, "capture_results.csv")
    generate_summary(counter, encoding, capture)

    print("\nExperiment completed.", flush=True)
    plt.show()

if __name__ == "__main__":
    main()