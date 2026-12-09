
#include <Arduino.h>
#include <mbed.h>
#include <math.h>

// ==========================================
// PIN CONFIGURATION
// ==========================================

#define MOTOR_PWM_PIN 1
#define MOTOR_DIR_PIN 0

#define ENC_PIN_A 3
#define ENC_PIN_B 2

// ==========================================
// EXPERIMENT SETTINGS
// ==========================================

const uint32_t BASELINE_US = 100000;     // 100 ms
const uint32_t PWM_DURATION_US = 250000; // 250 ms
const uint32_t COAST_US = 250000;        // 250 ms

const uint32_t SAMPLE_INTERVAL_US = 100; // 10 kHz

const float PWM_PERCENT = 50.0f;

// 100 + 250 + 250 = 600 ms
const uint32_t TOTAL_DURATION_US =
    BASELINE_US + PWM_DURATION_US + COAST_US;

// Approximately 6001 samples, with extra capacity
#define MAX_SAMPLES 6100

// ==========================================
// MOTOR PWM
// ==========================================

mbed::PwmOut motor_pwm(
    digitalPinToPinName(MOTOR_PWM_PIN)
);

void motor_set_speed(float percent) {

    percent = constrain(percent, -100.0f, 100.0f);

    if (percent >= 0.0f) {
        digitalWrite(MOTOR_DIR_PIN, LOW);
    } else {
        digitalWrite(MOTOR_DIR_PIN, HIGH);
    }

    motor_pwm.write(fabsf(percent) / 100.0f);
}

// ==========================================
// QUADRATURE ENCODER
// ==========================================

volatile int32_t ticks = 0;
volatile uint8_t encoder_state = 0;

// Quadrature decoding lookup table
const int8_t transition_table[16] = {
     0, -1,  1,  0,
     1,  0,  0, -1,
    -1,  0,  0,  1,
     0,  1, -1,  0
};

void encoderISR() {

    uint8_t a = digitalRead(ENC_PIN_A);
    uint8_t b = digitalRead(ENC_PIN_B);

    uint8_t new_state = (a << 1) | b;

    uint8_t index =
        (encoder_state << 2) | new_state;

    ticks += transition_table[index];

    encoder_state = new_state;
}

int32_t read_encoder_ticks() {

    noInterrupts();
    int32_t value = ticks;
    interrupts();

    return value;
}

// ==========================================
// SAMPLE BUFFER
// ==========================================

struct Sample {
    uint32_t time_us;
    int32_t encoder_ticks;
};

Sample samples[MAX_SAMPLES];

uint32_t sample_count = 0;
uint32_t missed_slots = 0;

// ==========================================
// EVENT DATA
// ==========================================

uint32_t pwm_on_time = 0;
uint32_t pwm_off_time = 0;

int32_t pwm_on_ticks = 0;
int32_t pwm_off_ticks = 0;

// ==========================================
// CSV OUTPUT
// ==========================================

void print_csv_row(
    uint32_t time_us,
    int32_t encoder_ticks,
    float pwm_percent,
    const char* event
) {

    Serial.print(time_us);
    Serial.print(",");

    Serial.print(encoder_ticks);
    Serial.print(",");

    Serial.print(pwm_percent, 1);
    Serial.print(",");

    Serial.println(event);
}

void print_results() {

    Serial.println(
        "Time_us,Encoder_Ticks,PWM_percent,Event"
    );

    bool on_printed = false;
    bool off_printed = false;

    for (uint32_t i = 0; i < sample_count; i++) {

        uint32_t current_time = samples[i].time_us;

        // Insert PWM ON event at its actual timestamp
        if (!on_printed && current_time >= pwm_on_time) {

            print_csv_row(
                pwm_on_time,
                pwm_on_ticks,
                PWM_PERCENT,
                "PWM_ON"
            );

            on_printed = true;
        }

        // Insert PWM OFF event at its actual timestamp
        if (!off_printed && current_time >= pwm_off_time) {

            print_csv_row(
                pwm_off_time,
                pwm_off_ticks,
                0.0f,
                "PWM_OFF"
            );

            off_printed = true;
        }

        float pwm_value = 0.0f;

        if (
            current_time >= pwm_on_time &&
            current_time < pwm_off_time
        ) {
            pwm_value = PWM_PERCENT;
        }

        print_csv_row(
            current_time,
            samples[i].encoder_ticks,
            pwm_value,
            "SAMPLE"
        );
    }

    if (!on_printed) {
        print_csv_row(
            pwm_on_time,
            pwm_on_ticks,
            PWM_PERCENT,
            "PWM_ON"
        );
    }

    if (!off_printed) {
        print_csv_row(
            pwm_off_time,
            pwm_off_ticks,
            0.0f,
            "PWM_OFF"
        );
    }

    Serial.println("END_OF_DATA");

    Serial.print("PWM ON (us): ");
    Serial.println(pwm_on_time);

    Serial.print("PWM OFF (us): ");
    Serial.println(pwm_off_time);

    Serial.print("Pulse duration (us): ");
    Serial.println(pwm_off_time - pwm_on_time);

    Serial.print("PWM ON ticks: ");
    Serial.println(pwm_on_ticks);

    Serial.print("PWM OFF ticks: ");
    Serial.println(pwm_off_ticks);

    Serial.print("Final ticks: ");
    Serial.println(read_encoder_ticks());

    Serial.print("Total samples: ");
    Serial.println(sample_count);

    Serial.print("Missed sample slots: ");
    Serial.println(missed_slots);
}

// ==========================================
// SETUP: RUN EXPERIMENT ONCE
// ==========================================

void setup() {

    Serial.begin(115200);

    pinMode(MOTOR_DIR_PIN, OUTPUT);

    pinMode(ENC_PIN_A, INPUT_PULLUP);
    pinMode(ENC_PIN_B, INPUT_PULLUP);

    // 20 kHz PWM frequency
    motor_pwm.period_us(50);

    motor_set_speed(0.0f);

    // Read initial quadrature state
    encoder_state =
        (digitalRead(ENC_PIN_A) << 1) |
        digitalRead(ENC_PIN_B);

    attachInterrupt(
        digitalPinToInterrupt(ENC_PIN_A),
        encoderISR,
        CHANGE
    );

    attachInterrupt(
        digitalPinToInterrupt(ENC_PIN_B),
        encoderISR,
        CHANGE
    );

    delay(2000);

    // Reset encoder
    noInterrupts();
    ticks = 0;
    interrupts();

    sample_count = 0;
    missed_slots = 0;

    bool pwm_started = false;
    bool pwm_stopped = false;

    uint32_t experiment_start = micros();
    uint32_t next_sample_time = experiment_start;

    // ======================================
    // HIGH-SPEED DATA ACQUISITION
    // ======================================

    while (true) {

        uint32_t now = micros();

        uint32_t elapsed = now - experiment_start;

        // ----------------------------------
        // MOTOR STATE MACHINE
        // ----------------------------------

        if (
            !pwm_started &&
            elapsed >= BASELINE_US
        ) {

            motor_set_speed(PWM_PERCENT);

            pwm_on_time = micros() - experiment_start;
            pwm_on_ticks = read_encoder_ticks();

            pwm_started = true;

        } else if (
            pwm_started &&
            !pwm_stopped &&
            elapsed >=
                BASELINE_US + PWM_DURATION_US
        ) {

            motor_set_speed(0.0f);

            pwm_off_time = micros() - experiment_start;
            pwm_off_ticks = read_encoder_ticks();

            pwm_stopped = true;
        }

        // ----------------------------------
        // RECORD ENCODER SAMPLES
        // ----------------------------------

        now = micros();

        if ((int32_t)(now - next_sample_time) >= 0) {

            if (sample_count < MAX_SAMPLES) {

                samples[sample_count].time_us =
                    now - experiment_start;

                samples[sample_count].encoder_ticks =
                    read_encoder_ticks();

                sample_count++;
            }

            // Advance to the next scheduled sample
            next_sample_time += SAMPLE_INTERVAL_US;

            // Count skipped sample slots
            while (
                (int32_t)(now - next_sample_time) >= 0
            ) {

                next_sample_time += SAMPLE_INTERVAL_US;
                missed_slots++;
            }
        }

        // ----------------------------------
        // END EXPERIMENT
        // ----------------------------------

        if (elapsed >= TOTAL_DURATION_US) {
            break;
        }
    }

    // Ensure motor is switched off
    motor_set_speed(0.0f);

    // Print only AFTER recording finishes
    print_results();
}

// ==========================================
// LOOP: NOTHING ELSE TO DO
// ==========================================

void loop() {
}
