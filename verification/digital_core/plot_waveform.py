import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = list(csv.DictReader(open("waveform.csv")))
t = [int(r["time_ps"]) for r in rows]
fig, axes = plt.subplots(4, 1, sharex=True, figsize=(10, 8))
for ax, name in zip(axes, ["q0", "start", "stop", "interval_ps"]):
    ax.step(t, [int(r[name]) for r in rows], where="post")
    ax.set_ylabel(name)
axes[-1].set_xlabel("waktu (ps)")
fig.tight_layout()
fig.savefig("waveform.png", dpi=150)
