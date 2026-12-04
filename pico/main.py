# main.py — BVM Ventilation Trainer, Raspberry Pi Pico W + MicroPython.
#
# TRAINING USE ONLY. Not a medical device. Never use on a real patient.
#
# Copy the 6 files in the pico/ folder onto the Pico. MicroPython runs
# main.py automatically whenever the Pico gets power from the laptop's USB.
#
# What happens each loop (100 times per second):
#   1. read the airway pressure (and the bag pressure, if a 2nd sensor is fitted)
#   2. the PulseDetector decides whether a breath just started or ended
#   3. the Coach judges each finished breath: rate, squeeze time, pressure
#   4. buttons, buzzer and LEDs; the screen is redrawn 5 times per second
#   5. numbers go out over USB for Thonny's Plotter (or as a CSV log)

import time

import config as cfg
import display as ui
from breath_detector import PulseDetector
from coach import Coach
from sensors import BME280, PressureSensor


class Clock:
    """A millisecond counter that never wraps around.

    time.ticks_ms() wraps (on the Pico after roughly 12 days, and the exact
    point is a MicroPython detail), so differences must go through
    ticks_diff(). We add those differences into an ordinary Python integer,
    and every other part of the program can then subtract times safely.
    """

    def __init__(self, ticks_ms, ticks_diff):
        self._ticks_ms = ticks_ms
        self._ticks_diff = ticks_diff
        self._last = ticks_ms()
        self.now = 0

    def update(self):
        t = self._ticks_ms()
        self.now += self._ticks_diff(t, self._last)
        self._last = t
        return self.now


class Button:
    """One debounced push button.

    The breadboard kit's buttons may read 1 or 0 when pressed depending on
    how the board is built, so the button learns its resting level at
    start-up (do not hold buttons while the Pico powers up) and treats the
    opposite level as "pressed". Reports a press once, when released.
    """

    DEBOUNCE_MS = 30

    def __init__(self, pin):
        self.pin = pin
        self.idle = pin.value()
        self.stable = self.idle
        self.last_change = 0

    def poll(self, now_ms):
        level = self.pin.value()
        if level != self.stable and now_ms - self.last_change > self.DEBOUNCE_MS:
            self.stable = level
            self.last_change = now_ms
            if level == self.idle:       # released -> one press
                return True
        return False


class Output:
    """An on/off pin (LED or the kit's buzzer) that can switch itself off
    after a set time. Does nothing if no pin is configured."""

    def __init__(self, pin, active_high=True):
        self.pin = pin
        self.on_level = 1 if active_high else 0
        self.off_at = None
        self.set(False)

    def set(self, on):
        if self.pin is not None:
            self.pin.value(self.on_level if on else 1 - self.on_level)

    def pulse(self, now_ms, ms):
        self.set(True)
        self.off_at = now_ms + ms

    def update(self, now_ms):
        if self.off_at is not None and now_ms >= self.off_at:
            self.set(False)
            self.off_at = None


def build_hardware():
    """Create the real Pico peripherals. Kept separate so tests can fake it."""
    from machine import I2C, Pin

    def out_pin(num):
        if num is None:
            return None
        try:
            return Pin(num, Pin.OUT)
        except (ValueError, TypeError):
            return None   # e.g. "LED" on a board that has no named LED

    hw = {"sleep_ms": time.sleep_ms,
          "ticks_ms": time.ticks_ms,
          "ticks_diff": time.ticks_diff}

    # Outputs first, so the kit's buzzer stops any power-on noise at once.
    hw["buzzer"] = Output(out_pin(cfg.BUZZER_PIN), cfg.BUZZER_ACTIVE_HIGH)
    hw["led_breath"] = Output(out_pin(cfg.LED_BREATH_PIN))
    hw["led_warning"] = Output(out_pin(cfg.LED_WARNING_PIN))
    hw["led_onboard"] = Output(out_pin(cfg.ONBOARD_LED))

    hw["buttons"] = {}
    for name, num in cfg.BUTTON_PINS.items():
        if num is not None:
            hw["buttons"][name] = Button(Pin(num, Pin.IN, Pin.PULL_DOWN))

    i2c = I2C(cfg.I2C_ID, sda=Pin(cfg.I2C_SDA_PIN), scl=Pin(cfg.I2C_SCL_PIN),
              freq=cfg.I2C_FREQ)
    found = i2c.scan()
    print("# I2C devices found:", ["0x%02X" % a for a in found])
    setup_i2c_devices(hw, i2c, found)
    return hw


def setup_i2c_devices(hw, i2c, found):
    """Find the OLED and the BME280(s) on the shared I2C bus."""
    hw["oled"] = None
    for addr in cfg.OLED_ADDRS:
        if addr in found:
            try:
                hw["oled"] = ui.SSD1306(i2c, cfg.OLED_WIDTH, cfg.OLED_HEIGHT,
                                        addr)
            except OSError as e:
                print("# OLED error:", e)
            break
    if hw["oled"] is None:
        print("# no OLED found - numbers will only go to the laptop")

    sensors = []
    for addr in (cfg.AIRWAY_SENSOR_ADDR, cfg.BAG_SENSOR_ADDR):
        if addr in found:
            try:
                chip = BME280(i2c, addr)
                print("# %s found at 0x%02X" % (chip.name, addr))
                sensors.append(PressureSensor(chip))
            except OSError as e:
                print("# sensor at 0x%02X failed:" % addr, e)
    if not sensors:
        msg = "No BME280 found"
        if hw["oled"] is not None:
            ui.draw_message(hw["oled"], msg, "Check SDA/SCL")
            show(hw["oled"])
        raise OSError(msg + ": check wiring (SDA=GP4, SCL=GP5, 3V3, GND)")
    hw["airway"] = sensors[0]
    hw["bag"] = sensors[1] if len(sensors) > 1 else None


def show(oled):
    if oled is not None:
        try:
            oled.show()
        except OSError:
            pass   # a loose display wire must not stop the trainer


def calibrate(hw):
    """Learn each sensor's zero from ROOM AIR.

    The mask must be OFF the test lung and the bag untouched. A BME280 reads
    absolute pressure (~1013 hPa), so "zero" here is simply today's room
    pressure; everything after is measured as pressure above the room.
    """
    oled = hw["oled"]
    print("# zeroing: mask off the test lung, hands off the bag")
    for attempt in range(3):
        if oled:
            ui.draw_message(oled, "ZEROING: mask", "off, hands off")
            show(oled)
        ok = True
        for name in ("airway", "bag"):
            s = hw[name]
            if s is None:
                continue
            zero_hpa, spread = s.calibrate_zero(cfg.ZERO_SAMPLES, hw["sleep_ms"])
            if zero_hpa is None:
                print("# %s sensor: no readings" % name)
                ok = False
                continue
            print("# %s zero = %.2f hPa room air (spread %.2f cmH2O)"
                  % (name, zero_hpa, spread))
            # A big spread means someone squeezed the bag during zeroing.
            if spread > 1.0:
                ok = False
        if ok:
            return True
        if oled:
            ui.draw_message(oled, "Zero unstable", "Retrying...")
            show(oled)
        hw["sleep_ms"](1000)
    print("# WARNING: zeroing never settled - check the sensor chamber")
    return False


def run(hw, max_loops=None):
    clock = Clock(hw["ticks_ms"], hw["ticks_diff"])
    sleep_ms = hw["sleep_ms"]
    oled = hw["oled"]
    airway, bag = hw["airway"], hw["bag"]
    buttons = hw["buttons"]
    buzzer = hw["buzzer"]
    leds = (hw["led_breath"], hw["led_warning"], hw["led_onboard"])

    mode_index = cfg.DEFAULT_MODE
    mode = cfg.MODES[mode_index]
    coach = Coach(mode, cfg.LATE_FACTOR, cfg.SEAL_WINDOW_MS)

    def new_detector(start, end):
        return PulseDetector(start, end, cfg.MIN_BREATH_MS, 4000,
                             cfg.FILTER_ALPHA, cfg.DRIFT_ALPHA)

    airway_det = new_detector(cfg.BREATH_START_CMH2O, cfg.BREATH_END_CMH2O)
    bag_det = (new_detector(cfg.BAG_SQUEEZE_CMH2O, cfg.BAG_SQUEEZE_CMH2O / 2)
               if bag is not None else None)

    def restart_detection():
        airway_det.reset()
        if bag_det is not None:
            bag_det.reset()

    view = "live"
    next_sample = clock.update()
    next_draw = next_sample
    metronome_fired = False
    loops = 0

    if cfg.SERIAL_MODE == "log":
        print("t_ms,event,rate_bpm,pip,peep,ti_s,message")

    while max_loops is None or loops < max_loops:
        now = clock.update()
        if now < next_sample:
            sleep_ms(1)
            continue
        loops += 1
        next_sample += cfg.SAMPLE_PERIOD_MS
        if now - next_sample > 100:
            next_sample = now   # we fell far behind: skip ahead, don't race

        # ---- 1+2: sensors and breath detection
        p_airway = airway.read()
        was_active = airway_det.active
        pulse = airway_det.update(now, p_airway)
        if airway_det.active and not was_active:
            coach.on_airway_breath_start(now)

        p_bag = 0.0
        if bag_det is not None:
            p_bag = bag.read()
            bag_was = bag_det.active
            bag_det.update(now, p_bag)
            if bag_det.active and not bag_was:
                coach.on_bag_squeeze_start(now)

        # ---- 3: coaching
        if pulse is not None:
            rep = coach.on_breath(pulse)
            metronome_fired = False
            leds[0].pulse(now, 200)
            leds[2].pulse(now, 200)
            if cfg.SERIAL_MODE == "log":
                print("%d,breath,%s,%.1f,%.1f,%.2f,%s" % (
                    now, "" if rep.rate is None else "%.1f" % rep.rate,
                    pulse.peak, pulse.floor_before, pulse.duration_s,
                    rep.message))
        if coach.tick(now) and cfg.SERIAL_MODE == "log":
            print("%d,leak,,,,,%s" % (now, coach.message))

        # ---- 4: buzzer + LEDs
        if (cfg.METRONOME and coach.cue_fraction(now) >= 1.0
                and not metronome_fired):
            buzzer.pulse(now, 60)        # "time for the next breath"
            metronome_fired = True
        buzzer.update(now)
        leds[0].update(now)
        leds[2].update(now)
        leds[1].set(coach.is_warning())

        # ---- buttons: K1 mode, K2 summary, K3 new session, K4 re-zero
        pressed = [n for n, b in buttons.items() if b.poll(now)]
        if "mode" in pressed:
            mode_index = (mode_index + 1) % len(cfg.MODES)
            mode = cfg.MODES[mode_index]
            coach.set_mode(mode)
            restart_detection()
            view = "live"
            print("# mode", mode["name"])
        if "summary" in pressed:
            view = "live" if view == "summary" else "summary"
            print("# summary", coach.stats.summary())
        if "reset" in pressed:
            coach.set_mode(mode)
            restart_detection()
            view = "live"
            print("# new session")
        if "zero" in pressed:
            calibrate(hw)
            restart_detection()
            next_sample = clock.update()   # zeroing took ~1 s; don't race
            next_draw = next_sample

        # ---- 5: laptop output for Thonny's Plotter
        if cfg.SERIAL_MODE == "plot" and loops % cfg.PLOT_EVERY == 0:
            if bag is not None:
                print("airway: %.1f  bag: %.1f" % (p_airway, p_bag))
            else:
                print("airway: %.1f  limit: %.0f" % (p_airway, mode["pip_max"]))

        # ---- screen
        if oled is not None and now >= next_draw:
            next_draw = now + cfg.DISPLAY_PERIOD_MS
            if view == "summary":
                ui.draw_summary(oled, mode, coach.stats.summary())
            else:
                fault = None
                if airway.fault or (bag is not None and bag.fault):
                    fault = "SENSOR?"
                elif airway.over_range:
                    fault = "PRESSURE MAX"
                ui.draw_live(oled, mode, coach, now, fault)
            show(oled)
    return coach


def main():
    hw = build_hardware()
    calibrate(hw)
    try:
        run(hw)
    except Exception as e:
        # Show the problem instead of freezing silently, then stop.
        if hw["oled"] is not None:
            ui.draw_message(hw["oled"], "ERROR - see USB", str(e)[:16])
            show(hw["oled"])
        hw["buzzer"].set(False)
        raise


if __name__ == "__main__":
    main()
