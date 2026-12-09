import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
from io import StringIO
from scipy.signal import savgol_filter
from scipy.optimize import curve_fit

# ==========================================
# FILE SETTINGS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
FILE = BASE_DIR / "ticks_vs_time.txt"

# ==========================================
# GLOBAL DATA / PLOT SETTINGS
# ==========================================

SAMPLE_STEP = 6      # 2 = every other sample; 1 = every sample
PLOT_START_MS = 0.0   # Beginning of the visible interval on ALL graphs
PLOT_END_MS = 600.0   # End of the visible interval on ALL graphs

# The tanh and Savitzky-Golay fits use the full downsampled recording.
# These plot bounds control the displayed time interval on all 3 graphs.
if not isinstance(SAMPLE_STEP, int) or SAMPLE_STEP < 1:
    raise ValueError("SAMPLE_STEP must be a positive integer")
if PLOT_START_MS >= PLOT_END_MS:
    raise ValueError("PLOT_START_MS must be smaller than PLOT_END_MS")

# ==========================================
# READ ARDUINO CSV DATA
# ==========================================

with open(FILE, "r", encoding="utf-8-sig") as f:
    lines = f.readlines()

csv_lines = []
recording = False

for line in lines:
    line = line.strip()

    if line.startswith("Time_us,Encoder_Ticks,"):
        csv_lines = [line]
        recording = True
        continue

    if line == "END_OF_DATA":
        break

    if recording and len(line.split(",")) == 4:
        try:
            float(line.split(",")[0])
            float(line.split(",")[1])
            float(line.split(",")[2])
            csv_lines.append(line)
        except ValueError:
            pass

if len(csv_lines) < 2:
    raise ValueError("No valid CSV data found.")

df = pd.read_csv(StringIO("\n".join(csv_lines)))

# ==========================================
# SEPARATE SAMPLES AND EVENTS
# ==========================================

samples = df[df["Event"] == "SAMPLE"].copy()
samples = samples.sort_values("Time_us").reset_index(drop=True)

# Use the same reduced sample set for EVERY plot, fit and derivative.
samples = samples.iloc[::SAMPLE_STEP].reset_index(drop=True)
if len(samples) < 5:
    raise ValueError("Not enough samples after downsampling")

events = df[df["Event"].isin(["PWM_ON", "PWM_OFF"])]

if samples.empty:
    raise ValueError("No encoder samples found.")

on_event = events[events["Event"] == "PWM_ON"]
off_event = events[events["Event"] == "PWM_OFF"]

if on_event.empty or off_event.empty:
    raise ValueError("PWM_ON or PWM_OFF event missing.")

samples["Time_ms"] = samples["Time_us"] / 1000.0

time = samples["Time_ms"]
ticks = samples["Encoder_Ticks"]

pwm_on_time = on_event.iloc[0]["Time_us"] / 1000.0
pwm_off_time = off_event.iloc[0]["Time_us"] / 1000.0

pwm_on_ticks = int(on_event.iloc[0]["Encoder_Ticks"])
pwm_off_ticks = int(off_event.iloc[0]["Encoder_Ticks"])

# ==========================================
# FIND FIRST ENCODER MOVEMENT
# ==========================================

after_on = samples[
    samples["Time_ms"] >= pwm_on_time
]

movement = after_on[
    after_on["Encoder_Ticks"] != pwm_on_ticks
]

first_movement_time = None
first_movement_ticks = None

if not movement.empty:
    first_movement_time = float(movement.iloc[0]["Time_ms"])
    first_movement_ticks = int(movement.iloc[0]["Encoder_Ticks"])

# ==========================================
# FIND FINAL ENCODER MOVEMENT
# ==========================================

tick_changes = samples["Encoder_Ticks"].diff()

change_indices = samples.index[
    tick_changes.notna() & (tick_changes != 0)
]

final_stable_time = None
final_stable_ticks = None

if len(change_indices) > 0:
    last_change_idx = int(change_indices[-1])

    if last_change_idx + 1 < len(samples):
        final_stable_time = float(
            samples.loc[last_change_idx + 1, "Time_ms"]
        )
        final_stable_ticks = int(
            samples.loc[last_change_idx + 1, "Encoder_Ticks"]
        )

# ==========================================
# CALCULATE RESULTS
# ==========================================

final_ticks = int(ticks.iloc[-1])

pulse_duration = pwm_off_time - pwm_on_time
post_stop_ticks = final_ticks - pwm_off_ticks

print("\n========== MOTOR RESULTS ==========")
print(f"PWM ON time:          {pwm_on_time:.3f} ms")
print(f"PWM OFF time:         {pwm_off_time:.3f} ms")
print(f"Pulse duration:       {pulse_duration:.3f} ms")

if first_movement_time is not None:
    response_delay = first_movement_time - pwm_on_time
    print(f"First movement:       {first_movement_time:.3f} ms")
    print(f"Response delay:       {response_delay:.3f} ms")
else:
    print("First movement:       Not detected")

if final_stable_time is not None:
    print(f"Movement stops:       {final_stable_time:.3f} ms")
    print(f"Final stable ticks:   {final_stable_ticks}")
else:
    print("Movement stops:       Not confirmed")

print(f"Ticks at PWM ON:      {pwm_on_ticks}")
print(f"Ticks at PWM OFF:     {pwm_off_ticks}")
print(f"Final ticks:          {final_ticks}")
print(f"Post-OFF movement:    {post_stop_ticks:+d} ticks")
print("===================================\n")
print(f"Retained samples (1 in {SAMPLE_STEP}): {len(samples)}")
print(f"Shared plot interval: {PLOT_START_MS:g}–{PLOT_END_MS:g} ms")

# ==========================================
# PREPARE DATA FOR FITTING
# ==========================================

TICKS_PER_REV = 2707
SG_WINDOW_SIZE = 151  # 151 retained samples (~30 ms when SAMPLE_STEP=2)
SG_POLYNOMIAL_DEGREE = 3

t = samples["Time_us"].to_numpy() / 1_000_000.0   # seconds
t_ms = t * 1000.0
N = samples["Encoder_Ticks"].to_numpy(dtype=float)

# ==========================================
# TANH FIT
# ==========================================

def tanh_func(x, a, b, c, d):
    return a * np.tanh(b * (x - c)) + d

a_guess = (np.max(N) - np.min(N)) / 2.0
b_guess = 10.0
c_guess = t[np.argmin(np.abs(N - (np.max(N) + np.min(N)) / 2.0))]
d_guess = (np.max(N) + np.min(N)) / 2.0
p0 = [a_guess, b_guess, c_guess, d_guess]

popt, pcov = curve_fit(
    tanh_func,
    t,
    N,
    p0=p0,
    maxfev=20000
)

a_fit, b_fit, c_fit, d_fit = popt

N_tanh = tanh_func(t, *popt)

# Analytical derivative of tanh fit
dNdt_tanh = a_fit * b_fit * (1.0 - np.tanh(b_fit * (t - c_fit))**2)

# Convert to angular velocity in rad/s
omega_tanh = dNdt_tanh * (2.0 * np.pi / TICKS_PER_REV)

# ==========================================
# SAVITZKY-GOLAY FIT
# ==========================================

if SG_WINDOW_SIZE >= len(N):
    SG_WINDOW_SIZE = len(N) - 1

if SG_WINDOW_SIZE % 2 == 0:
    SG_WINDOW_SIZE -= 1

if SG_WINDOW_SIZE <= SG_POLYNOMIAL_DEGREE:
    SG_WINDOW_SIZE = SG_POLYNOMIAL_DEGREE + 3
    if SG_WINDOW_SIZE % 2 == 0:
        SG_WINDOW_SIZE += 1

dt = np.mean(np.diff(t))

N_sg = savgol_filter(
    N,
    window_length=SG_WINDOW_SIZE,
    polyorder=SG_POLYNOMIAL_DEGREE
)

dNdt_sg = savgol_filter(
    N,
    window_length=SG_WINDOW_SIZE,
    polyorder=SG_POLYNOMIAL_DEGREE,
    deriv=1,
    delta=dt
)

omega_sg = dNdt_sg * (2.0 * np.pi / TICKS_PER_REV)

# ==========================================
# RAW ENCODER VELOCITY: CENTRAL DIFFERENCE
# ==========================================

# Interior points: second-order central differences using
# actual timestamps (handles small sampling-time variations).
# Endpoints: one-sided finite differences.
# Units: ticks/second, then radians/second.
dNdt_raw = np.gradient(N, t, edge_order=2)
omega_raw = dNdt_raw * (2.0 * np.pi / TICKS_PER_REV)

# ==========================================
# FIT QUALITY METRICS
# ==========================================

def fit_metrics(actual, fitted):
    residuals = actual - fitted
    rmse = np.sqrt(np.mean(residuals**2))
    ss_res = np.sum(residuals**2)
    ss_tot = np.sum((actual - np.mean(actual))**2)
    r_squared = 1 - ss_res / ss_tot
    max_error = np.max(np.abs(residuals))
    return rmse, r_squared, max_error

rmse_tanh, r2_tanh, maxerr_tanh = fit_metrics(N, N_tanh)
rmse_sg, r2_sg, maxerr_sg = fit_metrics(N, N_sg)

print("\n========== TANH FIT RESULTS ==========")
print(
    f"N(t) = {a_fit:.6f} * tanh({b_fit:.6f} * (t - {c_fit:.6f})) + {d_fit:.6f}"
)
print(f"R-squared:     {r2_tanh:.6f}")
print(f"RMSE:          {rmse_tanh:.6f} ticks")
print(f"Max error:     {maxerr_tanh:.6f} ticks")
print("======================================\n")

print("======= SAVITZKY-GOLAY RESULTS =======")
print(f"Window size:   {SG_WINDOW_SIZE}")
print(f"Polynomial:    {SG_POLYNOMIAL_DEGREE}")
print(f"R-squared:     {r2_sg:.6f}")
print(f"RMSE:          {rmse_sg:.6f} ticks")
print(f"Max error:     {maxerr_sg:.6f} ticks")
print("======================================\n")

# ==========================================
# ONE SINGLE POPUP WITH 3 SUBPLOTS
# ==========================================

fig, (ax1, ax2, ax3) = plt.subplots(
    3, 1,
    figsize=(13, 16),
    sharex=True
)

# ==========================================
# SUBPLOT 1: RAW ENCODER TICKS VS TIME
# ==========================================

ax1.plot(
    time,
    ticks,
    color="blue",
    linewidth=2,
    label="Encoder ticks"
)

ax1.axvspan(
    pwm_on_time,
    pwm_off_time,
    color="green",
    alpha=0.10,
    label="50% PWM applied"
)

ax1.axvline(
    pwm_on_time,
    color="green",
    linestyle="--",
    linewidth=1.8,
    label=f"PWM ON: {pwm_on_time:.3f} ms"
)

ax1.axvline(
    pwm_off_time,
    color="red",
    linestyle="--",
    linewidth=1.8,
    label=f"PWM OFF: {pwm_off_time:.3f} ms"
)

if first_movement_time is not None:
    ax1.scatter(
        first_movement_time,
        first_movement_ticks,
        color="orange",
        s=80,
        zorder=6,
        label=f"First movement: {first_movement_time:.3f} ms"
    )

if final_stable_time is not None:
    ax1.scatter(
        final_stable_time,
        final_stable_ticks,
        color="purple",
        s=90,
        zorder=7,
        label=f"Movement stops: {final_stable_time:.3f} ms"
    )

    ax1.annotate(
        "Movement stops",
        xy=(final_stable_time, final_stable_ticks),
        xytext=(-95, -45),
        textcoords="offset points",
        arrowprops=dict(
            arrowstyle="->",
            color="purple"
        ),
        fontsize=10,
        color="purple"
    )

results = (
    f"PWM ON: {pwm_on_time:.3f} ms\n"
    f"PWM OFF: {pwm_off_time:.3f} ms\n"
    f"Pulse: {pulse_duration:.3f} ms\n"
    f"Final position: {final_ticks} ticks\n"
    f"Post-OFF movement: {post_stop_ticks:+d} ticks"
)

if first_movement_time is not None:
    results += (
        f"\nResponse delay: "
        f"{first_movement_time - pwm_on_time:.3f} ms"
    )

if final_stable_time is not None:
    results += (
        f"\nMovement stops: {final_stable_time:.3f} ms"
    )

ax1.text(
    0.02,
    0.97,
    results,
    transform=ax1.transAxes,
    fontsize=10,
    verticalalignment="top",
    bbox=dict(
        boxstyle="round",
        facecolor="white",
        edgecolor="gray",
        alpha=0.9
    )
)

ax1.set_ylabel("Encoder ticks", fontsize=12)
ax1.set_title("Raw Encoder Ticks vs Time", fontsize=14)
ax1.grid(True, alpha=0.3)
ax1.legend(loc="upper left", bbox_to_anchor=(1.02, 1))

# ==========================================
# SUBPLOT 2: POSITION COMPARISON
# ==========================================

# Draw both fits first so the measured encoder data
# remains visible above them (especially above SG).
ax2.plot(
    t_ms,
    N_tanh,
    color="tab:orange",
    linewidth=2.2,
    label="Tanh fit",
    zorder=2
)

ax2.plot(
    t_ms,
    N_sg,
    color="tab:green",
    linewidth=2.0,
    linestyle="--",
    label="Savitzky-Golay fit",
    zorder=3
)

# Original measured ticks plotted LAST / ON TOP.
# Small spaced markers help distinguish original
# measurements from the nearly identical SG curve.
ax2.plot(
    t_ms,
    N,
    color="tab:blue",
    linewidth=1.0,
    alpha=0.9,
    marker=".",
    markersize=2.5,
    markevery=25,
    label="Original encoder ticks (measured)",
    zorder=5
)

fit_box = (
    "Tanh fit:\n"
    f"R² = {r2_tanh:.6f}\n"
    f"RMSE = {rmse_tanh:.3f} ticks\n\n"
    "Savitzky-Golay:\n"
    f"R² = {r2_sg:.6f}\n"
    f"RMSE = {rmse_sg:.3f} ticks"
)

ax2.text(
    0.02,
    0.97,
    fit_box,
    transform=ax2.transAxes,
    verticalalignment="top",
    fontsize=10,
    bbox=dict(facecolor="white", alpha=0.9)
)

ax2.set_ylabel("Encoder ticks", fontsize=12)
ax2.set_title("Position vs Time: Tanh Fit vs Savitzky-Golay", fontsize=14)
ax2.grid(True, alpha=0.3)
ax2.legend(loc="upper left", bbox_to_anchor=(1.02, 1))

# ==========================================
# SUBPLOT 3: ANGULAR VELOCITY COMPARISON
# ==========================================

# Scatter raw central-difference velocity for the SAME interval
# as every other plot (common x-axis limits are applied below).
ax3.scatter(
    t_ms,
    omega_raw,
    color="gray",
    s=9,
    alpha=0.7,
    zorder=1,
    label="Raw encoder velocity (central difference)"
)

ax3.plot(
    t_ms,
    omega_tanh,
    linewidth=2.2,
    label="Angular velocity from tanh fit"
)

ax3.plot(
    t_ms,
    omega_sg,
    linewidth=2.0,
    linestyle="--",
    label="Angular velocity from Savitzky-Golay"
)

ax3.axhline(
    0,
    color="gray",
    linestyle=":",
    linewidth=1
)

ax3.set_xlabel("Time (ms)", fontsize=12)
ax3.set_ylabel("Angular velocity (rad/s)", fontsize=12)
ax3.set_title("Angular Velocity vs Time", fontsize=14)
ax3.grid(True, alpha=0.3)
ax3.legend(loc="upper left", bbox_to_anchor=(1.02, 1))

# ==========================================
# PWM MARKERS ON ALL SUBPLOTS
# ==========================================

for axis in (ax1, ax2, ax3):
    axis.axvline(
        pwm_on_time,
        color="green",
        linestyle="--",
        linewidth=1.5
    )

    axis.axvline(
        pwm_off_time,
        color="red",
        linestyle="--",
        linewidth=1.5
    )

    axis.axvspan(
        pwm_on_time,
        pwm_off_time,
        color="green",
        alpha=0.07
    )

    axis.set_xlim(PLOT_START_MS, PLOT_END_MS)

# ==========================================
# SAVE + SHOW
# ==========================================

plt.tight_layout()

plt.savefig(
    BASE_DIR / "motor_all_plots_every_other_sample.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()
