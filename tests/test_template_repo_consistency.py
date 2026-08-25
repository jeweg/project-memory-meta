"""Consistency checks on the sibling `project-memory` template checkout itself.

The other suites exercise `compose.py` and `check.py` against synthetic trees.
These tests instead assert things about the real template repo, because the
template is a shipped artifact and some of its failure modes are invisible to
logic tests.

Motivating incident (2026-08-11): template commit dc00c0b edited
`_agent-rules/50-project-memory-core.md` and committed an `AGENTS.md` that was
never regenerated, so the composed file shipped without the newest rule. Every
compose unit test passed, because the composer was never wrong -- it simply had
not been run. `test_agents_md_matches_a_fresh_compose` is the guard for that.

Tests skip cleanly when the sibling template checkout is absent.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


TEMPLATE_ROOT = Path(__file__).resolve().parents[2] / "project-memory"
COMPOSE_SCRIPT_PATH = TEMPLATE_ROOT / "_agent-rules" / "compose.py"
STATE_SKELETON_PATH = TEMPLATE_ROOT / "_knowledge" / "STATE.md"
TEMPLATE_REVISION_PATH = TEMPLATE_ROOT / "_agent-rules" / "TEMPLATE_REVISION"


if not COMPOSE_SCRIPT_PATH.is_file():
    pytest.skip(
        f"compose.py not found at {COMPOSE_SCRIPT_PATH}; "
        "the sibling project-memory checkout is required",
        allow_module_level=True,
    )


def load_compose_module():
    """Load the composer with its real paths intact.

    Unlike the `compose` fixture in `test_compose_agent_rules.py`, nothing is
    monkeypatched here: `ROOT`, `SOURCE_DIR`, and `AGENTS_PATH` must point at
    the actual template repo for these assertions to mean anything.
    """
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "_compose_template_repo_under_test", COMPOSE_SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_agents_md_matches_a_fresh_compose():
    """`AGENTS.md` in the template must be what its fragments compose to.

    A failure means someone edited a fragment without re-running
    `compose.py`, or hand-edited `AGENTS.md`. Either way the shipped rules
    disagree with their own source. Run `python _agent-rules/compose.py`
    in the template repo; if that refuses, diff first -- the refusal cannot
    distinguish a stale file from a hand-edited one, because
    `.agents-md.hash` is gitignored and therefore per-clone.
    """
    compose = load_compose_module()
    expected = compose.compose_agents()
    actual = compose.AGENTS_PATH.read_text(encoding="utf-8")
    assert actual == expected, (
        "AGENTS.md is out of sync with _agent-rules/*.md; "
        "run `python _agent-rules/compose.py` in the template repo"
    )


def test_claude_md_is_the_agents_projection():
    compose = load_compose_module()
    actual = compose.CLAUDE_PATH.read_text(encoding="utf-8")
    assert actual == compose.EXPECTED_CLAUDE


def test_compose_check_reports_no_stale_outputs():
    """End-to-end form of the two assertions above, via the public entry point."""
    compose = load_compose_module()
    assert compose.main(["--check"]) == 0


def test_template_revision_is_explicit_and_emitted_verbatim():
    compose = load_compose_module()
    revision = TEMPLATE_REVISION_PATH.read_text(encoding="utf-8").strip()

    assert compose.template_revision() == revision
    assert f"Template-Revision: {revision}" in compose.compose_agents()


def test_shipped_state_skeleton_has_both_entry_point_sections():
    """New projects must start with the shape the rules describe.

    The map section is optional for projects that predate it, but the
    skeleton teaches the shape, so dropping it from the skeleton would
    silently stop new projects from ever growing one.
    """
    text = STATE_SKELETON_PATH.read_text(encoding="utf-8")
    headings = [
        line[3:].strip() for line in text.splitlines() if line.startswith("## ")
    ]
    assert "Hot List" in headings, headings
    assert "Where To Look" in headings, headings
    assert headings.index("Hot List") < headings.index("Where To Look"), headings
