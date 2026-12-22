import json
import subprocess as sp
import sys
import threading
import time

import numpy as np

STREAM = "https://potok.faero.top/"


def scale(data, level):
    return (np.frombuffer(data, dtype="<i2") * (level / 100)).astype("<i2").tobytes()


def relative_gain(target, system):
    """One cubic volume curve. Never amplify PCM above unity."""
    if system is None:
        return (target / 100) ** 3
    if system <= 0:
        return 0.0
    return min(1.0, (target / system) ** 3)


def system_level():
    try:
        import re

        volume = sp.check_output(
            ["pactl", "get-sink-volume", "@DEFAULT_SINK@"], timeout=2
        )
        mute = sp.check_output(
            ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
            timeout=2,
            env=dict(__import__("os").environ, LC_ALL="C"),
        )
        return 0 if b"yes" in mute else int(re.search(rb"(\d+)%", volume)[1])
    except (OSError, sp.SubprocessError, TypeError):
        return None


class Radio:
    def __init__(self):
        self.volume = 5
        self.master = None
        self.effective_db = -160
        self.active = False
        self.state = "idle"
        self.worker = None
        self.processes = []
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.failed = False
        self.retry = True

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        self.cancel.clear()
        self.effective_db = -160
        self.active = True
        self.state = "connecting"
        self.failed = False
        self.worker = threading.Thread(target=self.run, daemon=True)
        self.worker.start()

    def spawn(self, args, **kw):
        with self.lock:
            if self.cancel.is_set():
                raise InterruptedError
            proc = sp.Popen(args, **kw)
            self.processes.append(proc)
            return proc

    def verified(self, out):
        try:

            def nodes(kind):
                return json.loads(
                    sp.check_output(["pactl", "-f", "json", "list", kind], timeout=2)
                )

            inputs = nodes("sink-inputs")
            for x in inputs:
                if str(x.get("properties", {}).get("application.process.id")) != str(
                    out.pid
                ):
                    continue
                if (
                    x.get("corked")
                    or x.get("mute")
                    or not any(v.get("value", 0) for v in x.get("volume", {}).values())
                ):
                    return False
                for sink in nodes("sinks"):
                    if str(sink["index"]) == str(x["sink"]):
                        return (
                            sink["state"] == "RUNNING"
                            and not sink["mute"]
                            and any(v["value"] for v in sink["volume"].values())
                        )
        except (ValueError, KeyError, sp.SubprocessError, OSError):
            pass
        return False

    def stream(self):
        source = self.spawn(
            [
                "curl",
                "-fsSLN",
                "--connect-timeout",
                "6",
                "--speed-limit",
                "1024",
                "--speed-time",
                "8",
                STREAM,
            ],
            stdout=sp.PIPE,
        )
        dec = self.spawn(
            [
                "mpg123",
                "-q",
                "-s",
                "--stereo",
                "-r",
                "48000",
                "-",
            ],
            stdin=source.stdout,
            stdout=sp.PIPE,
        )
        source.stdout.close()
        out = None
        check = 0
        result = []
        verified = False
        checking = False

        def inspect_stream():
            result.append(self.verified(out))

        misses = 0
        signal_time = 0
        energy = frames = 0
        gain = 0.0
        while not self.cancel.is_set():
            data = dec.stdout.read(3840)
            if not data:
                return
            if out is None:
                self.state = "output"
                out = self.spawn(
                    [
                        "pacat",
                        "--playback",
                        "--raw",
                        "--format=s16le",
                        "--channels=2",
                        "--rate=48000",
                        "--latency-msec=150",
                        "--client-name=FaeroFM",
                    ],
                    stdin=sp.PIPE,
                )
            desired = relative_gain(self.volume, self.master)
            gain = min(desired, gain + 0.05)
            pcm = scale(data, 100 * gain)
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
            energy += float(samples @ samples)
            frames += len(samples)
            if frames >= 48000:
                rms = (energy / frames) ** 0.5 / 32768
                if self.master is not None:
                    rms *= (self.master / 100) ** 3
                self.effective_db = round(20 * np.log10(max(1e-8, rms)))
                energy = frames = 0
            if any(pcm):
                signal_time = time.monotonic()
            out.stdin.write(pcm)
            out.stdin.flush()
            now = time.monotonic()
            if result:
                verified = result.pop()
                checking = False
                check = now + (4 if verified else 0.45)
                misses = 0 if verified else misses + 1
                if misses >= 5:
                    raise OSError("No active sink")
            if now >= check and not checking:
                checking = True
                threading.Thread(target=inspect_stream, daemon=True).start()
            state = (
                ("playing" if now - signal_time < 3 and self.volume else "quiet")
                if verified
                else "output"
            )
            if (
                state == "playing"
                and self.master is not None
                and self.effective_db < -68
            ):
                state = "low"
            if state != self.state:
                print(
                    f"FaeroFM output={state} level={self.volume} master={self.master} est_dbfs={self.effective_db} pid={getattr(out, 'pid', 0)}",
                    file=sys.stderr,
                    flush=True,
                )
                self.state = state

    def run(self):
        for attempt in range(3):
            self.state = "connecting"
            try:
                self.stream()
            except (OSError, ValueError) as exc:
                if not self.cancel.is_set():
                    print("FaeroFM audio", exc, file=sys.stderr, flush=True)
                if self.processes and self.processes[-1].args[0] == "pacat":
                    self.state = "output"
            finally:
                with self.lock:
                    for proc in reversed(self.processes):
                        if proc.poll() is None:
                            proc.kill()
                        proc.wait()
                        for pipe in [proc.stdout, proc.stdin]:
                            if pipe:
                                try:
                                    pipe.close()
                                except OSError:
                                    pass
                    self.processes.clear()
            if (
                self.state == "output"
                or not self.retry
                or attempt == 2
                or self.cancel.wait(1)
            ):
                break
        self.failed = not self.cancel.is_set()
        self.state = (
            ("device" if self.state == "output" else "network")
            if self.failed
            else "idle"
        )
        self.active = False

    def stop(self):
        self.cancel.set()
        with self.lock:
            for proc in reversed(self.processes):
                if proc.poll() is None:
                    proc.kill()
        if self.worker:
            self.worker.join(1)
        self.state = "idle"


def set_level(value):
    try:
        sp.run(
            ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{value}%"],
            check=True,
            timeout=2,
        )
        return system_level()
    except (OSError, sp.SubprocessError):
        return None
