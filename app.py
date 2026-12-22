#!/usr/bin/python3
import fcntl
import io
import json
import os
import queue
import select
import signal
import struct
import threading
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image, ImageOps

import extras
import prefs
import ui
from radio import Radio, set_level, system_level

SITE = "https://fm.faero.top"


def fetch(path, post=None):
    req = Request(
        SITE + path,
        data=urlencode(post).encode() if post else None,
        headers={"User-Agent": "FaeroFM-CardputerZero/1.3"},
    )
    try:
        r = urlopen(req, timeout=7)
    except HTTPError as exc:
        if not post:
            raise
        r = exc
    with r:
        data = r.read(3500001)
        if len(data) > 3500000:
            raise ValueError("response too large")
        return data


def api(action, **params):
    if action == "status":
        raw = fetch("/api/status.php")
    elif action in ("submit", "rate"):
        raw = fetch("/api/requests.php", dict(action=action, **params))
    else:
        raw = fetch("/api/requests.php?" + urlencode(dict(action=action, **params)))
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise TypeError()
    return obj


def cover(path):
    if not path.startswith("/cache/covers/"):
        return None
    with Image.open(io.BytesIO(fetch(path))) as im:
        if im.width * im.height > 5000000:
            return None
        return ImageOps.fit(im.convert("RGB"), (93, 93), Image.Resampling.LANCZOS)


def frame(im):
    a = np.asarray(im, dtype=np.uint16)
    return (
        (((a[:, :, 0] >> 3) << 11) | ((a[:, :, 1] >> 2) << 5) | (a[:, :, 2] >> 3))
        .astype("<u2")
        .tobytes()
    )


class App:
    def __init__(self):
        self.audio = Radio()
        self.scrolling = False
        self.events = queue.Queue()
        self.info = {}
        self.cover = None
        self.error = False
        self.busy = False
        self.deadline = 0
        self.page = "home"
        self.tick = self.pos = self.serial = 0
        self.rows = []
        self.query = self.message = self.toast = ""
        self.layout = 0
        self.dirty = True
        self.running = True
        self.sending = False
        self.path_cfg = Path.home() / ".config/faerofm/settings.json"
        self.cfg = prefs.read(self.path_cfg)
        self.lang = prefs.LANG.index(self.cfg.get("lang", "Українська"))
        self.audio.volume = self.cfg.get("volume", 5)
        self.audio.retry = self.cfg.get("retry", True)
        self.audio_state = "idle"
        self.level = None
        self.volume_pending = False
        self.source_page = "home"
        self.next_level = 0
        self.allowed = False
        self.show("checking")
        self.region_due = 0
        self.standby = extras.Standby()
        self.sequence = ""
        self.last_key = 0
        self.egg_time = 0

    def sync_level(self, value):
        self.level = value
        self.audio.master = value
        if value is not None and value > 0:
            self.audio.volume = min(value, self.audio.volume)

    def mixer(self, target):
        if self.volume_pending:
            return
        self.source_page = self.page
        self.target = max(0, min(100, target))
        self.show("system")

    def close_mixer(self):
        if self.source_page == "settings":
            self.settings(2)
        else:
            self.show("home")

    def tr(self, key):
        return prefs.TEXT[key][self.lang] if key in prefs.TEXT else key

    def region(self, code):
        self.region_due = time.monotonic() + 900
        if not code or code in prefs.BLOCKED:
            self.allowed = False
            self.standby.wake()
            self.audio.stop()
            self.show("blocked" if code else "offline")
        elif not self.allowed:
            self.allowed = True
            if "lang" in self.cfg:
                self.show("home")
            else:
                self.language()

    def language(self):
        self.show("language", "Language  /  Мова  /  Язык", prefs.LANG)
        self.pos = self.lang

    def settings(self, i=0):
        flag = lambda k: self.tr("Вкл" if self.cfg.get(k, True) else "Выкл")
        self.show(
            "settings",
            self.tr("Настройки"),
            [
                self.tr("Язык") + "   " + prefs.LANG[self.lang],
                self.tr("Громкость при запуске") + f"   {self.cfg.get('volume', 5)}%",
                self.tr("Системная громкость") + "   ›",
                self.tr("Обложки") + "   " + flag("covers"),
                self.tr("Прокрутка") + "   " + flag("scroll"),
                self.tr("Переподключение") + "   " + flag("retry"),
                "NAOD   ›",
                self.tr("О приложении") + "   ›",
            ],
        )
        self.pos = i

    def night_settings(self, i=0):
        values = [self.cfg.get(k, v[0]) for k, v in extras.OPTIONS.items()]
        mode = self.tr(
            {"charge": "На зарядке", "off": "Выкл", "always": "Всегда"}[values[0]]
        )
        rows = [
            "NAOD   " + mode,
            self.tr("Задержка") + f"   {values[1]} s",
            self.tr("Яркость") + f"   {values[2]}%",
        ]
        rows.extend(
            self.tr(k) + "   " + self.tr("Вкл" if x else "Выкл")
            for k, x in zip(["Обложка", "Часы", "Трек и автор"], values[3:])
        )
        self.show("night", "NAOD", rows + [self.tr("Предпросмотр")])
        self.pos = i

    def store(self):
        try:
            prefs.save(self.path_cfg, self.cfg)
        except OSError:
            self.note(self.tr("Не удалось сохранить"))

    def job(self, fn, done):
        def task():
            try:
                value = fn()
            except (
                HTTPException,
                OSError,
                ValueError,
                TypeError,
                Image.DecompressionBombError,
            ):
                value = None
            self.events.put((done, value))

        threading.Thread(target=task, daemon=True).start()

    def status(self, obj):
        self.busy = False
        if not self.allowed:
            return
        self.deadline = time.monotonic() + 12
        self.error = not obj
        if not obj:
            return
        if obj.get("title") != self.info.get("title"):
            self.tick = 0
        self.info = obj
        path = obj.get("cover") or ""
        if path != getattr(self, "path", "") or (path and self.cover is None):
            self.path = path
            self.cover = None

            def assign(im):
                if path == self.path:
                    self.cover = im

            if path and self.cfg.get("covers", True):
                self.job(lambda: cover(path), assign)

    def update(self):
        now = time.monotonic()
        while not self.events.empty():
            done, value = self.events.get()
            done(value)
            self.dirty = True
        if now >= self.region_due:
            self.region_due = float("inf")
            self.job(prefs.country, self.region)
        if not self.allowed or self.page == "language":
            return
        self.standby.update(self, now)
        if self.page == "egg" and now - self.egg_time < 1.7:
            self.dirty = True
        if self.audio_state != self.audio.state:
            self.audio_state = self.audio.state
            self.dirty = True
        if now >= self.next_level and not self.volume_pending:
            self.next_level = now + (2 if self.audio.active else 6)
            stamp = self.next_level
            self.job(
                system_level,
                lambda v: self.sync_level(v) if self.next_level == stamp else None,
            )
        if now >= self.deadline and not self.busy:
            self.busy = True
            self.job(lambda: api("status"), self.status)
        if self.toast and now > self.until:
            self.toast = ""
            self.dirty = True
        if self.audio.failed:
            self.audio.failed = False
            self.note(
                self.tr("Ошибка звука")
                if self.audio.state == "device"
                else self.tr("Поток прерван. Пробел — повторить")
            )

    def note(self, t):
        self.toast = t
        self.until = time.monotonic() + 3
        self.dirty = True

    def show(self, page, heading="", rows=()):
        self.page = page
        self.heading = heading
        self.rows = rows
        self.pos = self.tick = 0
        self.serial += 1
        self.toast = ""
        self.dirty = True

    def menu(self):
        self.show(
            "menu",
            self.tr("Меню"),
            [
                self.tr("История эфира"),
                self.tr("Очередь заказов"),
                self.tr("Найти и заказать"),
                self.tr("Топ недели"),
                self.tr("Оценить трек"),
                self.tr("Настройки"),
                self.tr("Управление"),
            ],
        )

    def history(self):
        self.show(
            "history",
            self.tr("Недавно в эфире"),
            [x["track"] for x in self.info.get("history", [])]
            or [self.tr("История пока пуста")],
        )

    def listing(self, action, page=1):
        heading = {
            "list": self.tr("Поиск · ") + self.query,
            "top": self.tr("Топ недели"),
            "queue": self.tr("Очередь заказов"),
        }[action]
        self.show("loading", heading, [self.tr("Загрузка…")])
        token = self.serial

        def loaded(obj):
            if token != self.serial:
                return
            if not obj or not obj.get("success"):
                self.menu()
                self.note(self.tr("Не удалось получить список"))
                return
            self.items = obj.get("items", [])
            self.number = page
            rows = [x["artist"] + " — " + x["title"] for x in self.items]
            if action == "list" and page < obj.get("pages", 1):
                rows.append(self.tr("Далее  ›"))
            if page > 1:
                rows.append(self.tr("‹  Назад"))
            self.show(action, heading, rows or [self.tr("Список пуст")])

        params = (
            {"q": self.query, "page": page, "limit": 20} if action == "list" else {}
        )
        self.job(lambda: api(action, **params), loaded)

    def confirm(self, text, **params):
        if self.sending or not params.get("request_id"):
            self.note(self.tr("Действие пока недоступно"))
            return
        self.pending = params
        self.message = text
        self.show("confirm")

    def send(self):
        self.sending = True
        params = self.pending.copy()
        self.show("home")
        self.note(self.tr("Отправка…"))

        def finish(obj):
            self.sending = False
            if not self.allowed:
                return
            self.deadline = 0
            ok = (
                self.tr("Заказ принят")
                if params["action"] == "submit"
                else self.tr("Оценка принята")
            )
            self.message = (
                (
                    obj.get("message")
                    or (
                        ok
                        if obj.get("success")
                        else self.tr("Станция отклонила запрос")
                    )
                )
                if obj
                else self.tr("Нет ответа от станции")
            )
            if self.page == "home":
                self.show("message")
            else:
                self.note(self.message)

        self.job(lambda: api(**params), finish)

    def enter(self):
        p = self.page
        i = self.pos
        if p == "home":
            self.menu()
        elif p == "menu":
            if i == 0:
                self.history()
            elif i == 1:
                self.listing("queue")
            elif i == 2:
                self.show("search")
            elif i == 3:
                self.listing("top")
            elif i == 4:
                if not self.info.get("request_id") or self.error:
                    self.note(self.tr("Нет данных об эфире"))
                    return
                self.track = self.info.copy()
                self.show(
                    "rate",
                    self.tr("Оценка · ") + self.track["title"],
                    [f"{n} / 5" for n in range(1, 6)],
                )
                self.pos = 4
            elif i == 5:
                self.settings()
            else:
                self.show(
                    "help",
                    self.tr("Управление"),
                    [
                        self.tr("Пробел    Слушать / стоп"),
                        self.tr("Z / C    Тише / громче"),
                        self.tr("H    История эфира"),
                        self.tr("Q    Очередь"),
                        self.tr("S    Найти песню"),
                        self.tr("M    Меню"),
                        self.tr("Esc / Del    Назад или выход"),
                    ],
                )
        elif p == "language":
            first = "lang" not in self.cfg
            self.lang = i
            self.cfg["lang"] = prefs.LANG[i]
            if first:
                self.show("home")
            else:
                self.settings()
            self.store()
        elif p == "night":
            if i == 6:
                self.show("preview")
                return
            k = list(extras.OPTIONS)[i]
            opts = extras.OPTIONS[k]
            self.cfg[k] = opts[(opts.index(self.cfg.get(k, opts[0])) + 1) % len(opts)]
            self.night_settings(i)
            self.store()
        elif p == "settings":
            if i == 6:
                self.night_settings()
                return
            if i == 7:
                self.show("about")
                return
            if i == 0:
                self.language()
                return
            if i == 1:
                self.cfg["volume"] = (self.cfg.get("volume", 5) + 5) % 30
            else:
                if i == 2:
                    if self.level is None:
                        self.note(self.tr("Ошибка звука"))
                        return
                    self.mixer(self.level)
                    return
                key = ["covers", "scroll", "retry"][i - 3]
                self.cfg[key] = not self.cfg.get(key, True)
                self.audio.retry = self.cfg.get("retry", True)
                self.deadline = 0
            self.settings(i)
            self.store()
        elif p == "rate":
            self.confirm(
                self.tr("Оценить") + f" «{self.track['title']}» · {i + 1}/5?",
                action="rate",
                request_id=self.track["request_id"],
                rating=i + 1,
            )
        elif p == "search":
            self.listing("list")
        elif p in ("list", "top"):
            if i < len(self.items):
                item = self.items[i]
                self.confirm(
                    self.tr("Заказать в эфир? ") + self.rows[i],
                    action="submit",
                    request_id=item.get("request_id"),
                )
            elif self.rows[i] == self.tr("Далее  ›"):
                self.listing("list", self.number + 1)
            elif self.number > 1:
                self.listing("list", self.number - 1)
        elif p == "confirm":
            self.send()
        elif p == "message":
            self.show("home")
        elif p != "loading":
            self.menu()

    def key(self, k, repeat=False):
        p = self.page
        if repeat and (
            p == "search"
            or k not in ("F", "X", "UP", "DOWN", "Z", "C", "LEFT", "RIGHT")
        ):
            return
        self.dirty = True
        if not self.allowed:
            if k in ("ESC", "BACKSPACE"):
                self.running = False
            if p == "offline" and k == "ENTER":
                self.show("checking")
                self.region_due = 0
            return
        if self.standby.wake():
            return
        if p in ("egg", "preview", "about"):
            if k in ("ESC", "BACKSPACE") or p != "egg" and k == "ENTER":
                if p == "preview":
                    self.night_settings(6)
                elif p == "about":
                    self.settings(7)
                else:
                    self.show("home")
            return
        if p not in ("language", "search", "system", "confirm") and not repeat:
            now = time.monotonic()
            if now - self.last_key > 2:
                self.sequence = ""
            self.last_key = now
            self.sequence = (self.sequence + k)[-3:]
            if self.sequence == "MBD":
                self.show("egg")
                self.egg_time = now
                return
        if p == "home" and k == "V" and self.level is not None:
            self.mixer(self.level)
            return
        if p == "night" and k in ("ESC", "BACKSPACE"):
            self.settings(6)
            return
        if p == "system":
            if k in ("ESC", "BACKSPACE"):
                self.close_mixer()
            elif k in ("Z", "C", "LEFT", "RIGHT") and not repeat:
                self.target = max(
                    0, min(100, self.target + (5 if k in ("C", "RIGHT") else -5))
                )
            elif k == "ENTER":
                target = self.target
                self.close_mixer()
                self.volume_pending = True
                self.next_level = 0

                def result(v):
                    self.volume_pending = False
                    if v is None:
                        self.note(self.tr("Ошибка звука"))
                    else:
                        self.sync_level(v)
                        self.audio.volume = min(v, target)
                        self.note(self.tr("Громкость ") + str(v) + "%")

                self.job(lambda: set_level(target), result)
            return
        if p == "language":
            if k in ("ESC", "BACKSPACE"):
                if "lang" in self.cfg:
                    self.settings()
                else:
                    self.running = False
            elif k == "ENTER":
                self.enter()
            elif k in ("F", "X", "UP", "DOWN"):
                self.pos = (self.pos + (1 if k in ("X", "DOWN") else -1)) % 3
            return
        if k == "ESC" or (k == "BACKSPACE" and (p != "search" or not self.query)):
            if p == "home":
                self.running = False
            elif p in ("menu", "history", "message"):
                self.show("home")
            elif p == "list":
                self.show("search")
            else:
                self.menu()
        elif k == "ENTER":
            self.enter()
        elif p == "search":
            if k == "TAB":
                self.layout = (self.layout + 1) % 3
            elif k == "BACKSPACE":
                self.query = self.query[:-1]
            elif len(self.query) < 48:
                en = "qwertyuiop[]asdfghjkl;'zxcvbnm,."
                ru = "йцукенгшщзхъфывапролджэячсмитьбю"
                if self.layout == 1:
                    ru = ru.replace("ы", "і").replace("э", "є").replace("ъ", "ї")
                ch = {
                    "GRAVE": "ґ"
                    if self.layout == 1
                    else "ё"
                    if self.layout == 2
                    else "`",
                    "SPACE": " ",
                    "COMMA": ",",
                    "DOT": ".",
                    "LEFTBRACE": "[",
                    "RIGHTBRACE": "]",
                    "SEMICOLON": ";",
                    "APOSTROPHE": "'",
                    "MINUS": "-",
                }.get(k, k.lower())
                if len(ch) == 1:
                    self.query += (
                        ch.translate(str.maketrans(en, ru)) if self.layout else ch
                    )
        elif k == "SPACE" and p == "home":
            if self.audio.active:
                self.audio.stop()
            else:
                self.audio.start()
                if self.level is not None and self.level <= 15:
                    self.note(self.tr("V — тихий системный звук"))
        elif k in ("Z", "LEFT", "C", "RIGHT", "MINUS", "EQUAL"):
            if self.volume_pending:
                return
            if (
                k in ("C", "RIGHT", "EQUAL")
                and self.level is not None
                and self.audio.volume >= self.level
                and self.level < 100
            ):
                if not repeat:
                    self.mixer(self.level + 5)
                return
            self.audio.volume = min(
                self.level if self.level else 100,
                max(0, self.audio.volume + (5 if k in ("C", "RIGHT", "EQUAL") else -5)),
            )
            if p != "home":
                self.note(self.tr("Громкость ") + f"{self.audio.volume}%")
        elif k in ("UP", "DOWN", "F", "X") and self.rows:
            self.pos = (self.pos + (1 if k in ("DOWN", "X") else -1)) % len(self.rows)
            self.tick = 0
        elif k == "M":
            self.menu()
        elif k == "H":
            self.history()
        elif k == "S":
            self.show("search")
        elif k == "Q":
            self.listing("queue")


def main():
    from evdev import InputDevice, ecodes

    app = App()

    def leave(*_):
        app.running = False

    signal.signal(signal.SIGTERM, leave)
    signal.signal(signal.SIGHUP, leave)
    with open("/dev/fb_lcd", "r+b", buffering=0) as fb:
        v = struct.unpack("40I", fcntl.ioctl(fb, 0x4600, bytes(160)))
        if (v[0], v[1], v[4], v[5], v[6], v[8], v[11], v[14]) != (
            320,
            170,
            0,
            0,
            16,
            11,
            5,
            0,
        ):
            raise RuntimeError("Expected RGB565")
        kb = InputDevice("/dev/input/cardputer-zero-internal")
        try:
            next_frame = 0
            last = None
            while app.running:
                app.update()
                now = time.monotonic()
                if app.dirty or (app.scrolling and now >= next_frame):
                    if now >= next_frame:
                        app.tick += 1
                        next_frame = now + 0.12
                    img = ui.draw(app)
                    if img.tobytes() != last:
                        os.pwrite(fb.fileno(), frame(img), 0)
                        last = img.tobytes()
                    app.dirty = False
                if select.select(
                    [kb],
                    [],
                    [],
                    0.025
                    if app.page == "egg" and time.monotonic() - app.egg_time < 1.7
                    else 0.06,
                )[0]:
                    for e in kb.read():
                        if e.type == ecodes.EV_KEY and e.value:
                            name = ecodes.KEY.get(e.code, "")
                            if isinstance(name, str):
                                app.key(name.removeprefix("KEY_"), e.value == 2)
                        if not app.running:
                            break
        finally:
            app.standby.wake()
            kb.close()
            app.audio.stop()


if __name__ == "__main__":
    main()
