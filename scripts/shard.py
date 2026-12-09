"""FNV-1a 32-bit. Plan section 7.1.

The shard function is `fnv1a32(uppercase key) % 512`. It picks the file a ticker
or a fund is written to: `stocks/shard-267.json` for AAPL.

Two implementations must agree: this file and `scripts/shard.ts`. The site reads
the files this function names. A disagreement gives an empty page. Both are
pinned to the same vectors in the tests.

Test vectors (plan section 13.1, invariant 12):

    AAPL -> 267
    MSFT -> 115

The byte-level function is separate so the published FNV-1a vectors can be
tested directly. The key-level function uppercases first, as the plan says.
"""

from __future__ import annotations

FNV_OFFSET_BASIS = 0x811C9DC5
FNV_PRIME = 0x01000193
SHARD_COUNT = 512


def fnv1a32_bytes(data: bytes) -> int:
    """Return the FNV-1a 32-bit hash of a byte string.

    The multiply is masked to 32 bits after every byte, which is what makes this
    a 32-bit hash. Python integers do not overflow, so the mask is explicit.

    Published vectors: b"" -> 0x811C9DC5, b"a" -> 0xE40C292C,
    b"foobar" -> 0xBF9CF968, b"hello" -> 0x4F9F2CAB.
    """
    h = FNV_OFFSET_BASIS
    for byte in data:
        h ^= byte
        h = (h * FNV_PRIME) & 0xFFFFFFFF
    return h


def fnv1a32(key: str) -> int:
    """Return the FNV-1a 32-bit hash of the uppercase key, over its UTF-8 bytes."""
    return fnv1a32_bytes(key.upper().encode("utf-8"))


def shard_for(key: str) -> int:
    """Return the shard number for a key: fnv1a32(key) % 512."""
    return fnv1a32(key) % SHARD_COUNT


def shard_name(prefix: str, key: str) -> str:
    """Return the path of the shard file for a key, e.g. `stocks/shard-267.json`."""
    return f"{prefix}/shard-{shard_for(key):03d}.json"
