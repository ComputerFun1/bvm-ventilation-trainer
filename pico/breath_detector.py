# breath_detector.py — turns a stream of pressure samples into "pulses".
#
# Pure logic: no hardware imports, so the same file runs on the Pico and on a
# laptop (for the unit tests in tests/).
#
# A "pulse" is one squeeze: pressure rises clearly above the resting level and
# then falls back. On the airway sensor a pulse is a delivered breath; on the
# bag sensor it is a squeeze of the bag.
#
#   pressure
#      ^            peak
#      |            ___
#      |           /   \
#      |   start  /     \   end = floor + max(end_rise, END_FRACTION * rise)
#      |  -------/-------\------
#      |        /         \___
#      | ______/              \______  <- floor (lowest point of the pause:
#      +------^-----^-------------------> time     this is the PEEP level)
#           onset  peak
#
#   squeeze time (Ti) = peak time - onset time
#
# Why measure from the floor instead of from zero? With a PEEP valve fitted
# the pressure between breaths stays at the PEEP level (e.g. 5 cmH2O), so
# "zero" is the wrong reference. The floor of each pause is the right one.
#
# Why end relative to the peak? After the squeeze, the lung empties slowly.
# Waiting for the pressure to reach the floor again would count that slow
# exhale as part of the breath, and with PEEP it never reaches zero at all.

END_FRACTION = 0.3      # breath ends when it has fallen back to 30% of rise
ONSET_RISE = 1.0        # pressure this close to the floor = "not started"


class Pulse:
    """One completed squeeze / breath."""

    def __init__(self, start_ms, peak_ms, end_ms, peak, rise, floor_before,
                 interval_ms):
        self.start_ms = start_ms          # onset: when the pressure began rising
        self.peak_ms = peak_ms            # when the pressure was highest
        self.end_ms = end_ms
        self.peak = peak                  # highest pressure (cmH2O) = PIP
        self.rise = rise                  # peak minus floor (cmH2O)
        self.floor_before = floor_before  # lowest pressure in the pause before
                                          # this breath = measured PEEP
        self.interval_ms = interval_ms    # onset-to-onset time since the
                                          # previous pulse (None for the first)

    @property
    def duration_s(self):
        """Squeeze (inspiratory) time: onset to peak."""
        return (self.peak_ms - self.start_ms) / 1000.0

    def __repr__(self):
        return ("Pulse(start=%d, ti=%.2fs, peak=%.1f, rise=%.1f, floor=%.1f,"
                " interval=%s)" % (self.start_ms, self.duration_s, self.peak,
                                   self.rise, self.floor_before,
                                   self.interval_ms))


class PulseDetector:
    """Detects pulses in a pressure signal sampled at regular times.

    Call update(t_ms, pressure) for every sample. t_ms must be a plain,
    never-wrapping millisecond count (main.py builds one from ticks_ms).
    update() returns a Pulse when one finishes, otherwise None.
    """

    def __init__(self, start_rise=3.0, end_rise=1.5, min_ms=150,
                 max_ms=4000, filter_alpha=0.3, drift_alpha=0.001):
        if end_rise >= start_rise:
            raise ValueError("end_rise must be below start_rise (hysteresis)")
        self.start_rise = start_rise
        self.end_rise = end_rise
        self.min_ms = min_ms
        self.max_ms = max_ms
        self.filter_alpha = filter_alpha
        self.drift_alpha = drift_alpha
        self.reset()

    def reset(self):
        self.filtered = None
        self.floor = None           # lowest pressure since the last pulse
        self.active = False         # True while a pulse is in progress
        self.onset_ms = None
        self.start_floor = 0.0
        self.peak = 0.0
        self.peak_ms = None
        self.last_onset_ms = None   # onset of the last *accepted* pulse
        self.held = False           # set when a squeeze was held too long

    def update(self, t_ms, pressure):
        # 1. Smooth the signal (exponential moving average). This removes
        #    most sensor noise but still follows a 1-second squeeze easily.
        if self.filtered is None:
            self.filtered = pressure
            self.floor = pressure
            self.onset_ms = t_ms
        else:
            self.filtered += self.filter_alpha * (pressure - self.filtered)
        p = self.filtered

        if not self.active:
            # 2. Follow the floor: straight down at once, and up only very
            #    slowly (so long-term sensor drift cannot cause false breaths).
            if p < self.floor:
                self.floor = p
            else:
                self.floor += self.drift_alpha * (p - self.floor)

            # Remember the last moment the pressure was still "at rest", so
            # the breath's true onset is known once it is confirmed.
            if p - self.floor < ONSET_RISE:
                self.onset_ms = t_ms

            # 3. Start of a pulse? (clearly above the floor)
            if p - self.floor > self.start_rise:
                self.active = True
                self.start_floor = self.floor
                self.peak = p
                self.peak_ms = t_ms
            return None

        # 4. Inside a pulse: remember the peak and when it happened.
        if p > self.peak:
            self.peak = p
            self.peak_ms = t_ms

        rise = self.peak - self.start_floor

        # A squeeze held for many seconds is not a normal breath; drop it
        # and start again from the current level.
        if t_ms - self.onset_ms > self.max_ms:
            self.active = False
            self.held = True
            self.floor = p
            self.onset_ms = t_ms
            return None

        # 5. End of a pulse? (fallen most of the way back down)
        end_level = self.start_floor + max(self.end_rise, END_FRACTION * rise)
        if p < end_level:
            self.active = False
            self.floor = p          # the new pause starts here
            if t_ms - self.onset_ms < self.min_ms:
                self.onset_ms = t_ms
                return None         # too short: a knock, not a breath
            interval = None
            if self.last_onset_ms is not None:
                interval = self.onset_ms - self.last_onset_ms
            pulse = Pulse(self.onset_ms, self.peak_ms, t_ms, self.peak, rise,
                          self.start_floor, interval)
            self.last_onset_ms = self.onset_ms
            self.onset_ms = t_ms
            return pulse
        return None
