"""Tests for the project-memory template's `_knowledge/check.py`.

The script under test lives in the sibling `project-memory` template
repo, not in this meta repo. Tests skip cleanly if the sibling layout
is absent, so the suite is safe to run on machines that only have one
of the two repos checked out.
"""

from __future__ import annotations

import importlib.util
import io
import sys
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import pytest


CHECK_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "project-memory"
    / "_knowledge"
    / "check.py"
)


if not CHECK_SCRIPT_PATH.is_file():
    pytest.skip(
        f"check.py not found at {CHECK_SCRIPT_PATH}; "
        f"sibling template repo layout required",
        allow_module_level=True,
    )


def _load_check_module():
    # Avoid writing __pycache__ into the sibling template repo, which is
    # treated as read-only by this workspace and has no .gitignore.
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "_check_under_test", CHECK_SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check = _load_check_module()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

CLEAN_STATE_MD = (
    "# Foo Project -- State\n"
    "\n"
    "## Hot List\n"
    "\n"
    "* Ship the thing\n"
    "\n"
    "## Purpose (updated 2026-05-14)\n"
    "\n"
    "Foo is a project that does foo.\n"
)

CLEAN_OVERVIEW_MD = (
    "# Foo Project -- Overview (updated 2026-05-14)\n"
    "\n"
    "## Summary\n"
    "\n"
    "Foo is a project that does foo.\n"
    "\n"
    "## Description\n"
    "\n"
    "Foo exists to make foo easier to understand.\n"
    "\n"
    "## Keywords\n"
    "\n"
    "foo, bar, baz\n"
    "\n"
    "## Can Answer\n"
    "\n"
    "* What is foo for?\n"
)

EMPTY_INDEX_MD = (
    "<!-- INDEX of working files in this materials/ directory. -->\n"
)


def _make_tree(
    root: Path,
    *,
    state: str = CLEAN_STATE_MD,
    overview: str = CLEAN_OVERVIEW_MD,
    index: str = EMPTY_INDEX_MD,
    extra_materials: dict[str, str] | None = None,
) -> Path:
    """Build a minimal `_knowledge/` tree under `root` and return root."""
    knowledge = root / "_knowledge"
    materials = knowledge / "materials"
    materials.mkdir(parents=True)
    (knowledge / "STATE.md").write_text(state, encoding="utf-8")
    (materials / "OVERVIEW.md").write_text(overview, encoding="utf-8")
    (materials / "INDEX.md").write_text(index, encoding="utf-8")
    if extra_materials:
        for name, content in extra_materials.items():
            (materials / name).write_text(content, encoding="utf-8")
    return root


def _findings(root: Path) -> list[str]:
    revision_findings, _ = check.check_template_revision(root)
    return (
        list(revision_findings)
        + list(check.check_bootstrap(root))
        + list(check.check_index_membership(root))
    )


def _hot_list_state(bullet_count: int, *, with_map: bool = False) -> str:
    bullets = "".join(f"* Priority {i}\n" for i in range(bullet_count))
    text = "# Foo Project -- State\n\n## Hot List\n\n" + bullets
    if with_map:
        text += "\n## Where To Look\n\n* Architecture notes: `materials/arch.md`\n"
    return text


# ---------------------------------------------------------------------------
# Existing behavior
# ---------------------------------------------------------------------------


def test_clean_bootstrapped_tree_is_clean(tmp_path):
    _make_tree(tmp_path)
    assert _findings(tmp_path) == []


def test_state_banner_flagged_as_unbootstrapped(tmp_path):
    banner = (
        "> NOTE: This is template default content. Replace before use.\n"
        "\n"
        "# <Project Name> -- Project State\n"
    )
    _make_tree(tmp_path, state=banner)
    findings = _findings(tmp_path)
    assert any(
        "STATE.md" in f and "unbootstrapped" in f for f in findings
    ), findings


def test_overview_banner_flagged_as_unbootstrapped(tmp_path):
    banner = (
        "> NOTE: This is template default content. Replace before use.\n"
        "\n"
        "# <Project Name> -- Overview\n"
    )
    _make_tree(tmp_path, overview=banner)
    findings = _findings(tmp_path)
    assert any(
        "OVERVIEW.md" in f and "unbootstrapped" in f for f in findings
    ), findings


def test_missing_state_reports_recovery_hint(tmp_path):
    _make_tree(tmp_path)
    (tmp_path / "_knowledge" / "STATE.md").unlink()
    findings = _findings(tmp_path)
    assert any(
        "STATE.md" in f and "missing" in f and "git checkout HEAD" in f
        for f in findings
    ), findings


def test_missing_index_reports_recovery_hint(tmp_path):
    _make_tree(tmp_path)
    (tmp_path / "_knowledge" / "materials" / "INDEX.md").unlink()
    findings = _findings(tmp_path)
    assert any(
        "INDEX.md" in f and "missing" in f for f in findings
    ), findings


def test_working_file_without_index_entry_is_flagged(tmp_path):
    _make_tree(
        tmp_path,
        extra_materials={"orphan.md": "# Orphan\n\nNo index entry.\n"},
    )
    findings = check.check_index_membership(tmp_path)
    assert any(
        "orphan.md" in f and "not listed in INDEX.md" in f for f in findings
    ), findings


def test_stale_index_entry_is_flagged(tmp_path):
    _make_tree(
        tmp_path,
        index="## ghost.md\n\nfoo, bar\n",
    )
    findings = check.check_index_membership(tmp_path)
    assert any(
        "ghost.md" in f and "no longer present" in f for f in findings
    ), findings


def test_index_entry_with_matching_file_is_clean(tmp_path):
    _make_tree(
        tmp_path,
        index="## real.md\n\nfoo, bar\n",
        extra_materials={"real.md": "# Real\n"},
    )
    assert check.check_index_membership(tmp_path) == []


def test_unfilled_date_marker_is_broken_bootstrap(tmp_path):
    state = (
        "# Foo -- State\n"
        "\n"
        "## Purpose (updated YYYY-MM-DD)\n"
        "\n"
        "Real content.\n"
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert any(
        "STATE.md" in f and "broken bootstrap" in f and "YYYY-MM-DD" in f
        for f in findings
    ), findings


# ---------------------------------------------------------------------------
# Finding 1: INDEX heading regex must require filename shape
# ---------------------------------------------------------------------------


def test_index_non_filename_heading_is_not_treated_as_entry(tmp_path):
    """A `## How to add an entry` section in INDEX.md must not be reported
    as a stale entry, and must not require a matching working file."""
    index = (
        "# Index\n"
        "\n"
        "## How to add an entry\n"
        "\n"
        "Use the format below.\n"
        "\n"
        "## real.md\n"
        "\n"
        "foo, bar\n"
    )
    _make_tree(
        tmp_path,
        index=index,
        extra_materials={"real.md": "# Real\n"},
    )
    findings = check.check_index_membership(tmp_path)
    assert findings == [], findings


def test_index_meta_heading_with_punctuation_is_not_an_entry(tmp_path):
    """Notes-style headings like `## (updated YYYY-MM-DD)` or
    `## TODO` must not be reported as stale entries either."""
    index = (
        "## TODO\n"
        "\n"
        "Things to add later.\n"
        "\n"
        "## (updated 2026-05-14)\n"
    )
    _make_tree(tmp_path, index=index)
    findings = check.check_index_membership(tmp_path)
    assert all(
        "TODO" not in f and "(updated" not in f for f in findings
    ), findings


# ---------------------------------------------------------------------------
# Finding 2: PLACEHOLDER_RE must not flag legitimate angle-bracket content
# ---------------------------------------------------------------------------


def test_html_attribute_in_state_is_not_flagged_as_placeholder(tmp_path):
    state = (
        "# Foo -- State\n"
        "\n"
        "## Hot List\n"
        "\n"
        '* See <img src="diagram.png" alt="System diagram"> for layout.\n'
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert findings == [], findings


def test_anchor_tag_in_state_is_not_flagged_as_placeholder(tmp_path):
    state = (
        "# Foo -- State\n"
        "\n"
        '* Reference: <a href="https://example.com">link</a>\n'
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert findings == [], findings


def test_typescript_generic_in_fenced_code_block_is_not_flagged(tmp_path):
    state = (
        "# Foo -- State\n"
        "\n"
        "## Layout\n"
        "\n"
        "```ts\n"
        "function map<T extends Base>(items: T[]): Map<string, T> {}\n"
        "```\n"
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert findings == [], findings


def test_inline_code_generic_is_not_flagged(tmp_path):
    state = (
        "# Foo -- State\n"
        "\n"
        "* Use `Map<String, Integer>` for the lookup table.\n"
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert findings == [], findings


def test_real_placeholder_in_prose_is_still_flagged(tmp_path):
    """Regression guard: tightening must not break detection of the
    actual shipped placeholder shape."""
    state = (
        "# Foo -- State\n"
        "\n"
        "## Purpose\n"
        "\n"
        "<What this project is and why it exists. 1-3 paragraphs.>\n"
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    assert any(
        "STATE.md" in f and "broken bootstrap" in f and "placeholder" in f
        for f in findings
    ), findings


# ---------------------------------------------------------------------------
# Finding 3: list_working_files must enforce lowercase working-note scope
# ---------------------------------------------------------------------------


def test_list_working_files_keeps_human_markdown_sources_out_of_membership(tmp_path):
    _make_tree(
        tmp_path,
        index="## foo.md\n\nfoo, lowercase, working, note\n",
        extra_materials={
            "foo.md": "# Foo\n",
            "Meeting Notes.md": "# Human-added source\n",
        },
    )
    materials_dir = tmp_path / "_knowledge" / "materials"

    assert check.list_working_files(materials_dir) == ["foo.md"]
    assert check.check_index_membership(tmp_path) == []


# ---------------------------------------------------------------------------
# Finding 5: directory in place of a file must not crash the script
# ---------------------------------------------------------------------------


def test_state_as_directory_is_reported_not_crashed(tmp_path):
    _make_tree(tmp_path)
    state_path = tmp_path / "_knowledge" / "STATE.md"
    state_path.unlink()
    state_path.mkdir()
    findings = check.check_bootstrap(tmp_path)
    assert any(
        "STATE.md" in f and "missing" in f for f in findings
    ), findings


def test_index_as_directory_is_reported_not_crashed(tmp_path):
    _make_tree(tmp_path)
    index_path = tmp_path / "_knowledge" / "materials" / "INDEX.md"
    index_path.unlink()
    index_path.mkdir()
    findings = check.check_index_membership(tmp_path)
    assert any("INDEX.md" in f for f in findings), findings


# ---------------------------------------------------------------------------
# Finding 6: duplicate INDEX.md entries must be flagged
# ---------------------------------------------------------------------------


def test_duplicate_index_entry_is_flagged(tmp_path):
    index = (
        "## real.md\n"
        "\n"
        "foo, bar\n"
        "\n"
        "## real.md\n"
        "\n"
        "duplicate by accident\n"
    )
    _make_tree(
        tmp_path,
        index=index,
        extra_materials={"real.md": "# Real\n"},
    )
    findings = check.check_index_membership(tmp_path)
    assert any(
        "real.md" in f and ("duplicate" in f.lower() or "twice" in f.lower())
        for f in findings
    ), findings


# ---------------------------------------------------------------------------
# Finding 7: subdirectories under materials/ must be flagged
# ---------------------------------------------------------------------------


def test_subdirectory_under_materials_is_flagged(tmp_path):
    _make_tree(tmp_path)
    sub = tmp_path / "_knowledge" / "materials" / "topic"
    sub.mkdir()
    (sub / "nested.md").write_text("# Nested\n", encoding="utf-8")
    findings = check.check_index_membership(tmp_path)
    assert any(
        "topic" in f
        and (
            "directory" in f.lower()
            or "subdirector" in f.lower()
            or "flatten" in f.lower()
        )
        for f in findings
    ), findings


# ---------------------------------------------------------------------------
# Finding 8: bootstrap findings must include line numbers
# ---------------------------------------------------------------------------


def test_placeholder_finding_includes_line_number(tmp_path):
    state = (
        "# Foo -- State\n"  # line 1
        "\n"  # line 2
        "## Purpose\n"  # line 3
        "\n"  # line 4
        "<What this project is and why it exists.>\n"  # line 5
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    placeholder_findings = [
        f for f in findings if "STATE.md" in f and "placeholder" in f
    ]
    assert placeholder_findings, findings
    assert "5" in placeholder_findings[0], placeholder_findings


def test_date_marker_finding_includes_line_number(tmp_path):
    state = (
        "# Foo -- State\n"  # line 1
        "\n"  # line 2
        "## Purpose (updated YYYY-MM-DD)\n"  # line 3
    )
    _make_tree(tmp_path, state=state)
    findings = check.check_bootstrap(tmp_path)
    date_findings = [
        f for f in findings if "STATE.md" in f and "YYYY-MM-DD" in f
    ]
    assert date_findings, findings
    assert "3" in date_findings[0], date_findings


# ---------------------------------------------------------------------------
# Hot List size is semantic, not a mechanical invariant
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("with_map", [False, True])
def test_main_ignores_hot_list_size(tmp_path, monkeypatch, with_map):
    _make_tree(tmp_path, state=_hot_list_state(100, with_map=with_map))
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = check.main()
    assert rc == 0, (rc, out.getvalue(), err.getvalue())
    assert out.getvalue() == "clean\n"


# ---------------------------------------------------------------------------
# Template-Revision header
# ---------------------------------------------------------------------------


def test_template_revision_is_read_from_agents_header(tmp_path):
    _make_tree(tmp_path)
    (tmp_path / "AGENTS.md").write_text(
        "# Agent Rules\n\nTemplate-Revision: abcdef123456\n",
        encoding="utf-8",
    )

    findings, revision = check.check_template_revision(tmp_path)

    assert findings == []
    assert revision == "abcdef123456"


def test_existing_agents_without_template_revision_is_flagged(tmp_path):
    _make_tree(tmp_path)
    (tmp_path / "AGENTS.md").write_text("# Agent Rules\n", encoding="utf-8")

    findings, revision = check.check_template_revision(tmp_path)

    assert revision is None
    assert len(findings) == 1
    assert "Template-Revision" in findings[0]


def test_main_echoes_template_revision_before_clean(tmp_path, monkeypatch):
    _make_tree(tmp_path)
    (tmp_path / "AGENTS.md").write_text(
        "# Agent Rules\n\nTemplate-Revision: abcdef123456\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    err = io.StringIO()

    with redirect_stdout(out), redirect_stderr(err):
        rc = check.main()

    assert rc == 0, (rc, out.getvalue(), err.getvalue())
    assert out.getvalue().splitlines() == [
        "Template-Revision: abcdef123456",
        "clean",
    ]


# ---------------------------------------------------------------------------
# End-to-end: main() exit codes
# ---------------------------------------------------------------------------


def test_main_exits_clean_on_clean_tree(tmp_path, monkeypatch):
    _make_tree(tmp_path)
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = check.main()
    assert rc == 0, (rc, out.getvalue(), err.getvalue())
    assert out.getvalue().strip() == "clean"


def test_main_exits_one_when_findings_present(tmp_path, monkeypatch):
    _make_tree(
        tmp_path,
        extra_materials={"orphan.md": "# Orphan\n"},
    )
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = check.main()
    assert rc == 1, (rc, out.getvalue(), err.getvalue())
    assert "orphan.md" in out.getvalue()


def test_main_exits_two_when_no_knowledge_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = check.main()
    assert rc == 2, (rc, out.getvalue(), err.getvalue())
