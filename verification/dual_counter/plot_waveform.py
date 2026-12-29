import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = list(csv.DictReader(open("waveform.csv")))
t = [int(r["time_ps"]) / 1000 for r in rows]
names = ["coarse_a", "coarse_b", "phase", "coarse"]
fig, axes = plt.subplots(4, 1, sharex=True, figsize=(10, 8))
for ax, name in zip(axes, names):
    ax.step(t, [int(r[name]) for r in rows], where="post")
    ax.set_ylabel(name)
axes[-1].set_xlabel("waktu (ns)")
fig.suptitle("Dual-counter timebase di sekitar rollover 12-bit")
fig.tight_layout()
fig.savefig("waveform.png", dpi=150)
