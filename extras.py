import time
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent / "assets"
OPTIONS = {
    "naod": ["charge", "off", "always"],
    "idle": [60, 120, 300, 600, 15, 30],
    "dim": [10, 15, 20, 30, 50, 5],
    "art": [True, False],
    "clock": [True, False],
    "meta": [True, False],
}
LIGHT = Path("/sys/class/backlight/backlight/brightness")


def plugged():
    for file in Path("/sys/class/power_supply").glob("*/status"):
        try:
            status = file.read_text().strip()
            if status in ("Charging", "Full"):
                return True
            # At charge termination the BQ27220 may report idle at 100%.
            if (
                status == "Not charging"
                and int(file.with_name("capacity").read_text()) == 100
                and int(file.with_name("current_now").read_text()) == 0
            ):
                return True
        except (OSError, ValueError):
            pass
    for file in Path("/sys/class/udc").glob("*/state"):
        try:
            if file.read_text().strip() in ("configured", "suspended"):
                return True
        except (OSError, ValueError):
            pass
    return False


class Standby:
    def __init__(self):
        self.last = time.monotonic()
        self.check = 0
        self.saved = None
        self.active = False
        self.minute = None

    def wake(self):
        self.last = time.monotonic()
        was = self.active
        self.active = False
        if self.saved is not None:
            try:
                if int(LIGHT.read_text()) == self.applied:
                    LIGHT.write_text(str(self.saved))
            except (OSError, ValueError):
                pass
            self.saved = None
        return was

    def update(self, s, now):
        if now < self.check:
            return
        self.check = now + 2
        mode = s.cfg.get("naod", "charge")
        wanted = (
            s.allowed
            and s.page == "home"
            and now - self.last >= s.cfg.get("idle", 60)
            and (mode == "always" or (mode == "charge" and plugged()))
        )
        if not wanted:
            if self.active:
                self.wake()
                s.dirty = True
            return
        if not self.active:
            try:
                old = int(LIGHT.read_text())
                if not old:
                    return
                self.applied = min(old, s.cfg.get("dim", 10))
                LIGHT.write_text(str(self.applied))
                self.saved = old
            except (OSError, ValueError):
                return
            self.active = True
            s.dirty = True
        if self.minute != int(time.time() / 60):
            self.minute = int(time.time() / 60)
            s.dirty = True


@lru_cache(None)
def face(n, b=False):
    return ImageFont.truetype(
        str(ROOT / ("Ubuntu-Bold.ttf" if b else "Ubuntu-Regular.ttf")),
        n,
        layout_engine=ImageFont.Layout.BASIC,
    )


def battery():
    try:
        return max(
            0,
            min(
                100, int(Path("/sys/class/power_supply/bq27220-0/capacity").read_text())
            ),
        )
    except (OSError, ValueError):
        return None


def night(s):
    im = Image.new("RGB", (320, 170), "black")
    d = ImageDraw.Draw(im)
    offset = (int(time.time() / 60) % 5) - 2
    value = battery()
    if value is not None:
        color = "#827f73" if value > 10 else "#b77b54"
        d.text((284, 13), str(value) + "%", font=face(11), anchor="rm", fill=color)
        d.rounded_rectangle((290, 9, 307, 17), 2, outline=color)
        d.rectangle((308, 11, 309, 15), fill=color)
        if value:
            d.rectangle(
                (292, 11, 291 + max(1, round(14 * value / 100)), 15), fill=color
            )
    x = 18 + offset
    if s.cfg.get("art", True) and s.cover:
        art = s.cover.resize((88, 88), Image.Resampling.LANCZOS)
        mask = Image.new("L", art.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 87, 87), 10, 255)
        im.paste(art, (x, 41 + offset), mask)
        x += 102

    def line(y, t, n, color, b=False):
        f = face(n, b)
        t = str(t or "")[:120]
        if f.getlength(t) > 307 - x:
            while t and f.getlength(t + "…") > 307 - x:
                t = t[:-1]
            t += "…"
        if t:
            d.text((x, y + offset), t, font=f, fill=color, anchor="lt")

    clock = s.cfg.get("clock", True)
    meta = s.cfg.get("meta", True)
    if clock:
        line(35 if meta else 62, time.strftime("%H:%M"), 38, "#eee2c4")
    if meta:
        line(85 if clock else 62, s.info.get("title") or "FaeroFM", 17, "#e6e5df", True)
        line(111 if clock else 88, s.info.get("artist"), 14, "#c9a656")
    if not clock and not meta:
        line(75, "FaeroFM", 18, "#c9a656")
    return im


@lru_cache(1)
def photo():
    return (
        Image.open(ROOT / "mbd.png")
        .convert("RGB")
        .resize((320, 320), Image.Resampling.LANCZOS)
    )


def egg(t):
    im = Image.new("RGB", (320, 170))
    if t >= 1.55:
        return photo().resize(im.size, Image.Resampling.BILINEAR)
    r = min(1, t / 0.86)
    f = max(0, min(1, (t - 0.86) / 0.48))
    stretch = max(0, (t - 1.34) / 0.21)
    h = int(26 + 134 * r * r + 10 * stretch)
    w = int(h + (320 - h) * stretch)
    tile = photo().resize((w, h), Image.Resampling.BILINEAR)
    if 0 < f < 1:
        tile = tile.rotate(360 * f, expand=True, resample=Image.Resampling.BILINEAR)
    x = int(160 - tile.width / 2 + sin(50 * t) * (2 + 4 * r) * (f == 0))
    y = int(85 - tile.height / 2 + abs(cos(28 * t)) * 7 * (f == 0) - 20 * sin(pi * f))
    im.paste(tile, (x, y))
    return im
