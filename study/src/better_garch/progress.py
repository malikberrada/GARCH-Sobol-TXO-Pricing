"""Terminal and redirected-log progress with elapsed time and ETA."""
import os
import sys
import time


class Progress:
    def __init__(self, label, total, enabled=True, unit=""):
        prefix = os.environ.get("BETTER_GARCH_PROGRESS_LABEL")
        self.label = f"{prefix} | {label}" if prefix else label
        self.total, self.enabled, self.unit = total, enabled, unit
        self.start = time.monotonic()
        self.last = 0.0
        self.tty = sys.stderr.isatty() and not prefix
        self.update(0, force=True)

    def update(self, done, detail="", force=False):
        now = time.monotonic()
        if not self.enabled or (not force and done != self.total and now - self.last < (0.3 if self.tty else 8)):
            return
        self.last = now
        elapsed = now - self.start
        ratio = min(1.0, done / max(self.total, 1))
        eta = f"{elapsed * (self.total - done) / done:.0f}s" if done else "?"
        bar = "#" * int(20 * ratio) + "-" * (20 - int(20 * ratio))
        msg = f"{self.label} [{bar}] {done}/{self.total} {self.unit} {ratio:5.1%} | {elapsed:.0f}s | ETA {eta}  {detail}"
        print(("\r" if self.tty else "") + msg + (" " * 3 if self.tty else ""),
              end="" if self.tty and done < self.total else "\n", flush=True, file=sys.stderr)
