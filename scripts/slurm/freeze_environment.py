"""Record installed metadata without importing packages or executing their .pth files."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import re
import sys
from pathlib import Path
from typing import Any


def normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def freeze(prefix: Path, lock: Path) -> dict[str, Any]:
    """Use the explicit venv prefix because Python 3.11 -S leaves sys.prefix at base."""
    prefix = prefix.resolve(strict=True)
    if not (prefix / "pyvenv.cfg").is_file() or not (prefix / "bin/python").is_file():
        raise ValueError("Expected an existing virtual environment")
    raw = lock.read_bytes()
    text = raw.decode("utf-8")
    if ";" in text:
        raise ValueError("Expected the target-resolved lock without markers")
    pins = {
        normalized(name): version
        for name, version in re.findall(
            r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)(?:\s|$)", text, re.MULTILINE
        )
    }
    site = prefix / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    packages: dict[str, str] = {}
    for distribution in importlib.metadata.distributions(path=[str(site)]):
        name = normalized(distribution.metadata["Name"])
        if name in packages:
            raise ValueError("Duplicate installed distribution")
        packages[name] = distribution.version
    if not pins or packages != pins:
        raise ValueError("Installed distributions differ from the complete target lock")
    return {
        "version": 1,
        "python": platform.python_version(),
        "platform": platform.system(),
        "machine": platform.machine(),
        "prefix": str(prefix),
        "glibc": platform.libc_ver()[1],
        "lock_sha256": hashlib.sha256(raw).hexdigest(),
        "packages": packages,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    record = freeze(args.prefix, args.lock)
    with args.output.open("x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
