"""Tests for tools/docs_lint.py and live docs/ frontmatter health."""

from __future__ import annotations

import json
from pathlib import Path

from tools import docs_lint


def test_repo_docs_pass_frontmatter_lint() -> None:
    errors, checked = docs_lint.lint_docs()
    assert checked > 0
    assert errors == [], "\n".join(errors)


def test_docs_agents_references_existing_paths() -> None:
    agents_md = (docs_lint.DEFAULT_DOCS_DIR / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/front-matter-schema.json" in agents_md
    assert "docs/meta/front-matter-schema.json" not in agents_md
    assert "docs/tasks/" in agents_md
    assert (docs_lint.DEFAULT_DOCS_DIR / "front-matter-schema.json").is_file()
    assert (docs_lint.DEFAULT_DOCS_DIR / "tasks").is_dir()


def test_lint_reports_missing_and_unknown_fields(tmp_path: Path) -> None:
    schema = json.loads(docs_lint.DEFAULT_SCHEMA_PATH.read_text(encoding="utf-8"))
    schema_path = tmp_path / "schema.json"
    schema_path.write_text(json.dumps(schema), encoding="utf-8")

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "no_fm.md").write_text("# No frontmatter\n", encoding="utf-8")
    (docs_dir / "bad.md").write_text(
        "---\nid: Bad_ID\ntype: bogus\npurpose: test\nextra: 1\n---\n",
        encoding="utf-8",
    )
    (docs_dir / "sources").mkdir()
    (docs_dir / "sources" / "ignored.md").write_text("# Ignored\n", encoding="utf-8")

    errors, checked = docs_lint.lint_docs(docs_dir=docs_dir, schema_path=schema_path)
    assert checked == 2
    joined = "\n".join(errors)
    assert "no_fm.md: missing or unclosed YAML frontmatter" in joined
    assert "bad.md: unknown frontmatter field(s): extra" in joined
    assert "bad.md: 'id'='Bad_ID'" in joined
    assert "bad.md: 'type'='bogus'" in joined
