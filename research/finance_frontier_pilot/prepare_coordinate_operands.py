"""Prepare paired coordinate and numeric training targets from existing TRAIN rows."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from coordinate_operands import coordinate_prompt, encode_target


DATASETS = ("finqa", "tatqa")
DEPTHS = ("single", "multi")
PILOT_QUOTAS = {
    ("finqa", "single"): 64,
    ("finqa", "multi"): 64,
    ("tatqa", "single"): 128,
    ("tatqa", "multi"): 128,
}
SELECTION_SALT = "finance-coordinate-operands-v1"
RECORD_FIELDS = ("dataset", "id", "source_group", "depth", "prompt", "target")
PUBLIC_FIELDS = {"question", "table", "pre_text", "post_text"}


def read_targets(data: bytes) -> list[dict]:
    """Validate frozen TRAIN record identities and stratification fields."""
    rows = []
    identities = set()
    for line_number, line in enumerate(data.splitlines(), 1):
        record = json.loads(line)
        if not isinstance(record, dict) or any(
            not isinstance(record.get(field), str) or not record[field].strip()
            for field in RECORD_FIELDS
        ):
            raise ValueError(f"TRAIN record {line_number} lacks required string fields")
        dataset, identity, depth = record["dataset"], record["id"], record["depth"]
        if dataset not in DATASETS or depth not in DEPTHS:
            raise ValueError(f"TRAIN record {line_number} has an unsupported dataset or depth")
        key = (dataset, identity)
        if key in identities:
            raise ValueError(f"TRAIN record {line_number} repeats a dataset/question identity")
        identities.add(key)
        rows.append(record)
    if not rows:
        raise ValueError("TRAIN targets are empty")
    return rows


def _priority(record: dict) -> tuple[bytes, str, str]:
    dataset, identity = record["dataset"], record["id"]
    value = f"{SELECTION_SALT}\0{dataset}\0{identity}".encode()
    return sha256(value).digest(), dataset, identity


def select_pilot(rows: list[dict]) -> list[dict]:
    """Select fixed depth quotas without selecting a source group twice."""
    strata = {key: [] for key in PILOT_QUOTAS}
    for record in rows:
        strata[record["dataset"], record["depth"]].append(record)
    slack = {
        key: len({record["source_group"] for record in records}) - PILOT_QUOTAS[key]
        for key, records in strata.items()
    }
    selected = set()
    sources = set()
    for key in sorted(PILOT_QUOTAS, key=lambda key: (slack[key], key)):
        quota = PILOT_QUOTAS[key]
        for record in sorted(strata[key], key=_priority):
            source = record["source_group"]
            if source in sources:
                continue
            selected.add((record["dataset"], record["id"]))
            sources.add(source)
            quota -= 1
            if not quota:
                break
        if quota:
            raise ValueError(f"not enough independent TRAIN sources for {key[0]}/{key[1]}")
    return [record for record in rows if (record["dataset"], record["id"]) in selected]


def _public_row(record: dict) -> dict:
    _, separator, payload = record["prompt"].partition("\n\n")
    if not separator:
        raise ValueError("stored compact prompt lacks its public JSON payload")
    public = json.loads(payload)
    if not isinstance(public, dict) or set(public) != PUBLIC_FIELDS:
        raise ValueError("stored compact prompt does not have the expected public fields")
    return {
        **public, "dataset": record["dataset"], "id": record["id"], "report": record["source_group"],
    }


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for record in rows:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def prepare(source: Path, output: Path, *, full: bool = False) -> dict:
    """Write the two arms and publish them together after successful conversion."""
    if output.exists():
        raise FileExistsError(output)
    data = source.read_bytes()
    rows = read_targets(data)
    selected = rows if full else select_pilot(rows)
    actual_sizes = Counter((record["dataset"], record["depth"]) for record in selected)
    requested_sizes = actual_sizes if full else PILOT_QUOTAS
    numeric_rows, coordinate_rows = [], []
    changed_rows, changed_slots = Counter(), Counter()
    for record in selected:
        target, changes = encode_target(_public_row(record), record["target"])
        if type(changes) is not int or changes < 0 or (target != record["target"]) != (changes > 0):
            raise ValueError("coordinate target and changed-slot count are inconsistent")
        shared = {**record, "prompt": coordinate_prompt(record["prompt"])}
        numeric_rows.append(shared)
        coordinate_rows.append({**shared, "target": target})
        key = (record["dataset"], record["depth"])
        changed_rows[key] += int(changes > 0)
        changed_slots[key] += changes

    strata = {
        f"{dataset}/{depth}": {
            "requested_rows": requested_sizes[dataset, depth],
            "actual_rows": actual_sizes[dataset, depth],
            "changed_targets": changed_rows[dataset, depth],
            "changed_slots": changed_slots[dataset, depth],
        }
        for dataset, depth in sorted(actual_sizes)
    }
    summary = {
        "mode": "full" if full else "pilot",
        "source_sha256": sha256(data).hexdigest(),
        "selection_salt": None if full else SELECTION_SALT,
        "input_rows": len(rows),
        "requested_rows": sum(requested_sizes.values()),
        "actual_rows": len(selected),
        "source_groups": len({record["source_group"] for record in selected}),
        "changed_targets": sum(changed_rows.values()),
        "changed_slots": sum(changed_slots.values()),
        "strata": strata,
        "paired_fields": "The arms preserve prompt, identity, metadata and order. Only target may differ.",
        "encoding": "Unique public table binding with unchanged execution. Other operands stay numeric.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".coordinate-operands-") as temporary:
        staging = Path(temporary) / "payload"
        staging.mkdir()
        _write_jsonl(staging / "numeric.jsonl", numeric_rows)
        _write_jsonl(staging / "coordinate.jsonl", coordinate_rows)
        (staging / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if output.exists():
            raise FileExistsError(output)
        staging.rename(output)
    return summary


def main() -> None:
    """Select or convert existing TRAIN targets without model calls."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="existing compact TRAIN targets.jsonl")
    parser.add_argument("output", type=Path, help="new directory for both arms and summary")
    parser.add_argument("--full", action="store_true", help="convert every input row in existing order")
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.output, full=args.full), ensure_ascii=False))


if __name__ == "__main__":
    main()
