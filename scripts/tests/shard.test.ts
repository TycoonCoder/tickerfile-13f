/**
 * The shard function, TypeScript side. Plan section 13.1, invariant 12.
 *
 * The Python twin is `scripts/tests/test_shard.py`. Both pin AAPL -> 267 and
 * MSFT -> 115. If one changes, the other must change with it, or the site asks
 * for a file the pipeline never wrote.
 *
 * Run: node --test scripts/tests/shard.test.ts
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  SHARD_COUNT,
  fnv1a32,
  fnv1a32Bytes,
  shardFor,
  shardName,
} from "../shard.ts";

const bytes = (s: string) => new TextEncoder().encode(s);

test("AAPL shards to 267", () => {
  assert.equal(shardFor("AAPL"), 267);
});

test("MSFT shards to 115", () => {
  assert.equal(shardFor("MSFT"), 115);
});

test("shard name is a three-digit path", () => {
  assert.equal(shardName("stocks", "AAPL"), "stocks/shard-267.json");
  assert.equal(shardName("funds", "MSFT"), "funds/shard-115.json");
});

test("published FNV-1a 32-bit vectors", () => {
  assert.equal(fnv1a32Bytes(bytes("")), 0x811c9dc5);
  assert.equal(fnv1a32Bytes(bytes("a")), 0xe40c292c);
  assert.equal(fnv1a32Bytes(bytes("foobar")), 0xbf9cf968);
  assert.equal(fnv1a32Bytes(bytes("hello")), 0x4f9f2cab);
});

test("the key is uppercased", () => {
  assert.equal(shardFor("aapl"), shardFor("AAPL"));
  assert.equal(fnv1a32("msft"), fnv1a32("MSFT"));
  assert.equal(fnv1a32Bytes(bytes("A")), fnv1a32("a"));
});

test("the hash stays a 32-bit unsigned integer", () => {
  for (const key of ["AAPL", "MSFT", "BRK.B", "037833100", "0001067983"]) {
    const h = fnv1a32(key);
    assert.ok(h >= 0 && h <= 0xffffffff, key);
    assert.ok(shardFor(key) >= 0 && shardFor(key) < SHARD_COUNT, key);
  }
});

test("a CIK is a key too", () => {
  assert.equal(shardName("funds", "0001067983"), "funds/shard-325.json");
});
