#!/usr/bin/env python3
"""Split input and expected-output blocks from copier.txt."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


SEPARATOR = "-"


def split_blocks(text: str) -> list[str]:
    blocks: list[list[str]] = [[]]
    for line in text.splitlines():
        if line.strip() == SEPARATOR:
            blocks.append([])
        else:
            blocks[-1].append(line)

    # An optional final separator leaves one extra empty block.
    if len(blocks) % 2 and not any(line.strip() for line in blocks[-1]):
        blocks.pop()
    return ["\n".join(block).strip("\n") for block in blocks]


def expand(source: Path, input_file: Path, expected_file: Path,
           case_dir: Path | None = None) -> None:
    text = source.read_text(encoding="utf-8")
    if not text.strip():
        return

    blocks = split_blocks(text)
    if not blocks or len(blocks) % 2:
        raise ValueError("Expected equal numbers of input and output blocks.")
    count = len(blocks) // 2
    inputs, outputs = blocks[:count], blocks[count:]

    def terminated(block: str) -> str:
        return block + "\n" if block else ""

    input_text = f"{count}\n" + "".join(terminated(block) for block in inputs)
    expected_text = SEPARATOR + "\n" + "".join(
        terminated(output) + SEPARATOR + "\n" for output in outputs
    )

    if case_dir is not None:
        case_dir.mkdir(parents=True, exist_ok=True)
        for i, (case, output) in enumerate(zip(inputs, outputs), 1):
            (case_dir / f"{i}.in").write_text("1\n" + terminated(case), encoding="utf-8")
            (case_dir / f"{i}.out").write_text(terminated(output), encoding="utf-8")

    input_file.write_text(input_text, encoding="utf-8")
    expected_file.write_text(expected_text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=Path("copier.txt"))
    parser.add_argument("input", nargs="?", type=Path, default=Path("in.txt"))
    parser.add_argument(
        "expected", nargs="?", type=Path, default=Path("expected_out.txt")
    )
    parser.add_argument("--case-dir", type=Path)
    args = parser.parse_args()
    try:
        expand(args.source, args.input, args.expected, args.case_dir)
    except (OSError, ValueError) as error:
        print(f"copier: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
