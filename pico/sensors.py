# sensors.py — reads the Adafruit BME280 (product #2652) over I2C.
#
# The BME280 measures ABSOLUTE (barometric) pressure: about 1013 hPa in a
# normal room. The trainer wants GAUGE pressure: how much ABOVE room air
# the airway is. So at start-up we measure room air and call that "zero",
# then every reading is (pressure now - room pressure).
#
#   1 cmH2O = 98.0665 Pa      (so 20 cmH2O is only about 2% above room air)
#
# Why this sensor works for a trainer:
#   * noise is tiny (datasheet: about 0.2 Pa RMS, i.e. 0.002 cmH2O)
#   * it can measure up to 1100 hPa, so with ~1013 hPa room air there is
#     roughly 85 hPa = ~87 cmH2O of headroom - more than a BVM should make
#   * it reads 100 times a second with the settings below
#
# What it needs: the little board must sit inside a SEALED chamber that is
# connected by tubing to the airway (see README: "Building the sensor
# chamber"). Out in the open it only measures the room.
#
# The pressure math follows the integer compensation formulas in the
# Bosch BME280/BMP280 datasheets. Integers (not floats) are used because the
# Pico's floats are only 32-bit, while Python integers on the Pico are exact.
# The same code also works with a BMP280 (same pressure math, no humidity).

try:
    import struct
except ImportError:          # very old MicroPython builds
    import ustruct as struct

PA_PER_CMH2O = 98.0665

_REG_ID = 0xD0
_REG_RESET = 0xE0
_REG_CTRL_HUM = 0xF2
_REG_STATUS = 0xF3
_REG_CTRL_MEAS = 0xF4
_REG_CONFIG = 0xF5
_REG_DATA = 0xF7          # 6 bytes: pressure (3), temperature (3)
_REG_CALIB = 0x88         # 24 bytes of factory calibration

CHIP_IDS = {0x60: "BME280", 0x58: "BMP280"}


def compensate(adc_t, adc_p, cal):
    """Raw 20-bit readings -> (temperature degC, pressure Pa).

    `cal` is the 12 calibration numbers T1..T3, P1..P9 read from the chip.
    This is the datasheet's 64-bit integer version, written in Python.
    """
    t1, t2, t3, p1, p2, p3, p4, p5, p6, p7, p8, p9 = cal

    var1 = (((adc_t >> 3) - (t1 << 1)) * t2) >> 11
    var2 = (((((adc_t >> 4) - t1) * ((adc_t >> 4) - t1)) >> 12) * t3) >> 14
    t_fine = var1 + var2
    temp_c = ((t_fine * 5 + 128) >> 8) / 100.0

    var1 = t_fine - 128000
    var2 = var1 * var1 * p6
    var2 = var2 + ((var1 * p5) << 17)
    var2 = var2 + (p4 << 35)
    var1 = ((var1 * var1 * p3) >> 8) + ((var1 * p2) << 12)
    var1 = (((1 << 47) + var1) * p1) >> 33
    if var1 == 0:
        return temp_c, 0.0          # avoid dividing by zero (chip not ready)
    p = 1048576 - adc_p
    p = (((p << 31) - var2) * 3125) // var1
    var1 = (p9 * (p >> 13) * (p >> 13)) >> 25
    var2 = (p8 * p) >> 19
    p = ((p + var1 + var2) >> 8) + (p7 << 4)
    return temp_c, p / 256.0


class BME280:
    """Minimal BME280/BMP280 driver: pressure and temperature only."""

    def __init__(self, i2c, addr=0x77):
        self.i2c = i2c
        self.addr = addr
        chip = self._read(_REG_ID, 1)[0]
        if chip not in CHIP_IDS:
            raise OSError("no BME280 at 0x%02X (id 0x%02X)" % (addr, chip))
        self.name = CHIP_IDS[chip]
        self._write(_REG_RESET, 0xB6)           # soft reset
        self._wait_ready()
        self.cal = struct.unpack("<HhhHhhhhhhhh", self._read(_REG_CALIB, 24))
        # Settings chosen for speed (we need ~100 readings per second):
        #   humidity off, temperature x1, pressure x2 oversampling,
        #   no internal IIR filter (the trainer smooths the signal itself),
        #   0.5 ms standby, normal (continuous) mode.
        # Max measurement time = 1.25 + 2.3*1 + (2.3*2 + 0.575) = 8.7 ms.
        self._write(_REG_CTRL_HUM, 0x00)
        self._write(_REG_CONFIG, (0b000 << 5) | (0b000 << 2))
        self._write(_REG_CTRL_MEAS, (0b001 << 5) | (0b010 << 2) | 0b11)
        self.temperature = None

    def _read(self, reg, n):
        return self.i2c.readfrom_mem(self.addr, reg, n)

    def _write(self, reg, value):
        self.i2c.writeto_mem(self.addr, reg, bytes((value,)))

    def _wait_ready(self):
        for _ in range(50):
            # bit 0 = "im_update": still copying calibration after reset
            if not (self._read(_REG_STATUS, 1)[0] & 0x01):
                return
        raise OSError("BME280 did not finish resetting")

    def read_pa(self):
        d = self._read(_REG_DATA, 6)
        adc_p = (d[0] << 12) | (d[1] << 4) | (d[2] >> 4)
        adc_t = (d[3] << 12) | (d[4] << 4) | (d[5] >> 4)
        self.temperature, pa = compensate(adc_t, adc_p, self.cal)
        return pa


class PressureSensor:
    """Gauge pressure in cmH2O from a BME280, with zeroing to room air."""

    MAX_PA = 110000.0     # top of the BME280's rated range (1100 hPa)

    def __init__(self, chip):
        self.chip = chip
        self.zero_pa = None
        self.fault = False
        self.over_range = False
        self._last = 0.0

    def read(self):
        """cmH2O above the room-air zero. Never raises: on an I2C error it
        sets .fault and repeats the last good value, so a wobbly wire does
        not crash the trainer mid-session."""
        try:
            pa = self.chip.read_pa()
        except OSError:
            self.fault = True
            return self._last
        self.fault = pa <= 0
        self.over_range = pa >= self.MAX_PA
        if self.zero_pa is None or self.fault:
            return self._last
        self._last = (pa - self.zero_pa) / PA_PER_CMH2O
        return self._last

    def calibrate_zero(self, samples, sleep_ms=None):
        """Average room-air readings and call that zero.

        The mask must be OFF the test lung and the bag untouched, so the
        sensor sees plain room air. Returns (zero in hPa, spread in cmH2O);
        a big spread means something moved during zeroing.
        """
        values = []
        for _ in range(samples):
            try:
                values.append(self.chip.read_pa())
            except OSError:
                pass
            if sleep_ms:
                sleep_ms(10)            # let the chip make a fresh reading
        if not values:
            self.fault = True
            return None, 999.0
        self.zero_pa = sum(values) / len(values)
        spread = (max(values) - min(values)) / PA_PER_CMH2O
        return self.zero_pa / 100.0, spread
