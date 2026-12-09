from io import StringIO
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# ============= EDIT THESE SETTINGS =============
BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "multiple_pwm_sd.txt"
TICKS_PER_REV = 2707.0
OUTPUT_PNG = BASE_DIR / "multi_pwm_stopping_distance.png"
OUTPUT_SUMMARY_CSV = BASE_DIR / "multi_pwm_stopping_summary.csv"
# Display the raw, recorded encoder positions only (no fits or derivatives).
# Set to -1 if your encoder counts decrease in the intended forward direction.
POSITION_SIGN = 1
# ===============================================

raw_lines = DATA_FILE.read_text(encoding="utf-8-sig").splitlines()
header = "Run,PWM_percent,Time_us,Encoder_Ticks,Event"
try:
    start = next(i for i, line in enumerate(raw_lines) if line.strip() == header)
except StopIteration as exc:
    raise ValueError(f"No CSV header '{header}' found in {DATA_FILE}") from exc

csv_lines = [header]
found_end = False
for line in raw_lines[start + 1:]:
    line = line.strip()
    if line == "END_OF_DATA":
        found_end = True
        break
    parts = line.split(",")
    if len(parts) != 5:
        continue
    try:
        int(parts[0]); float(parts[1]); int(parts[2]); int(parts[3])
    except ValueError:
        continue
    if parts[4] in ("SAMPLE", "PWM_ON", "PWM_OFF"):
        csv_lines.append(line)

if not found_end:
    print("WARNING: END_OF_DATA missing. The pasted capture may be incomplete.")

df = pd.read_csv(StringIO("\n".join(csv_lines)))
if df.empty:
    raise ValueError("No valid experiment data found.")

fig, ax = plt.subplots(figsize=(14, 8))
colors = plt.get_cmap("tab10").colors
summary = []

for idx, (run, group) in enumerate(df.groupby("Run", sort=True)):
    group = group.sort_values("Time_us")
    samples = group[group["Event"] == "SAMPLE"].copy()
    on = group[group["Event"] == "PWM_ON"]
    off = group[group["Event"] == "PWM_OFF"]
    if samples.empty or on.empty or off.empty:
        print(f"WARNING: Skipping incomplete run {run}.")
        continue

    pwm = float(group["PWM_percent"].iloc[0])
    t_ms = samples["Time_us"].to_numpy(dtype=float) / 1000
    n = POSITION_SIGN * samples["Encoder_Ticks"].to_numpy(dtype=float)
    n = n - n[0]  # Align all runs at zero position.
    off_time_ms = float(off.iloc[0]["Time_us"]) / 1000
    off_raw_ticks = POSITION_SIGN * float(off.iloc[0]["Encoder_Ticks"])
    off_ticks = off_raw_ticks - POSITION_SIGN * float(samples.iloc[0]["Encoder_Ticks"])
    final_ticks = float(n[-1])
    stopping_ticks = final_ticks - off_ticks
    stopping_degrees = stopping_ticks * 360 / TICKS_PER_REV

    # Find last recorded encoder transition after PWM was switched off.
    after_off = samples[samples["Time_us"] >= float(off.iloc[0]["Time_us"])]
    after_n = POSITION_SIGN * after_off["Encoder_Ticks"].to_numpy(dtype=float)
    changes = np.flatnonzero(np.diff(after_n) != 0)
    last_change_ms = (float(after_off.iloc[changes[-1] + 1]["Time_us"]) / 1000
                      if len(changes) else off_time_ms)

    color = colors[idx % len(colors)]
    ax.plot(t_ms, n, color=color, lw=1.8,
            label=f"{pwm:g}% PWM — coast: {stopping_ticks:+.0f} ticks ({stopping_degrees:+.1f}°)")
    ax.scatter([off_time_ms], [off_ticks], color=color, s=45, marker="o", zorder=5)
    ax.scatter([t_ms[-1]], [final_ticks], color=color, s=48, marker="s", zorder=5)

    summary.append({
        "Run": int(run), "PWM_percent": pwm,
        "PWM_OFF_ms": off_time_ms,
        "Ticks_at_PWM_OFF": off_ticks,
        "Final_ticks": final_ticks,
        "Post_OFF_distance_ticks": stopping_ticks,
        "Post_OFF_distance_degrees": stopping_degrees,
        "Last_recorded_tick_change_ms": last_change_ms,
        "Recording_end_ms": float(t_ms[-1]),
    })

if not summary:
    raise ValueError("No complete runs found. Check CSV capture and event rows.")

# Shared event times. PWM event timing is near-identical across runs.
mean_on = float(df[df["Event"] == "PWM_ON"]["Time_us"].mean() / 1000)
mean_off = float(df[df["Event"] == "PWM_OFF"]["Time_us"].mean() / 1000)
ax.axvspan(mean_on, mean_off, color="green", alpha=0.055)
ax.axvline(mean_on, color="green", ls="--", lw=1.3, label="PWM ON (~100 ms)")
ax.axvline(mean_off, color="red", ls="--", lw=1.3, label="PWM OFF (~350 ms)")

ax.set_title("Motor Step Response at Multiple PWM Levels — Measured Encoder Position")
ax.set_xlabel("Time since each run started (ms)")
ax.set_ylabel("Encoder position relative to run start (ticks)")
ax.grid(True, alpha=0.25)
ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9,
          title="PWM / stopping distance")
ax.text(0.01, 0.02, "Circles: PWM OFF   |   Squares: end of recording\n"
        "Stopping distance = final position − position at PWM OFF",
        transform=ax.transAxes, fontsize=9,
        va="bottom", bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "lightgray"})
fig.tight_layout()
fig.savefig(OUTPUT_PNG, dpi=300, bbox_inches="tight")

summary_df = pd.DataFrame(summary)
summary_df.to_csv(OUTPUT_SUMMARY_CSV, index=False)
print("\nStopping distance comparison (positive = forward travel after cutoff):")
print(summary_df.to_string(index=False, float_format=lambda x: f"{x:.2f}"))
print(f"\nSaved {OUTPUT_PNG} and {OUTPUT_SUMMARY_CSV}")
plt.show()
