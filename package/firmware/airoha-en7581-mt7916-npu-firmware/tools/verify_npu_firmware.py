#!/usr/bin/env python3
"""Verify pinned stock, data, and 3-guard patched 98K MT7916 NPU firmware."""

import argparse
import hashlib
from pathlib import Path

STOCK_SHA256 = "d74aa2f81214fda24725529a6000bb05c22c2da6f40dfd63f0c20ef067db08af"
DATA_SHA256 = "11013d492120f406586413bad2689305f2713da2f0ebdde21feaf03fc93b0e3a"
GUARDED_SHA256 = "c2ac0920cf8ba5cf9a3168335ab0557d04cf83afc5090b40afaff207c3140339"
GUARDED_SIZE = 258208


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_firmware(stock: Path, data: Path, guarded: Path | None = None) -> None:
    if sha256_file(stock) != STOCK_SHA256:
        raise ValueError(f"Unexpected stock NPU firmware SHA256 for {stock}")
    if sha256_file(data) != DATA_SHA256:
        raise ValueError(f"Unexpected NPU data firmware SHA256 for {data}")
    if guarded is not None:
        raw = guarded.read_bytes()
        if len(raw) != GUARDED_SIZE:
            raise ValueError(f"Unexpected guarded NPU firmware size: {len(raw)} != {GUARDED_SIZE}")
        if hashlib.sha256(raw).hexdigest() != GUARDED_SHA256:
            raise ValueError(f"Unexpected guarded NPU firmware SHA256 for {guarded}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify pinned 98K NPU firmware images")
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--guarded", type=Path)
    args = parser.parse_args()
    verify_firmware(args.stock, args.data, args.guarded)


if __name__ == "__main__":
    main()
