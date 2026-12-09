
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from io import StringIO

# ==========================================
# FILE SETTINGS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
FILE = BASE_DIR / "pos_control_motor_1.txt"
PLOTS_DIR = BASE_DIR / "plots"
PLOTS_DIR.mkdir(exist_ok=True)

TICKS_PER_REV = 2707

# ==========================================
# READ ARDUINO SERIAL DATA
# ==========================================

with open(FILE, "r", encoding="utf-8-sig") as f:
    lines = f.readlines()

# Ignore summary lines such as END_OF_DATA
csv_lines = []
recording = False

for line in lines:
    line = line.strip()

    if line.startswith("Time_ms,"):
        csv_lines = [line]
        recording = True
        continue

    if line == "END_OF_DATA":
        recording = False
        continue

    if recording:
        parts = line.split(",")

        if len(parts) == 5:
            try:
                [float(value) for value in parts]
                csv_lines.append(line)
            except ValueError:
                pass

if len(csv_lines) < 2:
    raise ValueError("No valid CSV measurements found.")

df = pd.read_csv(StringIO("\n".join(csv_lines)))

# ==========================================
# EXTRACT DATA
# ==========================================

time = df["Time_ms"] / 1000.0
ticks = df["Encoder_Ticks"]
angle = df["Angle_deg"]
target_ticks = df["Target_Ticks"]
pwm = df["PWM_percent"]

target_angle = target_ticks * 360.0 / TICKS_PER_REV

# ==========================================
# FIND MOTOR STOP TIME
# ==========================================

stop_rows = df.index[df["PWM_percent"] == 0]

stop_time = None

if len(stop_rows) > 0:
    stop_time = time.iloc[stop_rows[0]]

# ==========================================
# CALCULATE RESULTS
# ==========================================

final_ticks = ticks.iloc[-1]
final_angle = angle.iloc[-1]

target = target_ticks.iloc[-1]

tick_error = final_ticks - target
angle_error = final_angle - target_angle.iloc[-1]

peak_ticks = ticks.max()
overshoot_ticks = max(0, peak_ticks - target)

peak_overshoot_deg = (
    overshoot_ticks * 360.0 / TICKS_PER_REV
)

print("\n========== MOTOR RESULTS ==========")

print(f"Target:           {target} ticks")
print(f"Final position:   {final_ticks} ticks")
print(f"Final angle:      {final_angle:.3f} degrees")

print(f"Final tick error: {tick_error:+d} ticks")
print(f"Final angle error:{angle_error:+.3f} degrees")

print(f"Peak overshoot:   {overshoot_ticks} ticks")
print(f"Peak overshoot:   {peak_overshoot_deg:.3f} degrees")

if stop_time is not None:
    print(f"Motor cutoff:     {stop_time:.3f} seconds")

print("===================================\n")

# ==========================================
# PLOT 1: ENCODER POSITION VS TIME
# ==========================================

plt.figure(figsize=(11, 5))

plt.plot(
    time,
    ticks,
    linewidth=2,
    label="Actual encoder position"
)

plt.plot(
    time,
    target_ticks,
    "--",
    linewidth=1.5,
    label="Target position"
)

if stop_time is not None:
    plt.axvline(
        stop_time,
        color="gray",
        linestyle=":",
        label=f"Motor cutoff ({stop_time:.3f} s)"
    )

plt.xlabel("Time (seconds)")
plt.ylabel("Encoder ticks")
plt.title("DC Motor Position Response")

plt.grid(True, alpha=0.3)
plt.legend()
plt.tight_layout()

plt.savefig(PLOTS_DIR / "motor_position.png", dpi=300)

# ==========================================
# PLOT 2: ANGULAR POSITION VS TIME
# ==========================================


# ==========================================
# PLOT 2: ANGULAR POSITION VS TIME
# FULL 0 TO 360 DEGREE SCALE
# ==========================================

import numpy as np

fig, ax = plt.subplots(figsize=(12, 6))

# Actual angular position
ax.plot(
    time,
    angle,
    color="blue",
    linewidth=2,
    label=f"Actual angle (Final: {final_angle:.2f}°)"
)

# Target angle
final_target_angle = target_angle.iloc[-1]

ax.axhline(
    final_target_angle,
    color="red",
    linestyle="--",
    linewidth=1.8,
    label=f"Target angle: {final_target_angle:.2f}°"
)

# Motor cutoff marker
if stop_time is not None:
    ax.axvline(
        stop_time,
        color="gray",
        linestyle=":",
        linewidth=1.5,
        label=f"Motor cutoff: {stop_time:.3f} s"
    )

# Final actual angle (horizontal line)
ax.axhline(
    final_angle,
    color="green",
    linestyle=":",
    linewidth=1.5,
    label=f"Final angle: {final_angle:.2f}°"
)

# ==========================================
# SHOW RESULTS INSIDE GRAPH
# ==========================================

results = (
    f"Target: {final_target_angle:.3f}°\n"
    f"Actual: {final_angle:.3f}°\n"
    f"Error: {final_angle - final_target_angle:+.3f}°\n"
    f"Final ticks: {final_ticks}"
)

ax.text(
    0.03,
    0.97,
    results,
    transform=ax.transAxes,
    fontsize=11,
    verticalalignment="top",
    bbox=dict(
        boxstyle="round",
        facecolor="white",
        edgecolor="gray",
        alpha=0.9
    )
)

# ==========================================
# AXIS SETTINGS
# ==========================================

# Full degree scale from 0 to 360
ax.set_ylim(0, 360)

# Mark every 30 degrees
ax.set_yticks(np.arange(0, 361, 30))

# Show the full recorded time
ax.set_xlim(0, time.max())

ax.set_xlabel("Time (seconds)", fontsize=12)
ax.set_ylabel("Angular Position (degrees)", fontsize=12)

ax.set_title(
    "DC Motor Angular Position vs Time",
    fontsize=14
)

ax.grid(True, alpha=0.3)
ax.legend(loc="lower right")

plt.tight_layout()

# Save high-resolution graph
plt.savefig(PLOTS_DIR / "motor_angle_0_to_360.png", dpi=300)

plt.show()


# ==========================================
# PLOT 3: PWM VS TIME
# ==========================================

plt.figure(figsize=(11, 5))

plt.step(
    time,
    pwm,
    where="post",
    linewidth=2,
    label="Commanded PWM"
)

if stop_time is not None:
    plt.axvline(
        stop_time,
        color="gray",
        linestyle=":",
        label="Motor cutoff"
    )

plt.xlabel("Time (seconds)")
plt.ylabel("PWM (%)")
plt.title("Motor PWM vs Time")

plt.grid(True, alpha=0.3)
plt.legend()
plt.tight_layout()

plt.savefig(PLOTS_DIR / "motor_pwm.png", dpi=300)

# ==========================================
# PLOT 4: ZOOM NEAR TARGET
# ==========================================


plt.figure(figsize=(11, 5))

# Actual encoder position
plt.plot(
    time,
    ticks,
    linewidth=2,
    label=f"Actual position (Final: {final_ticks} ticks)"
)

# Target line
plt.axhline(
    target,
    color="red",
    linestyle="--",
    label=f"Target: {target} ticks"
)

# Motor cutoff
if stop_time is not None:
    plt.axvline(
        stop_time,
        color="gray",
        linestyle=":",
        label=f"Motor cutoff: {stop_time:.3f} s"
    )

    plt.xlim(
        max(0, stop_time - 1.5),
        stop_time + 1.5
    )

# Mark final actual position
plt.scatter(
    time.iloc[-1],
    final_ticks,
    color="blue",
    s=60,
    zorder=5
)

# Display results inside graph
error = final_ticks - target

results = (
    f"Target: {target} ticks\n"
    f"Final: {final_ticks} ticks\n"
    f"Error: {error:+d} ticks\n"
    f"Error: {error * 360 / 2707:+.3f}°"
)

plt.text(
    0.03, 0.97,
    results,
    transform=plt.gca().transAxes,
    fontsize=11,
    verticalalignment="top",
    bbox=dict(
        boxstyle="round",
        facecolor="white",
        edgecolor="gray",
        alpha=0.9
    )
)

plt.ylim(
    min(target, final_ticks, peak_ticks) - 30,
    max(target, final_ticks, peak_ticks) + 30
)

plt.xlabel("Time (seconds)")
plt.ylabel("Encoder ticks")
plt.title("Position Response Near Target")

plt.grid(True, alpha=0.3)
plt.legend(loc="lower right")
plt.tight_layout()



plt.savefig(PLOTS_DIR / "motor_zoom.png", dpi=300)

# ==========================================
# DISPLAY ALL PLOTS
# ==========================================

plt.show()
