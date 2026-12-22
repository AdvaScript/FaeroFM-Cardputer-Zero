import time
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

import extras

A = Path(__file__).resolve().parent / "assets"
gold = "#ffcf42"
muted = "#bcb6a7"
white = "#fffaf0"


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype(
        str(A / ("Ubuntu-Bold.ttf" if bold else "Ubuntu-Regular.ttf")),
        size,
        layout_engine=ImageFont.Layout.BASIC,
    )


def art(name, size):
    return Image.open(A / name).convert("RGBA").resize(size, Image.Resampling.LANCZOS)


base = Image.new("RGB", (320, 170), "black")
bg = art("background-mobile.jpg", (365, 92))
base.paste(ImageEnhance.Brightness(bg.convert("RGB")).enhance(1.65), (-22, -6))
logo = art("logo-mobile.gif", (106, 27))
base.paste(logo, (9, 5), logo)


def icon():
    im = Image.new("RGBA", (80, 80))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((1, 1, 78, 78), 17, "#100e08", gold, 2)
    pic = bg.crop((130, 0, 210, 80)).convert("RGB")
    mask = Image.new("L", (80, 80))
    ImageDraw.Draw(mask).rounded_rectangle((3, 3, 76, 76), 15, 255)
    im.paste(pic, (0, 0), mask)
    mark = Image.open(A / "logo-mobile.gif").convert("RGBA")
    for box, size, xy in [
        ((0, 0, 922, 361), (60, 24), (10, 10)),
        ((924, 0, 1414, 361), (45, 33), (18, 38)),
    ]:
        part = mark.crop(box).resize(size, Image.Resampling.LANCZOS)
        im.paste(part, xy, part)
    return im


def draw(s):
    s.scrolling = False
    if s.standby.active or s.page == "preview":
        return extras.night(s)
    if s.page == "egg":
        return extras.egg(time.monotonic() - s.egg_time)
    if s.page == "checking":
        im = Image.new("RGB", (320, 170))
        im.paste(bg, (0, 0))
        mark = art("logo-mobile.gif", (188, 48))
        im.paste(mark, (66, 57), mark)
        ImageDraw.Draw(im).text(
            (160, 124),
            "old hits. Good memories.",
            font=font(13, True),
            fill=gold,
            anchor="mt",
        )
        return im
    im = base.copy()
    d = ImageDraw.Draw(im)

    def label(x, y, t, size=13, c=white, b=True, w=None, scroll=False):
        t = " ".join(str(t or "").split())[:250]
        f = font(size, b)
        if w and f.getlength(t) > w:
            if scroll and s.cfg.get("scroll", True):
                s.scrolling = True
                length = int(f.getlength(t))
                offset = max(0, min(length - w, (s.tick * 3) % (length - w + 75) - 30))
                box = im.crop((x, y, x + w, y + size + 5))
                ImageDraw.Draw(box).text((-offset, 0), t, c, font=f, anchor="lt")
                im.paste(box, (x, y))
                return
            while t and f.getlength(t + "…") > w:
                t = t[:-1]
            t += "…"
        if t:
            d.text((x, y), t, c, font=f, anchor="lt")

    p = s.page
    info = s.info
    status = {
        "idle": "СТОП",
        "quiet": "ТИХО",
        "low": "СЛАБО",
        "playing": "ИГРАЕТ",
        "connecting": "СВЯЗЬ…",
        "output": "СВЯЗЬ…",
        "device": "СБОЙ",
        "network": "СБОЙ",
    }[s.audio.state]
    if p not in ("checking", "blocked", "offline", "language"):
        if s.level is not None:
            label(
                123,
                14,
                "V  " + s.tr("Система") + f" {s.level}%",
                11,
                gold if s.level <= 15 else white,
            )
        d.ellipse((232, 16, 238, 22), gold if s.audio.state == "playing" else muted)
        label(244, 14, s.tr(status), 11)
    d.line((9, 37, 310, 37), "#a57b13")
    d.rectangle((0, 145, 319, 169), "#15130f")
    d.line((0, 145, 319, 145), "#594719")

    def footer(*items):
        x = 9
        for key, text in items:
            label(x, 153, key, 11, gold)
            x += int(font(11, True).getlength(key)) + 4
            label(x, 153, text, 11, white, False)
            x += int(font(11, False).getlength(text)) + 12

    if p == "about":
        label(11, 46, "FaeroFM", 19, gold)
        label(
            11,
            70,
            s.tr("Версия") + " 1.3.0   ·   " + s.tr("Сборка") + " 130",
            12,
            muted,
        )
        for j, (role, name) in enumerate(
            [
                ("Автор программы", "AdvaScriptCC"),
                ("Автор FaeroFM", "madebydimas"),
                ("Любимый и не заменимый", "Codex"),
            ]
        ):
            label(11, 91 + j * 17, s.tr(role) + ": " + name, 13, white, False)
        footer(("Esc", s.tr("назад")))
    elif p == "system":
        label(10, 47, s.tr("Системная громкость"), 15, gold)
        label(10, 72, str(s.target) + "%", 22)
        d.rectangle((87, 80, 309, 86), "#514933")
        if s.target:
            d.rectangle((87, 80, 87 + int(222 * s.target / 100), 86), gold)
        label(10, 108, s.tr("Для всех приложений"), 13, muted)
        import math

        db = f"{60 * math.log10(s.target / 100):.1f} dB" if s.target else "Mute"
        label(10, 126, "FaeroFM + " + s.tr("Система") + "   ·   " + db, 12, gold)
        footer(
            ("Z/C", s.tr("звук")), ("Enter", s.tr("применить")), ("Esc", s.tr("назад"))
        )
    elif p == "blocked":
        for i, line in enumerate(
            [
                "Цей застосунок розроблено в Україні.",
                "Розробник обмежив доступ із країн,",
                "які голосували проти резолюції ООН",
                "про сталий мир в Україні.",
                "Пам’ятаймо про загиблих цивільних.",
            ]
        ):
            label(10, 45 + i * 16, line, 13, white, False)
        label(10, 127, "#немовчітьпроолешки", 14, gold)
        footer(("Esc", "Вихід"))
    elif p == "offline":
        label(
            10,
            84,
            s.tr("Нет связи. Enter — повторить"),
            15,
            gold,
        )
        footer(("Esc", s.tr("выход")))
    elif p == "home":
        d.rectangle((9, 44, 103, 138), "#17130c", "#c39621")
        if s.cover is not None and s.cfg.get("covers", True):
            im.paste(s.cover, (10, 45))
        else:
            im.paste(icon(), (16, 51), icon())
        label(
            114,
            45,
            info.get("title") or (s.tr("Проверь Wi-Fi") if s.error else "FaeroFM"),
            19,
            w=198,
            scroll=True,
        )
        label(
            114,
            68,
            info.get("artist") or "Old hits. Good memories.",
            14,
            gold,
            w=197,
            scroll=True,
        )
        label(
            114,
            86,
            info.get("album") or info.get("bitrate"),
            12,
            muted,
            False,
            197,
            True,
        )
        rating = float(info.get("rating") or 0)
        for i in range(5):
            pts = []
            for j in range(10):
                a = pi * j / 5
                r = 6 if j % 2 == 0 else 3
                pts.append((120 + i * 15 + r * sin(a), 108 - r * cos(a)))
            d.polygon(pts, gold if i < round(rating) else "#615b50")
        label(
            198,
            103,
            (f"{rating:.1f}") if rating else s.tr("нет оценок"),
            11,
            muted,
            False,
        )
        for j in range(21):
            v = int(255 - 4 * j - (34 if j >= 12 else 0))
            d.line((114, 118 + j, 202, 118 + j), (v, int(v * 0.77), int(v * 0.12)))
        if s.audio.active:
            d.rectangle((122, 125, 128, 131), "black")
        else:
            d.polygon([(122, 124), (122, 132), (129, 128)], "black")
        label(
            135, 123, s.tr("Стоп") if s.audio.active else s.tr("Слушать"), 12, "#221900"
        )
        for i in range(15):
            x = 213 + i * 4
            d.rectangle(
                (x, 126, x + 2, 131),
                gold if i * 100 < s.audio.volume * 15 else "#524d40",
            )
        label(277, 123, str(s.audio.volume) + "%", 12)
        footer(
            ("SPC", s.tr("эфир")),
            ("Z/C", s.tr("звук")),
            ("H", s.tr("история")),
            ("M", s.tr("меню")),
            ("Esc", s.tr("выход")),
        )
    elif p in ("confirm", "search", "message"):
        label(
            10,
            48,
            {
                "confirm": s.tr("Подтверждение"),
                "search": s.tr("Поиск в каталоге"),
                "message": "FaeroFM",
            }[p],
            16,
            gold,
        )
        if p == "search":
            label(10, 79, s.query[-24:] + "_", 17, w=300)
            label(
                10,
                116,
                "Tab   "
                + ["ENG", "УКР", "РУС"][s.layout]
                + s.tr("     Введите исполнителя или трек"),
                12,
                muted,
            )
            footer(
                ("Enter", s.tr("найти")),
                ("Del", s.tr("стереть")),
                ("Esc", s.tr("назад")),
            )
        else:
            import textwrap

            for i, line in enumerate(textwrap.wrap(s.message, 34)[:4]):
                label(10, 73 + i * 17, line, 14, w=300)
            footer(
                ("Enter", s.tr("отправить") if p == "confirm" else s.tr("готово")),
                ("Esc", s.tr("назад")),
            )
    else:
        label(9, 45, s.heading, 14, gold, w=245)
        if s.rows:
            label(264, 46, f"{s.pos + 1}/{len(s.rows)}", 12, muted)
        for i, t in enumerate(s.rows):
            if i // 4 != s.pos // 4:
                continue
            y = 63 + i % 4 * 20
            if i == s.pos:
                d.rounded_rectangle((7, y, 312, y + 19), 3, "#47350a")
            label(13, y + 3, t, 13, white, i == s.pos, 294, i == s.pos)
        footer(
            ("F/X", s.tr("выбор")), ("Enter", s.tr("открыть")), ("Esc", s.tr("назад"))
        )
    if p == "home" and s.audio.state == "low":
        d.rectangle((0, 146, 319, 169), "#342807")
        label(
            9,
            152,
            s.tr("Тихо · C громче · V система") + f"  {s.audio.effective_db} dBFS",
            12,
            gold,
            w=303,
        )
    if s.toast:
        d.rectangle((0, 146, 319, 169), "#342807")
        label(10, 152, s.toast, 12, gold, w=300)
    return im
