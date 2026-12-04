# sensors.py — reads an analog pressure sensor through the Pico's ADC.
#
# Default part: NXP MPXV5010 (0-10 kPa, about 0-102 cmH2O).
# Datasheet transfer function:  Vout = Vs * (0.09 * P_kPa + 0.04)
#
# WIRING (one sensor):
#   sensor Vs   -> Pico VBUS (pin 40, 5 V from USB)
#   sensor GND  -> Pico GND
#   sensor Vout -> 10k -> ADC pin -> 20k -> GND      (voltage divider!)
#   Without the divider the 4.7 V full-scale output could damage the
#   Pico, whose ADC pins are only rated to 3.3 V.
#
# The conversion helpers are plain functions so they can be unit-tested
# on a laptop without a Pico.


def counts_to_cmh2o(counts, supply_v, divider_ratio, adc_ref_v, sens,
                    offset, kpa_to_cmh2o):
    """Convert a 16-bit ADC reading (0-65535) to gauge pressure in cmH2O."""
    v_adc = counts * adc_ref_v / 65535.0
    v_sensor = v_adc / divider_ratio
    p_kpa = (v_sensor / supply_v - offset) / sens
    return p_kpa * kpa_to_cmh2o


class AnalogPressureSensor:
    """Pressure sensor on one ADC pin, with software zeroing."""

    OVERSAMPLE = 4          # average a few reads: the Pico ADC is noisy

    def __init__(self, adc, cfg):
        self.adc = adc          # machine.ADC (or a fake in tests)
        self.cfg = cfg
        self.zero = 0.0         # learned by calibrate_zero()
        self.fault = False

    def _raw_counts(self):
        total = 0
        for _ in range(self.OVERSAMPLE):
            total += self.adc.read_u16()
        return total // self.OVERSAMPLE

    def _uncorrected(self, counts):
        c = self.cfg
        return counts_to_cmh2o(counts, c.SENSOR_SUPPLY_V, c.DIVIDER_RATIO,
                               c.ADC_REF_V, c.SENSOR_SENS, c.SENSOR_OFFSET,
                               c.KPA_TO_CMH2O)

    def read(self):
        """Pressure in cmH2O relative to the zero learned at start-up."""
        counts = self._raw_counts()
        # A reading pinned near 0 V or near 3.3 V usually means a loose
        # wire or a missing divider, not a real pressure.
        self.fault = counts < 300 or counts > 65000
        return self._uncorrected(counts) - self.zero

    def calibrate_zero(self, samples, sleep_ms=None):
        """Average readings with the bag untouched and call that zero.

        Every sensor's 0-pressure output is a little different (the
        datasheet allows a spread), so a quick zero at start-up is worth
        more than any constant in the code. Returns (zero, spread) so the
        caller can complain if the bag was being squeezed during zeroing.
        """
        values = []
        for _ in range(samples):
            values.append(self._uncorrected(self._raw_counts()))
            if sleep_ms:
                sleep_ms(2)
        self.zero = sum(values) / len(values)
        spread = max(values) - min(values)
        return self.zero, spread
