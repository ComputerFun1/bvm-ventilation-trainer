# sim.py — fake breaths and fake Pico hardware for laptop testing.
#
# None of this goes on the Pico.

import math
import random
import struct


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


# Calibration numbers from the Bosch datasheet's worked example.
DATASHEET_CAL = (27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7,
                 15500, -14600, 6000)
DATASHEET_ADC_T = 519888        # 25.08 degC
ROOM_PA = 101325.0


def pa_to_adc(pa, compensate, cal=DATASHEET_CAL, adc_t=DATASHEET_ADC_T):
    """Inverse of the chip's math: which raw reading gives `pa` pascals?
    (Pressure falls as the raw number rises, so a binary search works.)"""
    lo, hi = 0, (1 << 20) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if compensate(adc_t, mid, cal)[1] > pa:
            lo = mid + 1
        else:
            hi = mid
    return lo


class FakeBME280:
    """Behaves like the real chip, register by register, on a FakeI2C bus.

    wave(t_s) gives the gauge pressure (cmH2O) the chamber sees at time t.
    """

    def __init__(self, clock, wave, compensate, noise=0.1, seed=3,
                 room_pa=ROOM_PA, chip_id=0x60):
        self.clock, self.wave, self.compensate = clock, wave, compensate
        self.noise = noise
        self.rnd = random.Random(seed)
        self.room_pa = room_pa
        self.regs = {0xD0: chip_id, 0xF3: 0}
        calib = struct.pack("<HhhHhhhhhhhh", *DATASHEET_CAL)
        for i, b in enumerate(calib):
            self.regs[0x88 + i] = b
        self.fail = False          # set True to simulate a loose wire

    def read(self, reg, n):
        if self.fail:
            raise OSError(5, "EIO")
        if reg == 0xF7:
            cm = self.wave(self.clock.t / 1000.0) + self.rnd.gauss(0, self.noise)
            adc_p = pa_to_adc(self.room_pa + cm * 98.0665, self.compensate)
            adc_t = DATASHEET_ADC_T
            return bytes((adc_p >> 12, (adc_p >> 4) & 0xFF, (adc_p & 0xF) << 4,
                          adc_t >> 12, (adc_t >> 4) & 0xFF, (adc_t & 0xF) << 4))
        return bytes(self.regs.get(reg + i, 0) for i in range(n))

    def write(self, reg, data):
        if self.fail:
            raise OSError(5, "EIO")
        for i, b in enumerate(data):
            self.regs[reg + i] = b


class FakeI2C:
    def __init__(self, devices):
        self.devices = devices      # {address: FakeBME280}

    def scan(self):
        return sorted(self.devices)

    def readfrom_mem(self, addr, reg, n):
        if addr not in self.devices:
            raise OSError(19, "ENODEV")
        return self.devices[addr].read(reg, n)

    def writeto_mem(self, addr, reg, data):
        if addr not in self.devices:
            raise OSError(19, "ENODEV")
        self.devices[addr].write(reg, data)


class FakePin:
    """A kit button. idle=0 means it reads 1 when pressed (and vice versa)."""

    def __init__(self, clock, presses=(), idle=0):
        # presses: list of (down_ms, up_ms)
        self.clock, self.presses, self.idle = clock, presses, idle

    def value(self):
        for down, up in self.presses:
            if down <= self.clock.t < up:
                return 1 - self.idle
        return self.idle


class FakeOutPin:
    def __init__(self):
        self.level = None
        self.history = []

    def value(self, v):
        self.level = v
        self.history.append(v)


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
