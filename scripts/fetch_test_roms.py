"""
Download the Intel 8080 diagnostic programs used by the integration tests.

The ROMs are not committed to the repository because their licenses do not
clearly allow redistribution. They are downloaded from a pinned commit and
verified with SHA-256 before being saved.

Usage:
    python scripts/fetch_test_roms.py [--dest DIR]
"""

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

SOURCE_COMMIT = "274ffd700b81baabea99b0963bc1260b67132185"
SOURCE_URL = (
    "https://raw.githubusercontent.com/superzazu/8080/"
    f"{SOURCE_COMMIT}/cpu_tests/{{name}}"
)

ROMS = {
    "TST8080.COM": "9561c6fb6c99efe3de00eb77e4044fd102151058b39ac2d7bce10483838a08e7",
    "8080PRE.COM": "18eb3c79cba42c0718f160be6a1853cb64cdce7aa47d65780189a57bdd98c4e0",
    "CPUTEST.COM": "e61a9a75348c774486c2207080ea4effbf6c2367fdace31b0731081a4144030b",
    "8080EXM.COM": "6e3286e11bb1a8f47b8ee1280b4a067be813193363e3223c99b0d21912f44aeb",
}

DEFAULT_DEST = Path(__file__).resolve().parent.parent / "tests" / "integration" / "roms"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(name: str, expected_hash: str, dest: Path) -> None:
    target = dest / name
    if target.exists() and sha256(target.read_bytes()) == expected_hash:
        print(f"{name}: already present")
        return

    url = SOURCE_URL.format(name=name)
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read()

    actual_hash = sha256(data)
    if actual_hash != expected_hash:
        raise RuntimeError(
            f"{name}: checksum mismatch (expected {expected_hash}, got {actual_hash})"
        )

    target.write_bytes(data)
    print(f"{name}: downloaded")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    args = parser.parse_args()

    args.dest.mkdir(parents=True, exist_ok=True)
    for name, expected_hash in ROMS.items():
        fetch(name, expected_hash, args.dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
