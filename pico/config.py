# config.py — every number an instructor might want to change lives here.
#
# BVM Ventilation Trainer for Raspberry Pi Pico (MicroPython)
# TRAINING USE ONLY. This is not a medical device and must never be
# connected to a real patient. See README.md.
#
# Clinical targets below come from the 2025 AHA Guidelines for CPR and ECC
# (adult and pediatric BLS) and the 2025 AHA/AAP neonatal update.
# Pressure warning limits are teaching thresholds drawn from the airway
# literature (gastric insufflation risk rises above ~15-20 cmH2O during face
# mask ventilation). They are deliberately conservative and an instructor
# can change them.

# ---------------------------------------------------------------- pins ----
# Airway pressure sensor: sits on the patient side of the valve, between the
# BVM patient valve and the mask / test lung. This is the main sensor.
AIRWAY_ADC_PIN = 26          # GP26 / ADC0

# Bag pressure sensor: tube into the self-inflating bag. Optional.
# Set to None if you do not fit it.
BAG_ADC_PIN = 27             # GP27 / ADC1

# OLED display (SSD1306, 128x64, I2C). Optional: the trainer keeps working
# and prints to USB serial if no display answers.
I2C_ID = 0
I2C_SDA_PIN = 4              # GP4
I2C_SCL_PIN = 5              # GP5
I2C_FREQ = 400000
OLED_ADDR = 0x3C
OLED_WIDTH = 128
OLED_HEIGHT = 64

# Mode button (to GND, internal pull-up). Short press = next mode,
# long press = show session summary, very long press = reset session.
BUTTON_PIN = 15              # GP15

# Optional piezo buzzer for the breath metronome. None = no buzzer.
BUZZER_PIN = None            # e.g. 16

# ------------------------------------------------------- sensor model ----
# Default: NXP MPXV5010 (0-10 kPa, analog, 5 V supply).
#   Vout = Vs * (0.09 * P_kPa + 0.04)     (datasheet transfer function)
# The sensor runs on 5 V (VBUS) but the Pico ADC must never see more than
# 3.3 V, so Vout MUST go through a voltage divider.
# With R_top = 10k and R_bottom = 20k the ratio is 20/30 = 0.667, so the
# 4.7 V full-scale output becomes ~3.13 V at the ADC pin.
SENSOR_SUPPLY_V = 5.0
DIVIDER_RATIO = 20.0 / 30.0   # V_adc = V_sensor * DIVIDER_RATIO
ADC_REF_V = 3.3
SENSOR_SENS = 0.09           # fraction of Vs per kPa
SENSOR_OFFSET = 0.04         # fraction of Vs at 0 kPa
KPA_TO_CMH2O = 10.1972

# On start-up the trainer averages this many samples with the bag untouched
# to learn the sensor's real zero (every sensor's offset is a bit different).
ZERO_SAMPLES = 200

# -------------------------------------------------------------- timing ----
SAMPLE_PERIOD_MS = 10        # 100 samples per second
DISPLAY_PERIOD_MS = 200      # redraw the screen 5x per second
LOG_TO_SERIAL = True         # CSV lines on USB serial for later analysis

# ----------------------------------------------------- breath detection ----
FILTER_ALPHA = 0.3           # low-pass smoothing (0..1, lower = smoother)
BREATH_START_CMH2O = 3.0     # rise above the resting level that starts a breath
BREATH_END_CMH2O = 1.5       # minimum "fallen back" level (see breath_detector)
MIN_BREATH_MS = 150          # shorter pulses are bumps, not breaths
DRIFT_ALPHA = 0.001         # how slowly the resting level may creep upward

# Bag-squeeze detection (only if BAG_ADC_PIN is set)
BAG_SQUEEZE_CMH2O = 4.0
SEAL_WINDOW_MS = 600         # a squeeze with no airway breath within this
                             # window is reported as a mask leak

# ---------------------------------------------------------------- modes ----
# rate_*: breaths per minute.  ti_*: inspiratory (squeeze) time in seconds.
# pip_max: peak pressure above which the trainer warns (cmH2O).
# pip_min: below this rise the breath probably did not inflate the lung.
MODES = [
    {
        "name": "ADULT",
        # AHA 2025: 1 breath every 6 s (10/min) with a pulse, or with an
        # advanced airway during CPR. The 9-11 "good" band is a trainer choice.
        "rate_target": 10, "rate_low": 9, "rate_high": 11,
        "ti_min": 0.7, "ti_max": 1.5,   # "give each breath over about 1 s"
        "pip_min": 8.0, "pip_max": 20.0,
    },
    {
        "name": "CHILD",
        # AHA/AAP 2025: 1 breath every 2-3 s (20-30/min) for infants and
        # children with a pulse, or with an advanced airway during CPR.
        "rate_target": 25, "rate_low": 20, "rate_high": 30,
        "ti_min": 0.5, "ti_max": 1.2,
        "pip_min": 6.0, "pip_max": 20.0,
    },
    {
        "name": "NEWBORN",
        # AHA/AAP 2025 neonatal: 30-60 inflations per minute.
        # Pressure limits here are placeholders: set them from your NRP /
        # local protocol before teaching with this mode.
        "rate_target": 40, "rate_low": 30, "rate_high": 60,
        "ti_min": 0.3, "ti_max": 1.0,
        "pip_min": 5.0, "pip_max": 30.0,
    },
]
DEFAULT_MODE = 0

# A pause longer than this many target intervals triggers "BREATHE NOW".
LATE_FACTOR = 1.5
