/**
 * FNV-1a 32-bit. Plan section 7.1. Mirrors `scripts/shard.py`.
 *
 * The site fetches `shard-267.json` for AAPL. This function must return 267 for
 * "AAPL" and 115 for "MSFT", the same as the Python side. Both are pinned by
 * tests in this repo.
 *
 * `Math.imul` keeps the multiply in 32 bits. A plain `*` would leave the exact
 * integer and drift from Python, whose version masks after every byte.
 *
 * The byte-level function is separate so the published FNV-1a vectors can be
 * tested directly. The key-level function uppercases first, as the plan says.
 */

export const FNV_OFFSET_BASIS = 0x811c9dc5;
export const FNV_PRIME = 0x01000193;
export const SHARD_COUNT = 512;

/** Return the FNV-1a 32-bit hash of a byte string. */
export function fnv1a32Bytes(data: Uint8Array): number {
  let h = FNV_OFFSET_BASIS;
  for (const byte of data) {
    h = Math.imul(h ^ byte, FNV_PRIME) >>> 0;
  }
  return h >>> 0;
}

/** Return the FNV-1a 32-bit hash of the uppercase key, over its UTF-8 bytes. */
export function fnv1a32(key: string): number {
  return fnv1a32Bytes(new TextEncoder().encode(key.toUpperCase()));
}

/** Return the shard number for a key: fnv1a32(key) % 512. */
export function shardFor(key: string): number {
  return fnv1a32(key) % SHARD_COUNT;
}

/** Return the path of the shard file for a key, e.g. `stocks/shard-267.json`. */
export function shardName(prefix: string, key: string): string {
  return `${prefix}/shard-${String(shardFor(key)).padStart(3, "0")}.json`;
}
