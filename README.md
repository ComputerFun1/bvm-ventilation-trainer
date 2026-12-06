# BVM Ventilation Trainer

**ENGR 1050 final project · University of Pennsylvania · Fall 2026**
**Team:** Prattay Bhattacharya, Sahil Ganjyal, Adonias Tadesse

🌐 **Project website:** <https://computerfun1.github.io/bvm-ventilation-trainer/>

A Raspberry Pi Pico W trainer that measures each breath given with a
bag-valve-mask and coaches the rescuer in real time on rate, squeeze time and
pressure, following the 2025 American Heart Association targets.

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

## The website (GitHub Pages)

The project website is the three HTML pages at the top of this repo, as the
[final project rubric](https://natrask.github.io/engr1050-fall2026/NewMaterial/FinalProject/rubric.html) asks:

| Page | File | Rubric item |
|---|---|---|
| 1. Overview | `index.html` | The two bullets: goal and what we achieved |
| 2. Components | `components.html` | Each component, what it does, photos of it working |
| 3. Final demo | `demo.html` | What the demo does, the video, results, partial success |

`style.css` controls the whole look (change the colours at the top). Plain
HTML and CSS only, with no JavaScript, as the course guide asks.

### Turn the site on (once)
1. On GitHub: **Settings → Pages**.
2. **Source:** Deploy from a branch. **Branch:** `main`, folder `/ (root)`. Click **Save**.
3. After 1–2 minutes the page says **Your site is live at …**.
4. Open that link in a **private/incognito window** to check it works, then
   submit the `github.io` link on Canvas (due Thursday, December 17).

If **Pages** is greyed out, the repo is private. Either make it **Public**
(Settings → General → Danger Zone → Change visibility), or get GitHub Pro free
through the GitHub Student Developer Pack, which allows Pages on private repos.
The "View the code" links on the site only work for visitors if the repo is public.

### Adding your photos and videos
Every "Photo coming soon" box shows the photo **automatically** as soon as a
file with that exact name is in `media/`. Just upload it, with no code edits.
Names are case-sensitive: use lower-case `.jpg` exactly as written.

| Upload this file to `media/` | What it should show | Page |
|---|---|---|
| `test-buttons-leds.jpg` | LEDs lit during `hardware_check.py` | Components 1 |
| `test-pressure.jpg` | Thonny's Plotter: pressure jumps when someone blows into the tube | Components 2 |
| `test-oled.jpg` | The screen showing the live trainer display | Components 3 |
| `sensor-chamber.jpg` | The finished sensor chamber connected to the airway | Components 4 |
| `demo-photo-1.jpg` | The whole setup during the demo | Final demo |
| `demo-photo-2.jpg` | Close-up of the screen showing a coaching message | Final demo |
| `final-demo.mp4` | The demo video (see below) | Final demo |

**The video needs one small edit.** Upload `media/final-demo.mp4` (phone video
under about 1 minute / 25 MB). Then open `demo.html`, find
`HOW TO ADD THE VIDEO`, delete the `<div class="placeholder">…</div>` line
under it, and remove the `<!--` and `-->` around the `<video>` line. For a
longer video, upload it to YouTube as **Unlisted**, click Share → Embed, and
paste the `<iframe>` in place of the placeholder line.

**After the demo, also edit:** the "What we observed" column and the
"Where we are" box in `demo.html`, and the "What we achieved" bullet in
`index.html`. Write what really happened, including what didn't work: the
rubric doesn't take points off for partial success, as long as it's documented.

**Before uploading:** this site is public. Check photos and videos for faces,
name tags and laptop screens with personal information. Phone photos also hide
your location in the file. On Windows: right-click → Properties → Details →
"Remove Properties and Personal Information".

## How the repo is organized

```
bvm-ventilation-trainer/
├── index.html         ← website page 1: overview
├── components.html    ← website page 2: components
├── demo.html          ← website page 3: final demo
├── style.css          ← the website's look
├── media/             ← photos and videos for the website
├── pico/              ← copy everything in here onto the Pico
│   ├── main.py            main loop, buttons, buzzer, LEDs, zeroing
│   ├── config.py          pins and targets per mode  ← the file to edit
│   ├── breath_detector.py finds breaths in the pressure signal (no hardware code)
│   ├── coach.py           judges each breath, keeps the session score (no hardware code)
│   ├── sensors.py         BME280 driver → pressure in cmH2O, plus zeroing
│   └── display.py         SSD1306 OLED driver + screen layouts
├── pico_tools/
│   └── hardware_check.py  run once in Thonny to test every wire
├── tests/             ← runs on a laptop, NOT on the Pico
│   ├── sim.py             fake breaths, fake BME280, fake Pico parts
│   └── test_trainer.py    37 tests
├── docs/              ← diagrams (also used on the website)
└── README.md
```

## The whole setup at a glance

![Complete setup: air path, sensor tube, chamber, cables, Pico kit and laptop](docs/setup_overview.png)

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

### Step by step on the kit's breadboard

![Breadboard layout](docs/breadboard.png)

**Pin names:** the BME280 has no pins called SDA/SCL. On this board,
**SCK is the clock (= SCL)** and **SDI is the data (= SDA)**. On the OLED they
are called **Clk** and **Data**.

**How a breadboard works:** the 5 holes a–e in one numbered row are joined
underneath, so a wire in row 6 hole *a* touches whatever pin is in row 6
hole *c*. Different rows are not joined. Each side rail (red +, blue −) is
one long strip.

1. **Solder the header pins** onto both boards (7 pins on the BME280, 8 on the
   OLED), long side pointing down. Loose pins only pressed into the holes
   wobble and make the I2C bus fail randomly.
2. **BME280:** push its pins into **column c, rows 3–9**, so each pin sits in
   its own row. The board lies flat over columns d–e.
   Row 3 = VIN, 4 = 3Vo, 5 = GND, 6 = SCK, 7 = SDO, 8 = SDI, 9 = CS.
3. **OLED:** push its pins into **column c, rows 14–21**, screen facing up.
   The board lies flat over columns d–e.
   Row 14 = Data, 15 = Clk, 16 = DC, 17 = Rst, 18 = CS, 19 = 3Vo, 20 = Vin, 21 = GND.
4. **Power rails** (male-to-male jumpers):
   * kit's **3V3** socket → red **+** rail
   * any kit **GND** socket → blue **−** rail
   * Never use **VBUS** or **VSYS**: those are 5 V.
5. **Power to the parts:**
   * row 3 hole a → + rail (BME280 VIN)
   * row 5 hole a → − rail (BME280 GND)
   * row 20 hole a → + rail (OLED Vin)
   * row 21 hole a → − rail (OLED GND)
6. **Data wires to the Pico:**
   * row 8 hole b → the kit's **GP4** socket (data)
   * row 6 hole b → the kit's **GP5** socket (clock)
7. **Share the bus with the OLED:**
   * row 8 hole a → row 14 hole a (data: BME280 SDI → OLED Data)
   * row 6 hole a → row 15 hole a (clock: BME280 SCK → OLED Clk)
8. Leave BME280 3Vo, SDO, CS and OLED DC, Rst, CS, 3Vo **unconnected**.
9. Buttons, buzzer and LEDs: female-to-female jumpers from the kit's BUTTON and
   LED headers to the GP sockets in the table above.

**Check before running:** in Thonny's Shell type
`from machine import I2C, Pin; print([hex(a) for a in I2C(0, sda=Pin(4), scl=Pin(5)).scan()])`.
You should see `['0x3d', '0x77']`: 0x3D is the OLED and 0x77 the BME280. An
empty list means the GP4/GP5 wires or the power rails are wrong.

**When the sensor goes into its chamber:** pull the BME280 out of rows 3–9 and
connect it with 4 longer female-to-male jumpers from its VIN, GND, SCK and SDI
pins into **column c of rows 3, 5, 6 and 8**, the same rows it used before. Everything
else stays the same.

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

### Connecting the airway to the sensor (step by step)

![Airway connection options and sensor chamber](docs/airway_connection.png)

* **Option A:** the patient valve has a small pressure/manometer nipple →
  pull its cap off and push the clear tubing over it.
* **Option B:** no port → measure inside the balloon test lung: the tube
  slides ~3 cm into the balloon through its neck, and the neck is taped
  airtight around both the mask opening (or 22 mm adapter) and the tube.
* **Chamber:** move the BME280 off the breadboard into a small sealed bottle;
  4 wires (VIN, GND, SCK, SDI) come out through a hot-glued hole and plug into
  the same breadboard rows its pins used before.

## Check every wire: `pico_tools/hardware_check.py`

Open it in Thonny (with the 6 `pico/` files already on the Pico) and press
Run. It tests the I2C bus, the pressure sensor (blow into the tube), the
screen, LEDs, buzzer and all four buttons, and prints PASS/CHECK with what to
fix. Run it after any re-wiring.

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

## Credits
Photos: taken by our team. Code and diagrams were made with help from an AI
assistant (Claude); our team reviewed them and is responsible for every result
reported. Website layout based on the
[ENGR 1050 project template](https://github.com/natrask/engr1050-project-template).
