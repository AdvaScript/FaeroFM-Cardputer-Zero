"""Silent checks. Never open an audio device or write to the station."""

import time
from unittest.mock import patch

import numpy as np

import app
import radio
import ui


def wait(s, condition):
    end = time.monotonic() + 18
    while not condition():
        s.update()
        assert time.monotonic() < end
        time.sleep(0.05)


def run():
    s = app.App()
    s.region("UA")
    assert s.page == "language"
    ui.draw(s).save("language.png")
    s.key("ENTER")
    assert app.App().lang == 1 and app.App().cfg["lang"] == "Українська"
    s.settings()
    ui.draw(s).save("settings.png")
    s.show("home")
    for code in app.prefs.BLOCKED:
        other = app.App()
        other.region(code)
        other.key("SPACE")
        other.key("M")
        assert other.page == "blocked" and not other.audio.active
    ui.draw(other).save("blocked.png")
    other.region("CN")
    assert other.allowed
    other.region(None)
    assert not other.allowed
    s.level = 10
    wait(s, lambda: s.info and (s.cover or not s.info.get("cover")))
    print(s.info.get("title"), s.info.get("artist"), flush=True)
    for key, name in [
        ("", "home"),
        ("H", "history"),
        ("M", "menu"),
        ("Q", "queue"),
        ("S", "search"),
    ]:
        if key:
            s.key(key)
        if key == "Q":
            wait(s, lambda: s.page == "queue")
        im = ui.draw(s)
        assert len(app.frame(im)) == 108800
        im.save(name + ".png")
    for key in "MOBY":
        s.key(key)
    s.key("ENTER")
    wait(s, lambda: s.page == "list")
    assert s.items
    s.key("ENTER")
    assert s.page == "confirm"
    s.key("ESC")
    s.pos = 4
    s.key("ENTER")
    s.key("ENTER")
    assert s.page == "confirm" and s.pending["action"] == "rate"
    s.key("ESC")
    s.key("ESC")
    assert s.page == "home"
    s.key("C")
    assert s.audio.volume == 10
    s.key("Z")
    assert s.audio.volume == 5
    s.key("ESC")
    assert not s.running
    assert not s.audio.active
    raw = np.array([32767, -32768, 0], dtype="<i2").tobytes()
    assert radio.scale(raw, 0) == bytes(6) and radio.scale(raw, 100) == raw
    assert max(abs(np.frombuffer(radio.scale(raw, 5), dtype="<i2"))) < 1640
    print("silent checks passed")


if __name__ == "__main__":
    original = app.fetch

    def readonly(path, post=None):
        assert post is None
        return original(path)

    with (
        __import__("tempfile").TemporaryDirectory() as temp,
        patch("pathlib.Path.home", return_value=app.Path(temp)),
        patch("app.system_level", return_value=10),
        patch("subprocess.Popen", side_effect=AssertionError),
        patch("app.fetch", readonly),
    ):
        run()
