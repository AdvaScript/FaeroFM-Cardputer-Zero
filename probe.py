"""Decode live MP3 into memory only. No audio backend is started."""

import time

import numpy as np

import radio


class Collector:
    def __init__(self):
        self.stdin = self
        self.count = self.peak = 0

    def write(self, data):
        self.count += len(data)
        self.peak = max(self.peak, int(np.abs(np.frombuffer(data, dtype="<i2")).max()))

    def flush(self):
        pass


class Probe(radio.Radio):
    def verified(self, out):
        return out is sink

    def spawn(self, args, **kw):
        if args[0] == "pacat":
            return sink
        if args[0] not in ["curl", "mpg123"]:
            raise AssertionError
        return super().spawn(args, **kw)


sink = Collector()
r = Probe()
r.start()
try:
    end = time.monotonic() + 25
    while time.monotonic() < end and (sink.count < 384000 or r.state != "playing"):
        time.sleep(0.05)
    print(sink.count, sink.peak, r.state, flush=True)
    assert sink.count >= 384000 and sink.peak and r.state == "playing"
finally:
    r.stop()
assert not r.processes
