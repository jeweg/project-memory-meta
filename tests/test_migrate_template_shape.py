from __future__ import annotations

import importlib.util
import io
import os
import pickle
import stat
import sys
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "tools" / "migrate-template-shape.py"


def load_migration_module():
    spec = importlib.util.spec_from_file_location("migrate_template_shape", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


migration = load_migration_module()
Action = migration.Action
Console = migration.Console
Plan = migration.Plan


class PickleMarker:
    def __init__(self, path: Path):
        self.path = path

    def __reduce__(self):
        return (Path.write_text, (self.path, "executed"))


def test_print_plan_plain_output_is_stable(tmp_path):
    stream = io.StringIO()
    plan = Plan(
        actions=[
            Action("CREATE", "_knowledge/STATE.md", "current template content"),
            Action("REVIEW", "AGENTS.md", "customized template-owned path"),
        ],
        ok_count=1,
        ignored_count=2,
        sightings_count=3,
        sighted_paths_count=4,
        desired_count=5,
        cache_status="disabled",
    )

    migration.print_plan(
        plan,
        tmp_path / "project",
        tmp_path / "template",
        force=False,
        console=Console(color="never", stream=stream),
    )

    output = stream.getvalue()
    assert "Project:" in output
    assert "Summary: [OK      ] 1; [IGNORE  ] 2; [CREATE  ] 1" in output
    assert "  [CREATE  ] _knowledge/STATE.md  (current template content)" in output
    assert "Legacy reference checks:" not in output


def test_print_plan_color_always_styles_actions(tmp_path):
    stream = io.StringIO()
    plan = Plan(
        actions=[Action("CONFLICT", "AGENTS.md", "case-only path collision")],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=0,
        cache_status="disabled",
    )

    migration.print_plan(
        plan,
        tmp_path / "project",
        tmp_path / "template",
        force=False,
        console=Console(color="always", stream=stream),
    )

    output = stream.getvalue()
    assert "\033[" in output
    assert "[CONFLICT]" in output


def test_template_analysis_cache_round_trips_as_validated_json(tmp_path):
    content = b"template\r\ncontent\n"
    content_hash = migration.normalized_hash(content)
    analysis = migration.TemplateAnalysis(
        desired={"AGENTS.md": content},
        desired_hashes={"AGENTS.md": content_hash},
        sightings={("AGENTS.md", content_hash)},
        paths_seen={"AGENTS.md"},
    )
    cache_path = migration.cache_file_for(tmp_path, "abc123")

    migration.write_cached_analysis(cache_path, "abc123", analysis)

    assert cache_path.suffix == ".json"
    assert migration.read_cached_analysis(cache_path, "abc123") == analysis


def test_template_analysis_cache_does_not_execute_pickle_payload(tmp_path):
    marker = tmp_path / "executed.txt"
    cache_path = migration.cache_file_for(tmp_path, "abc123")
    cache_path.write_bytes(pickle.dumps(PickleMarker(marker)))

    with pytest.raises(UnicodeError):
        migration.read_cached_analysis(cache_path, "abc123")

    assert not marker.exists()


def test_template_analysis_cache_rejects_unsafe_paths(tmp_path):
    cache_path = migration.cache_file_for(tmp_path, "abc123")
    cache_path.write_text(
        '{"desired":{"../outside.md":""},"desired_hashes":{},'
        '"head_commit":"abc123","paths_seen":[],"schema_version":4,'
        '"sightings":[]}',
        encoding="utf-8",
    )

    assert migration.read_cached_analysis(cache_path, "abc123") is None


def test_agent_reference_sweep_prompt_includes_project_memory_mappings():
    prompt = migration.agent_reference_sweep_prompt()

    assert "Project Memory workspace" in prompt
    assert "renamed project memory locations" in prompt
    assert "_agents/working/" in prompt
    assert "_knowledge/materials/" in prompt
    assert "_agents/archive/" in prompt
    assert "_knowledge/archive/" in prompt
    assert "_agents/attic/` and `_attic/` -> `_knowledge/archive/" in prompt
    assert "`attic/` -> `_knowledge/attic/" not in prompt
    assert "root `attic/`" in prompt
    assert "Verify `_knowledge/materials/OVERVIEW.md`" in prompt
    assert "external reader's and routing agent's perspective" in prompt
    assert "not just the current shape of `materials/`" in prompt
    assert "freshness markers" in prompt
    assert "ambiguous matches" in prompt


def test_agent_reference_sweep_prompt_calls_out_created_overview():
    prompt = migration.agent_reference_sweep_prompt(
        ["_knowledge/materials/OVERVIEW.md"]
    )

    assert "_knowledge/materials/OVERVIEW.md" in prompt
    assert "still need to be populated" in prompt
    assert "template default banner" in prompt
    assert "Summary, Description, Keywords, and Can Answer" in prompt
    assert "file-by-file inventory" in prompt


def test_legacy_attic_collapses_into_archive():
    assert migration.legacy_target_for("_attic/parked.md") == "_knowledge/archive/parked.md"
    assert migration.legacy_target_for("_agents/attic/parked.md") == (
        "_knowledge/archive/parked.md"
    )
    assert migration.legacy_target_for("attic/parked.md") is None


def test_legacy_attic_file_moves_to_archive_and_old_dir_is_removed(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    old_attic = project / "_attic"
    old_attic.mkdir(parents=True)
    (old_attic / "parked.md").write_text("project-owned parked note\n", encoding="utf-8")

    archive_gitkeep = "_knowledge/archive/.gitkeep"
    analysis = migration.TemplateAnalysis(
        desired={archive_gitkeep: b""},
        desired_hashes={archive_gitkeep: migration.normalized_hash(b"")},
        sightings=set(),
        paths_seen=set(),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert any(
        action.kind == "MOVE"
        and action.path == "_attic/parked.md"
        and action.target == "_knowledge/archive/parked.md"
        for action in plan.actions
    )

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert not old_attic.exists()
    assert (project / "_knowledge/archive/parked.md").read_text(encoding="utf-8") == (
        "project-owned parked note\n"
    )
    assert (project / archive_gitkeep).is_file()


def test_legacy_attic_move_conflicts_when_archive_target_differs(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    old_attic = project / "_attic"
    archive = project / "_knowledge" / "archive"
    old_attic.mkdir(parents=True)
    archive.mkdir(parents=True)
    (old_attic / "parked.md").write_text("old parked note\n", encoding="utf-8")
    (archive / "parked.md").write_text("different archive note\n", encoding="utf-8")

    archive_gitkeep = "_knowledge/archive/.gitkeep"
    analysis = migration.TemplateAnalysis(
        desired={archive_gitkeep: b""},
        desired_hashes={archive_gitkeep: migration.normalized_hash(b"")},
        sightings=set(),
        paths_seen=set(),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert any(
        action.kind == "CONFLICT"
        and action.path == "_attic/parked.md"
        and action.target == "_knowledge/archive/parked.md"
        for action in plan.actions
    )


def test_legacy_state_move_suppresses_template_default_create(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    project.mkdir(parents=True)
    legacy_state = b"# STATE\n\nReal project state from before the migration.\n"
    (project / "STATE.md").write_bytes(legacy_state)

    template_state_default = b"# STATE (template default)\n\nFill me in.\n"
    desired = {"_knowledge/STATE.md": template_state_default}
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    sightings = {(path, h) for path, h in desired_hashes.items()}
    paths_seen = set(desired)

    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings=sightings,
        paths_seen=paths_seen,
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    move_actions = [
        a
        for a in plan.actions
        if a.kind == "MOVE"
        and a.path == "STATE.md"
        and a.target == "_knowledge/STATE.md"
    ]
    create_actions = [
        a
        for a in plan.actions
        if a.kind == "CREATE" and a.path == "_knowledge/STATE.md"
    ]
    conflict_actions = [
        a for a in plan.actions if a.kind == "CONFLICT" and a.path == "_knowledge/STATE.md"
    ]
    assert len(move_actions) == 1
    assert create_actions == []
    assert conflict_actions == []

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert not (project / "STATE.md").exists()
    assert (project / "_knowledge" / "STATE.md").read_bytes() == legacy_state


def test_validate_apply_plan_rejects_overlapping_writes_to_same_target(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "STATE.md").write_bytes(b"legacy state\n")
    legacy_hash = migration.normalized_hash(b"legacy state\n")

    plan = Plan(
        actions=[
            Action(
                "MOVE",
                "STATE.md",
                "legacy template location; move to _knowledge/STATE.md",
                content=b"legacy state\n",
                target="_knowledge/STATE.md",
                expected_hash=legacy_hash,
                expected_raw_hash=migration.raw_hash(b"legacy state\n"),
            ),
            Action(
                "CREATE",
                "_knowledge/STATE.md",
                "current template content",
                content=b"template default\n",
            ),
        ],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=1,
        cache_status="disabled",
    )

    with pytest.raises(RuntimeError) as exc_info:
        migration.validate_apply_plan(plan, project)
    message = str(exc_info.value)
    assert "_knowledge/STATE.md" in message
    assert "multiple actions write to the same path" in message


def test_apply_rejects_line_ending_change_after_planning(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    source = project / "STATE.md"
    source.write_bytes(b"legacy state\n")
    plan = Plan(
        actions=[
            Action(
                "MOVE",
                "STATE.md",
                "legacy template location",
                content=b"legacy state\n",
                target="_knowledge/STATE.md",
                expected_hash=migration.normalized_hash(b"legacy state\n"),
                expected_raw_hash=migration.raw_hash(b"legacy state\n"),
            )
        ],
        ok_count=0,
        ignored_count=0,
        sightings_count=1,
        sighted_paths_count=1,
        desired_count=0,
        cache_status="disabled",
    )
    source.write_bytes(b"legacy state\r\n")

    with pytest.raises(RuntimeError, match="changed since planning"):
        migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert source.read_bytes() == b"legacy state\r\n"
    assert not (project / "_knowledge" / "STATE.md").exists()


def test_file_to_directory_transition_is_rejected_before_any_write(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    legacy = project / "legacy"
    legacy.write_bytes(b"old file\n")
    plan = Plan(
        actions=[
            Action(
                "DELETE",
                "legacy",
                "recognized stale template file",
                expected_hash=migration.normalized_hash(legacy.read_bytes()),
                expected_raw_hash=migration.raw_hash(legacy.read_bytes()),
            ),
            Action("CREATE", "a-created-first.txt", "current template content", b"new\n"),
            Action("CREATE", "legacy/child.txt", "current template content", b"child\n"),
        ],
        ok_count=0,
        ignored_count=0,
        sightings_count=1,
        sighted_paths_count=1,
        desired_count=2,
        cache_status="disabled",
    )

    with pytest.raises(RuntimeError, match="file-to-directory transitions"):
        migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert legacy.read_bytes() == b"old file\n"
    assert not (project / "a-created-first.txt").exists()


def test_empty_retired_template_dirs_are_removed_without_deleted_files(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    (project / "_knowledge" / "attic").mkdir(parents=True)
    (project / "_attic").mkdir()
    (project / "attic").mkdir()

    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings=set(),
        paths_seen=set(),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert any(
        action.kind == "CLEANUP" and action.path == "_knowledge/attic"
        for action in plan.actions
    )
    assert any(action.kind == "CLEANUP" and action.path == "_attic" for action in plan.actions)
    assert not any(action.kind == "CLEANUP" and action.path == "attic" for action in plan.actions)

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert not (project / "_knowledge" / "attic").exists()
    assert not (project / "_attic").exists()
    assert (project / "attic").is_dir()


def test_empty_readonly_retired_template_dir_is_removed(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    attic = project / "_knowledge" / "attic"
    attic.mkdir(parents=True)
    os.chmod(attic, stat.S_IREAD)

    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings=set(),
        paths_seen=set(),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    try:
        migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))
    finally:
        if attic.exists():
            os.chmod(attic, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)

    assert not attic.exists()


def test_cleanup_skip_reason_is_reported_for_nonempty_dir(tmp_path):
    project = tmp_path / "project"
    attic = project / "_knowledge" / "attic"
    attic.mkdir(parents=True)
    (attic / "keep.md").write_text("project-owned note\n", encoding="utf-8")
    plan = Plan(
        actions=[Action("CLEANUP", "_knowledge/attic", "remove if empty")],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=0,
        cache_status="disabled",
    )
    stream = io.StringIO()

    migration.apply_plan(plan, project, Console(color="never", stream=stream))

    output = stream.getvalue()
    assert "[WARN    ] _knowledge/attic (cleanup skipped: not empty)" in output


def test_stale_template_attic_gitkeep_is_deleted_and_empty_dir_removed(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    attic = project / "_knowledge" / "attic"
    attic.mkdir(parents=True)
    (attic / ".gitkeep").write_bytes(b"")

    archive_gitkeep = "_knowledge/archive/.gitkeep"
    analysis = migration.TemplateAnalysis(
        desired={archive_gitkeep: b""},
        desired_hashes={archive_gitkeep: migration.normalized_hash(b"")},
        sightings={("_knowledge/attic/.gitkeep", migration.normalized_hash(b""))},
        paths_seen={"_knowledge/attic/.gitkeep"},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert any(
        action.kind == "DELETE" and action.path == "_knowledge/attic/.gitkeep"
        for action in plan.actions
    )
    assert any(
        action.kind == "CLEANUP" and action.path == "_knowledge/attic"
        for action in plan.actions
    )

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert not (attic / ".gitkeep").exists()
    assert not attic.exists()
    assert (project / archive_gitkeep).is_file()


def test_stale_template_attic_gitkeep_does_not_remove_nonempty_dir(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    attic = project / "_knowledge" / "attic"
    attic.mkdir(parents=True)
    (attic / ".gitkeep").write_bytes(b"")
    (attic / "keep.md").write_text("project-owned parked note\n", encoding="utf-8")

    archive_gitkeep = "_knowledge/archive/.gitkeep"
    analysis = migration.TemplateAnalysis(
        desired={archive_gitkeep: b""},
        desired_hashes={archive_gitkeep: migration.normalized_hash(b"")},
        sightings={("_knowledge/attic/.gitkeep", migration.normalized_hash(b""))},
        paths_seen={"_knowledge/attic/.gitkeep"},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert not (attic / ".gitkeep").exists()
    assert attic.is_dir()
    assert (attic / "keep.md").is_file()


def test_customized_root_readme_is_ignored_without_force(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "README.md").write_bytes(b"# My Project\n\nProject-owned readme.\n")

    template_readme = b"# Project Memory Template\n\nTemplate-shipped readme.\n"
    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings={("README.md", migration.normalized_hash(template_readme))},
        paths_seen={"README.md"},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert plan.ignored_count == 1
    assert not any(action.path == "README.md" for action in plan.actions)


def test_customized_root_readme_is_ignored_under_force(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / "README.md").write_bytes(b"# My Project\n\nProject-owned readme.\n")

    template_readme = b"# Project Memory Template\n\nTemplate-shipped readme.\n"
    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings={("README.md", migration.normalized_hash(template_readme))},
        paths_seen={"README.md"},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=True,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert plan.ignored_count == 1
    assert not any(action.path == "README.md" for action in plan.actions)


def test_customized_pre_shipped_knowledge_file_is_ignored_without_force(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    (project / "_knowledge").mkdir(parents=True)
    project_state = b"# State\n\nReal project state filled in by the team.\n"
    (project / "_knowledge" / "STATE.md").write_bytes(project_state)

    template_state = b"# State\n\n<!-- bootstrap me -->\n"
    desired = {"_knowledge/STATE.md": template_state}
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings={(path, h) for path, h in desired_hashes.items()},
        paths_seen=set(desired),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert plan.ignored_count == 1
    assert not any(action.path == "_knowledge/STATE.md" for action in plan.actions)


def test_customized_pre_shipped_knowledge_file_is_ignored_under_force(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    (project / "_knowledge").mkdir(parents=True)
    project_state = b"# State\n\nReal project state filled in by the team.\n"
    (project / "_knowledge" / "STATE.md").write_bytes(project_state)

    template_state = b"# State\n\n<!-- template default -->\n"
    desired = {"_knowledge/STATE.md": template_state}
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings={(path, h) for path, h in desired_hashes.items()},
        paths_seen=set(desired),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=True,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert plan.ignored_count == 1
    assert not any(
        action.path == "_knowledge/STATE.md" for action in plan.actions
    )


def _overview_plan(tmp_path, monkeypatch, project, *, force=False):
    template_overview = (
        b"> NOTE: This is template default content. Replace before use.\n"
        b"\n"
        b"# <Project Name> -- Overview (updated YYYY-MM-DD)\n"
        b"\n"
        b"## Summary\n\n<Exactly one sentence.>\n"
        b"\n"
        b"## Description\n\n<Description.>\n"
        b"\n"
        b"## Keywords\n\n<Keywords.>\n"
        b"\n"
        b"## Can Answer\n\n* <Question family.>\n"
    )
    desired = {"_knowledge/materials/OVERVIEW.md": template_overview}
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings={(path, h) for path, h in desired_hashes.items()},
        paths_seen=set(desired),
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    return template_overview, migration.build_plan(
        tmp_path / "template",
        project,
        force=force,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )


def test_populated_old_shape_overview_is_preserved(tmp_path, monkeypatch):
    project = tmp_path / "project"
    overview = project / "_knowledge" / "materials" / "OVERVIEW.md"
    overview.parent.mkdir(parents=True)
    populated = (
        b"# Dashboard -- Knowledge Base Overview\n\n"
        b"This materials namespace captures dashboard notes.\n\n"
        b"## Keywords\n\ndashboard, git, project memory\n\n"
        b"## Coverage\n\n"
        b"* Product sketch: Working coverage of the dashboard concept.\n"
    )
    overview.write_bytes(populated)

    _template_overview, plan = _overview_plan(tmp_path, monkeypatch, project)

    assert plan.ignored_count == 1
    assert not any(
        action.path == "_knowledge/materials/OVERVIEW.md" for action in plan.actions
    )
    assert overview.read_bytes() == populated


def test_locally_modified_overview_is_preserved_under_force(tmp_path, monkeypatch):
    project = tmp_path / "project"
    overview = project / "_knowledge" / "materials" / "OVERVIEW.md"
    overview.parent.mkdir(parents=True)
    locally_modified = (
        b"# Dashboard -- Overview\n\n"
        b"Local project description added during bootstrap.\n\n"
        b"## Keywords\n\ndashboard, local workflow\n"
    )
    overview.write_bytes(locally_modified)

    _template_overview, plan = _overview_plan(
        tmp_path,
        monkeypatch,
        project,
        force=True,
    )

    assert plan.ignored_count == 1
    assert not any(
        action.path == "_knowledge/materials/OVERVIEW.md" for action in plan.actions
    )
    assert overview.read_bytes() == locally_modified


def test_missing_overview_is_created(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()

    template_overview, plan = _overview_plan(tmp_path, monkeypatch, project)

    overview_actions = [
        action
        for action in plan.actions
        if action.path == "_knowledge/materials/OVERVIEW.md"
    ]
    assert [(action.kind, action.content) for action in overview_actions] == [
        ("CREATE", template_overview)
    ]


def test_sentinel_default_overview_is_refreshed(tmp_path, monkeypatch):
    project = tmp_path / "project"
    overview = project / "_knowledge" / "materials" / "OVERVIEW.md"
    overview.parent.mkdir(parents=True)
    overview.write_bytes(
        b"> NOTE: This is template default content. Replace before use.\n"
        b"\n"
        b"# <Old Project Name> -- Overview (updated YYYY-MM-DD)\n"
    )

    template_overview, plan = _overview_plan(tmp_path, monkeypatch, project)

    overview_actions = [
        action
        for action in plan.actions
        if action.path == "_knowledge/materials/OVERVIEW.md"
    ]
    assert [action.kind for action in overview_actions] == ["DELETE", "CREATE"]
    assert "bootstrap sentinel" in overview_actions[0].note

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert overview.read_bytes() == template_overview


def test_pristine_template_readme_still_warns(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    template_readme = b"# Project Memory Template\n\nTemplate-shipped readme.\n"
    (project / "README.md").write_bytes(template_readme)

    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings={("README.md", migration.normalized_hash(template_readme))},
        paths_seen={"README.md"},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    warn_actions = [
        a for a in plan.actions if a.kind == "WARN" and a.path == "README.md"
    ]
    assert len(warn_actions) == 1
    assert "setup artifact" in warn_actions[0].note


@pytest.mark.parametrize("rel", [".editorconfig", ".gitattributes", ".gitignore"])
@pytest.mark.parametrize("force", [False, True])
def test_retired_root_policy_files_are_preserved(
    tmp_path,
    monkeypatch,
    rel,
    force,
):
    project = tmp_path / "project"
    project.mkdir()
    template_policy = b"# template repo policy\n"
    (project / rel).write_bytes(template_policy)

    analysis = migration.TemplateAnalysis(
        desired={},
        desired_hashes={},
        sightings={(rel, migration.normalized_hash(template_policy))},
        paths_seen={rel},
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=force,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert plan.ignored_count == 1
    assert not any(action.path == rel for action in plan.actions)

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert (project / rel).read_bytes() == template_policy


def test_reference_sweep_advisory_prints_prompt():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(Console(color="never", stream=stream))

    output = stream.getvalue()
    assert "Recommended follow-up:" in output
    assert "Use this prompt: =====================>" in output
    assert "<===================== end prompt" in output
    assert "post-migration consistency sweep" in output
    assert "Verify `_knowledge/materials/OVERVIEW.md`" in output


def test_reference_sweep_advisory_mentions_created_overview():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(
        Console(color="never", stream=stream),
        ["_knowledge/materials/OVERVIEW.md"],
    )

    output = stream.getvalue()
    assert "populate the default knowledge files" in output
    assert "_knowledge/materials/OVERVIEW.md" in output
    assert "Summary, Description, Keywords, and Can Answer" in output
    assert "file-by-file inventory" in output


def test_reference_sweep_advisory_colors_prompt_block():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(Console(color="always", stream=stream))

    output = stream.getvalue()
    assert "\033[33mUse this prompt: =====================>" not in output
    assert "\033[33mPlease do a post-migration consistency sweep" in output
    assert "\033[33m<===================== end prompt" not in output


def test_main_does_not_print_reference_sweep_advisory_for_noop_plan(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    overview = project / "_knowledge" / "materials" / "OVERVIEW.md"
    overview.parent.mkdir(parents=True)
    overview.write_text(
        "# Real Overview\n\nThis project has a populated discovery profile.\n",
        encoding="utf-8",
    )
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[],
            ok_count=5,
            ignored_count=34,
            sightings_count=59,
            sighted_paths_count=26,
            desired_count=5,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "No applicable changes." in output
    assert "Recommended follow-up:" not in output
    assert "post-migration consistency sweep" not in output


def test_main_prints_follow_up_for_existing_default_overview(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    overview = project / "_knowledge" / "materials" / "OVERVIEW.md"
    overview.parent.mkdir(parents=True)
    overview.write_text(
        "> NOTE: This is template default content. Replace before use.\n"
        "\n"
        "# <Project Name> -- Overview (updated YYYY-MM-DD)\n",
        encoding="utf-8",
    )
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[],
            ok_count=5,
            ignored_count=34,
            sightings_count=59,
            sighted_paths_count=26,
            desired_count=5,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "No applicable changes." in output
    assert "Recommended follow-up:" in output
    assert "_knowledge/materials/OVERVIEW.md" in output
    assert "Summary, Description, Keywords, and Can Answer" in output


def test_main_prints_follow_up_for_existing_default_state(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    state = project / "_knowledge" / "STATE.md"
    state.parent.mkdir(parents=True)
    state.write_text(
        "> NOTE: This is template default content. Replace before use.\n"
        "\n"
        "# <Project Name> -- Project State\n",
        encoding="utf-8",
    )
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[],
            ok_count=5,
            ignored_count=34,
            sightings_count=59,
            sighted_paths_count=26,
            desired_count=5,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "No applicable changes." in output
    assert "Recommended follow-up:" in output
    assert "_knowledge/STATE.md" in output


def test_knowledge_files_needing_bootstrap_ignores_index_file(tmp_path):
    project = tmp_path / "project"
    index = project / "_knowledge" / "materials" / "INDEX.md"
    index.parent.mkdir(parents=True)
    index.write_text("<!-- template index stub -->\n", encoding="utf-8")

    assert migration.knowledge_files_needing_bootstrap(project) == []


def test_main_previews_reference_sweep_advisory_for_dry_run(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    project.mkdir()
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[
                Action(
                    "CREATE",
                    "_knowledge/STATE.md",
                    "current template content",
                    b"> NOTE: This is template default content. Replace before use.\n",
                )
            ],
            ok_count=0,
            ignored_count=0,
            sightings_count=1,
            sighted_paths_count=1,
            desired_count=1,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "No changes applied." in output
    assert "Pass --yes" in output
    assert "Follow-up that would be recommended after applying:" in output
    assert "post-migration consistency sweep" in output
    # Named from the plan, since the file does not exist yet.
    assert "`_knowledge/STATE.md`" in output
    assert not (project / "_knowledge" / "STATE.md").exists()


def test_main_prints_reference_sweep_advisory_after_applying_changes(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    project.mkdir()
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[
                Action(
                    "CREATE",
                    "_knowledge/STATE.md",
                    "current template content",
                    b"> NOTE: This is template default content. Replace before use.\n",
                )
            ],
            ok_count=0,
            ignored_count=0,
            sightings_count=1,
            sighted_paths_count=1,
            desired_count=1,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
            "--yes",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Done." in output
    assert "Recommended follow-up:" in output
    assert "post-migration consistency sweep" in output
    assert (project / "_knowledge" / "STATE.md").is_file()


def test_main_follow_up_names_created_overview(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    project.mkdir()
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[
                Action(
                    "CREATE",
                    "_knowledge/materials/OVERVIEW.md",
                    "current template content",
                    b"> NOTE: This is template default content. Replace before use.\n",
                )
            ],
            ok_count=0,
            ignored_count=0,
            sightings_count=1,
            sighted_paths_count=1,
            desired_count=1,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
            "--yes",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "_knowledge/materials/OVERVIEW.md" in output
    assert "Summary, Description, Keywords, and Can Answer" in output


def test_agent_reference_sweep_prompt_calls_out_modular_rules_when_added():
    prompt = migration.agent_reference_sweep_prompt(modular_rules_added=True)

    assert "modular agent-rules system" in prompt
    assert "_agent-rules/" in prompt
    assert "compose.py" in prompt
    assert "Do not hand-edit `AGENTS.md` or `CLAUDE.md`" in prompt
    assert "70-project.example.md" in prompt
    assert "--force" in prompt


def test_agent_reference_sweep_prompt_omits_modular_rules_note_by_default():
    prompt = migration.agent_reference_sweep_prompt()

    assert "modular agent-rules system" not in prompt
    assert "_agent-rules/" not in prompt
    assert "compose.py" not in prompt


def test_reference_sweep_advisory_announces_modular_rules_in_header():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(
        Console(color="never", stream=stream),
        modular_rules_added=True,
    )

    output = stream.getvalue()
    assert "Recommended follow-up:" in output
    assert "AGENTS.md is now generated from `_agent-rules/*.md`" in output
    assert "modular agent-rules system" in output


def test_reference_sweep_advisory_combines_followups_when_both_apply():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(
        Console(color="never", stream=stream),
        ["_knowledge/STATE.md"],
        modular_rules_added=True,
    )

    output = stream.getvalue()
    assert (
        "Ask an agent to populate the default knowledge files, "
        "note that AGENTS.md is now generated from `_agent-rules/*.md`, and "
        "sweep this workspace for stale path references."
    ) in output


def test_created_modular_rules_system_detects_compose_py_create_action():
    plan_with_compose = Plan(
        actions=[
            Action("CREATE", "_agent-rules/compose.py", "current template content", b""),
            Action("CREATE", "AGENTS.md", "current template content", b""),
        ],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=2,
        cache_status="disabled",
    )
    plan_without_compose = Plan(
        actions=[Action("CREATE", "AGENTS.md", "current template content", b"")],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=1,
        cache_status="disabled",
    )

    assert migration.created_modular_rules_system(plan_with_compose) is True
    assert migration.created_modular_rules_system(plan_without_compose) is False


def test_compose_py_replacement_is_a_refresh_not_first_install():
    plan = Plan(
        actions=[
            Action("DELETE", "_agent-rules/compose.py", "older template content"),
            Action(
                "CREATE",
                "_agent-rules/compose.py",
                "current template content",
                b"",
            ),
            Action(
                "DELETE",
                "_agent-rules/50-project-memory-core.md",
                "older template content",
            ),
            Action(
                "CREATE",
                "_agent-rules/50-project-memory-core.md",
                "current template content",
                b"",
            ),
        ],
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=2,
        cache_status="disabled",
    )

    assert migration.created_modular_rules_system(plan) is False
    assert migration.refreshed_modular_rules(plan) is True


def test_modular_template_replaces_legacy_monolithic_agents_md(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    project.mkdir()

    legacy_agents = b"# Agent Rules\n\nLegacy monolithic content from the previous template.\n"
    (project / "AGENTS.md").write_bytes(legacy_agents)

    new_agents = b"# Agent Rules\n\nThis file is generated. ...\n"
    new_claude = b"@AGENTS.md\n"
    new_compose = b"#!/usr/bin/env python3\n# composer stub\n"
    new_fragment = b"## Project Memory Core Rules\n\nstub content.\n"
    new_gitignore = b"__pycache__/\n.agents-md.hash\n"

    desired = {
        "AGENTS.md": new_agents,
        "CLAUDE.md": new_claude,
        "_agent-rules/.gitignore": new_gitignore,
        "_agent-rules/compose.py": new_compose,
        "_agent-rules/50-project-memory-core.md": new_fragment,
    }
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    sightings = {(path, h) for path, h in desired_hashes.items()}
    sightings.add(("AGENTS.md", migration.normalized_hash(legacy_agents)))
    paths_seen = {"AGENTS.md"} | set(desired)

    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings=sightings,
        paths_seen=paths_seen,
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    delete_paths = {a.path for a in plan.actions if a.kind == "DELETE"}
    create_paths = {a.path for a in plan.actions if a.kind == "CREATE"}
    assert "AGENTS.md" in delete_paths
    assert {
        "AGENTS.md",
        "CLAUDE.md",
        "_agent-rules/.gitignore",
        "_agent-rules/compose.py",
        "_agent-rules/50-project-memory-core.md",
    } <= create_paths
    assert migration.created_modular_rules_system(plan) is True

    migration.apply_plan(plan, project, Console(color="never", stream=io.StringIO()))

    assert (project / "AGENTS.md").read_bytes() == new_agents
    assert (project / "CLAUDE.md").read_bytes() == new_claude
    assert (project / "_agent-rules" / "compose.py").read_bytes() == new_compose
    assert (project / "_agent-rules" / "50-project-memory-core.md").read_bytes() == new_fragment
    assert (project / "_agent-rules" / ".gitignore").read_bytes() == new_gitignore


def test_modular_rules_already_present_does_not_trigger_added_followup(
    tmp_path,
    monkeypatch,
):
    project = tmp_path / "project"
    (project / "_agent-rules").mkdir(parents=True)

    new_compose = b"#!/usr/bin/env python3\n# composer stub\n"
    (project / "_agent-rules" / "compose.py").write_bytes(new_compose)

    desired = {"_agent-rules/compose.py": new_compose}
    desired_hashes = {
        path: migration.normalized_hash(content) for path, content in desired.items()
    }
    sightings = {(path, h) for path, h in desired_hashes.items()}
    paths_seen = set(desired)

    analysis = migration.TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings=sightings,
        paths_seen=paths_seen,
    )

    def fake_load_template_analysis(*args, **kwargs):
        return analysis, "test"

    monkeypatch.setattr(migration, "load_template_analysis", fake_load_template_analysis)

    plan = migration.build_plan(
        tmp_path / "template",
        project,
        force=False,
        use_cache=False,
        cache_dir=tmp_path / "cache",
        allow_temp_fallback=False,
    )

    assert migration.created_modular_rules_system(plan) is False


def test_main_follow_up_announces_modular_rules_when_compose_py_created(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    project.mkdir()
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[
                Action(
                    "CREATE",
                    "_agent-rules/compose.py",
                    "current template content",
                    b"",
                ),
                Action("CREATE", "AGENTS.md", "current template content", b""),
            ],
            ok_count=0,
            ignored_count=0,
            sightings_count=2,
            sighted_paths_count=2,
            desired_count=2,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
            "--yes",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Recommended follow-up:" in output
    assert "AGENTS.md is now generated from `_agent-rules/*.md`" in output
    assert "modular agent-rules system" in output


# ---------------------------------------------------------------------------
# STATE.md entry-point split (Hot List + Where To Look)
#
# The migrator detects and reports; it must never restructure a populated
# STATE.md itself. The prompt it emits has to leave "change nothing" on the
# table, because an unrequested rewrite of the most-read file in a project is
# the failure this follow-up exists to avoid.
# ---------------------------------------------------------------------------


LEGACY_STATE_MD = (
    "# Foo -- State\n"
    "\n"
    "## Hot List\n"
    "\n"
    "* Live thing\n"
    "* Design notes live in `materials/design.md`\n"
)


def _write_state(project: Path, text: str) -> Path:
    path = project / "_knowledge" / "STATE.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_state_needs_split_for_populated_state_without_map(tmp_path):
    _write_state(tmp_path, LEGACY_STATE_MD)
    assert migration.state_needs_entry_point_split(tmp_path) is True


def test_state_does_not_need_split_when_map_section_present(tmp_path):
    _write_state(
        tmp_path,
        LEGACY_STATE_MD + "\n## Where To Look\n\n* Design: `materials/design.md`\n",
    )
    assert migration.state_needs_entry_point_split(tmp_path) is False


def test_map_heading_with_freshness_marker_counts_as_present(tmp_path):
    _write_state(
        tmp_path,
        LEGACY_STATE_MD + "\n## Where To Look (updated 2026-08-11)\n\n* Design\n",
    )
    assert migration.state_needs_entry_point_split(tmp_path) is False


def test_unbootstrapped_state_does_not_need_split(tmp_path):
    """The template default already carries the current shape."""
    _write_state(
        tmp_path,
        "> NOTE: This is template default content. Replace before use.\n"
        "\n"
        "# <Project Name> -- Project State\n"
        "\n"
        "## Hot List\n",
    )
    assert migration.state_needs_entry_point_split(tmp_path) is False


def test_missing_state_does_not_need_split(tmp_path):
    assert migration.state_needs_entry_point_split(tmp_path) is False


def test_sweep_prompt_omits_the_split_note_by_default():
    prompt = migration.agent_reference_sweep_prompt()
    assert "Where To Look" not in prompt


def test_sweep_prompt_explains_the_split_and_permits_no_change():
    prompt = migration.agent_reference_sweep_prompt(state_needs_split=True)
    assert "## Where To Look" in prompt
    assert "Do not restructure it silently" in prompt
    assert "request and authorization" in prompt
    assert "perform it in the same turn without stopping for another approval" in prompt
    assert "change nothing" in prompt
    assert "not malformed" in prompt


def test_advisory_header_mentions_the_split():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(
        Console(color="never", stream=stream),
        state_needs_split=True,
    )

    output = stream.getvalue()
    assert "splitting the STATE.md entry point" in output
    assert "## Where To Look" in output


def test_main_prints_split_follow_up_for_an_otherwise_settled_project(
    tmp_path,
    capsys,
    monkeypatch,
):
    """The important case: a project that needs no file migration at all.

    Before the split was introduced, a no-op plan printed nothing, so a
    settled adopter would never learn the shape had changed.
    """
    project = tmp_path / "project"
    template = tmp_path / "template"
    _write_state(project, LEGACY_STATE_MD)
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[],
            ok_count=5,
            ignored_count=34,
            sightings_count=59,
            sighted_paths_count=26,
            desired_count=5,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "No applicable changes." in output
    assert "Recommended follow-up:" in output
    assert "splitting the STATE.md entry point" in output


def test_main_leaves_a_migrated_state_untouched_and_unmentioned(
    tmp_path,
    capsys,
    monkeypatch,
):
    project = tmp_path / "project"
    template = tmp_path / "template"
    state = _write_state(
        project,
        LEGACY_STATE_MD + "\n## Where To Look\n\n* Design: `materials/design.md`\n",
    )
    before = state.read_text(encoding="utf-8")
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return Plan(
            actions=[],
            ok_count=5,
            ignored_count=34,
            sightings_count=59,
            sighted_paths_count=26,
            desired_count=5,
            cache_status="disabled",
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Recommended follow-up:" not in output
    assert state.read_text(encoding="utf-8") == before


def _plan(actions):
    return Plan(
        actions=list(actions),
        ok_count=0,
        ignored_count=0,
        sightings_count=0,
        sighted_paths_count=0,
        desired_count=len(actions),
        cache_status="disabled",
    )


def test_refreshed_modular_rules_detects_a_fragment_refresh():
    refresh = _plan(
        [
            Action("DELETE", "_agent-rules/50-project-memory-core.md", "older template content"),
            Action(
                "CREATE",
                "_agent-rules/50-project-memory-core.md",
                "current template content",
                b"",
            ),
        ]
    )

    assert migration.refreshed_modular_rules(refresh) is True


def test_refreshed_modular_rules_is_false_when_the_system_was_just_created():
    """First adoption already gets the introduction note; two notes would nag."""
    introduction = _plan(
        [
            Action("CREATE", "_agent-rules/compose.py", "current template content", b""),
            Action(
                "CREATE",
                "_agent-rules/50-project-memory-core.md",
                "current template content",
                b"",
            ),
        ]
    )

    assert migration.refreshed_modular_rules(introduction) is False


def test_refreshed_modular_rules_ignores_changes_outside_agent_rules():
    unrelated = _plan(
        [Action("CREATE", "_knowledge/materials/OVERVIEW.md", "current template content", b"")]
    )

    assert migration.refreshed_modular_rules(unrelated) is False


def test_refreshed_modular_rules_ignores_non_compositional_metadata():
    metadata_only = _plan(
        [Action("CREATE", "_agent-rules/.gitignore", "current template content", b"")]
    )

    assert migration.refreshed_modular_rules(metadata_only) is False


def test_sweep_prompt_omits_the_recompose_note_by_default():
    prompt = migration.agent_reference_sweep_prompt()

    assert "compose.py" not in prompt


def test_sweep_prompt_asks_for_a_recompose_after_a_fragment_refresh():
    prompt = migration.agent_reference_sweep_prompt(modular_rules_refreshed=True)

    assert "python _agent-rules/compose.py" in prompt
    assert "this project reads the old rules" in prompt
    # The composer's refusal is a signal, not an obstacle to bulldoze.
    assert "do not pass `--force` blind" in prompt


def test_advisory_header_mentions_the_recompose():
    stream = io.StringIO()
    console = migration.Console(color="never", stream=stream, error_stream=stream)

    migration.print_agent_reference_sweep_advisory(console, modular_rules_refreshed=True)

    assert "regenerate AGENTS.md from the refreshed rule fragments" in stream.getvalue()


def test_main_asks_for_a_recompose_after_refreshing_a_fragment(
    tmp_path,
    capsys,
    monkeypatch,
):
    """The gap this closes: refreshed fragments, stale generated AGENTS.md.

    A project carrying its own fragment has a composed `AGENTS.md` that matches
    no template sighting, so it stays REVIEW while the fragment underneath it is
    replaced. Without this note the project keeps running the old rules.
    """
    project = tmp_path / "project"
    template = tmp_path / "template"
    fragment = project / "_agent-rules" / "50-project-memory-core.md"
    fragment.parent.mkdir(parents=True)
    fragment.write_bytes(b"## Project Memory Core Rules\n\nold content.\n")
    (project / "_agent-rules" / "70-project.md").write_bytes(b"## Local\n\nkept.\n")
    compose_script = project / "_agent-rules" / "compose.py"
    compose_script.write_bytes(b"#!/usr/bin/env python3\n# old composer\n")
    template.mkdir()

    def fake_require_template_repo(path):
        assert path == template.resolve()

    def fake_build_plan(*args, **kwargs):
        return _plan(
            [
                Action(
                    "DELETE",
                    "_agent-rules/50-project-memory-core.md",
                    "recognized older template content; will refresh from template",
                    expected_hash=migration.normalized_hash(fragment.read_bytes()),
                    expected_raw_hash=migration.raw_hash(fragment.read_bytes()),
                ),
                Action(
                    "CREATE",
                    "_agent-rules/50-project-memory-core.md",
                    "current template content",
                    b"## Project Memory Core Rules\n\nnew content.\n",
                ),
                Action(
                    "DELETE",
                    "_agent-rules/compose.py",
                    "recognized older template content; will refresh from template",
                    expected_hash=migration.normalized_hash(
                        compose_script.read_bytes()
                    ),
                    expected_raw_hash=migration.raw_hash(
                        compose_script.read_bytes()
                    ),
                ),
                Action(
                    "CREATE",
                    "_agent-rules/compose.py",
                    "current template content",
                    b"#!/usr/bin/env python3\n# new composer\n",
                ),
                Action(
                    "CREATE",
                    "_agent-rules/TEMPLATE_REVISION",
                    "current template content",
                    b"202608250002\n",
                ),
                Action(
                    "REVIEW",
                    "AGENTS.md",
                    "template-owned path with project modifications",
                ),
            ]
        )

    monkeypatch.setattr(migration, "require_template_repo", fake_require_template_repo)
    monkeypatch.setattr(migration, "build_plan", fake_build_plan)

    result = migration.main(
        [
            "--template",
            str(template),
            "--project",
            str(project),
            "--color",
            "never",
            "--yes",
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "regenerate AGENTS.md from the refreshed rule fragments" in output
    assert "python _agent-rules/compose.py" in output
    assert "introduced the modular agent-rules system" not in output
    assert (project / "_agent-rules" / "70-project.md").is_file()
    assert compose_script.read_bytes() == b"#!/usr/bin/env python3\n# new composer\n"
    assert (
        project / "_agent-rules" / "TEMPLATE_REVISION"
    ).read_bytes() == b"202608250002\n"
