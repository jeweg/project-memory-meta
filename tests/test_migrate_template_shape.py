from __future__ import annotations

import importlib.util
import io
import os
import stat
import sys
from pathlib import Path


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
    assert "freshness markers" in prompt
    assert "ambiguous matches" in prompt


def test_agent_reference_sweep_prompt_calls_out_created_overview():
    prompt = migration.agent_reference_sweep_prompt(
        ["_knowledge/materials/OVERVIEW.md"]
    )

    assert "_knowledge/materials/OVERVIEW.md" in prompt
    assert "created these pre-shipped knowledge files" in prompt
    assert "template default banner" in prompt
    assert "do not leave it as generic template text" in prompt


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


def test_reference_sweep_advisory_prints_prompt():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(Console(color="never", stream=stream))

    output = stream.getvalue()
    assert "Recommended follow-up:" in output
    assert "Use this prompt: =====================>" in output
    assert "<===================== end prompt" in output
    assert "post-migration consistency sweep" in output


def test_reference_sweep_advisory_mentions_created_overview():
    stream = io.StringIO()

    migration.print_agent_reference_sweep_advisory(
        Console(color="never", stream=stream),
        ["_knowledge/materials/OVERVIEW.md"],
    )

    output = stream.getvalue()
    assert "populate the created default knowledge files" in output
    assert "_knowledge/materials/OVERVIEW.md" in output
    assert "do not leave it as generic template text" in output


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
    project.mkdir()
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


def test_main_does_not_print_reference_sweep_advisory_for_dry_run(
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
            actions=[Action("CREATE", "_knowledge/STATE.md", "current template content", b"")],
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
    assert "Recommended follow-up:" not in output
    assert "post-migration consistency sweep" not in output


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
            actions=[Action("CREATE", "_knowledge/STATE.md", "current template content", b"")],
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
                    b"",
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
    assert "do not leave it as generic template text" in output
