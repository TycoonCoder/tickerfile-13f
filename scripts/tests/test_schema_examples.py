"""Every output schema accepts its example. Plan section 12.3.

The examples in `schema/examples/` are the specimens from plan section 7, filled
out where the plan shows an empty list. A schema that rejects its own specimen is
wrong, and the site would read a file it cannot type.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCHEMA_DIR = ROOT / "schema"
EXAMPLES_DIR = SCHEMA_DIR / "examples"

# Schema file, example file.
PAIRS = [
    ("meta.schema.json", "meta.json"),
    ("source.schema.json", "source.json"),
    ("securities.schema.json", "securities.json"),
    ("stocks-index.schema.json", "stocks-index.json"),
    ("stock-shard.schema.json", "stock-shard.json"),
    ("holders-pages.schema.json", "holders-pages.json"),
    ("funds-index.schema.json", "funds-index.json"),
    ("funds-top.schema.json", "funds-top.json"),
    ("fund-shard.schema.json", "fund-shard.json"),
    ("filings-latest.schema.json", "filings-latest.json"),
]


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


class SchemaExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import jsonschema
            from referencing import Registry, Resource
        except ImportError as exc:  # pragma: no cover
            raise unittest.SkipTest(f"jsonschema is not installed: {exc}")

        cls.jsonschema = jsonschema
        cls.schemas = {}
        registry = Registry()
        for path in sorted(SCHEMA_DIR.glob("*.schema.json")):
            doc = load_json(path)
            cls.schemas[path.name] = doc
            registry = registry.with_resource(doc["$id"], Resource.from_contents(doc))
        cls.registry = registry

    def test_every_schema_is_declared(self):
        for name, doc in self.schemas.items():
            with self.subTest(schema=name):
                self.assertEqual(
                    doc.get("$schema"),
                    "https://json-schema.org/draft/2020-12/schema",
                )
                self.assertTrue(doc.get("$id", "").endswith(name), doc.get("$id"))
                self.assertTrue(doc.get("title"))

    def test_every_output_schema_has_an_example(self):
        covered = {schema for schema, _ in PAIRS}
        declared = set(self.schemas) - {"defs.schema.json"}
        self.assertEqual(covered, declared)

    def test_examples_validate(self):
        for schema_name, example_name in PAIRS:
            with self.subTest(schema=schema_name, example=example_name):
                schema = self.schemas[schema_name]
                validator = self.jsonschema.validators.validator_for(schema)(
                    schema, registry=self.registry
                )
                instance = load_json(EXAMPLES_DIR / example_name)
                errors = sorted(validator.iter_errors(instance), key=lambda e: e.json_path)
                self.assertEqual(
                    errors,
                    [],
                    "\n".join(f"{e.json_path}: {e.message}" for e in errors),
                )

    def test_version_is_pinned(self):
        for schema_name, example_name in PAIRS:
            with self.subTest(schema=schema_name):
                instance = load_json(EXAMPLES_DIR / example_name)
                self.assertEqual(instance["v"], 3)


if __name__ == "__main__":
    unittest.main()
