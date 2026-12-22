import json
import os
import re
from pathlib import Path
from urllib.request import urlopen

import extras

LANG = ["English", "Українська", "Русский"]
BLOCKED = {"RU", "BY", "BF", "BI", "CU", "KP", "ER", "IR", "ML", "NI", "NE", "SD"}


def country():
    with urlopen("https://www.cloudflare.com/cdn-cgi/trace", timeout=6) as r:
        match = re.search(rb"^loc=([A-Z]{2})\s*$", r.read(4096), re.MULTILINE)
        if match and match[1] not in (b"XX", b"T1"):
            return match[1].decode()
    return None


def read(path):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        k: data[k]
        for k, values in {
            **extras.OPTIONS,
            "lang": LANG,
            "volume": [0, 5, 10, 15, 20, 25],
            "retry": [True, False],
            "covers": [True, False],
            "scroll": [True, False],
        }.items()
        if k in data and data[k] in values
    }


def save(path, cfg):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg))
    os.replace(tmp, path)


TEXT = {}
for row in (Path(__file__).parent / "strings.txt").read_text().splitlines():
    ru, uk, en = row.split("|")
    TEXT[ru] = [en, uk, ru]
