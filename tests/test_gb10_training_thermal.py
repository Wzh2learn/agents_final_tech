from argparse import Namespace

import pytest

from scripts.graph.gb10_training_thermal import ThermalSchedule


class FakeGuard:
    SYSFS = object()
    THERMAL_HOLD = 75

    def __init__(self, statuses, *, cooldown_code=0):
        self.statuses = iter(statuses)
        self.cooldown_code = cooldown_code
        self.now = 100
        self.events = []
        self.schedule = None

    def clock(self):
        return self.now

    def synchronize(self):
        self.events.append("drain")

    def observe(self, args):
        assert args.sysfs_root is self.SYSFS
        status = next(self.statuses)
        return {"status": status, "admission_ready": status == "READY"}

    def emit(self, record, _log):
        self.events.append(record)

    def cooldown(self, args):
        assert args == Namespace(
            sysfs_root=self.SYSFS, no_nvidia_smi=False, nvidia_smi_telemetry=True,
            seconds=900, stable_seconds=180, timeout=3600, interval=15, log=args.log,
        )
        active = self.schedule.monotonic()
        self.now += 900
        assert self.schedule.monotonic() == active
        return self.cooldown_code


def make_schedule(tmp_path, guard, updates):
    guard.schedule = ThermalSchedule(
        updates, guard=guard, synchronize=guard.synchronize,
        log=tmp_path / "thermal.jsonl", clock=guard.clock,
    )
    return guard.schedule


def test_cooling_between_updates_preserves_identity_order_and_active_clock(tmp_path):
    updates = [(0, 1), (2, 3), (4, 5)]
    guard = FakeGuard(["READY", "COOLING", "READY", "READY"])
    schedule = make_schedule(tmp_path, guard, updates)

    assert len(schedule) == len(updates)
    for index, update in enumerate(schedule):
        assert update is updates[index]
        assert schedule.monotonic() == 100 + index * 4
        guard.events.append(index)
        guard.now += 4

    recorded = [event for event in guard.events if isinstance(event, dict)]
    boundaries = [event for event in recorded if event["event"] == "TRAINING_OPTIMIZER_BOUNDARY"]
    assert [r["completed_updates"] for r in boundaries] == [0, 1, 2, 3]
    assert guard.events.count("drain") == 4
    assert sum(event["event"] == "TRAINING_COOLDOWN_COMPLETE" for event in recorded) == 1
    assert guard.events.index(boundaries[1]) > guard.events.index(0)
    assert guard.events.index(boundaries[1]) < guard.events.index(1)
    assert schedule.receipt() == {
        "elapsed_seconds": 912, "training_active_seconds": 12,
        "cooldown_seconds": 900, "cooldowns": 1,
    }


@pytest.mark.parametrize(
    "status,cooldown_code,expected_cooling", [("HOT", 0, 0), ("UNKNOWN", 0, 0), ("COOLING", 2, 900)],
)
def test_unsafe_boundary_never_exposes_next_update(tmp_path, status, cooldown_code, expected_cooling):
    guard = FakeGuard(["READY", status], cooldown_code=cooldown_code)
    schedule = make_schedule(tmp_path, guard, [(0,), (1,)])
    updates = iter(schedule)

    assert next(updates) == (0,)
    guard.now += 4
    with pytest.raises(SystemExit) as failure:
        next(updates)

    assert failure.value.code == guard.THERMAL_HOLD
    assert schedule.receipt()["cooldown_seconds"] == expected_cooling
    assert schedule.receipt()["training_active_seconds"] == 4


def test_interrupt_during_final_cooldown_is_preserved_and_metered(tmp_path):
    guard = FakeGuard(["READY", "COOLING"])

    def interrupt(_args):
        guard.now += 37
        raise InterruptedError("supervisor stopped training")

    guard.cooldown = interrupt
    schedule = make_schedule(tmp_path, guard, [(0,)])
    updates = iter(schedule)
    assert next(updates) == (0,)
    guard.now += 4

    with pytest.raises(InterruptedError, match="supervisor stopped training"):
        next(updates)

    assert schedule.receipt() == {
        "elapsed_seconds": 41, "training_active_seconds": 4,
        "cooldown_seconds": 37, "cooldowns": 1,
    }
