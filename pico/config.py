# config.py — every number an instructor might want to change lives here.
#
# BVM Ventilation Trainer for Raspberry Pi Pico W (MicroPython)
# TRAINING USE ONLY. This is not a medical device and must never be
# connected to a real patient. See README.md.
#
# Hardware this file is set up for (from the team's parts):
#   * Raspberry Pi Pico W on a 52Pi "Pico Breadboard Kit" (EP-0140)
#   * Adafruit BME280 pressure sensor (#2652), I2C
#   * Adafruit 0.96" 128x64 OLED, SSD1306, STEMMA QT (#326), I2C
#   * powered by the laptop's USB cable (no battery)
#   * room air only: no oxygen tank, no reservoir bag
#
# Clinical targets below come from the 2025 AHA Guidelines for CPR and ECC
# (adult and pediatric BLS) and the 2025 AHA/AAP neonatal update.
# Pressure warning limits are teaching thresholds drawn from the airway
# literature (gastric insufflation risk rises above ~15-20 cmH2O during face
# mask ventilation). They are deliberately conservative and an instructor
# can change them.

# ------------------------------------------------------------- I2C bus ----
# The OLED and the BME280 share ONE I2C bus (two wires: SDA and SCL).
I2C_ID = 0
I2C_SDA_PIN = 4              # GP4  -> SDA on both boards (blue STEMMA wire)
I2C_SCL_PIN = 5              # GP5  -> SCL on both boards (yellow STEMMA wire)
I2C_FREQ = 400000

# BME280 addresses. Adafruit's board is 0x77; connecting its SDO pin to GND
# changes it to 0x76. The FIRST one found is the airway sensor. If a second
# BME280 is fitted (at the other address) it becomes the optional bag sensor.
AIRWAY_SENSOR_ADDR = 0x77
BAG_SENSOR_ADDR = 0x76

# Adafruit's 0.96" OLED uses 0x3D or 0x3C (set by a solder jumper on the
# back). The code tries both, so you do not need to know which.
OLED_ADDRS = (0x3D, 0x3C)
OLED_WIDTH = 128
OLED_HEIGHT = 64

# --------------------------------------------- 52Pi breadboard kit parts ----
# The kit's buttons, LEDs and buzzer are NOT connected to the Pico until you
# add jumper wires from the kit's BUTTON / LED headers to these GP pins.
# Set any of them to None if you do not wire it.
BUTTON_PINS = {
    "mode": 15,              # K1 -> GP15 : next mode (adult / child / newborn)
    "summary": 14,           # K2 -> GP14 : show / hide the session summary
    "reset": 13,             # K3 -> GP13 : start a new session (clears score)
    "zero": 12,              # K4 -> GP12 : re-zero the sensor to room air
}
BUZZER_PIN = 16              # BEEP -> GP16 (the kit's buzzer)
BUZZER_ACTIVE_HIGH = True    # if it beeps when it should be quiet, set False
LED_BREATH_PIN = 17          # LED1 -> GP17 : flashes on every breath
LED_WARNING_PIN = 18         # LED2 -> GP18 : on while a warning is shown
ONBOARD_LED = "LED"          # Pico W's own LED (needs no wiring): flashes
                             # on every breath. Use 25 on a plain Pico.

METRONOME = True             # short beep when the next breath is due

# ---------------------------------------------------------------- sensor ----
# On start-up (and when K4 is pressed) the trainer averages this many
# readings of ROOM AIR and calls that zero. Mask off the test lung!
ZERO_SAMPLES = 100           # ~1 second

# ------------------------------------------------------------- timing ----
SAMPLE_PERIOD_MS = 10        # 100 samples per second
DISPLAY_PERIOD_MS = 200      # redraw the screen 5x per second

# What to print on the USB cable (the Pico is plugged into the laptop):
#   "plot" : live pressure numbers. In Thonny open View -> Plotter to see
#            the breaths drawn as a moving graph.
#   "log"  : one CSV line per breath (paste into a spreadsheet later).
#   None   : print nothing.
SERIAL_MODE = "plot"
PLOT_EVERY = 5               # in "plot" mode, print every 5th sample (20/s)

# ----------------------------------------------------- breath detection ----
FILTER_ALPHA = 0.3           # low-pass smoothing (0..1, lower = smoother)
BREATH_START_CMH2O = 3.0     # rise above the resting level that starts a breath
BREATH_END_CMH2O = 1.5       # minimum "fallen back" level (see breath_detector)
MIN_BREATH_MS = 150          # shorter pulses are bumps, not breaths
DRIFT_ALPHA = 0.001          # how slowly the resting level may creep upward

# Bag-squeeze detection (only used if a second BME280 is found)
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
