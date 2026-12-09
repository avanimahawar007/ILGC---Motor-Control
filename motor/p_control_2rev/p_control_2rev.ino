
#include <Arduino.h>
#include <mbed.h>
#include <math.h>

// ==========================================
// PIN DEFINITIONS
// ==========================================

#define MOTOR_PWM_PIN 1
#define MOTOR_DIR_PIN 0

#define ENC_PIN_A 3
#define ENC_PIN_B 2

// ==========================================
// MOTOR SETTINGS
// ==========================================

#define TARGET_TICKS 5414
#define TICKS_PER_REV 2707.0f

// ==========================================
// ENCODER VARIABLES
// ==========================================

volatile int32_t ticks = 0;
volatile uint8_t prev_state = 0;

const int8_t step_table[16] = {
    0, -1, 1, 0,
    1, 0, 0, -1,
    -1, 0, 0, 1,
    0, 1, -1, 0
};

// ==========================================
// MOTOR INITIALIZATION
// ==========================================

mbed::PwmOut motor_pwm(digitalPinToPinName(MOTOR_PWM_PIN));

void motor_init() {

    pinMode(MOTOR_DIR_PIN, OUTPUT);
    digitalWrite(MOTOR_DIR_PIN, LOW);

    // 20 kHz PWM
    motor_pwm.period_us(50);

    motor_pwm.write(0.0f);
}

// ==========================================
// MOTOR SPEED CONTROL
// ==========================================

void motor_set_speed(float percent) {

    percent = constrain(percent, -100.0f, 100.0f);

    // Stop PWM before changing direction
    motor_pwm.write(0.0f);

    // Positive = forward, negative = reverse
    digitalWrite(MOTOR_DIR_PIN, percent < 0.0f);

    // Preserve fractional PWM
    float duty = fabsf(percent) / 100.0f;

    motor_pwm.write(duty);
}

// ==========================================
// ENCODER INTERRUPT
// ==========================================

void encoder_isr() {

    uint8_t state =
        (digitalRead(ENC_PIN_A) << 1) |
        digitalRead(ENC_PIN_B);

    ticks += step_table[(prev_state << 2) | state];

    prev_state = state;
}

// ==========================================
// ENCODER INITIALIZATION
// ==========================================

void encoder_init() {

    pinMode(ENC_PIN_A, INPUT_PULLUP);
    pinMode(ENC_PIN_B, INPUT_PULLUP);

    prev_state =
        (digitalRead(ENC_PIN_A) << 1) |
        digitalRead(ENC_PIN_B);

    attachInterrupt(
        digitalPinToInterrupt(ENC_PIN_A),
        encoder_isr,
        CHANGE
    );

    attachInterrupt(
        digitalPinToInterrupt(ENC_PIN_B),
        encoder_isr,
        CHANGE
    );
}

// ==========================================
// GET ENCODER COUNT
// ==========================================

int32_t encoder_get_count() {

    noInterrupts();

    int32_t current_ticks = ticks;

    interrupts();

    return current_ticks;
}

// ==========================================
// RESET ENCODER
// ==========================================

void encoder_reset() {

    noInterrupts();

    ticks = 0;

    interrupts();
}

// ==========================================
// MAIN SETUP
// ==========================================

void setup() {

    Serial.begin(115200);
    delay(5000);

    motor_init();
    encoder_init();
    encoder_reset();

    // ======================================
    // P CONTROLLER SETTINGS
    // ======================================

    float K_p = 0.02f;

    const float MAX_PWM = 40.0f;
    const float MIN_FORWARD_PWM = 5.0f;
    const float MIN_REVERSE_PWM = 6.0f;

    // ======================================
    // CSV HEADER
    // ======================================

    Serial.println(
        "Time_ms,Encoder_Ticks,Target_Ticks,PWM_percent"
    );

    unsigned long start_time = millis();

    // ======================================
    // P CONTROL FOR 15 SECONDS
    // ======================================

    while (millis() - start_time < 15000) {

        int32_t current_ticks = encoder_get_count();

        // Position error
        float p_error = TARGET_TICKS - current_ticks;

        // Proportional controller
        float speed = K_p * p_error;

        // Maximum PWM limit
        speed = constrain(speed, -MAX_PWM, MAX_PWM);

        // Minimum nonzero PWM
        if (speed > 0.0f && speed < MIN_FORWARD_PWM) {
            speed = MIN_FORWARD_PWM;
        }
        else if (speed < 0.0f && speed > -MIN_REVERSE_PWM) {
            speed = -MIN_REVERSE_PWM;
        }

        // Apply motor command
        motor_set_speed(speed);

        // ==================================
        // CSV DATA
        // ==================================

        Serial.print(millis() - start_time);
        Serial.print(",");

        Serial.print(current_ticks);
        Serial.print(",");

        Serial.print(TARGET_TICKS);
        Serial.print(",");

        Serial.println(speed, 3);

        delay(10);
    }

    // ======================================
    // STOP MOTOR
    // ======================================

    motor_set_speed(0);

    // ======================================
    // RECORD 3 SECONDS AFTER STOPPING
    // ======================================

    for (int i = 0; i < 300; i++) {

        int32_t current_ticks = encoder_get_count();

        Serial.print(millis() - start_time);
        Serial.print(",");

        Serial.print(current_ticks);
        Serial.print(",");

        Serial.print(TARGET_TICKS);
        Serial.print(",");

        Serial.println(0);

        delay(10);
    }

    // ======================================
    // END OF EXPERIMENT
    // ======================================

    Serial.println("END_OF_DATA");
}

// ==========================================
// MAIN LOOP
// ==========================================

void loop() {

    // Experiment runs once inside setup()
}
