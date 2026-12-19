"""Lightweight docs/ frontmatter linter validated against docs/front-matter-schema.json."""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_SCHEMA_PATH = DEFAULT_DOCS_DIR / "front-matter-schema.json"
EXCLUDED_PREFIXES = ("sources/", ".gent/")
FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)


def _normalize_yaml_value(value: Any) -> Any:
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return value.isoformat()
    return value


def extract_frontmatter(text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Return (parsed_mapping, error_message) from a markdown document."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None, "missing or unclosed YAML frontmatter"
    try:
        loaded = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        return None, f"invalid YAML frontmatter: {exc}"
    if not isinstance(loaded, dict):
        return None, "frontmatter must be a YAML mapping"
    return {str(k): _normalize_yaml_value(v) for k, v in loaded.items()}, None


def _validate_property(key: str, value: Any, prop_schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    expected_type = prop_schema.get("type")
    if expected_type == "string":
        if not isinstance(value, str):
            return [f"'{key}' must be a string, got {type(value).__name__}"]
        min_len = prop_schema.get("minLength")
        if min_len is not None and len(value.strip()) < min_len:
            errors.append(f"'{key}' must not be empty")
        enum = prop_schema.get("enum")
        if enum is not None and value not in enum:
            errors.append(f"'{key}'={value!r} not in {enum}")
        pattern = prop_schema.get("pattern")
        if pattern is not None and not re.match(pattern, value):
            errors.append(f"'{key}'={value!r} does not match {pattern!r}")
    elif expected_type == "array":
        if not isinstance(value, list):
            return [f"'{key}' must be an array, got {type(value).__name__}"]
        item_type = prop_schema.get("items", {}).get("type")
        if item_type == "string" and not all(isinstance(item, str) for item in value):
            errors.append(f"'{key}' items must all be strings")
    return errors


def validate_frontmatter(data: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Validate a frontmatter dict against the JSON schema."""
    errors: list[str] = []
    for req in schema.get("required", []):
        if req not in data or data[req] in (None, ""):
            errors.append(f"missing required field '{req}'")

    properties = schema.get("properties", {})
    if schema.get("additionalProperties") is False:
        unknown = sorted(set(data.keys()) - set(properties.keys()))
        if unknown:
            errors.append(f"unknown frontmatter field(s): {', '.join(unknown)}")

    for key, value in data.items():
        if key in properties:
            errors.extend(_validate_property(key, value, properties[key]))

    return errors


def lint_docs(
    docs_dir: Path = DEFAULT_DOCS_DIR,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
) -> tuple[list[str], int]:
    """Validate all markdown files under docs_dir against schema_path.

    Returns (errors, files_checked).
    """
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    checked = 0

    for path in sorted(docs_dir.rglob("*.md")):
        rel = path.relative_to(docs_dir).as_posix()
        if rel.startswith(EXCLUDED_PREFIXES):
            continue
        checked += 1
        data, parse_err = extract_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        if parse_err is not None or data is None:
            errors.append(f"{rel}: {parse_err}")
            continue
        for err in validate_frontmatter(data, schema):
            errors.append(f"{rel}: {err}")

    return errors, checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint docs/ frontmatter against front-matter-schema.json")
    parser.add_argument("--docs-dir", type=Path, default=DEFAULT_DOCS_DIR)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH)
    args = parser.parse_args(argv)

    errors, checked = lint_docs(args.docs_dir, args.schema)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print(f"docs-lint: {len(errors)} error(s) across {checked} file(s)", file=sys.stderr)
        return 1

    print(f"docs-lint: {checked} file(s) OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
