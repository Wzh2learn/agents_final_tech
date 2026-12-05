"""Encode uniquely grounded table operands and lower predicted coordinates."""

from __future__ import annotations

from dataclasses import replace
import re

from grounding import NUMBER_SPAN, _value, ground
from scoring import finqa, parse_dsl, public_execution


ADDRESS = re.compile(r"r([0-9]+)c([0-9]+)")
ADDRESS_IN_PROGRAM = re.compile(r"\br[0-9]+c[0-9]+\b")
INSTRUCTION = (
    "\nAn arithmetic operand can be a number or r<row>c<column> for one numeric table cell. "
    "Indices are zero-based, counting headers and labels. Use numbers when unclear."
)


def coordinate_prompt(original_prompt: str) -> str:
    """Add the same public instructions for both supervised experiment arms."""
    instructions, separator, payload = original_prompt.partition("\n\n")
    if not separator:
        raise ValueError("compact prompt lacks its public JSON payload")
    return instructions + INSTRUCTION + separator + payload


def _numeric_cell(table: list, row_index: int, column_index: int) -> str:
    if not 0 < row_index < len(table) or not 0 < column_index < len(table[row_index]):
        raise ValueError("coordinate is outside the table body")
    spans = list(NUMBER_SPAN.finditer(str(table[row_index][column_index])))
    if len(spans) != 1:
        raise ValueError("coordinate must identify one numeric span")
    value = _value(spans[0][0])
    if value is None:
        raise ValueError("coordinate does not denote a supported number")
    number, percent = value
    return str(number) + ("%" if percent else "")


def _declaration(program: str, scale: str) -> str:
    return f"Final program: {program}\nFinal scale: {scale or 'none'}"


def decode_reply(row: dict, reply: str) -> tuple[str | None, int]:
    """Lower coordinate operands to numeric DSL using only the input table."""
    parsed = parse_dsl(reply)
    program = parsed["program"]
    if not program or not ADDRESS_IN_PROGRAM.search(program):
        return reply, 0
    if parsed["scale"] is None:
        return None, 0
    executor = finqa.executor()
    count = 0
    try:
        steps = executor.parse_program(program)
        decoded = []
        for step in steps:
            args = []
            for operand in (step.arg1, step.arg2):
                address = ADDRESS.fullmatch(operand)
                if address is not None:
                    if step.op in executor.TABLE_OPS:
                        return None, 0
                    i, j = map(int, address.groups())
                    operand = _numeric_cell(row["table"], i, j)
                    executor.parse_numeric_argument(operand)
                    count += 1
                elif ADDRESS_IN_PROGRAM.search(operand):
                    return None, 0
                args.append(operand)
            decoded.append(replace(step, arg1=args[0], arg2=args[1]))
    except ValueError:
        return None, 0
    return _declaration(executor.render_program(decoded), parsed["scale"]), count


def encode_target(row: dict, target: str) -> tuple[str, int]:
    """Rewrite independently unique, conflict-free table literals in an existing target."""
    parsed = parse_dsl(target)
    executor = finqa.executor()
    bindings = ground(row, parsed["program"])
    addresses = {}
    for b in bindings:
        source = b["selected"]
        if not source or "row" not in source or source["label_cell"] or b["explicit_conflicts"]:
            continue
        i, j = source["row"], source["column"]
        try:
            numeric = _numeric_cell(row["table"], i, j)
            if executor.parse_numeric_argument(numeric) != executor.parse_numeric_argument(b["token"]):
                continue
        except ValueError:
            continue
        step_index, slot = map(int, b["operand_id"].split(":"))
        addresses[step_index, slot] = f"r{i}c{j}"
    if not addresses:
        return target, 0

    steps = [
        replace(step, arg1=addresses.get((step.index, 1), step.arg1),
                arg2=addresses.get((step.index, 2), step.arg2))
        for step in executor.parse_program(parsed["program"])
    ]
    encoded = _declaration(executor.render_program(steps), parsed["scale"])
    decoded, count = decode_reply(row, encoded)
    if decoded is None or count != len(addresses):
        raise ValueError("coordinate target does not roundtrip")
    before = public_execution(row, parsed)
    after = public_execution(row, parse_dsl(decoded))
    if (before["status"] != "executed" or after["status"] != "executed"
            or before["terminal_execution_answer"] != after["terminal_execution_answer"]):
        raise ValueError("coordinate encoding changed the target execution")
    return encoded, count
