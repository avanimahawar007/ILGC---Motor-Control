# ILGC---Motor-Control

Motors and everything related to them.

## Repository Structure

```text
.
├── balancing_bot/
│   └── momentofinertia.m              # Two-axis flywheel moment of inertia calculation
└── motor/
    ├── motormoveticks/                # 1-rev (2707 ticks) P-control (95% -> 5% PWM)
    │   ├── motormoveticks.ino         # Arduino sketch (Serial Plotter output)
    │   └── motor_p_control.txt        # 5-trial 1-rev P-control serial log (Trial, Time_ms, Ticks, Angle, RPM, PWM)
    ├── position_control_1rev/         # 1-rev position control (5-column CSV + Matplotlib plots)
    │   ├── pos_control_motor_1.txt    # 2707-tick (360°) serial log (PWM 19% -> 5% -> 0%)
    │   ├── bblink.py                  # Plots position, 0-360° angle, PWM, and target zoom
    │   └── plots/                     # Saved figures from bblink.py (1288-tick / 171.3° run)
    ├── p_control_2rev/                # 2-rev (5414 ticks) Kp=0.02 P-control (40% max PWM, 4-column CSV)
    │   ├── p_control_2rev.ino         # Arduino sketch (originally motormoveticks.ino)
    │   └── andy_show_graphs.txt       # Recorded serial output from p_control_2rev.ino
    ├── pd_gain_test/                  # Standalone PD gain sanity-check script
    │   └── motor_test.py              # Computes minimum speed across target ticks for Kp/Kd test
    ├── ticks_vs_time/                 # 10 kHz step-response & stopping-distance experiment (50% PWM, 250 ms)
    │   ├── ticks_vs_time.ino          # Arduino sketch (100 ms baseline, 250 ms 50% PWM, 250 ms coast)
    │   ├── ticks_vs_time.txt          # 6001-sample 10 kHz serial capture
    │   ├── ticks_vs_time.py           # 3-subplot analysis (raw ticks, tanh vs. Savitzky-Golay, angular velocity)
    │   └── Figure_1.png               # Rendered 3-subplot comparison (SAMPLE_STEP = 6)
    ├── motor_stopping_distance/       # Refactored 10 kHz stopping-distance Arduino sketch
    │   └── motor_stopping_distance.ino
    └── multi_pwm_stopping_distance/   # Multi-PWM (10%–100%) stopping-distance sweep
        ├── multiple_pwm_sd.txt        # 10-run 2 kHz serial capture (10%–100% PWM, 250 ms pulse)
        ├── plot_multi_pwm_stopping_distance.py  # Plots step responses and computes coasting distance
        └── step_response_multiple_pwms.png      # Rendered multi-PWM position & stopping-distance plot
```

## Notes

- All Arduino `.ino` sketches are placed in folders matching their sketch name so they open and compile cleanly in the Arduino IDE.
- Python plotting scripts resolve their input data files relative to the script directory (`Path(__file__).resolve().parent`) and require `pandas`, `matplotlib`, `numpy`, and `scipy`.
- Full iteration history of `motor/ticks_vs_time/ticks_vs_time.py` (raw overlay, central-difference velocity, windowed scatter, and adjustable downsampling/interval) is preserved in the Git commit history.
