# display.py — a small SSD1306 OLED driver plus the trainer's screen layout.
#
# Made for the Adafruit 0.96" 128x64 OLED (#326), which uses the SSD1306
# chip and speaks I2C out of the box (STEMMA QT version, auto-reset, so its
# RST pin can be left unconnected).
#
# The driver was written for this project from the SSD1306 datasheet's
# power-on sequence; it uses MicroPython's built-in `framebuf` for drawing.
# (MicroPython also publishes an ssd1306.py driver under the MIT licence in
# micropython-lib; you could use that instead.)

try:
    import framebuf
except ImportError:          # running the unit tests on a laptop
    framebuf = None

_INIT = (
    0xAE,        # display off while we configure
    0x20, 0x00,  # horizontal addressing mode
    0x40,        # start line 0
    0xA1,        # mirror columns (so text is not backwards)
    0xA8, 63,    # 64 rows
    0xC8,        # mirror rows
    0xD3, 0x00,  # no vertical offset
    0xDA, 0x12,  # COM pin layout for 128x64 panels
    0xD5, 0x80,  # clock
    0xD9, 0xF1,  # pre-charge period
    0xDB, 0x30,  # VCOM level
    0x81, 0xCF,  # contrast
    0xA4,        # show RAM contents
    0xA6,        # normal (not inverted)
    0x8D, 0x14,  # turn on the internal charge pump
    0xAF,        # display on
)


class SSD1306:
    def __init__(self, i2c, width=128, height=64, addr=0x3C):
        self.i2c = i2c
        self.addr = addr
        self.width = width
        self.height = height
        self.buffer = bytearray(width * height // 8)
        self.fb = framebuf.FrameBuffer(self.buffer, width, height,
                                       framebuf.MONO_VLSB)
        self._glyph_buf = bytearray(8)
        self._glyph = framebuf.FrameBuffer(self._glyph_buf, 8, 8,
                                           framebuf.MONO_VLSB)
        for cmd in _INIT:
            self._cmd(cmd)
        self.fill(0)
        self.show()

    def _cmd(self, c):
        self.i2c.writeto(self.addr, bytes((0x80, c)))

    def show(self):
        for c in (0x21, 0, self.width - 1, 0x22, 0, self.height // 8 - 1):
            self._cmd(c)
        self.i2c.writevto(self.addr, (b"\x40", self.buffer))

    # Thin wrappers so the layout code does not care which driver it uses.
    def fill(self, c):
        self.fb.fill(c)

    def text(self, s, x, y, c=1):
        self.fb.text(s, x, y, c)

    def fill_rect(self, x, y, w, h, c):
        self.fb.fill_rect(x, y, w, h, c)

    def rect(self, x, y, w, h, c):
        self.fb.rect(x, y, w, h, c)

    def big_text(self, s, x, y, scale=3, c=1):
        """Draw text `scale` times larger than the built-in 8x8 font."""
        for ch in s:
            self._glyph.fill(0)
            self._glyph.text(ch, 0, 0, 1)
            for gy in range(8):
                for gx in range(8):
                    if self._glyph.pixel(gx, gy):
                        self.fb.fill_rect(x + gx * scale, y + gy * scale,
                                          scale, scale, c)
            x += 8 * scale


# ----------------------------------------------------------------- layout ----
#
#  +--------------------------------+
#  |ADULT          goal 10/min      |  row 0  : mode + target
#  | 11            PIP  18          |  rows 12-35: big live rate
#  | 11   bpm      PEEP  5          |            + small numbers
#  | 11            Ti  1.0s         |
#  |[  SLOW DOWN  ]                 |  row 40 : coaching message
#  |[#########---------------]      |  row 54 : time until next breath
#  +--------------------------------+

def draw_live(d, mode, coach, now_ms, fault=None):
    """fault: None, or a short text such as "SENSOR?" to show instead of
    the coaching message."""
    d.fill(0)
    d.text(mode["name"], 0, 0)
    d.text("goal%3d/m" % mode["rate_target"], 56, 0)

    rep = coach.last_report
    rate_txt = "--" if rep is None or rep.rate is None else "%d" % round(rep.rate)
    d.big_text(rate_txt, 0, 12, 3)
    d.text("bpm", 48, 28)   # breaths per minute

    if rep is not None:
        p = rep.pulse
        d.text("PIP %3d" % round(p.peak), 72, 12)
        d.text("PEEP%3d" % round(p.floor_before), 72, 22)
        d.text("Ti %.1fs" % p.duration_s, 72, 32)

    msg = fault if fault else coach.message
    if fault or coach.is_warning():
        d.fill_rect(0, 42, 128, 10, 1)      # white bar = pay attention
        d.text(msg, (128 - 8 * len(msg)) // 2, 43, 0)
    else:
        d.text(msg, (128 - 8 * len(msg)) // 2, 43, 1)

    # Breath cue: the bar fills up; when it is full, give the next breath.
    frac = coach.cue_fraction(now_ms)
    d.rect(0, 55, 128, 9, 1)
    d.fill_rect(2, 57, int(124 * frac), 5, 1)


def draw_summary(d, mode, summary):
    d.fill(0)
    d.text("SESSION " + mode["name"], 0, 0)
    d.text("Breaths  %4d" % summary["breaths"], 0, 12)
    d.text("Rate ok  %3d%%" % summary["rate_pct"], 0, 22)
    d.text("Press ok %3d%%" % summary["pressure_pct"], 0, 32)
    d.text("Ti ok    %3d%%" % summary["ti_pct"], 0, 42)
    d.text("Leaks%3d Max%3d" % (summary["leaks"], round(summary["max_pip"])),
           0, 54)


def draw_message(d, line1, line2=""):
    d.fill(0)
    d.text(line1, 0, 20)
    d.text(line2, 0, 34)
