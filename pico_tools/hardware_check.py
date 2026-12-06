# hardware_check.py — run this ONCE in Thonny to test every wire.
#
# How to use:
#   1. Upload the 6 files in pico/ to the Pico as usual.
#   2. Open THIS file in Thonny (it can stay on your laptop) and press Run.
#   3. Follow the instructions it prints in the Shell.
#
# It checks, one part at a time:
#   I2C bus (sensor + screen) -> pressure sensor -> screen -> LEDs ->
#   buzzer -> the 4 buttons
# and prints PASS / CHECK for each, with what to look at if something fails.
#
# It does not change any files and is not needed by the trainer itself.

import time
from machine import I2C, Pin

import config as cfg

results = []


def report(name, ok, hint=""):
    results.append((name, ok))
    print("  [%s] %s" % ("PASS" if ok else "CHECK", name))
    if not ok and hint:
        print("         -> " + hint)


def heading(text):
    print("\n=== " + text + " ===")


# ------------------------------------------------------------------ 1. I2C
heading("1. I2C bus (GP4 = data, GP5 = clock)")
i2c = I2C(cfg.I2C_ID, sda=Pin(cfg.I2C_SDA_PIN), scl=Pin(cfg.I2C_SCL_PIN),
          freq=100000)          # slow and safe for testing
found = i2c.scan()
print("  devices found:", [hex(a) for a in found])
oled_addr = None
for a in cfg.OLED_ADDRS:
    if a in found:
        oled_addr = a
bme_found = cfg.AIRWAY_SENSOR_ADDR in found
report("pressure sensor (BME280) answers at 0x77", bme_found,
       "check BME280 VIN->3V3 rail, GND->GND rail, SCK->GP5, SDI->GP4")
report("screen (OLED) answers at 0x3D or 0x3C", oled_addr is not None,
       "check OLED Vin, GND, Clk->GP5 row, Data->GP4 row; "
       "press the taped connector firmly onto the pins")
if not found:
    print("  Nothing answered at all: the GP4/GP5 wires or the power rails")
    print("  are the problem, not the parts. Check the +3V3 and GND wires first.")

# ---------------------------------------------------------- 2. pressure
if bme_found:
    heading("2. Pressure sensor")
    from sensors import BME280, PressureSensor
    try:
        chip = BME280(i2c, cfg.AIRWAY_SENSOR_ADDR)
        s = PressureSensor(chip)
        zero_hpa, spread = s.calibrate_zero(50, time.sleep_ms)
        print("  room air = %.1f hPa (normal indoors: about 980-1040)" % zero_hpa)
        report("room pressure looks normal", 950 < zero_hpa < 1060,
               "a strange value usually means a bad SDI/SCK connection")
        print("  For the next 8 seconds, BLOW GENTLY into the sensor tube")
        print("  (or press a finger on the BME280's tiny metal can if no tube yet).")
        peak = 0.0
        t_end = time.ticks_add(time.ticks_ms(), 8000)
        while time.ticks_diff(t_end, time.ticks_ms()) > 0:
            p = s.read()
            if p > peak:
                peak = p
            print("  pressure: %6.1f cmH2O   (max so far %.1f)" % (p, peak))
            time.sleep_ms(250)
        report("pressure rose when you blew (more than 2 cmH2O)", peak > 2.0,
               "if the sensor is in its chamber: check the chamber and tube "
               "for leaks (hot glue)")
    except OSError as e:
        report("pressure sensor reads", False, str(e))

# ------------------------------------------------------------- 3. screen
if oled_addr is not None:
    heading("3. Screen")
    import display as ui
    try:
        oled = ui.SSD1306(i2c, cfg.OLED_WIDTH, cfg.OLED_HEIGHT, oled_addr)
        oled.fill(0)
        oled.text("HARDWARE CHECK", 8, 8)
        oled.big_text("OK", 40, 26, 3)
        oled.show()
        print("  The screen should now say HARDWARE CHECK / OK.")
        report("screen accepted the picture", True)
    except OSError as e:
        report("screen draws", False,
               "the taped ribbon is probably loose: " + str(e))


def out_pin(num):
    if num is None:
        return None
    try:
        return Pin(num, Pin.OUT)
    except (ValueError, TypeError):
        return None


# --------------------------------------------------------------- 4. LEDs
heading("4. LEDs (watch the board)")
for label, num in (("LED1 (kit, breath)", cfg.LED_BREATH_PIN),
                   ("LED2 (kit, warning)", cfg.LED_WARNING_PIN),
                   ("Pico W green LED", cfg.ONBOARD_LED)):
    pin = out_pin(num)
    if pin is None:
        print("  %s: not configured" % label)
        continue
    print("  blinking %s 3 times..." % label)
    for _ in range(3):
        pin.value(1)
        time.sleep_ms(250)
        pin.value(0)
        time.sleep_ms(250)
print("  If a kit LED did not blink, its jumper is not on the GP pin in config.py")

# ------------------------------------------------------------- 5. buzzer
heading("5. Buzzer")
bz = out_pin(cfg.BUZZER_PIN)
if bz is None:
    print("  no buzzer pin configured")
else:
    on = 1 if cfg.BUZZER_ACTIVE_HIGH else 0
    bz.value(1 - on)
    print("  Now it should be QUIET for 1 second...")
    time.sleep_ms(1000)
    print("  ...then beep 3 times.")
    for _ in range(3):
        bz.value(on)
        time.sleep_ms(150)
        bz.value(1 - on)
        time.sleep_ms(250)
    print("  Beeped when it should be quiet?  -> set BUZZER_ACTIVE_HIGH = False")
    print("  No sound at all?                -> BEEP jumper not on GP%d" % cfg.BUZZER_PIN)

# ------------------------------------------------------------ 6. buttons
heading("6. Buttons: press K1, K2, K3, K4 one at a time (15 seconds)")
buttons = {}
for name, num in cfg.BUTTON_PINS.items():
    if num is not None:
        p = Pin(num, Pin.IN, Pin.PULL_DOWN)
        buttons[name] = (p, p.value(), num)
seen = set()
t_end = time.ticks_add(time.ticks_ms(), 15000)
while time.ticks_diff(t_end, time.ticks_ms()) > 0 and len(seen) < len(buttons):
    for name, (p, idle, num) in buttons.items():
        if p.value() != idle and name not in seen:
            seen.add(name)
            print("  pressed: %-8s (GP%d)" % (name, num))
    time.sleep_ms(20)
for name, (p, idle, num) in buttons.items():
    report("button '%s' on GP%d" % (name, num), name in seen,
           "its jumper is not on GP%d, or that button was not pressed" % num)

# ------------------------------------------------------------- summary
heading("Summary")
bad = [n for n, ok in results if not ok]
if bad:
    print("  %d thing(s) to check:" % len(bad))
    for n in bad:
        print("   - " + n)
else:
    print("  Everything passed. Run main.py to start the trainer.")
