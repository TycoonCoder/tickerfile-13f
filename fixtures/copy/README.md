# copy/

Golden fixtures for the fixed copy rules. One file per interpretation shape,
plus one per bullet rule. Plan sections 8.3, 8.4 and 8.6.

```
copy/stock-accumulation.json
copy/stock-reduction.json
copy/stock-rotation.json
copy/stock-concentrated.json
copy/stock-stable.json
copy/stock-thin.json
copy/stock-first.json
copy/stock-early.json
copy/fund-stable.json
```

Each file holds the entry object that `scripts/copy.py` reads and the exact
strings it must return:

```json
{
  "shape": "accumulation",
  "input": { "...": "the entry fields the rules read" },
  "changed": ["...", "..."],
  "interpretation": "..."
}
```

The tests assert the exact strings, assert no banned word from plan section 8.5
appears, assert `len(changed) <= 6` and `len(interpretation) <= 420`, and assert
two runs give byte-identical JSON.

Phase 1 fills this folder. Phase 0 only reserves it.
