# Run from the repo root:   python3 -m unittest discover tests -v
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pico"))
sys.path.insert(0, HERE)

import config as cfg                      # noqa: E402
import main                               # noqa: E402
import sim                                # noqa: E402
from breath_detector import PulseDetector  # noqa: E402
from coach import (Coach, GOOD, TOO_FAST, TOO_SLOW, TOO_MUCH_PRESSURE,  # noqa
                   WEAK, LEAK, BREATHE_NOW, SQUEEZE_TOO_QUICK)
from sensors import BME280, PressureSensor, compensate  # noqa: E402

ADULT, CHILD, NEWBORN = cfg.MODES


def detect(wave, seconds, noise=0.3):
    det = PulseDetector(cfg.BREATH_START_CMH2O, cfg.BREATH_END_CMH2O,
                        cfg.MIN_BREATH_MS, 4000, cfg.FILTER_ALPHA,
                        cfg.DRIFT_ALPHA)
    out = []
    for t, p in sim.samples(wave, seconds, noise=noise):
        r = det.update(t, p)
        if r:
            out.append(r)
    return out


def coach_run(mode, wave, seconds, noise=0.3):
    c = Coach(mode)
    reports = [c.on_breath(p) for p in detect(wave, seconds, noise)]
    return c, reports


class SensorMath(unittest.TestCase):
    def test_datasheet_worked_example(self):
        # Bosch datasheet example: 25.08 degC and about 100653.27 Pa.
        t, pa = compensate(519888, 415148, sim.DATASHEET_CAL)
        self.assertAlmostEqual(t, 25.08, places=2)
        self.assertAlmostEqual(pa, 100653.27, delta=0.05)

    def chip(self, wave, **kw):
        clk = sim.FakeClock()
        fake = sim.FakeBME280(clk, wave, compensate, noise=0.0, **kw)
        return clk, fake, BME280(sim.FakeI2C({0x77: fake}), 0x77)

    def test_driver_setup(self):
        _, fake, chip = self.chip(lambda t: 0.0)
        self.assertEqual(chip.name, "BME280")
        self.assertEqual(fake.regs[0xF2], 0x00)       # humidity off
        self.assertEqual(fake.regs[0xF4], 0b00101011)  # T x1, P x2, normal
        self.assertEqual(fake.regs[0xF5], 0x00)       # no IIR filter

    def test_bmp280_also_works(self):
        _, _, chip = self.chip(lambda t: 0.0, chip_id=0x58)
        self.assertEqual(chip.name, "BMP280")

    def test_wrong_chip_rejected(self):
        with self.assertRaises(OSError):
            self.chip(lambda t: 0.0, chip_id=0x12)

    def test_gauge_pressure_after_zero(self):
        level = {"cm": 0.0}
        clk, _, chip = self.chip(lambda t: level["cm"])
        s = PressureSensor(chip)
        zero_hpa, spread = s.calibrate_zero(50, clk.sleep_ms)
        self.assertAlmostEqual(zero_hpa, sim.ROOM_PA / 100, delta=0.01)
        self.assertLess(spread, 0.05)
        for cm in (0, 5, 20, 40, 80):
            level["cm"] = cm
            self.assertAlmostEqual(s.read(), cm, delta=0.02)
        self.assertFalse(s.over_range)

    def test_high_weather_pressure_still_has_headroom(self):
        # A very high-pressure day (1040 hPa) still leaves ~60 cmH2O.
        level = {"cm": 0.0}
        clk, _, chip = self.chip(lambda t: level["cm"], room_pa=104000.0)
        s = PressureSensor(chip)
        s.calibrate_zero(20, clk.sleep_ms)
        level["cm"] = 60
        self.assertAlmostEqual(s.read(), 60, delta=0.05)
        self.assertFalse(s.over_range)

    def test_loose_wire_does_not_crash(self):
        level = {"cm": 0.0}
        clk, fake, chip = self.chip(lambda t: level["cm"])
        s = PressureSensor(chip)
        s.calibrate_zero(20, clk.sleep_ms)
        level["cm"] = 12
        good = s.read()
        fake.fail = True
        self.assertEqual(s.read(), good)   # repeats last good value
        self.assertTrue(s.fault)
        fake.fail = False
        s.read()
        self.assertFalse(s.fault)


class Detector(unittest.TestCase):
    def test_counts_breaths(self):
        starts = sim.schedule(10, 60)
        pulses = detect(lambda t: sim.breath_wave(t, starts), 62)
        self.assertEqual(len(pulses), len(starts))

    def test_interval_and_timing(self):
        starts = sim.schedule(10, 40)
        pulses = detect(lambda t: sim.breath_wave(t, starts, ti=1.0), 42)
        for p in pulses[1:]:
            self.assertAlmostEqual(p.interval_ms, 6000, delta=60)
        # Measured squeeze time is a bit under the true 1.0 s because the
        # thresholds sit above the baseline; it should still be close.
        for p in pulses:
            self.assertTrue(0.7 < p.duration_s < 1.3, p)

    def test_peep_baseline(self):
        starts = sim.schedule(10, 40)
        pulses = detect(lambda t: sim.breath_wave(t, starts, pip=20,
                                                  peep=5), 42)
        self.assertEqual(len(pulses), len(starts))
        for p in pulses[1:]:
            self.assertAlmostEqual(p.floor_before, 5, delta=1.0)
            self.assertAlmostEqual(p.peak, 20, delta=1.0)

    def test_peep_builds_up_after_first_breath(self):
        # Real life: the lung starts at 0, and the PEEP valve only holds
        # 5 cmH2O once the first breath has gone in.
        starts = sim.schedule(10, 40)

        def wave(t):
            peep = 5.0 if t > starts[0] + 1.0 else 0.0
            return sim.breath_wave(t, starts, pip=20, peep=peep)
        pulses = detect(wave, 42)
        self.assertEqual(len(pulses), len(starts))
        self.assertAlmostEqual(pulses[-1].floor_before, 5, delta=1.0)

    def test_slow_drift_is_not_a_breath(self):
        # Sensor warming up: +4 cmH2O over 2 minutes, no squeezes.
        self.assertEqual(detect(lambda t: 4.0 * t / 120.0, 120), [])

    def test_noise_alone_is_not_a_breath(self):
        self.assertEqual(detect(lambda t: 0.0, 30, noise=0.8), [])

    def test_short_knock_ignored(self):
        def knock(t):
            return 15.0 if 5.0 <= t < 5.05 else 0.0
        self.assertEqual(detect(knock, 10), [])

    def test_fast_child_rate(self):
        starts = sim.schedule(30, 30)
        pulses = detect(lambda t: sim.breath_wave(t, starts, ti=0.6,
                                                  tau=0.2), 31)
        self.assertEqual(len(pulses), len(starts))

    def test_newborn_60(self):
        starts = sim.schedule(60, 20)
        pulses = detect(lambda t: sim.breath_wave(t, starts, ti=0.4,
                                                  pip=22, tau=0.12), 21)
        self.assertEqual(len(pulses), len(starts))


class Coaching(unittest.TestCase):
    def test_good_adult(self):
        starts = sim.schedule(10, 60)
        c, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts), 62)
        self.assertTrue(all(r.message == GOOD for r in reps[1:]),
                        [r.message for r in reps])
        self.assertEqual(c.stats.summary()["rate_pct"], 100)

    def test_hyperventilation_flagged(self):
        starts = sim.schedule(20, 30)   # a common real-world error
        _, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts), 31)
        self.assertEqual(reps[-1].message, TOO_FAST)
        self.assertAlmostEqual(reps[-1].rate, 20, delta=0.5)

    def test_too_slow(self):
        starts = sim.schedule(6, 60)
        _, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts), 62)
        self.assertEqual(reps[-1].message, TOO_SLOW)

    def test_pressure_beats_rate(self):
        # Fast AND too hard: pressure is the more urgent message.
        starts = sim.schedule(20, 20)
        _, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts,
                                                              pip=35), 21)
        self.assertEqual(reps[-1].message, TOO_MUCH_PRESSURE)

    def test_weak_breath(self):
        starts = sim.schedule(10, 40)
        _, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts,
                                                              pip=6), 42)
        self.assertEqual(reps[-1].message, WEAK)

    def test_jab_squeeze(self):
        starts = sim.schedule(10, 40)
        _, reps = coach_run(ADULT, lambda t: sim.breath_wave(t, starts,
                                                              ti=0.3), 42)
        self.assertEqual(reps[-1].message, SQUEEZE_TOO_QUICK)

    def test_child_mode_25_is_good(self):
        starts = sim.schedule(25, 30)
        _, reps = coach_run(CHILD, lambda t: sim.breath_wave(
            t, starts, ti=0.7, tau=0.2), 31)
        self.assertEqual(reps[-1].message, GOOD)

    def test_late_breath_prompt(self):
        c = Coach(ADULT)
        starts = [1.0]
        for p in detect(lambda t: sim.breath_wave(t, starts), 3):
            c.on_breath(p)
        c.tick(1000 + 8000)    # 8 s: late, but under 1.5 x 6 s
        self.assertNotEqual(c.message, BREATHE_NOW)
        c.tick(1000 + 9500)    # 9.5 s: past 1.5 x 6 s = 9 s
        self.assertEqual(c.message, BREATHE_NOW)

    def test_leak_detected(self):
        c = Coach(ADULT)
        c.on_bag_squeeze_start(1000)
        self.assertFalse(c.tick(1300))
        self.assertTrue(c.tick(1700))
        self.assertEqual(c.message, LEAK)
        self.assertEqual(c.stats.leaks, 1)

    def test_no_leak_when_air_arrives(self):
        c = Coach(ADULT)
        c.on_bag_squeeze_start(1000)
        c.on_airway_breath_start(1080)
        self.assertFalse(c.tick(2000))
        # ...and also if the airway side tripped first
        c.on_airway_breath_start(3000)
        c.on_bag_squeeze_start(3040)
        self.assertFalse(c.tick(4000))


class FullProgram(unittest.TestCase):
    """Runs the real main.run() loop on fake hardware: fake BME280(s) on a
    fake I2C bus, fake kit buttons, buzzer and LEDs, and a fake OLED."""

    def make_hw(self, airway_wave, bag_wave=None, presses=None, wrap_at=None,
                button_idle=0, zero=True):
        clk = sim.FakeClock(wrap_at)
        devices = {cfg.AIRWAY_SENSOR_ADDR: sim.FakeBME280(clk, airway_wave,
                                                          compensate)}
        if bag_wave:
            devices[cfg.BAG_SENSOR_ADDR] = sim.FakeBME280(
                clk, bag_wave, compensate, seed=9)
        bus = sim.FakeI2C(devices)
        hw = {"sleep_ms": clk.sleep_ms, "ticks_ms": clk.ticks_ms,
              "ticks_diff": clk.ticks_diff}
        main.setup_i2c_devices(hw, bus, bus.scan())
        oled = sim.FakeOLED()
        hw["oled"] = oled
        presses = presses or {}
        hw["buttons"] = {name: main.Button(sim.FakePin(
            clk, presses.get(name, ()), idle=button_idle))
            for name in cfg.BUTTON_PINS}
        self.pins = {k: sim.FakeOutPin() for k in
                     ("buzzer", "led_breath", "led_warning", "led_onboard")}
        for k, pin in self.pins.items():
            hw[k] = main.Output(pin)
        self.bus = bus
        if zero:
            self.assertTrue(main.calibrate(hw))
        return hw, clk, oled

    def test_one_minute_session(self):
        starts = sim.schedule(10, 60, first=3.0)
        wave = lambda t: sim.breath_wave(t, starts)  # noqa: E731
        hw, clk, oled = self.make_hw(wave)
        coach = main.run(hw, max_loops=6000)
        s = coach.stats.summary()
        self.assertEqual(s["breaths"], len(starts))
        self.assertEqual(s["rate_pct"], 100)
        self.assertIn("GOOD", oled.frames[-1])
        self.assertIn("<10>", oled.frames[-1])
        self.assertIn("PIP  16", oled.frames[-1])
        # LEDs flashed and the metronome beeped
        self.assertIn(1, self.pins["led_breath"].history)
        self.assertIn(1, self.pins["buzzer"].history)
        self.assertEqual(self.pins["buzzer"].level, 0)   # quiet afterwards

    def test_only_one_sensor_is_fine(self):
        hw, _, _ = self.make_hw(lambda t: 0.0)
        self.assertIsNone(hw["bag"])

    def test_no_sensor_gives_clear_error(self):
        clk = sim.FakeClock()
        hw = {"sleep_ms": clk.sleep_ms}
        with self.assertRaises(OSError) as ctx:
            main.setup_i2c_devices(hw, sim.FakeI2C({}), [])
        self.assertIn("GP4", str(ctx.exception))

    def test_survives_ticks_wraparound(self):
        starts = sim.schedule(10, 30, first=2.0)
        wave = lambda t: sim.breath_wave(t, starts)  # noqa: E731
        hw, clk, _ = self.make_hw(wave, wrap_at=7919)  # wraps every ~8 s
        coach = main.run(hw, max_loops=3000)
        self.assertEqual(coach.stats.breaths, len(starts))
        self.assertEqual(coach.stats.summary()["rate_pct"], 100)

    def test_warning_led(self):
        starts = sim.schedule(20, 20, first=2.0)    # far too fast
        hw, _, oled = self.make_hw(lambda t: sim.breath_wave(t, starts))
        main.run(hw, max_loops=2000)
        self.assertIn("SLOW DOWN", oled.frames[-1])
        self.assertEqual(self.pins["led_warning"].level, 1)

    def test_mask_leak_with_two_sensors(self):
        starts = sim.schedule(10, 30, first=2.0)
        bag = lambda t: sim.breath_wave(t, starts, pip=25)    # noqa: E731
        # The 3rd breath leaks: almost nothing reaches the mask side.
        airway = lambda t: (sim.breath_wave(t, [s for s in starts  # noqa
                                                if s != starts[2]]))
        hw, _, _ = self.make_hw(airway, bag)
        self.assertIsNotNone(hw["bag"])
        coach = main.run(hw, max_loops=3000)
        self.assertEqual(coach.stats.leaks, 1)

    def test_buttons(self):
        for idle in (0, 1):      # works whichever way the kit's buttons read
            # (zeroing takes ~1 s, so the loop starts at about t = 1 s)
            presses = {"mode": [(2500, 2600)], "summary": [(3500, 3600)]}
            hw, _, oled = self.make_hw(lambda t: 0.0, presses=presses,
                                       button_idle=idle)
            coach = main.run(hw, max_loops=400)
            self.assertEqual(coach.mode["name"], "CHILD")
            self.assertIn("SESSION CHILD", oled.frames[-1])

    def test_reset_button_clears_score(self):
        starts = [2.0, 8.0, 14.0]
        wave = lambda t: sim.breath_wave(t, starts)  # noqa: E731
        hw, _, _ = self.make_hw(wave)
        self.assertEqual(main.run(hw, max_loops=1600).stats.breaths, 3)
        hw, _, _ = self.make_hw(wave, presses={"reset": [(15500, 15600)]})
        self.assertEqual(main.run(hw, max_loops=1600).stats.breaths, 0)

    def test_rezero_button(self):
        # The room pressure drifts by 2 cmH2O (weather / HVAC); pressing
        # K4 learns the new room level.
        hw, clk, _ = self.make_hw(lambda t: 0.0,
                                  presses={"zero": [(3000, 3100)]})
        fake = self.bus.devices[cfg.AIRWAY_SENSOR_ADDR]
        fake.room_pa += 2 * 98.0665
        self.assertAlmostEqual(hw["airway"].read(), 2.0, delta=0.3)
        main.run(hw, max_loops=500)
        self.assertAlmostEqual(hw["airway"].read(), 0.0, delta=0.3)

    def test_loose_sensor_wire_shows_fault(self):
        hw, clk, oled = self.make_hw(lambda t: 0.0)
        self.bus.devices[cfg.AIRWAY_SENSOR_ADDR].fail = True
        main.run(hw, max_loops=100)
        self.assertIn("SENSOR?", oled.frames[-1])

    def test_plot_output(self):
        import io
        import contextlib
        hw, _, _ = self.make_hw(lambda t: 0.0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main.run(hw, max_loops=50)
        lines = [ln for ln in buf.getvalue().splitlines()
                 if ln.startswith("airway:")]
        self.assertEqual(len(lines), 50 // cfg.PLOT_EVERY)


if __name__ == "__main__":
    unittest.main()
