"""Tests for the project-memory `_agent-rules/compose.py` script.

The composer lives in the sibling `project-memory` template repo. These tests
exercise it from the meta repo so changes here can be verified without leaving
the maintainer workspace.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


COMPOSE_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "project-memory"
    / "_agent-rules"
    / "compose.py"
)


if not COMPOSE_SCRIPT_PATH.is_file():
    pytest.skip(
        f"compose.py not found at {COMPOSE_SCRIPT_PATH}; "
        "the sibling project-memory checkout is required",
        allow_module_level=True,
    )


def load_compose_module():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "_compose_agent_rules_under_test",
        COMPOSE_SCRIPT_PATH,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def compose(tmp_path, monkeypatch):
    module = load_compose_module()
    source_dir = tmp_path / "_agent-rules"
    source_dir.mkdir()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "SOURCE_DIR", source_dir)
    monkeypatch.setattr(module, "AGENTS_PATH", tmp_path / "AGENTS.md")
    monkeypatch.setattr(module, "CLAUDE_PATH", tmp_path / "CLAUDE.md")
    monkeypatch.setattr(module, "HASH_PATH", source_dir / ".agents-md.hash")
    revision_path = source_dir / "TEMPLATE_REVISION"
    revision_path.write_text("202608250002\n", encoding="utf-8", newline="\n")
    monkeypatch.setattr(module, "TEMPLATE_REVISION_PATH", revision_path)
    return module


def write_fragment(compose, name: str, text: str) -> Path:
    path = compose.SOURCE_DIR / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_compose_skips_local_rules_by_default(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* secret path: C:/secrets/token.txt\n")

    text = compose.compose_agents()

    assert "Shared rule" in text
    assert "secret path" not in text


def test_compose_can_include_local_rules_explicitly(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* local-only rule\n")

    text = compose.compose_agents(include_local=True)

    assert "Shared rule" in text
    assert "local-only rule" in text


def test_header_carries_explicit_template_release_identifier(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    text = compose.compose_agents()

    assert "Template-Revision: 202608250002" in text


def test_rule_changes_do_not_change_explicit_template_revision(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    before = compose.template_revision()
    write_fragment(compose, "20-project.md", "## Project\n\n* project rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* local-only rule\n")

    after = compose.template_revision()

    assert before == after == "202608250002"


def test_template_revision_advances_only_when_release_source_changes(compose):
    assert compose.template_revision() == "202608250002"

    compose.TEMPLATE_REVISION_PATH.write_text(
        "202608250003\n", encoding="utf-8", newline="\n"
    )

    assert compose.template_revision() == "202608250003"


@pytest.mark.parametrize("revision", ["", "20260825002", "20260825ZZZZ", "ABCDEF123456"])
def test_invalid_template_revision_is_rejected(compose, revision):
    compose.TEMPLATE_REVISION_PATH.write_text(
        revision + "\n", encoding="utf-8", newline="\n"
    )
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    with pytest.raises(compose.FragmentError, match="12 lowercase hexadecimal"):
        compose.compose_agents()


def test_generated_header_directly_forbids_edits(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    text = compose.compose_agents()
    normalized = " ".join(text.split())

    assert "Generated file -- do not edit." in text
    assert "whether you or the user started it" in normalized


def test_h1_inside_fenced_code_does_not_reject_fragment(compose):
    write_fragment(
        compose,
        "00-core.md",
        "## Core\n\nExample:\n\n```markdown\n# Do not write this\n```\n",
    )

    text = compose.compose_agents()

    assert "# Do not write this" in text


def test_h1_inside_nested_fence_does_not_reject_fragment(compose):
    write_fragment(
        compose,
        "00-core.md",
        (
            "## Core\n\n"
            "````markdown\n"
            "```python\n"
            "# inside inner fence\n"
            "```\n"
            "````\n"
        ),
    )

    text = compose.compose_agents()

    assert "# inside inner fence" in text


def test_real_h1_is_normalized_to_fragment_depth(compose):
    write_fragment(compose, "00-core.md", "# Imported Rules\n\n## Core\n")

    text = compose.compose_agents()

    assert "## Imported Rules" in text
    assert "### Core" in text
    assert "\n# Imported Rules" not in text


def test_first_h3_is_normalized_to_h2(compose):
    write_fragment(compose, "00-core.md", "### Imported Rules\n\n#### Core\n")

    text = compose.compose_agents()

    assert "## Imported Rules" in text
    assert "### Core" in text


def test_shallowest_heading_governs_shift_even_if_not_first(compose):
    write_fragment(
        compose,
        "00-core.md",
        "### Setup\n\n### Why\n\n## Top-Level Section\n\n### Detail\n",
    )

    text = compose.compose_agents()

    assert "### Setup" in text
    assert "### Why" in text
    assert "## Top-Level Section" in text
    assert "### Detail" in text


def test_shallowest_governs_shift_when_first_is_deeper_h1_appears_later(compose):
    write_fragment(
        compose,
        "00-core.md",
        "### Preamble\n\n#### Aside\n\n# Imported Rules\n\n## Sub\n",
    )

    text = compose.compose_agents()

    assert "#### Preamble" in text
    assert "##### Aside" in text
    assert "## Imported Rules" in text
    assert "### Sub" in text
    assert "\n# Imported Rules" not in text


def test_normalization_overflow_is_reported(compose):
    write_fragment(
        compose,
        "00-core.md",
        "# Top\n\n###### Deepest\n",
    )

    with pytest.raises(compose.FragmentError, match="exceeding"):
        compose.compose_agents()


def test_numeric_prefix_sort_handles_three_digits(compose):
    write_fragment(compose, "20-project.md", "## Project\n\nproject\n")
    write_fragment(compose, "100-late.md", "## Late\n\nlate\n")

    text = compose.compose_agents()

    assert text.index("## Project") < text.index("## Late")


def test_bad_fragment_name_is_rejected(compose):
    write_fragment(compose, "project.md", "## Project\n\nproject\n")

    with pytest.raises(compose.FragmentError):
        compose.compose_agents()


def test_common_documentation_fragments_are_ignored(compose):
    for name in [
        "README.md",
        "CONTRIBUTING.md",
        "LICENSE.md",
        "CHANGELOG.md",
        "notes.md",
        "TODO.md",
    ]:
        write_fragment(compose, name, f"# {name}\n\nNot a rule fragment.\n")
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    text = compose.compose_agents()

    assert "Shared rule" in text
    assert "Not a rule fragment" not in text


def test_case_duplicate_fragments_are_rejected(compose):
    paths = [
        compose.SOURCE_DIR / "20-project.md",
        compose.SOURCE_DIR / "20-Project.md",
    ]

    with pytest.raises(compose.FragmentError, match="differing only by case"):
        compose.ensure_no_case_duplicates(paths)


def test_numeric_slot_alias_fragments_are_rejected(compose):
    paths = [
        compose.SOURCE_DIR / "0-core.md",
        compose.SOURCE_DIR / "00-core.md",
    ]

    with pytest.raises(compose.FragmentError, match="duplicate numeric"):
        compose.ensure_no_numeric_slot_aliases(paths)


def test_comments_only_fragments_do_not_count_as_composable(compose):
    write_fragment(compose, "00-core.md", "<!-- placeholder only -->\n")

    with pytest.raises(compose.FragmentError, match="no composable"):
        compose.compose_agents()


def test_check_reports_stale_generated_files(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    result = compose.main(["--check"])

    assert result == compose.STALE_OUTPUT
    assert "stale generated file" in capsys.readouterr().out


def test_check_passes_after_regeneration(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    assert compose.main([]) == 0
    assert compose.main(["--check"]) == 0


def test_check_reports_include_local_output(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* local rule\n")

    assert compose.main(["--include-local"]) == 0
    result = compose.main(["--check"])

    assert result == compose.STALE_OUTPUT
    assert "composed with --include-local" in capsys.readouterr().out


def test_check_ignores_malformed_local_rules_when_default_output_clean(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "# Bad local scratch\n")

    assert compose.main([]) == 0
    assert compose.main(["--check"]) == 0


def test_check_reports_include_local_and_other_stale_outputs(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* local rule\n")

    assert compose.main(["--include-local"]) == 0
    compose.CLAUDE_PATH.unlink()
    result = compose.main(["--check"])

    assert result == compose.STALE_OUTPUT
    captured = capsys.readouterr().out
    assert "composed with --include-local" in captured
    assert "CLAUDE.md" in captured


def test_bad_argv_does_not_scan_fragments_first(compose, capsys):
    write_fragment(compose, "00-core.md", "# Bad\n")

    result = compose.main(["--wat"])

    assert result == compose.USAGE_ERROR
    captured = capsys.readouterr()
    assert "usage:" in captured.out
    assert "cannot normalize" not in captured.err


def test_help_is_testable_and_does_not_raise(compose, capsys):
    write_fragment(compose, "00-core.md", "# Bad\n")

    result = compose.main(["--help"])

    assert result == 0
    assert "usage:" in capsys.readouterr().out


def test_first_regenerate_creates_hash_baseline(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    assert compose.main([]) == 0

    assert compose.HASH_PATH.is_file()
    expected = compose.hash_text(
        compose.AGENTS_PATH.read_text(encoding="utf-8")
    )
    assert compose.HASH_PATH.read_text(encoding="utf-8").strip() == expected


def test_regenerate_silently_overwrites_when_only_fragments_changed(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    assert compose.main([]) == 0
    write_fragment(compose, "00-core.md", "## Core\n\n* Updated\n")

    assert compose.main([]) == 0

    assert "Updated" in compose.AGENTS_PATH.read_text(encoding="utf-8")


def test_regenerate_refuses_when_agents_md_was_hand_edited(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    assert compose.main([]) == 0
    edited = (
        compose.AGENTS_PATH.read_text(encoding="utf-8")
        + "\n## Hand-Edited Section\n"
    )
    compose.AGENTS_PATH.write_text(edited, encoding="utf-8", newline="\n")

    result = compose.main([])

    assert result == compose.EDITED_OUTPUT
    captured = capsys.readouterr()
    assert "Refusing to overwrite" in captured.err
    assert "--force" in captured.err
    assert compose.AGENTS_PATH.read_text(encoding="utf-8") == edited


def test_force_overrides_hand_edit_protection(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    assert compose.main([]) == 0
    edited = (
        compose.AGENTS_PATH.read_text(encoding="utf-8")
        + "\n## Hand-Edited Section\n"
    )
    compose.AGENTS_PATH.write_text(edited, encoding="utf-8", newline="\n")

    assert compose.main(["--force"]) == 0

    text = compose.AGENTS_PATH.read_text(encoding="utf-8")
    assert "Hand-Edited Section" not in text
    assert (
        compose.HASH_PATH.read_text(encoding="utf-8").strip()
        == compose.hash_text(text)
    )


def test_regenerate_refuses_when_no_hash_and_agents_md_diverges(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    compose.AGENTS_PATH.write_text(
        "# Old hand-rolled AGENTS.md\n", encoding="utf-8", newline="\n"
    )

    result = compose.main([])

    assert result == compose.EDITED_OUTPUT
    assert "Refusing to overwrite" in capsys.readouterr().err
    assert (
        compose.AGENTS_PATH.read_text(encoding="utf-8")
        == "# Old hand-rolled AGENTS.md\n"
    )


def test_regenerate_silent_when_no_hash_but_agents_md_already_matches(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    expected = compose.compose_agents()
    compose.AGENTS_PATH.write_text(expected, encoding="utf-8", newline="\n")
    compose.CLAUDE_PATH.write_text("@AGENTS.md\n", encoding="utf-8", newline="\n")

    assert compose.main([]) == 0
    assert compose.HASH_PATH.is_file()
    assert (
        compose.HASH_PATH.read_text(encoding="utf-8").strip()
        == compose.hash_text(expected)
    )


def test_regenerate_refuses_when_claude_md_was_hand_edited(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    assert compose.main([]) == 0
    capsys.readouterr()
    edited = "@AGENTS.md\n@.claude/extra.md\n"
    compose.CLAUDE_PATH.write_text(edited, encoding="utf-8", newline="\n")

    result = compose.main([])

    assert result == compose.EDITED_OUTPUT
    captured = capsys.readouterr()
    assert "CLAUDE.md" in captured.err
    assert "Refusing to overwrite" in captured.err
    assert "--force" in captured.err
    assert compose.CLAUDE_PATH.read_text(encoding="utf-8") == edited


def test_force_overrides_claude_md_edit(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    assert compose.main([]) == 0
    compose.CLAUDE_PATH.write_text(
        "@something_else.md\n", encoding="utf-8", newline="\n"
    )

    assert compose.main(["--force"]) == 0
    assert (
        compose.CLAUDE_PATH.read_text(encoding="utf-8")
        == compose.EXPECTED_CLAUDE
    )


def test_warning_lists_both_files_when_both_edited(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    assert compose.main([]) == 0
    capsys.readouterr()
    compose.AGENTS_PATH.write_text(
        compose.AGENTS_PATH.read_text(encoding="utf-8") + "\n## Hand\n",
        encoding="utf-8",
        newline="\n",
    )
    compose.CLAUDE_PATH.write_text(
        "@AGENTS.md\n@extra.md\n", encoding="utf-8", newline="\n"
    )

    result = compose.main([])

    assert result == compose.EDITED_OUTPUT
    captured = capsys.readouterr()
    assert "AGENTS.md" in captured.err
    assert "CLAUDE.md" in captured.err
    assert "have changes" in captured.err


def test_first_regenerate_announces_write(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")

    assert compose.main([]) == 0

    captured = capsys.readouterr()
    assert "wrote AGENTS.md and CLAUDE.md" in captured.out
    assert "1 fragment)" in captured.out
    assert "--force" not in captured.out
    assert "--include-local" not in captured.out


def test_no_op_regenerate_is_silent(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    assert compose.main([]) == 0
    capsys.readouterr()

    assert compose.main([]) == 0

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_force_regenerate_announces_force_flag(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    assert compose.main([]) == 0
    edited = (
        compose.AGENTS_PATH.read_text(encoding="utf-8")
        + "\n## Hand-Edited Section\n"
    )
    compose.AGENTS_PATH.write_text(edited, encoding="utf-8", newline="\n")
    capsys.readouterr()

    assert compose.main(["--force"]) == 0

    captured = capsys.readouterr()
    assert "wrote AGENTS.md and CLAUDE.md" in captured.out
    assert "--force" in captured.out


def test_include_local_regenerate_announces_include_local(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    write_fragment(compose, "90-local.md", "## Local\n\n* local rule\n")

    assert compose.main(["--include-local"]) == 0

    captured = capsys.readouterr()
    assert "wrote AGENTS.md and CLAUDE.md" in captured.out
    assert "--include-local" in captured.out
    assert "2 fragments" in captured.out


def test_check_remains_silent_on_success(compose, capsys):
    write_fragment(compose, "00-core.md", "## Core\n\n* Shared rule\n")
    assert compose.main([]) == 0
    capsys.readouterr()

    assert compose.main(["--check"]) == 0

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_regenerate_silent_after_cross_machine_pull_sequence(compose):
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    assert compose.main([]) == 0
    snapshot = compose.AGENTS_PATH.read_text(encoding="utf-8")

    compose.HASH_PATH.unlink()
    write_fragment(compose, "00-core.md", "## Core\n\n* Updated\n")
    assert compose.main(["--force"]) == 0
    compose.AGENTS_PATH.write_text(snapshot, encoding="utf-8", newline="\n")
    write_fragment(compose, "00-core.md", "## Core\n\n* Original\n")
    compose.HASH_PATH.unlink()

    assert compose.main([]) == 0
    assert compose.AGENTS_PATH.read_text(encoding="utf-8") == snapshot
