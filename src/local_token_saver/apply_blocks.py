#!/usr/bin/env python3
"""Apply FILE/SEARCH/REPLACE blocks to a repository with indentation-tolerant fallback.

Usage:
    cat patch.txt | apply-blocks --root . [--dry-run]
Each SEARCH block must match exactly once; otherwise it is safely skipped and reported.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

PAT = re.compile(
    r"(?:^|\n)FILE:\s*(\S+)[ \t]*(?=\n)"
    r"|<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE",
    re.S,
)


def parse_blocks(text: str) -> list[tuple[str, str, str]]:
    """Parse FILE/SEARCH/REPLACE blocks, allowing multiple hunks under one FILE header."""
    norm = text.replace("\r\n", "\n")
    blocks: list[tuple[str, str, str]] = []
    current_file: str | None = None
    for m in PAT.finditer(norm):
        if m.group(1) is not None:
            current_file = m.group(1).strip("`'\"")
        elif current_file is not None:
            blocks.append((current_file, m.group(2), m.group(3)))
    return blocks


def apply_blocks(text: str, base_dir: os.PathLike | str | None = None, dry_run: bool = False) -> bool:
    """Programmatically apply FILE/SEARCH/REPLACE blocks. Returns True if all applied cleanly."""
    root = os.path.realpath(str(base_dir or os.getcwd()))
    blocks = parse_blocks(text)
    if not blocks:
        return False
    ok = bad = 0
    for rel, old, new in blocks:
        path = os.path.realpath(os.path.join(root, rel))
        if not path.startswith(root + os.sep) or not os.path.isfile(path):
            print(f"SKIP {rel}: not a file inside root")
            bad += 1
            continue
        with open(path, encoding="utf-8", newline="") as f:
            data = f.read()
        nl = "\r\n" if "\r\n" in data else "\n"
        old_n, new_n = old.replace("\n", nl), new.replace("\n", nl)
        n = data.count(old_n)
        if n == 0:
            lines = data.split(nl)
            olds = [l.strip() for l in old.split("\n")]
            hits = [
                i
                for i in range(len(lines) - len(olds) + 1)
                if [l.strip() for l in lines[i : i + len(olds)]] == olds
            ]
            if len(hits) == 1:
                i = hits[0]
                first = lines[i]
                indent = first[: len(first) - len(first.lstrip())]
                old_n = nl.join(lines[i : i + len(olds)])
                new_lines = new.split("\n")
                base = len(new_lines[0]) - len(new_lines[0].lstrip())
                new_n = nl.join(indent + l[base:] if l.strip() else l for l in new_lines)
                n = 1
        if n != 1:
            print(f"SKIP {rel}: SEARCH matched {n} times")
            bad += 1
            continue
        if not dry_run:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(data.replace(old_n, new_n, 1))
        print(f"{'WOULD APPLY' if dry_run else 'APPLIED'} {rel}")
        ok += 1
    return bad == 0 and ok > 0


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply FILE/SEARCH/REPLACE diff blocks safely.")
    ap.add_argument("--root", default=os.getcwd(), help="Repository root directory")
    ap.add_argument("--dry-run", action="store_true", help="Validate matches without modifying files")
    ap.add_argument("input", nargs="?", help="File containing blocks (default: stdin)")
    args = ap.parse_args()
    text = open(args.input, encoding="utf-8").read() if args.input else sys.stdin.read()
    ok = apply_blocks(text, base_dir=args.root, dry_run=args.dry_run)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
