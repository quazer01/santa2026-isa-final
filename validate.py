"""Replay Elf Calculator programs under the official rules and score a submission.

Usage: python validate.py submission.csv [puzzles.csv]
"""
import csv
import json
import sys

OPS = {"+", "-", "*", "/"}
MAX_INSTRUCTIONS = 4096
MAX_CELL_BYTES = 131072


def load_puzzles(path):
    puzzles = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            puzzles[row["id"]] = {
                "start": json.loads(row["starting_values"]),
                "targets": json.loads(row["targets"]),
                "limit": int(row["value_limit"]),
                "registers": int(row["registers"]),
            }
    return puzzles


def run(puzzle, program):
    """Return None if the program is legal and covers every target, else an error string."""
    if len(program) > MAX_INSTRUCTIONS:
        return f"{len(program)} instructions > {MAX_INSTRUCTIONS}"
    nreg, limit = puzzle["registers"], puzzle["limit"]
    regs = [None] * nreg
    for k, v in enumerate(puzzle["start"]):
        regs[k] = v
    remaining = set(puzzle["targets"]) - set(puzzle["start"])
    for step, ins in enumerate(program):
        if not (isinstance(ins, list) and len(ins) == 4):
            return f"step {step}: malformed {ins!r}"
        op, i, j, d = ins
        if op not in OPS:
            return f"step {step}: bad op {op!r}"
        for r in (i, j, d):
            if type(r) is not int or not 0 <= r < nreg:
                return f"step {step}: bad register {r!r}"
        a, b = regs[i], regs[j]
        if a is None or b is None:
            return f"step {step}: undefined source"
        if op == "+":
            v = a + b
        elif op == "-":
            if a <= b:
                return f"step {step}: {a} - {b} not positive"
            v = a - b
        elif op == "*":
            v = a * b
        else:
            if a % b:
                return f"step {step}: {a} / {b} not exact"
            v = a // b
        if v > limit:
            return f"step {step}: {v} > limit {limit}"
        regs[d] = v
        remaining.discard(v)
    if remaining:
        return f"{len(remaining)} targets missing, e.g. {min(remaining)}"
    return None


def score_file(sub_path, puzzle_path="data/puzzles.csv"):
    puzzles = load_puzzles(puzzle_path)
    seen, total, errors = set(), 0, []
    with open(sub_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        if next(reader) != ["id", "program"]:
            errors.append("header must be id,program")
        for pid, cell in reader:
            if pid not in puzzles or pid in seen:
                errors.append(f"{pid}: unknown or duplicate id")
                continue
            seen.add(pid)
            if len(cell.encode("utf-8")) > MAX_CELL_BYTES:
                errors.append(f"{pid}: cell too large")
                continue
            program = json.loads(cell)
            err = run(puzzles[pid], program)
            if err:
                errors.append(f"{pid}: {err}")
            total += len(program)
    missing = set(puzzles) - seen
    if missing:
        errors.append(f"{len(missing)} ids missing")
    return total, errors


if __name__ == "__main__":
    total, errors = score_file(*sys.argv[1:])
    for e in errors[:20]:
        print("ERROR", e)
    print(f"score {total}  ({'VALID' if not errors else f'INVALID, {len(errors)} errors'})")
