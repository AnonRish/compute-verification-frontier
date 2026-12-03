"""Vendored inference-proofs schemas (claim/1, controls/1, controls-seed/1, controls-part/1, manifest/1, quantity/1):
every upstream example under examples/valid validates and every one under examples/invalid fails, offline."""
import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from referencing import Registry, Resource

from cvf_contracts import SCHEMAS

TREE = SCHEMAS / "iproofs"
SCHEMA_FILES = sorted(TREE.glob("*/1.schema.json"))


def registry() -> Registry:
    resources = []
    for path in SCHEMA_FILES:
        doc = json.loads(path.read_text(encoding="utf-8"))
        resources.append((doc["$id"], Resource.from_contents(doc)))
    return Registry().with_resources(resources)


def load(path: Path):
    text = path.read_text(encoding="utf-8")
    return yaml.safe_load(text) if path.suffix in (".yaml", ".yml") else json.loads(text)


def examples(kind: str):
    return [p for p in sorted(TREE.glob(f"*/examples/{kind}/*")) if p.suffix != ".reason"]


def validator(example: Path) -> jsonschema.Draft202012Validator:
    schema = json.loads((example.parents[2] / "1.schema.json").read_text(encoding="utf-8"))
    if example.parents[2].name == "quantity":   # shared $defs only: <def>.<case>.json validates against $defs/<def>
        schema = {"$schema": schema["$schema"], "$ref": f"{schema['$id']}#/$defs/{example.name.split('.')[0]}"}
    return jsonschema.Draft202012Validator(schema, registry=registry(),
                                           format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER)


def messages(errors) -> str:
    """Every error, nested context included, as `/<json pointer>: <message>` (the form of the upstream .reason
    files, schema/README.md "Examples rule")."""
    out = []
    stack = list(errors)
    while stack:
        e = stack.pop()
        out.append("/" + "/".join(str(p) for p in e.absolute_path) + ": " + e.message)
        stack.extend(e.context)
    return "\n".join(out)


# Reasons produced by upstream's YAML loader (iproofs.serialize, not vendored), not by the schema: the schema must
# still reject the example, but the reason text cannot appear in a jsonschema error.
LOADER_REASONS = {"claim/date-unquoted.yaml": "not of type 'string'"}


def test_the_vendored_set_is_closed_under_ref():
    assert [p.parent.name for p in SCHEMA_FILES] == ["claim", "controls", "controls-part", "controls-seed",
                                                     "manifest", "quantity"]
    for path in SCHEMA_FILES:
        jsonschema.Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("example", examples("valid"), ids=lambda p: f"{p.parents[2].name}/{p.name}")
def test_valid_examples_validate(example):
    validator(example).validate(load(example))


@pytest.mark.parametrize("example", examples("invalid"), ids=lambda p: f"{p.parents[2].name}/{p.name}")
def test_invalid_examples_fail(example):
    errors = list(validator(example).iter_errors(load(example)))
    assert errors, f"{example} validated but must fail"
    reason = example.with_name(example.name + ".reason").read_text(encoding="utf-8").strip()
    reason = LOADER_REASONS.get(f"{example.parents[2].name}/{example.name}", reason)
    assert reason in messages(errors), (reason, messages(errors))
