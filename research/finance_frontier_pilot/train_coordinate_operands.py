"""Prepare or launch the matched coordinate-operand continuation using the warm trainer."""

import argparse
import json
import os
from pathlib import Path
import sys


ARMS = ("numeric", "coordinate")
STATUS = "TRAINED_ODA_JOINT_COMPACT_COORDINATE_OPERANDS"


def read(path: Path) -> dict:
    """Read a frozen experiment record."""
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list:
    """Read JSONL targets or encoded examples."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def warm_engine(study: Path):
    """Reuse the admitted continuation trainer and its checkpoint contract."""
    driver = study / "training/planning_v1"
    sys.path.insert(0, str(driver))
    try:
        import train_plan
    finally:
        sys.path.remove(str(driver))
    if Path(train_plan.__file__).resolve() != driver / "train_plan.py":
        raise ValueError("expected the existing compact warm trainer")
    return train_plan


def prepare(study: Path, paired: Path, out: Path) -> None:
    """Encode both arms and freeze one schedule that fits both sets of lengths."""
    from transformers import AutoTokenizer

    engine = warm_engine(study)
    base = engine.base
    tokenizer = AutoTokenizer.from_pretrained(base.MODEL, local_files_only=True, trust_remote_code=False)
    targets = {arm: rows(paired / f"{arm}.jsonl") for arm in ARMS}
    for a, b in zip(*targets.values(), strict=True):
        if {k: v for k, v in a.items() if k != "target"} != {k: v for k, v in b.items() if k != "target"}:
            raise ValueError("the target is the only permitted row difference")
    if len(targets["numeric"]) != 384:
        raise ValueError("expected a 384-source pilot")

    encoded = {arm: list(base.encode(targets[arm], tokenizer)) for arm in ARMS}
    longest = []
    for a, b in zip(*encoded.values(), strict=True):
        if a["input_ids"][:a["prefix"]] != b["input_ids"][:b["prefix"]]:
            raise ValueError("encoded prompts differ")
        longest.append(max((a, b), key=base.length))
    schedule = [list(base.minibatches(longest, update)) for update in base.schedule(longest)]
    if len(schedule) != 96:
        raise ValueError("expected 96 matched updates")

    adapter, warm_hashes, model_hashes = engine.warm_receipt()
    out.mkdir(mode=0o700)
    base.write_json(out / "schedule.json", schedule)
    shared = {
        "examples": len(longest), "optimizer_updates": len(schedule),
        "planned": False, "pad_token_id": tokenizer.pad_token_id,
        "warm_adapter_path": str(adapter), "warm_adapter": warm_hashes,
        "model_files": model_hashes, "trainer_sha256": base.digest(Path(engine.__file__)),
        "schedule_sha256": base.digest(out / "schedule.json"),
    }
    manifest = {}
    for arm in ARMS:
        run = out / arm / "run"
        run.mkdir(parents=True)
        path = run / "encoded.jsonl"
        with path.open("x", encoding="utf-8") as stream:
            for row in encoded[arm]:
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        supervised = [base.length(row) - row["prefix"] for row in encoded[arm]]
        plan = {**shared, "arm": arm, "encoded_sha256": base.digest(path),
                "targets_sha256": base.digest(paired / f"{arm}.jsonl"),
                "sequence_tokens": sum(map(base.length, encoded[arm])),
                "supervised_tokens": sum(supervised), "max_supervised_tokens": max(supervised)}
        base.write_json(run / "PLAN.json", plan)
        manifest[arm] = base.digest(run / "PLAN.json")
    base.write_json(out / "READY.json", {**shared, "plans": manifest})


def run_or_check(study: Path, out: Path, *, train: bool) -> None:
    """Verify both plans before optionally taking the warm trainer's GPU lease."""
    engine = warm_engine(study)
    base = engine.base
    ready = read(out / "READY.json")
    schedule = json.loads((out / "schedule.json").read_text(encoding="utf-8"))
    adapter, warm_hashes, model_hashes = engine.warm_receipt()
    if (base.digest(out / "schedule.json") != ready["schedule_sha256"]
            or base.digest(Path(engine.__file__)) != ready["trainer_sha256"]
            or (str(adapter), warm_hashes, model_hashes) !=
            (ready["warm_adapter_path"], ready["warm_adapter"], ready["model_files"])):
        raise ValueError("training schedule, engine, or warm checkpoint changed")
    prepared = {}
    for arm in ARMS:
        run = out / arm / "run"
        plan = read(run / "PLAN.json")
        path = run / "encoded.jsonl"
        if (plan["arm"] != arm or base.digest(run / "PLAN.json") != ready["plans"][arm]
                or base.digest(path) != plan["encoded_sha256"] or (run / "LIVE.json").exists()):
            raise ValueError(f"{arm} payload changed or already started")
        prepared[arm] = (run, plan, rows(path))
    if train:
        guard = os.environ.get("GB10_THERMAL_GUARD_SCRIPT")
        hold = os.environ.get("GB10_THERMAL_HOLD_FILE")
        if not guard or not Path(guard).is_file() or not hold or os.path.lexists(hold):
            raise RuntimeError("coordinate training requires an active thermal supervisor without a hold")
        engine.ARMS, engine.STATUS = ARMS, STATUS
        engine.train(prepared, schedule)
    else:
        print(json.dumps({arm: entry[1]["supervised_tokens"] for arm, entry in prepared.items()}))


def main() -> None:
    """Prepare CPU artifacts, check them, or run within an admitted GPU window."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check", "train"))
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--paired", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        if args.paired is None:
            parser.error("prepare requires --paired")
        prepare(args.study.resolve(), args.paired.resolve(), args.out.resolve())
    else:
        run_or_check(args.study.resolve(), args.out.resolve(), train=args.action == "train")


if __name__ == "__main__":
    main()
