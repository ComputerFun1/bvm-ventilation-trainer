# sim.py — fake breaths and fake Pico hardware for laptop testing.
#
# None of this goes on the Pico.

import math
import random


def breath_wave(t_s, starts, ti=1.0, pip=16.0, peep=0.0, tau=0.3):
    """Airway pressure (cmH2O) at time t_s for breaths beginning at `starts`.

    Each breath: a smooth half-sine rise to `pip` over `ti` seconds while the
    bag is squeezed, then an exponential fall back to `peep` as the lung
    empties.
    """
    p = peep
    for s in starts:
        dt = t_s - s
        if dt < 0:
            continue
        if dt <= ti:
            p = max(p, peep + (pip - peep) * math.sin(math.pi / 2 * dt / ti))
        else:
            p = max(p, peep + (pip - peep) * math.exp(-(dt - ti) / tau))
    return p


def schedule(rate_bpm, duration_s, first=1.0, jitter=0.0, seed=1):
    rnd = random.Random(seed)
    interval = 60.0 / rate_bpm
    t, out = first, []
    while t < duration_s:
        out.append(t)
        t += interval + rnd.uniform(-jitter, jitter)
    return out


def samples(wave, duration_s, period_ms=10, noise=0.3, seed=2):
    """Yield (t_ms, pressure) like the Pico loop sees them."""
    rnd = random.Random(seed)
    t_ms = 0
    while t_ms < duration_s * 1000:
        yield t_ms, wave(t_ms / 1000.0) + rnd.gauss(0, noise)
        t_ms += period_ms


# --------------------------------------------------------- fake hardware ----

class FakeClock:
    def __init__(self, wrap_at=None):
        self.t = 0
        self.wrap_at = wrap_at   # simulate ticks_ms wrap-around

    def ticks_ms(self):
        return self.t if self.wrap_at is None else self.t % self.wrap_at

    def ticks_diff(self, a, b):
        d = a - b
        if self.wrap_at is not None:
            half = self.wrap_at // 2
            d = (d + half) % self.wrap_at - half
        return d

    def sleep_ms(self, ms):
        self.t += ms


def cmh2o_to_counts(p, cfg):
    kpa = p / cfg.KPA_TO_CMH2O
    v_sensor = cfg.SENSOR_SUPPLY_V * (cfg.SENSOR_SENS * kpa + cfg.SENSOR_OFFSET)
    v_adc = v_sensor * cfg.DIVIDER_RATIO
    return max(0, min(65535, int(round(v_adc / cfg.ADC_REF_V * 65535))))


class FakeADC:
    """Returns ADC counts for whatever pressure the wave gives right now."""

    def __init__(self, clock, wave, cfg, noise=0.3, seed=3):
        self.clock, self.wave, self.cfg = clock, wave, cfg
        self.noise = noise
        self.rnd = random.Random(seed)

    def read_u16(self):
        p = self.wave(self.clock.t / 1000.0) + self.rnd.gauss(0, self.noise)
        return cmh2o_to_counts(p, self.cfg)


class FakePin:
    def __init__(self, clock, presses=()):
        # presses: list of (down_ms, up_ms)
        self.clock, self.presses = clock, presses

    def value(self):
        for down, up in self.presses:
            if down <= self.clock.t < up:
                return 0
        return 1


class FakeOLED:
    """Records what would be drawn, as text, so tests can read the screen."""

    def __init__(self):
        self.items = []
        self.frames = []
        self.inverted_bar = False

    def fill(self, c):
        self.items = []
        self.inverted_bar = False

    def text(self, s, x, y, c=1):
        self.items.append((y, x, s))

    def big_text(self, s, x, y, scale=3, c=1):
        self.items.append((y, x, "<" + s + ">"))

    def fill_rect(self, x, y, w, h, c):
        if y == 42 and w == 128:
            self.inverted_bar = True

    def rect(self, *a):
        pass

    def show(self):
        self.frames.append(" | ".join(s for _, _, s in sorted(self.items)))
