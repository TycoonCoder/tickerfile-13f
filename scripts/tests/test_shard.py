"""The shard function. Plan section 13.1, invariant 12.

The TypeScript twin of this test is `scripts/tests/shard.test.ts`. Both files
must pin the same two vectors. If one changes, the other must change with it.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.shard import (  # noqa: E402
    SHARD_COUNT,
    fnv1a32,
    fnv1a32_bytes,
    shard_for,
    shard_name,
)


class PinnedVectors(unittest.TestCase):
    def test_aapl_is_267(self):
        self.assertEqual(shard_for("AAPL"), 267)

    def test_msft_is_115(self):
        self.assertEqual(shard_for("MSFT"), 115)

    def test_shard_name(self):
        self.assertEqual(shard_name("stocks", "AAPL"), "stocks/shard-267.json")
        self.assertEqual(shard_name("funds", "MSFT"), "funds/shard-115.json")


class PublishedVectors(unittest.TestCase):
    """The FNV-1a 32-bit vectors from the FNV authors, checked on raw bytes."""

    def test_empty_is_the_offset_basis(self):
        self.assertEqual(fnv1a32_bytes(b""), 0x811C9DC5)

    def test_a(self):
        self.assertEqual(fnv1a32_bytes(b"a"), 0xE40C292C)

    def test_foobar(self):
        self.assertEqual(fnv1a32_bytes(b"foobar"), 0xBF9CF968)

    def test_hello(self):
        self.assertEqual(fnv1a32_bytes(b"hello"), 0x4F9F2CAB)


class KeyBehaviour(unittest.TestCase):
    def test_the_key_is_uppercased(self):
        self.assertEqual(fnv1a32("aapl"), fnv1a32("AAPL"))
        self.assertEqual(shard_for("msft"), shard_for("MSFT"))
        # 0x811C9DA4 * 0x01000193 is the first step for b"A".
        self.assertEqual(fnv1a32_bytes(b"A"), fnv1a32("a"))

    def test_stays_in_range(self):
        for key in ["AAPL", "MSFT", "BRK.B", "037833100", "0001067983"]:
            with self.subTest(key=key):
                self.assertGreaterEqual(shard_for(key), 0)
                self.assertLess(shard_for(key), SHARD_COUNT)
                self.assertLessEqual(fnv1a32(key), 0xFFFFFFFF)

    def test_a_cik_is_a_key_too(self):
        # Pinned so a refactor cannot move a fund to another file.
        self.assertEqual(shard_name("funds", "0001067983"), "funds/shard-325.json")


if __name__ == "__main__":
    unittest.main()
