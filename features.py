import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import app
import extras
import ui

with (
    tempfile.TemporaryDirectory() as tmp,
    patch("pathlib.Path.home", return_value=Path(tmp)),
    patch("extras.LIGHT", Path(tmp) / "brightness"),
    patch("extras.plugged", return_value=True),
):
    extras.LIGHT.write_text("77")
    s = app.App()
    ui.draw(s).save("splash.png")
    s.region("UA")
    s.key("ENTER")
    s.level = 10
    s.info = {"title": "In And Out Of Love", "artist": "Armin van Buuren"}
    s.cover = Image.open("home.png").crop((10, 45, 103, 138))
    s.key("M")
    s.pos = 5
    s.key("ENTER")
    assert s.page == "settings"
    s.pos = 6
    s.key("ENTER")
    assert s.page == "night"
    ui.draw(s).save("options.png")
    s.key("ENTER")
    assert app.App().cfg["naod"] == "off"
    s.key("ENTER")
    s.key("ENTER")
    s.key("ESC")
    s.pos = 7
    s.key("ENTER")
    assert s.page == "about"
    ui.draw(s).save("about.png")
    s.key("ESC")
    s.key("ESC")
    s.key("ESC")
    assert s.page == "home"
    s.standby.last -= 65
    s.standby.update(s, time.monotonic())
    assert s.standby.active and extras.LIGHT.read_text() == "10"
    ui.draw(s).save("naod.png")
    s.key("X")
    assert not s.standby.active and extras.LIGHT.read_text() == "77"
    for k in "MBD":
        s.key(k)
    assert s.page == "egg"
    for t in (0, 0.4, 0.8, 1.03, 1.28, 1.6):
        assert extras.egg(t).size == (320, 170)
    s.key("ESC")
    assert s.page == "home"
    print("features pass")
from radio import relative_gain

for master in (5, 10, 25, 50, 80, 100):
    for volume in range(master + 1):
        assert (
            abs(
                relative_gain(volume, master) * (master / 100) ** 3
                - (volume / 100) ** 3
            )
            < 1e-8
        )
assert relative_gain(100, 0) == 0
assert relative_gain(100, 10) == 1
with (
    tempfile.TemporaryDirectory() as tmp,
    patch("pathlib.Path.home", return_value=Path(tmp)),
):
    s = app.App()
    s.region("UA")
    s.key("ENTER")
    s.sync_level(10)
    s.key("C")
    assert s.audio.volume == 10
    s.key("C")
    assert s.page == "system" and s.target == 15
    ui.draw(s).save("volume.png")
    s.key("ESC")
    assert s.level == 10 and s.page == "home"
    with (
        patch("app.set_level", side_effect=lambda v: v),
        patch.object(s, "job", side_effect=lambda f, done: done(f())),
    ):
        s.key("V")
        s.key("C")
        s.key("ENTER")
        assert s.level == s.audio.master == s.audio.volume == 15
    s.audio.state = "low"
    s.audio.effective_db = -94
    s.toast = ""
    ui.draw(s).save("low.png")
    print("volume checks passed")
