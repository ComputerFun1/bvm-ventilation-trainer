# BVM Ventilation Trainer — Raspberry Pi Pico W (MicroPython)

> **TRAINING USE ONLY.** This is a classroom/skills-lab trainer. It is not a
> medical device, has not been validated, and must never be connected to a
> real patient. Use it with a manikin or a test lung.

The trainer watches the pressure on the mask side of a bag-valve-mask (BVM)
and coaches the person squeezing the bag in real time:

| It measures | How | Target (adult mode) |
|---|---|---|
| Breath rate | time between breath onsets, averaged over the last 3 | 10/min (1 every 6 s), "good" band 9–11 |
| Squeeze time (Ti) | breath onset → pressure peak | about 1 s (0.7–1.5 s) |
| Peak pressure (PIP) | highest pressure of each breath | warn above 20 cmH2O |
| PEEP | lowest pressure in the pause before a breath | shown, not judged |
| Late breath | no breath for 1.5 × the target interval | "BREATHE NOW" + beep |
| Mask leak | bag squeezed but no pressure reached the mask side | needs a 2nd BME280 (optional) |

Child (20–30/min) and newborn (30–60/min) modes are picked with button K1.
All targets are in `pico/config.py`.

## How the repo is organized

```
bvm-ventilation-trainer/
├── pico/              ← copy everything in here onto the Pico
│   ├── main.py            main loop, buttons, buzzer, LEDs, zeroing
│   ├── config.py          pins and targets per mode  ← the file to edit
│   ├── breath_detector.py finds breaths in the pressure signal (no hardware code)
│   ├── coach.py           judges each breath, keeps the session score (no hardware code)
│   ├── sensors.py         BME280 driver → pressure in cmH2O, plus zeroing
│   └── display.py         SSD1306 OLED driver + screen layouts
├── tests/             ← runs on a laptop, NOT on the Pico
│   ├── sim.py             fake breaths, fake BME280, fake Pico parts
│   └── test_trainer.py    37 tests
├── docs/
│   ├── wiring.png
│   └── breath_detection.png
└── README.md
```

## Our parts

| Part | Used for |
|---|---|
| Raspberry Pi Pico W | the brain (runs MicroPython) |
| 52Pi Pico Breadboard Kit (EP-0140) | holds the Pico; its buttons K1–K4, buzzer and LEDs are the controls |
| Adafruit BME280 (#2652) | **the pressure sensor**, sealed in a small chamber (see below) |
| Adafruit 0.96" 128×64 OLED (#326) | the screen |
| Self-inflating BVM + mask + valves | what the trainee squeezes |
| Clear oxygen tubing (from the BVM kit) | **reused** as the sensor tube (we have no oxygen) |
| Jumper wires | wiring |
| Laptop + USB cable | power (no battery) and the live graph in Thonny |

**Not used:** the 2000 mL reservoir bag (only needed with an oxygen supply).
**Still needed:** something to breathe *into*: a manikin with lungs, or a
DIY test lung (see "Test lung").

### Room air only (no oxygen tank)

That's fine for a trainer. A self-inflating bag refills with **room air**
through its air inlet valve every time you let go, so it works without any
oxygen. Leave the reservoir bag off and keep the air inlet uncovered. The
trainer only measures **pressure and timing**, which are the same with or
without oxygen, so the code needs no change for this.

## Wiring

![Wiring diagram](docs/wiring.png)

Everything runs from the Pico's **3V3** pin. Nothing goes to VBUS or VSYS.

| From | To (Pico pin) | Notes |
|---|---|---|
| BME280 **VIN** | 3V3 (OUT) | |
| BME280 **GND** | GND | |
| BME280 **SCK** | GP5 | SCK is also the I2C clock (SCL) |
| BME280 **SDI** | GP4 | SDI is also the I2C data (SDA) |
| BME280 SDO, CS, 3Vo | leave unconnected | address stays 0x77 |
| OLED **Vin** | 3V3 (OUT) | |
| OLED **GND** | GND | |
| OLED **Clk** | GP5 | shares the I2C bus with the BME280 |
| OLED **Data** | GP4 | |
| OLED Rst, DC, CS, 3Vo | leave unconnected | the STEMMA QT version resets itself |
| Kit **K1** | GP15 | next mode |
| Kit **K2** | GP14 | show / hide session summary |
| Kit **K3** | GP13 | new session (clears the score) |
| Kit **K4** | GP12 | re-zero the sensor to room air |
| Kit **BEEP** | GP16 | metronome beep |
| Kit **LED1** | GP17 | flashes on each breath |
| Kit **LED2** | GP18 | on while a warning is showing |

The kit's buttons, buzzer and LEDs are **not** connected to the Pico until you
add these jumper wires (from the kit's BUTTON and LED headers). The kit's
buzzer may buzz at power-up until `main.py` starts and switches it off.

**Headers:** the BME280 and OLED came with loose header pins. Either solder
them on, or skip soldering by using STEMMA QT cables: one "STEMMA QT to male
jumper" cable from the breadboard into either board, and one STEMMA QT
cable linking the BME280 to the OLED (blue = SDA, yellow = SCL, red = 3V3,
black = GND).

The Pico W's own green LED also flashes on each breath (no wiring needed).

## Building the sensor chamber

The BME280 measures the air pressure **right around it**. Out on the desk it
only measures the room, so it has to sit in a small **sealed box connected
by a tube to the airway**:

```
   BVM ── patient valve ──┬── mask ── test lung / manikin
                          │
                  (side port or T-piece)
                          │  clear oxygen tubing (reused)
                          ▼
                ┌──────────────────┐
                │  BME280 board    │  ← small airtight container
                └────────┬─────────┘    (pill bottle / film canister)
                         │ 4 wires out, hole sealed with hot glue
                         ▼
                    Pico breadboard
```

1. Put the BME280 board in a small rigid container with a tight lid.
2. Make two small holes: one for the tubing, one for the 4 wires. Seal both
   with hot glue all the way round. **Any leak makes the readings too low.**
3. Connect the other end of the tubing to the airway **between the patient
   valve and the mask**. Use a pressure/manometer port if the patient valve
   has one (often a small capped nipple). If not, use a 22 mm T-piece adapter
   between the valve and the mask.
4. **Leak test:** with the trainer running, gently blow into the free end
   of the tube until the screen shows ~15 cmH2O, then pinch the tube shut.
   The number should hold steady. If it sinks, re-glue.

Do not put the sensor on the oxygen inlet nipple: that is on the air-intake
side and never sees the patient's pressure.

## Test lung

The trainer needs something that inflates and then pushes the air back out,
like real lungs. Options:

* a CPR manikin with lungs (best, if your class has one)
* a DIY test lung: a large balloon stretched over the patient port (or over
  a 22 mm adapter) instead of the mask

The 2000 mL reservoir bag is **not** a good test lung: it is floppy, so it
does not push air back out, and the pressure curve will not look like real
breathing.

## Installing (Thonny)

1. Install Thonny (thonny.org).
2. Hold **BOOTSEL** on the Pico W while plugging it into the laptop. In
   Thonny, click the bottom-right corner → **Install MicroPython…** → choose
   **Raspberry Pi Pico W** → Install. (Once per Pico.)
3. Pick **MicroPython (Raspberry Pi Pico)** in the bottom-right corner.
4. **View → Files**. Open this repo's `pico/` folder in the top pane, select
   all 6 `.py` files → right-click → **Upload to /**.
5. Take the mask **off** the test lung and keep your hands off the bag.
6. Open `main.py` from the Pico and press the green **Run** button. It zeroes
   to room air for ~1 s, then starts coaching.
7. **View → Plotter** shows the airway pressure as a moving graph on the
   laptop, next to a line at the pressure limit.

Once it works it also starts on its own whenever the Pico gets USB power.
After changing `config.py`, upload that one file again.

## Using it

| Button | Does |
|---|---|
| **K1** | next mode: ADULT → CHILD → NEWBORN |
| **K2** | show / hide the session summary (breaths, % rate OK, % pressure OK…) |
| **K3** | start a new session |
| **K4** | re-zero to room air (mask off the lung first!) |

The bar at the bottom of the screen fills up between breaths. When it is
full (and the buzzer beeps) it is time to squeeze again.

Press **K4** whenever the room pressure may have changed: a long session,
weather changing, a door or window opened, the heating/AC switching on. The
BME280 measures *absolute* pressure, so "zero" is simply the room's pressure
at that moment.

**Laptop output:** `SERIAL_MODE = "plot"` (default) is for Thonny's Plotter.
`SERIAL_MODE = "log"` prints one CSV line per breath
(`t_ms,event,rate_bpm,pip,peep,ti_s,message`) to paste into a spreadsheet.

## Testing without a Pico

```
# from the repo root
python3 -m unittest discover tests -v
```

The 37 tests run the real code (including the full `main.run()` loop and the
BME280 driver) against simulated breaths and a simulated BME280 that answers
register by register like the real chip. They cover:

* the chip's pressure math, checked against the worked example in the Bosch datasheet
* correct rates, too fast, too slow, weak breaths, too much pressure, jabbing squeezes
* PEEP appearing after the first breath, sensor drift, noise and knocks
* a loose sensor wire, no sensor at all, high-pressure weather days
* the `ticks_ms` wrap-around
* all 4 buttons, whichever way the kit's buttons read (pressed = 1 or 0)
* the warning LED, the metronome, the Plotter output, and mask leaks

What these tests **cannot** show: real tubing, real leaks, or the Pico's
real timing. Do the bench check before using it in a class.

### Bench check before teaching
1. **Water manometer:** fill a clear U-shaped tube partly with water and
   connect one side to the airway. The difference in water height, in cm,
   is the pressure in cmH2O by definition. Compare it with the screen at a
   few pressures (±2 cmH2O is a reasonable goal).
2. If you have a PEEP valve, set 5 and 10 cmH2O and check the PEEP reading.
3. Squeeze in time with a stopwatch at 6/min, 10/min and 20/min and check the rate.
4. Do the chamber leak test above.

## Known limits (please read)

* **Pressure is not volume.** The same squeeze gives a higher pressure in a
  stiff lung than in a soft one. Guidelines ask for "enough volume for visible
  chest rise", and this trainer cannot measure volume. Adding a flow sensor
  (for example a Sensirion SDP810 across a small restriction) and adding up
  the flow over time would.
* The BME280 is rated up to 1100 hPa (absolute). With normal room air
  (~1013 hPa) that leaves about 85 cmH2O. Above that the screen shows
  "PRESSURE MAX".
* Squeeze time is measured from when pressure is ~1 cmH2O up, so it reads
  ~5–10% short of the true squeeze.
* The pressure warning limits are teaching thresholds, not clinical rules.
  The newborn mode's pressure limits are placeholders to set from your
  NRP/local protocol.
* 30:2 CPR (two breaths in the compression pause) is not a separate mode. The
  rate logic is written for continuous rescue breathing / advanced-airway
  ventilation.

## References
* 2025 AHA Guidelines for CPR and ECC: Part 7 Adult BLS; Part 6 Pediatric BLS; 2025 AHA/AAP neonatal update.
* Aufderheide TP et al. *Hyperventilation-induced hypotension during CPR.* Circulation 2004;109:1960–5.
* Bosch Sensortec BME280 datasheet (registers, compensation formulas).
* Adafruit learning guides for the BME280 (#2652) and the monochrome OLED (#326).
* 52Pi wiki: EP-0140 Pico Breadboard Kit.
