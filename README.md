# BVM Ventilation Trainer — Raspberry Pi Pico (MicroPython)

> **TRAINING USE ONLY.** This is a classroom/skills-lab trainer. It is not a
> medical device, has not been validated, and must never be connected to a
> real patient. Use it with a manikin or a test lung.

The trainer watches the pressure on the mask side of a bag-valve-mask and
coaches the person squeezing the bag in real time:

| It measures | How | Target (adult mode) |
|---|---|---|
| Breath rate | time between breath onsets, averaged over the last 3 | 10/min (1 every 6 s), "good" band 9–11 |
| Squeeze time (Ti) | breath onset → pressure peak | about 1 s (0.7–1.5 s) |
| Peak pressure (PIP) | highest pressure of each breath | warn above 20 cmH2O |
| PEEP | lowest pressure in the pause before a breath | shown, not judged |
| Mask leak | bag squeezed but no pressure reached the mask side | flagged (needs the bag sensor) |
| Late breath | no breath for 1.5 × the target interval | "BREATHE NOW" |

Child (20–30/min) and newborn (30–60/min) modes are selected with the button.
All targets are in `pico/config.py`.

## How the repo is organized

```
bvm-ventilation-trainer/
├── pico/              ← copy everything in here onto the Pico
│   ├── main.py            main loop, button, buzzer, start-up zeroing
│   ├── config.py          pins, sensor constants, targets per mode  ← edit this one
│   ├── breath_detector.py finds breaths in the pressure signal (no hardware code)
│   ├── coach.py           judges each breath, keeps the session score (no hardware code)
│   ├── sensors.py         ADC reading → cmH2O, plus zeroing
│   └── display.py         small SSD1306 OLED driver + screen layouts
├── tests/             ← runs on a laptop, NOT on the Pico
│   ├── sim.py             fake breaths and fake Pico hardware
│   └── test_trainer.py    26 tests
├── docs/
│   └── breath_detection.png
└── README.md
```

### How a breath is detected

![Simulated airway pressure with detected breath onsets and peaks](docs/breath_detection.png)

The code smooths the pressure signal, counts a breath only when the pressure
clearly rises above the resting level (the PEEP floor), and ends it once the
pressure has fallen most of the way back. Squeeze time (Ti) is onset → peak.
(Plot made from simulated test data.)

## Hardware

* Raspberry Pi Pico (or Pico W/Pico 2) with MicroPython firmware
* 1–2 × NXP **MPXV5010GP/DP** (0–10 kPa analog) pressure sensors
* SSD1306 128×64 I2C OLED (optional — without it, everything goes to USB serial)
* push button, optional piezo buzzer
* 2 × (10 kΩ + 20 kΩ) resistors for the voltage dividers
* a tee/side-port between the BVM patient valve and the mask, silicone tube to the sensor
* a test lung or manikin with lungs

### Wiring

```
MPXV5010  Vs   ── Pico VBUS (pin 40, 5 V)        ← sensor needs 5 V
          GND  ── Pico GND
          Vout ──[10k]──┬── GP26 (ADC0)  airway sensor
                        └──[20k]── GND            ← divider: 4.7 V max → 3.13 V

Second sensor (bag) the same way into GP27 (ADC1).

OLED  SDA ── GP4    SCL ── GP5    VCC ── 3V3    GND ── GND
Button  GP15 ── button ── GND     (internal pull-up used)
Buzzer  (optional) GPxx ── piezo ── GND, set BUZZER_PIN in config.py
```

**Never connect the sensor output straight to the Pico.** The ADC pins are 3.3 V
max; the divider is not optional.

### Where the sensors go

* **Airway sensor (required):** on the *patient side* of the valve — a tee
  between the BVM's patient valve and the mask/test lung. Many BVMs already
  have a manometer port there; use that. This is the sensor that counts breaths.
* **Bag sensor (optional):** a tube into the bag body. Comparing the two is
  what lets the trainer tell "squeezed but the air escaped around the mask"
  (leak) apart from "didn't squeeze".

## Installing

1. Flash MicroPython for your board from micropython.org.
2. Open Thonny, connect to the Pico, and upload the six files inside the
   `pico/` folder to the Pico's top level (not inside a folder).
3. Take the mask **off** the test lung, hands off the bag, and power up. The
   trainer spends ~1 s learning each sensor's zero. (If a PEEP valve is holding
   pressure in the lung during zeroing, all readings will come out low.)
4. Put the mask on the lung and start ventilating.

**Button:** short press = next mode (or leave the summary); hold ~1 s = session
summary; hold 3 s = reset the session.

**Serial log:** with `LOG_TO_SERIAL = True` each breath prints a CSV line
(`t_ms,event,rate_bpm,pip,peep,ti_s,message`) you can paste into a spreadsheet.

## Testing without a Pico

```
# from the repo root
python3 -m unittest discover tests -v
```

26 tests run the real detection, coaching, and even the full `main.run()` loop
on simulated breaths with fake hardware: correct rates, hyperventilation,
slow rates, weak breaths, too-high pressure, jabbing squeezes, PEEP appearing
after the first breath, sensor drift, noise, knocks, mask leaks, an unplugged
sensor, the `ticks_ms` wrap-around, and the button.

What these tests **cannot** show: real sensor noise, real tubing delays, or
the Pico's actual timing. Check on the bench before trusting it in a class
(see "Bench check" below).

### Bench check before teaching
1. Compare the displayed PIP with a BVM manometer at a few pressures (±2 cmH2O is a reasonable goal).
2. Fit a PEEP valve at 5 and 10 cmH2O and check the PEEP reading.
3. Squeeze in time with a stopwatch at 6/min, 10/min, 20/min and check the rate.
4. Lift the mask off the lung during a squeeze and check "CHECK MASK SEAL" appears.

## Known limits (please read)

* **Pressure is not volume.** The same squeeze gives a higher pressure in a
  stiff lung than in a soft one. Guidelines ask for "enough volume for visible
  chest rise"; this trainer cannot measure volume. Adding a flow sensor (e.g.
  a Sensirion SDP810 across a small restriction) and integrating flow would.
* Squeeze time is measured from when pressure is ~1 cmH2O up, so it reads
  ~5–10% short of the true squeeze.
* The MPXV5010's output scales with its 5 V supply; USB voltage varies
  (4.75–5.25 V), which zeroing does not fully correct (a few % gain error).
* The pressure warning limits are teaching thresholds, not clinical rules.
  The newborn mode's pressure limits are placeholders to be set from your
  NRP/local protocol.
* 30:2 CPR (two breaths in the compression pause) is not a separate mode; the
  rate logic is written for continuous rescue breathing / advanced-airway
  ventilation.

## References for the targets
* 2025 AHA Guidelines for CPR and ECC — Part 7 Adult BLS; Part 6 Pediatric BLS; 2025 AHA/AAP neonatal update.
* Aufderheide TP et al. *Hyperventilation-induced hypotension during CPR.* Circulation 2004;109:1960–5.
* NXP MPXV5010 datasheet (transfer function).
