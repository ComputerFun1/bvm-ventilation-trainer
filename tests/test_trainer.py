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
from sensors import counts_to_cmh2o        # noqa: E402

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
    def test_round_trip(self):
        for p in (0, 5, 20, 40, 80):
            counts = sim.cmh2o_to_counts(p, cfg)
            back = counts_to_cmh2o(counts, cfg.SENSOR_SUPPLY_V,
                                   cfg.DIVIDER_RATIO, cfg.ADC_REF_V,
                                   cfg.SENSOR_SENS, cfg.SENSOR_OFFSET,
                                   cfg.KPA_TO_CMH2O)
            self.assertAlmostEqual(back, p, delta=0.05)

    def test_divider_keeps_adc_below_3v3(self):
        # Sensor full scale is 4.7 V on a 5 V supply (0.09*10 + 0.04 = 0.94).
        v_full = cfg.SENSOR_SUPPLY_V * 0.94 * cfg.DIVIDER_RATIO
        self.assertLess(v_full, 3.3)
        # ... even if USB supplies a bit more than 5 V
        self.assertLess(5.25 * 0.94 * cfg.DIVIDER_RATIO, 3.3)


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
    """Runs the real main.run() loop on fake hardware."""

    def make_hw(self, airway_wave, bag_wave=None, presses=(), wrap_at=None):
        clk = sim.FakeClock(wrap_at)
        oled = sim.FakeOLED()
        hw = {
            "sleep_ms": clk.sleep_ms, "ticks_ms": clk.ticks_ms,
            "ticks_diff": clk.ticks_diff,
            "airway": main.AnalogPressureSensor(
                sim.FakeADC(clk, airway_wave, cfg), cfg),
            "bag": (main.AnalogPressureSensor(
                sim.FakeADC(clk, bag_wave, cfg, seed=9), cfg)
                if bag_wave else None),
            "button": main.Button(sim.FakePin(clk, presses)),
            "buzzer": main.Buzzer(None),
            "oled": oled,
        }
        return hw, clk, oled

    def test_one_minute_session(self):
        starts = sim.schedule(10, 60, first=3.0)
        wave = lambda t: sim.breath_wave(t, starts)  # noqa: E731
        hw, clk, oled = self.make_hw(wave)
        self.assertTrue(main.calibrate(hw))
        coach = main.run(hw, max_loops=6200)
        s = coach.stats.summary()
        self.assertEqual(s["breaths"], len(starts))
        self.assertEqual(s["rate_pct"], 100)
        self.assertIn("GOOD", oled.frames[-1])
        self.assertIn("<10>", oled.frames[-1])

    def test_survives_ticks_wraparound(self):
        starts = sim.schedule(10, 30, first=2.0)
        wave = lambda t: sim.breath_wave(t, starts)  # noqa: E731
        hw, clk, _ = self.make_hw(wave, wrap_at=7919)  # wraps every ~8 s
        coach = main.run(hw, max_loops=3200)
        self.assertEqual(coach.stats.breaths, len(starts))
        self.assertEqual(coach.stats.summary()["rate_pct"], 100)

    def test_mask_leak_with_two_sensors(self):
        starts = sim.schedule(10, 30, first=2.0)
        bag = lambda t: sim.breath_wave(t, starts, pip=25)    # noqa: E731
        # The 3rd breath leaks: almost nothing reaches the mask side.
        airway = lambda t: (sim.breath_wave(t, [s for s in starts  # noqa
                                                if s != starts[2]]))
        hw, _, _ = self.make_hw(airway, bag)
        coach = main.run(hw, max_loops=3200)
        self.assertEqual(coach.stats.leaks, 1)

    def test_button_changes_mode_and_summary(self):
        presses = [(1000, 1100), (2000, 3000)]   # short, then long
        hw, _, oled = self.make_hw(lambda t: 0.0, presses=presses)
        coach = main.run(hw, max_loops=400)
        self.assertEqual(coach.mode["name"], "CHILD")
        self.assertIn("SESSION CHILD", oled.frames[-1])

    def test_unplugged_sensor_shows_fault(self):
        hw, clk, oled = self.make_hw(lambda t: 0.0)
        hw["airway"].adc.read_u16 = lambda: 0      # wire fell out
        main.run(hw, max_loops=100)
        self.assertIn("SENSOR?", oled.frames[-1])


if __name__ == "__main__":
    unittest.main()
