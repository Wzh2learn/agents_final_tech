"""Pause a live GB10 training schedule at drained optimizer boundaries."""

from argparse import Namespace
from pathlib import Path
import time


class ThermalSchedule:
    """Keep the loaded guard, GPU drain, and clock injectable for offline tests."""

    def __init__(self, updates, *, guard, synchronize, log, clock=time.monotonic):
        self._updates = tuple(updates)
        self._guard = guard
        self._synchronize = synchronize
        self._log = Path(log)
        self._clock = clock
        self._started = clock()
        self._paused_at = None
        self._cooldown_seconds = 0.0
        self._cooldowns = 0
        self._probe = Namespace(
            sysfs_root=guard.SYSFS, no_nvidia_smi=False, nvidia_smi_telemetry=False,
        )
        self._cooldown = Namespace(
            sysfs_root=guard.SYSFS, no_nvidia_smi=False, nvidia_smi_telemetry=True,
            seconds=900, stable_seconds=180, timeout=3600, interval=15, log=self._log,
        )

    def __len__(self):
        return len(self._updates)

    def __iter__(self):
        for completed, update in enumerate(self._updates):
            self._boundary(completed)
            yield update
        self._boundary(len(self))

    def _boundary(self, completed):
        self._synchronize()
        try:
            record = self._guard.observe(self._probe)
            self._guard.emit({
                **record, "event": "TRAINING_OPTIMIZER_BOUNDARY", "completed_updates": completed,
            }, self._log)
            if record["status"] == "READY" and record["admission_ready"]:
                return
            if record["status"] != "COOLING":
                raise SystemExit(self._guard.THERMAL_HOLD)

            self._cooldowns += 1
            self._paused_at = self._clock()
            try:
                code = self._guard.cooldown(self._cooldown)
            finally:
                paused = self._clock() - self._paused_at
                self._cooldown_seconds += paused
                self._paused_at = None
            self._guard.emit({
                "event": "TRAINING_COOLDOWN_COMPLETE", "completed_updates": completed,
                "returncode": code, "cooldown_seconds": round(paused, 3),
            }, self._log)
            if code != 0:
                raise SystemExit(self._guard.THERMAL_HOLD)
        except InterruptedError:
            raise
        except OSError as exc:
            raise SystemExit(self._guard.THERMAL_HOLD) from exc

    def _paused_seconds(self, now):
        pending = 0.0 if self._paused_at is None else now - self._paused_at
        return self._cooldown_seconds + pending

    def monotonic(self):
        """Supply the trainer clock with cooling intervals excluded."""
        now = self._clock()
        return now - self._paused_seconds(now)

    def receipt(self):
        now = self._clock()
        elapsed = now - self._started
        paused = self._paused_seconds(now)
        return {
            "elapsed_seconds": round(elapsed, 3),
            "training_active_seconds": round(elapsed - paused, 3),
            "cooldown_seconds": round(paused, 3),
            "cooldowns": self._cooldowns,
        }
