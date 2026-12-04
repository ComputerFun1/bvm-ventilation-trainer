# coach.py — judges each breath against the current mode's targets and keeps
# score for the session. Pure logic (no hardware), so it is unit-tested.
#
# Message priority, most important first. Over-pressure and over-fast
# ventilation are listed first because they are the errors linked to harm
# (gastric inflation, raised chest pressure, less blood returning to the heart).

GOOD = "GOOD"
TOO_MUCH_PRESSURE = "LESS PRESSURE"
TOO_FAST = "SLOW DOWN"
LEAK = "CHECK MASK SEAL"
WEAK = "SQUEEZE MORE"
TOO_SLOW = "FASTER"
SQUEEZE_TOO_QUICK = "SQUEEZE SLOWER"
SQUEEZE_TOO_LONG = "SHORTER SQUEEZE"
BREATHE_NOW = "BREATHE NOW"
WAITING = "READY"

WARNINGS = (TOO_MUCH_PRESSURE, TOO_FAST, LEAK, WEAK, TOO_SLOW,
            SQUEEZE_TOO_QUICK, SQUEEZE_TOO_LONG, BREATHE_NOW)

RATE_WINDOW = 3   # average the last few breath-to-breath intervals


class BreathReport:
    """What the coach concluded about one breath."""

    def __init__(self, pulse, rate, rate_ok, ti_ok, pressure_ok, message):
        self.pulse = pulse
        self.rate = rate              # breaths/min (None for the first breath)
        self.rate_ok = rate_ok        # None when no rate is known yet
        self.ti_ok = ti_ok
        self.pressure_ok = pressure_ok
        self.message = message


class SessionStats:
    def __init__(self):
        self.reset()

    def reset(self):
        self.breaths = 0
        self.rated = 0          # breaths that had a rate to judge
        self.rate_ok = 0
        self.ti_ok = 0
        self.pressure_ok = 0
        self.leaks = 0
        self.max_pip = 0.0
        self.rate_sum = 0.0

    def add(self, report):
        self.breaths += 1
        if report.rate_ok is not None:
            self.rated += 1
            self.rate_sum += report.rate
            if report.rate_ok:
                self.rate_ok += 1
        if report.ti_ok:
            self.ti_ok += 1
        if report.pressure_ok:
            self.pressure_ok += 1
        if report.pulse.peak > self.max_pip:
            self.max_pip = report.pulse.peak

    @staticmethod
    def _pct(part, whole):
        return 0 if whole == 0 else int(round(100.0 * part / whole))

    def summary(self):
        return {
            "breaths": self.breaths,
            "rate_pct": self._pct(self.rate_ok, self.rated),
            "ti_pct": self._pct(self.ti_ok, self.breaths),
            "pressure_pct": self._pct(self.pressure_ok, self.breaths),
            "leaks": self.leaks,
            "max_pip": self.max_pip,
            "avg_rate": (self.rate_sum / self.rated) if self.rated else 0.0,
        }


class Coach:
    def __init__(self, mode, late_factor=1.5, seal_window_ms=600):
        self.late_factor = late_factor
        self.seal_window_ms = seal_window_ms
        self.stats = SessionStats()
        self.set_mode(mode)

    def set_mode(self, mode):
        self.mode = mode
        self.target_interval_ms = 60000.0 / mode["rate_target"]
        self.intervals = []
        self.last_breath_start = None
        self.last_report = None
        self.message = WAITING
        self.pending_squeeze_ms = None
        self.last_airway_start_ms = None
        self.stats.reset()

    # -------------------------------------------------------- per breath ----
    def on_breath(self, pulse):
        m = self.mode

        # Rate: ignore the gap before the very first breath, and ignore very
        # long pauses (> 4 target intervals: the trainee stopped, e.g. for a
        # mode change) so they do not poison the average for many breaths.
        if pulse.interval_ms is not None:
            if pulse.interval_ms <= 4 * self.target_interval_ms:
                self.intervals.append(pulse.interval_ms)
                if len(self.intervals) > RATE_WINDOW:
                    self.intervals.pop(0)
            else:
                self.intervals = []

        rate = None
        rate_ok = None
        if self.intervals:
            rate = 60000.0 / (sum(self.intervals) / len(self.intervals))
            rate_ok = m["rate_low"] <= rate <= m["rate_high"]

        ti = pulse.duration_s
        ti_ok = m["ti_min"] <= ti <= m["ti_max"]
        too_high = pulse.peak > m["pip_max"]
        too_weak = pulse.rise < m["pip_min"]
        pressure_ok = not too_high and not too_weak

        # Pick the single most important thing to tell the trainee.
        if too_high:
            msg = TOO_MUCH_PRESSURE
        elif rate is not None and rate > m["rate_high"]:
            msg = TOO_FAST
        elif too_weak:
            msg = WEAK
        elif rate is not None and rate < m["rate_low"]:
            msg = TOO_SLOW
        elif ti < m["ti_min"]:
            msg = SQUEEZE_TOO_QUICK
        elif ti > m["ti_max"]:
            msg = SQUEEZE_TOO_LONG
        else:
            msg = GOOD

        report = BreathReport(pulse, rate, rate_ok, ti_ok, pressure_ok, msg)
        self.stats.add(report)
        self.last_report = report
        self.last_breath_start = pulse.start_ms
        self.message = msg
        self.pending_squeeze_ms = None   # air reached the lung: seal is fine
        return report

    # --------------------------------------------------- seal / leak check ----
    def on_bag_squeeze_start(self, t_ms):
        # The two sensors trip at slightly different moments, so the airway
        # side may already have seen this breath start.
        if (self.last_airway_start_ms is not None and
                t_ms - self.last_airway_start_ms <= self.seal_window_ms):
            return
        if self.pending_squeeze_ms is None:
            self.pending_squeeze_ms = t_ms

    def on_airway_breath_start(self, t_ms):
        # Air arrived at the mask side, so this squeeze was not a leak.
        self.last_airway_start_ms = t_ms
        self.pending_squeeze_ms = None

    # ------------------------------------------------------- every tick ----
    def tick(self, now_ms):
        """Live checks that do not wait for a breath. Returns a leak flag."""
        leak = False
        if (self.pending_squeeze_ms is not None and
                now_ms - self.pending_squeeze_ms > self.seal_window_ms):
            # The bag was squeezed but almost no pressure reached the mask
            # side: the air escaped around the mask.
            self.pending_squeeze_ms = None
            self.stats.leaks += 1
            self.message = LEAK
            leak = True

        if (self.last_breath_start is not None and
                now_ms - self.last_breath_start >
                self.late_factor * self.target_interval_ms):
            self.message = BREATHE_NOW
        return leak

    def cue_fraction(self, now_ms):
        """0.0 right after a breath, 1.0 when the next one is due.

        Drives the progress bar on screen (and the optional metronome),
        so the trainee can *see* the rhythm instead of counting.
        """
        if self.last_breath_start is None:
            return 0.0
        f = (now_ms - self.last_breath_start) / self.target_interval_ms
        return 1.0 if f > 1.0 else f

    def is_warning(self):
        return self.message in WARNINGS
