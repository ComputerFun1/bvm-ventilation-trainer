# main.py — BVM Ventilation Trainer, Raspberry Pi Pico + MicroPython.
#
# TRAINING USE ONLY. Not a medical device. Never use on a real patient.
#
# Copy every .py file in this folder (not tests/) onto the Pico. MicroPython
# runs main.py automatically at power-up.
#
# What happens each loop (100 times per second):
#   1. read the airway pressure (and the bag pressure, if fitted)
#   2. the PulseDetector decides whether a breath just started or ended
#   3. the Coach judges each finished breath: rate, squeeze time, pressure
#   4. the screen is redrawn 5 times per second; events go to USB serial

import time

import config as cfg
import display as ui
from breath_detector import PulseDetector
from coach import Coach
from sensors import AnalogPressureSensor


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
    """Debounced push button wired to GND with the internal pull-up on."""

    LONG_MS = 700
    RESET_MS = 3000
    DEBOUNCE_MS = 30

    def __init__(self, pin):
        self.pin = pin
        self.down_since = None
        self.last_change = 0
        self.stable = 1

    def poll(self, now_ms):
        level = self.pin.value()
        if level != self.stable and now_ms - self.last_change > self.DEBOUNCE_MS:
            self.stable = level
            self.last_change = now_ms
            if level == 0:                     # pressed
                self.down_since = now_ms
            elif self.down_since is not None:  # released
                held = now_ms - self.down_since
                self.down_since = None
                if held >= self.RESET_MS:
                    return "reset"
                if held >= self.LONG_MS:
                    return "long"
                return "short"
        return None


class Buzzer:
    """Optional metronome click. Does nothing if no pin is configured."""

    def __init__(self, pwm):
        self.pwm = pwm
        self.off_at = None

    def beep(self, now_ms, ms=60, freq=2000):
        if self.pwm is None:
            return
        self.pwm.freq(freq)
        self.pwm.duty_u16(20000)
        self.off_at = now_ms + ms

    def update(self, now_ms):
        if self.pwm is not None and self.off_at is not None and now_ms >= self.off_at:
            self.pwm.duty_u16(0)
            self.off_at = None


def build_hardware():
    """Create the real Pico peripherals. Kept separate so tests can fake it."""
    from machine import ADC, I2C, PWM, Pin

    hw = {"sleep_ms": time.sleep_ms,
          "ticks_ms": time.ticks_ms,
          "ticks_diff": time.ticks_diff}
    hw["airway"] = AnalogPressureSensor(ADC(Pin(cfg.AIRWAY_ADC_PIN)), cfg)
    hw["bag"] = (AnalogPressureSensor(ADC(Pin(cfg.BAG_ADC_PIN)), cfg)
                 if cfg.BAG_ADC_PIN is not None else None)
    hw["button"] = Button(Pin(cfg.BUTTON_PIN, Pin.IN, Pin.PULL_UP))
    hw["buzzer"] = Buzzer(PWM(Pin(cfg.BUZZER_PIN))
                          if cfg.BUZZER_PIN is not None else None)
    hw["oled"] = None
    try:
        i2c = I2C(cfg.I2C_ID, sda=Pin(cfg.I2C_SDA_PIN),
                  scl=Pin(cfg.I2C_SCL_PIN), freq=cfg.I2C_FREQ)
        if cfg.OLED_ADDR in i2c.scan():
            hw["oled"] = ui.SSD1306(i2c, cfg.OLED_WIDTH, cfg.OLED_HEIGHT,
                                    cfg.OLED_ADDR)
        else:
            print("# no OLED found at 0x%02X - serial output only" % cfg.OLED_ADDR)
    except OSError as e:
        print("# OLED error, serial output only:", e)
    return hw


def show(oled):
    if oled is not None:
        try:
            oled.show()
        except OSError:
            pass   # a loose display wire must not stop the trainer


def calibrate(hw):
    """Learn each sensor's zero.

    The mask must be OFF the test lung (open to room air) and the bag
    untouched. If a PEEP valve is still holding pressure in the lung, that
    pressure would be learned as "zero" and every reading after would be low.
    """
    oled = hw["oled"]
    print("# zeroing: mask open to room air, hands off the bag")
    for attempt in range(3):
        if oled:
            ui.draw_message(oled, "ZEROING: mask", "off, hands off")
            show(oled)
        ok = True
        for name in ("airway", "bag"):
            s = hw[name]
            if s is None:
                continue
            zero, spread = s.calibrate_zero(cfg.ZERO_SAMPLES, hw["sleep_ms"])
            print("# zero %s = %.2f cmH2O (spread %.2f)" % (name, zero, spread))
            # A big spread means someone touched the bag during zeroing.
            # A big offset means the wiring or divider is probably wrong.
            if spread > 2.0 or abs(zero) > 10.0:
                ok = False
        if ok:
            return True
        if oled:
            ui.draw_message(oled, "Zero unstable", "Retrying...")
            show(oled)
        hw["sleep_ms"](1000)
    print("# WARNING: zeroing never settled - check wiring")
    return False


def run(hw, max_loops=None):
    clock = Clock(hw["ticks_ms"], hw["ticks_diff"])
    sleep_ms = hw["sleep_ms"]
    oled = hw["oled"]
    airway, bag = hw["airway"], hw["bag"]
    button, buzzer = hw["button"], hw["buzzer"]

    mode_index = cfg.DEFAULT_MODE
    mode = cfg.MODES[mode_index]
    coach = Coach(mode, cfg.LATE_FACTOR, cfg.SEAL_WINDOW_MS)

    def new_detector(start, end):
        return PulseDetector(start, end, cfg.MIN_BREATH_MS, 4000,
                             cfg.FILTER_ALPHA, cfg.DRIFT_ALPHA)

    airway_det = new_detector(cfg.BREATH_START_CMH2O, cfg.BREATH_END_CMH2O)
    bag_det = (new_detector(cfg.BAG_SQUEEZE_CMH2O, cfg.BAG_SQUEEZE_CMH2O / 2)
               if bag is not None else None)

    view = "live"
    next_sample = clock.update()
    next_draw = next_sample
    metronome_fired = False
    loops = 0

    if cfg.LOG_TO_SERIAL:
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
        was_active = airway_det.active
        pulse = airway_det.update(now, airway.read())
        if airway_det.active and not was_active:
            coach.on_airway_breath_start(now)

        if bag_det is not None:
            bag_was = bag_det.active
            bag_det.update(now, bag.read())
            if bag_det.active and not bag_was:
                coach.on_bag_squeeze_start(now)

        # ---- 3: coaching
        if pulse is not None:
            rep = coach.on_breath(pulse)
            metronome_fired = False
            if cfg.LOG_TO_SERIAL:
                print("%d,breath,%s,%.1f,%.1f,%.2f,%s" % (
                    now, "" if rep.rate is None else "%.1f" % rep.rate,
                    pulse.peak, pulse.floor_before, pulse.duration_s,
                    rep.message))
        if coach.tick(now) and cfg.LOG_TO_SERIAL:
            print("%d,leak,,,,,%s" % (now, coach.message))

        # Optional click when the next breath is due.
        if coach.cue_fraction(now) >= 1.0 and not metronome_fired:
            buzzer.beep(now)
            metronome_fired = True
        buzzer.update(now)

        # ---- button
        ev = button.poll(now)
        if ev == "short":
            if view == "summary":
                view = "live"
            else:
                mode_index = (mode_index + 1) % len(cfg.MODES)
                mode = cfg.MODES[mode_index]
                coach.set_mode(mode)
                airway_det.reset()
                if bag_det is not None:
                    bag_det.reset()
                print("# mode", mode["name"])
        elif ev == "long":
            view = "summary"
            print("# summary", coach.stats.summary())
        elif ev == "reset":
            coach.set_mode(mode)
            view = "live"
            print("# session reset")

        # ---- 4: screen
        if oled is not None and now >= next_draw:
            next_draw = now + cfg.DISPLAY_PERIOD_MS
            if view == "summary":
                ui.draw_summary(oled, mode, coach.stats.summary())
            else:
                fault = airway.fault or (bag is not None and bag.fault)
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
        raise


if __name__ == "__main__":
    main()
