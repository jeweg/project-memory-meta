#!/usr/bin/env python3
"""Migrate template-owned Project Memory files safely.

The migration model is intentionally small:

* derive historical template ownership from `(path, normalized-content-hash)`
  sightings in the template git history;
* supplement git history with small hard-coded pre-git template sightings and
  legacy knowledge-layer paths whose project content should be moved into the
  current `_knowledge/` shape;
* derive the desired output from the template HEAD tree, minus setup-only
  opt-outs;
* classify each project file independently.

Customized files at template-owned paths become REVIEW by default. Passing
`--force` makes REVIEW files eligible for replacement or deletion, but the tool
never acts on paths the template has never owned.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Dict, Iterable, List, Optional, Sequence, Set, TextIO, Tuple


COLOR_CHOICES = ("auto", "always", "never")

RESET = "\033[0m"
STYLES = {
    "heading": "\033[36m",
    "label": "\033[1m",
    "path": "\033[37m",
    "success": "\033[32m",
    "warning": "\033[33m",
    "error": "\033[31m",
    "command": "\033[36m",
    "dim": "\033[2m",
    "create": "\033[32m",
    "move": "\033[36m",
    "delete": "\033[31m",
    "review": "\033[33m",
    "cleanup": "\033[36m",
    "reference": "\033[35m",
}

ACTION_STYLES = {
    "CREATE": "create",
    "MOVE": "move",
    "DELETE": "delete",
    "REPLACE": "move",
    "REVIEW": "review",
    "WARN": "warning",
    "CONFLICT": "error",
    "CLEANUP": "cleanup",
    "OK": "success",
    "IGNORE": "dim",
}


def _stream_is_tty(stream: TextIO) -> bool:
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def _env_forces_color() -> bool:
    value = os.environ.get("CLICOLOR_FORCE")
    return value not in (None, "", "0")


def _env_disables_color() -> bool:
    return "NO_COLOR" in os.environ or os.environ.get("CLICOLOR") == "0"


def _term_is_dumb() -> bool:
    return os.environ.get("TERM", "").lower() == "dumb"


def should_use_color(
    mode: str,
    stream: TextIO,
    *,
    windows_ansi_enabled: bool = True,
) -> bool:
    if mode == "always":
        return True
    if mode == "never":
        return False
    if _env_disables_color():
        return False
    if _env_forces_color():
        return True
    if _term_is_dumb():
        return False
    if os.name == "nt" and not windows_ansi_enabled:
        return False
    return _stream_is_tty(stream)


def enable_windows_ansi() -> bool:
    if os.name != "nt":
        return True
    try:
        from colorama import just_fix_windows_console
    except ImportError:
        return False
    just_fix_windows_console()
    return True


@dataclass
class Console:
    color: str = "auto"
    stream: TextIO | None = None
    error_stream: TextIO | None = None

    def __post_init__(self) -> None:
        if self.color not in COLOR_CHOICES:
            choices = ", ".join(COLOR_CHOICES)
            raise ValueError(f"color must be one of: {choices}")
        if self.stream is None:
            self.stream = sys.stdout
        if self.error_stream is None:
            self.error_stream = sys.stderr

        windows_ansi_enabled = True
        if self.color != "never":
            windows_ansi_enabled = enable_windows_ansi()
        self.enabled = should_use_color(
            self.color,
            self.stream,
            windows_ansi_enabled=windows_ansi_enabled,
        )
        self.error_enabled = should_use_color(
            self.color,
            self.error_stream,
            windows_ansi_enabled=windows_ansi_enabled,
        )

    def style(self, text: str, name: str, *, error: bool = False) -> str:
        enabled = self.error_enabled if error else self.enabled
        style = STYLES.get(name, "")
        if not enabled or not style:
            return text
        return f"{style}{text}{RESET}"

    def write(self, text: str = "") -> None:
        print(text, file=self.stream)

    def write_error(self, text: str = "") -> None:
        print(text, file=self.error_stream)

    def heading(self, text: str) -> None:
        self.write(self.style(text, "heading"))

    def label(self, label: str, value: str) -> None:
        self.write(f"{self.style(label, 'label')}: {value}")

    def info(self, text: str) -> None:
        prefix = self.style("INFO", "heading")
        self.write(f"{prefix} {text}")

    def success(self, text: str) -> None:
        prefix = self.style("OK", "success")
        self.write(f"{prefix} {text}")

    def warning(self, text: str) -> None:
        prefix = self.style("WARNING", "warning", error=True)
        self.write_error(f"{prefix} {text}")

    def error(self, text: str) -> None:
        prefix = self.style("ERROR", "error", error=True)
        self.write_error(f"{prefix} {text}")

    def path(self, text: str) -> str:
        return self.style(text, "path")

    def action(self, kind: str) -> str:
        return self.style(f"[{kind:<8}]", ACTION_STYLES.get(kind, "label"))

    def command(self, text: str) -> str:
        return self.style(text, "command")


ROOT_SETUP_DOCS = {"INSTRUCTIONS.md", "README.md", "README.txt"}
# Subset of ROOT_SETUP_DOCS where a customized file is almost always the
# project's own document, not stale template residue: every project that
# isn't freshly bootstrapped has its own README. Customized files at these
# paths stay ignored even under --force.
PROJECT_OWNED_OPT_OUT_DOCS = {"README.md", "README.txt"}
# Root repo policy files are naturally project-owned once present. If the
# current template no longer ships them, leave existing copies alone instead
# of treating a historical template sighting as deletion authority.
PROJECT_OWNED_ROOT_POLICY_FILES = {".editorconfig", ".gitattributes", ".gitignore"}
OPT_OUT_PREFIXES = ("_template-docs/",)
SKIP_DIR_NAMES = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".venv",
    "__pycache__",
    "node_modules",
}
CACHE_SCHEMA_VERSION = 4
PROMPT_BLOCK_MARKER = "=" * 21
TEMPLATE_DEFAULT_SENTINEL = "template default content"
STATE_PATH = "_knowledge/STATE.md"
MATERIALS_OVERVIEW_PATH = "_knowledge/materials/OVERVIEW.md"
BANNERED_BOOTSTRAP_KNOWLEDGE_FILES = (
    STATE_PATH,
    MATERIALS_OVERVIEW_PATH,
)
# Template-shipped placeholders that the project is expected to populate.
# A divergent copy at one of these paths is the project's own content, not
# stale template residue, so it stays ignored even under --force. An existing
# OVERVIEW.md is replaceable only while it still carries the recognized
# bootstrap sentinel. The template still ships current content at these paths,
# so a brand-new project gets the placeholder via the usual CREATE path.
PRE_SHIPPED_KNOWLEDGE_FILES = {
    STATE_PATH,
    "_knowledge/materials/INDEX.md",
    MATERIALS_OVERVIEW_PATH,
}
# `STATE.md`'s entry point was split into a priority section and a routing
# section. A populated `STATE.md` without the routing section predates the
# split. The migrator only reports this; restructuring a project's own
# `STATE.md` is never a mechanical edit, so it stays an agent task.
#
# Unlike `check.py`, no bullet-count threshold applies here. `check.py` runs
# continuously and needs a threshold to avoid nagging; the migrator runs once
# per template upgrade, and reporting a shape change is its whole job.
STATE_MAP_HEADING = "where to look"
PRE_GIT_TEMPLATE_HASHES = {
    ".cursor/rules/follow-agents-md.mdc": (
        "beb528e961557fae7126bc70b05c37affaf48cce1e569a9c5284d5ce144032b7"
    ),
    "INSTRUCTIONS.md": (
        "d6f68ecb07ee570d6c329c36906c745627a4f15d6a4d96955b1ba344e8ce7b1d"
    ),
}
LEGACY_RELOCATIONS = (
    ("STATE.md", "_knowledge/STATE.md"),
    ("IDENTITY.md", "_knowledge/IDENTITY.md"),
    ("VISION.md", "_knowledge/VISION.md"),
    ("_working/", "_knowledge/materials/"),
    ("_archive/", "_knowledge/archive/"),
    ("_attic/", "_knowledge/archive/"),
    ("_agents/STATE.md", "_knowledge/STATE.md"),
    ("_agents/IDENTITY.md", "_knowledge/IDENTITY.md"),
    ("_agents/VISION.md", "_knowledge/VISION.md"),
    ("_agents/working/", "_knowledge/materials/"),
    ("_agents/archive/", "_knowledge/archive/"),
    ("_agents/attic/", "_knowledge/archive/"),
)
STALE_EMPTY_DIRS = (
    ".cursor/rules",
    ".cursor",
    "_agents/attic",
    "_agents/archive",
    "_agents/working",
    "_agents",
    "_archive",
    "_attic",
    "_knowledge/attic",
    "_template-docs",
    "_working",
)


@dataclass(frozen=True)
class Action:
    kind: str
    path: str
    note: str
    content: Optional[bytes] = None
    target: Optional[str] = None
    expected_hash: Optional[str] = None
    expected_raw_hash: Optional[str] = None


@dataclass
class TemplateAnalysis:
    desired: Dict[str, bytes]
    desired_hashes: Dict[str, str]
    sightings: Set[Tuple[str, str]]
    paths_seen: Set[str]


@dataclass
class Plan:
    actions: List[Action]
    ok_count: int
    ignored_count: int
    sightings_count: int
    sighted_paths_count: int
    desired_count: int
    cache_status: str


class UsageError(Exception):
    pass


def run_git(
    args: Sequence[str],
    cwd: Path,
    *,
    text: bool = True,
    check: bool = False,
) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            text=text,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise UsageError("git is required on PATH") from exc

    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise UsageError(f"git {' '.join(args)} failed in {cwd}: {detail}")
    return proc


def require_git() -> None:
    run_git(["--version"], Path.cwd(), check=True)


def git_root(path: Path) -> Path:
    proc = run_git(["rev-parse", "--show-toplevel"], path, check=True)
    return Path(proc.stdout.strip()).resolve()


def is_git_work_tree(path: Path) -> bool:
    proc = run_git(["rev-parse", "--is-inside-work-tree"], path)
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def git_path_exists(repo: Path, rev: str, rel: str) -> bool:
    proc = run_git(["cat-file", "-e", f"{rev}:{rel}"], repo)
    return proc.returncode == 0


def require_template_repo(template: Path) -> None:
    if not template.is_dir():
        raise UsageError(f"template path is not a directory: {template}")

    require_git()
    if not is_git_work_tree(template):
        raise UsageError(
            "Migration analysis needs a local git checkout of the template at "
            f"{template}. Clone the template repo and pass that checkout path."
        )

    root = git_root(template)
    if root != template.resolve():
        raise UsageError(
            f"--template must point at the template git checkout root. "
            f"Got {template}; git root is {root}."
        )
    if not git_path_exists(template, "HEAD", "AGENTS.md"):
        raise UsageError(f"template HEAD is missing AGENTS.md: {template}")
    if not git_path_exists(template, "HEAD", "_knowledge"):
        raise UsageError(f"template HEAD is missing _knowledge/: {template}")


def normalize_newlines(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def normalized_hash(data: bytes) -> str:
    return hashlib.sha256(normalize_newlines(data)).hexdigest()


def raw_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_tree_paths(repo: Path, rev: str) -> List[str]:
    proc = run_git(["ls-tree", "-r", "-z", "--name-only", rev], repo, text=False, check=True)
    raw_paths = [p for p in proc.stdout.split(b"\0") if p]
    return sorted(p.decode("utf-8", errors="surrogateescape") for p in raw_paths)


def git_blob(repo: Path, rev: str, rel: str) -> bytes:
    proc = run_git(["show", f"{rev}:{rel}"], repo, text=False, check=True)
    return proc.stdout


def git_commits(repo: Path) -> List[str]:
    proc = run_git(["rev-list", "--reverse", "HEAD"], repo, check=True)
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def template_head_commit(template: Path) -> str:
    proc = run_git(["rev-parse", "HEAD"], template, check=True)
    return proc.stdout.strip()


def is_opt_out(rel: str) -> bool:
    if rel in ROOT_SETUP_DOCS:
        return True
    return any(rel.startswith(prefix) for prefix in OPT_OUT_PREFIXES)


def legacy_target_for(rel: str) -> Optional[str]:
    for old, new in LEGACY_RELOCATIONS:
        if old.endswith("/"):
            if rel.startswith(old) and rel != old:
                return f"{new}{rel[len(old):]}"
        elif rel == old:
            return new
    return None


def load_desired(template: Path) -> Tuple[Dict[str, bytes], Dict[str, str]]:
    desired: Dict[str, bytes] = {}
    desired_hashes: Dict[str, str] = {}

    for rel in git_tree_paths(template, "HEAD"):
        if is_opt_out(rel):
            continue
        data = git_blob(template, "HEAD", rel)
        desired[rel] = data
        desired_hashes[rel] = normalized_hash(data)

    return desired, desired_hashes


def load_sightings(template: Path) -> Tuple[Set[Tuple[str, str]], Set[str]]:
    sightings: Set[Tuple[str, str]] = set()
    paths_seen: Set[str] = set()

    for commit in git_commits(template):
        for rel in git_tree_paths(template, commit):
            data = git_blob(template, commit, rel)
            sightings.add((rel, normalized_hash(data)))
            paths_seen.add(rel)

    for rel, content_hash in PRE_GIT_TEMPLATE_HASHES.items():
        sightings.add((rel, content_hash))
        paths_seen.add(rel)

    return sightings, paths_seen


def default_cache_dir() -> Path:
    override = os.environ.get("PROJECT_MEMORY_MIGRATE_CACHE_DIR")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "project-memory-meta" / "template-cache"

    xdg_cache_home = os.environ.get("XDG_CACHE_HOME")
    if xdg_cache_home:
        return Path(xdg_cache_home) / "project-memory-meta" / "template-cache"

    return Path.home() / ".cache" / "project-memory-meta" / "template-cache"


def temp_cache_dir() -> Path:
    uid = getattr(os, "getuid", lambda: None)()
    if uid is None:
        root_name = "project-memory-meta"
    else:
        root_name = f"project-memory-meta-{uid}"
    return Path(tempfile.gettempdir()) / root_name / "template-cache"


def cache_file_for(cache_dir: Path, head_commit: str) -> Path:
    return cache_dir / f"template-analysis-v{CACHE_SCHEMA_VERSION}-{head_commit}.json"


def is_cache_path(value: object) -> bool:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or "\0" in value
        or ":" in value
    ):
        return False
    path = PurePosixPath(value)
    return (
        not path.is_absolute()
        and value == path.as_posix()
        and all(part not in {"", ".", ".."} for part in path.parts)
    )


def is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def read_cached_analysis(cache_path: Path, head_commit: str) -> Optional[TemplateAnalysis]:
    if not cache_path.is_file():
        return None

    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return None
    if payload.get("schema_version") != CACHE_SCHEMA_VERSION:
        return None
    if payload.get("head_commit") != head_commit:
        return None

    desired_payload = payload.get("desired")
    desired_hashes_payload = payload.get("desired_hashes")
    sightings_payload = payload.get("sightings")
    paths_seen_payload = payload.get("paths_seen")
    if not isinstance(desired_payload, dict) or not isinstance(desired_hashes_payload, dict):
        return None
    if not isinstance(sightings_payload, list) or not isinstance(paths_seen_payload, list):
        return None

    desired: Dict[str, bytes] = {}
    for rel, encoded in desired_payload.items():
        if not is_cache_path(rel) or not isinstance(encoded, str):
            return None
        try:
            desired[rel] = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError, TypeError):
            return None

    desired_hashes: Dict[str, str] = {}
    for rel, content_hash in desired_hashes_payload.items():
        if not is_cache_path(rel) or not is_sha256(content_hash):
            return None
        desired_hashes[rel] = content_hash
    if desired.keys() != desired_hashes.keys():
        return None
    if any(normalized_hash(data) != desired_hashes[rel] for rel, data in desired.items()):
        return None

    sightings: Set[Tuple[str, str]] = set()
    for item in sightings_payload:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not is_cache_path(item[0])
            or not is_sha256(item[1])
        ):
            return None
        sightings.add((item[0], item[1]))

    if not all(is_cache_path(rel) for rel in paths_seen_payload):
        return None
    paths_seen = set(paths_seen_payload)
    if len(paths_seen) != len(paths_seen_payload):
        return None

    return TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings=sightings,
        paths_seen=paths_seen,
    )


def write_cached_analysis(cache_path: Path, head_commit: str, analysis: TemplateAnalysis) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "head_commit": head_commit,
        "desired": {
            rel: base64.b64encode(data).decode("ascii")
            for rel, data in sorted(analysis.desired.items())
        },
        "desired_hashes": dict(sorted(analysis.desired_hashes.items())),
        "sightings": [list(item) for item in sorted(analysis.sightings)],
        "paths_seen": sorted(analysis.paths_seen),
    }
    tmp_path = cache_path.with_name(f"{cache_path.name}.{os.getpid()}.tmp")
    try:
        tmp_path.write_text(
            json.dumps(payload, separators=(",", ":"), sort_keys=True),
            encoding="utf-8",
        )
        tmp_path.replace(cache_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def compute_template_analysis(template: Path) -> TemplateAnalysis:
    desired, desired_hashes = load_desired(template)
    sightings, paths_seen = load_sightings(template)
    return TemplateAnalysis(
        desired=desired,
        desired_hashes=desired_hashes,
        sightings=sightings,
        paths_seen=paths_seen,
    )


def load_template_analysis(
    template: Path,
    *,
    use_cache: bool,
    cache_dir: Path,
    allow_temp_fallback: bool,
) -> Tuple[TemplateAnalysis, str]:
    head_commit = template_head_commit(template)
    cache_path = cache_file_for(cache_dir, head_commit)
    fallback_path = cache_file_for(temp_cache_dir(), head_commit)

    if use_cache:
        try:
            cached = read_cached_analysis(cache_path, head_commit)
        except Exception as exc:
            cached = None
            cache_read_status = f"cache read failed; rebuilt ({exc})"
        else:
            cache_read_status = "cache miss"

        if cached is not None:
            return cached, f"hit {cache_path}"

        if allow_temp_fallback:
            try:
                cached = read_cached_analysis(fallback_path, head_commit)
            except Exception as exc:
                cache_read_status = f"{cache_read_status}; temp fallback read failed ({exc})"
            else:
                if cached is not None:
                    return cached, f"hit temp fallback {fallback_path}"
    else:
        cache_read_status = "disabled"

    analysis = compute_template_analysis(template)

    if use_cache:
        try:
            write_cached_analysis(cache_path, head_commit, analysis)
        except Exception as exc:
            if allow_temp_fallback:
                try:
                    write_cached_analysis(fallback_path, head_commit, analysis)
                except Exception as fallback_exc:
                    return (
                        analysis,
                        f"{cache_read_status}; write failed ({exc}); "
                        f"temp fallback write failed ({fallback_exc})",
                    )
                return (
                    analysis,
                    f"{cache_read_status}; primary write failed ({exc}); "
                    f"wrote temp fallback {fallback_path}",
                )
            return analysis, f"{cache_read_status}; write failed ({exc})"
        return analysis, f"{cache_read_status}; wrote {cache_path}"

    return analysis, cache_read_status


def rel_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def iter_project_files(project: Path) -> Iterable[Tuple[str, Path]]:
    for path in sorted(project.rglob("*")):
        rel_parts = path.relative_to(project).parts
        if any(part in SKIP_DIR_NAMES for part in rel_parts):
            continue
        if path.is_file():
            yield rel_posix(path, project), path


def parent_rels(rel: str) -> List[str]:
    pure = PurePosixPath(rel)
    parents = []
    for parent in pure.parents:
        if str(parent) == ".":
            break
        parents.append(parent.as_posix())
    return parents


def case_key(rel: str) -> str:
    return rel.casefold()


def is_link_or_junction(path: Path) -> bool:
    is_junction = getattr(path, "is_junction", lambda: False)
    return path.is_symlink() or is_junction()


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def existing_path_keys(paths: Iterable[str]) -> Dict[str, List[str]]:
    result: Dict[str, List[str]] = {}
    for rel in paths:
        result.setdefault(case_key(rel), []).append(rel)
    return result


def case_collision(
    rel: str,
    existing_by_key: Dict[str, List[str]],
    deleted_paths: Set[str],
) -> Optional[str]:
    collisions = [
        existing
        for existing in existing_by_key.get(case_key(rel), [])
        if existing != rel and existing not in deleted_paths
    ]
    if collisions:
        return collisions[0]
    return None


def path_safety_issue(project: Path, rel: str, deleted_paths: Set[str]) -> Optional[str]:
    root = project.resolve()
    target = project / Path(rel)

    for parent in reversed(parent_rels(rel)):
        parent_path = project / Path(parent)
        if parent_path.exists():
            if parent in deleted_paths and parent_path.is_file():
                return (
                    f"parent path {parent} is a file scheduled for deletion; "
                    "file-to-directory transitions are not applied atomically"
                )
            if parent in deleted_paths:
                continue
            if is_link_or_junction(parent_path):
                return f"parent path {parent} is a symlink or junction"
            if parent_path.is_file():
                return f"parent path {parent} is a file"

    if target.exists() and is_link_or_junction(target):
        return f"{rel} is a symlink or junction"

    resolved_target = target.resolve(strict=False)
    if not is_relative_to(resolved_target, root):
        return f"{rel} resolves outside the project root"

    return None


def create_is_blocked(
    project: Path,
    rel: str,
    deleted_paths: Set[str],
    existing_by_key: Dict[str, List[str]],
) -> Optional[str]:
    collision = case_collision(rel, existing_by_key, deleted_paths)
    if collision is not None:
        return f"{rel} differs only by case from existing path {collision}"

    safety_issue = path_safety_issue(project, rel, deleted_paths)
    if safety_issue is not None:
        return safety_issue

    target = project / Path(rel)
    if target.exists() and not target.is_file() and rel not in deleted_paths:
        return f"{rel} exists and is not a file"
    return None


def add_delete(
    actions: List[Action],
    deleted_paths: Set[str],
    rel: str,
    note: str,
    expected_hash: str,
    expected_raw_hash: str,
) -> None:
    actions.append(
        Action(
            "DELETE",
            rel,
            note,
            expected_hash=expected_hash,
            expected_raw_hash=expected_raw_hash,
        )
    )
    deleted_paths.add(rel)


def add_move(
    actions: List[Action],
    deleted_paths: Set[str],
    rel: str,
    target: str,
    content: bytes,
    note: str,
    expected_hash: str,
    expected_raw_hash: str,
) -> None:
    actions.append(
        Action(
            "MOVE",
            rel,
            note,
            content,
            target,
            expected_hash,
            expected_raw_hash,
        )
    )
    deleted_paths.add(rel)


def cleanup_dirs_for(deleted_paths: Set[str]) -> List[str]:
    dirs: Set[str] = set(STALE_EMPTY_DIRS)
    for rel in deleted_paths:
        dirs.update(parent_rels(rel))
    return sorted(dirs, key=lambda value: (-value.count("/"), value))


def build_plan(
    template: Path,
    project: Path,
    force: bool,
    *,
    use_cache: bool,
    cache_dir: Path,
    allow_temp_fallback: bool,
) -> Plan:
    analysis, cache_status = load_template_analysis(
        template,
        use_cache=use_cache,
        cache_dir=cache_dir,
        allow_temp_fallback=allow_temp_fallback,
    )
    desired = analysis.desired
    desired_hashes = analysis.desired_hashes
    sightings = analysis.sightings
    paths_seen = analysis.paths_seen

    actions: List[Action] = []
    project_files = list(iter_project_files(project))
    existing_paths: Set[str] = {rel for rel, _path in project_files}
    existing_by_key = existing_path_keys(existing_paths)
    deleted_paths: Set[str] = set()
    reserved_targets: Set[str] = set()
    ok_count = 0
    ignored_count = 0

    for rel, path in project_files:
        file_content = path.read_bytes()
        file_hash = normalized_hash(file_content)
        file_raw_hash = raw_hash(file_content)

        if rel == MATERIALS_OVERVIEW_PATH and rel in desired:
            if file_hash == desired_hashes[rel]:
                ok_count += 1
            elif has_template_default_banner(file_content):
                add_delete(
                    actions,
                    deleted_paths,
                    rel,
                    "recognized bootstrap sentinel; will refresh from template",
                    file_hash,
                    file_raw_hash,
                )
            else:
                ignored_count += 1
            continue

        if rel in PROJECT_OWNED_ROOT_POLICY_FILES and rel not in desired:
            ignored_count += 1
            continue

        if (rel, file_hash) in sightings:
            if rel in desired:
                if file_hash == desired_hashes[rel]:
                    ok_count += 1
                else:
                    add_delete(
                        actions,
                        deleted_paths,
                        rel,
                        "recognized older template content; will refresh from template",
                        file_hash,
                        file_raw_hash,
                    )
            elif is_opt_out(rel):
                actions.append(
                    Action(
                        "WARN",
                        rel,
                        "recognized template setup artifact; recommend deleting it",
                    )
                )
            else:
                add_delete(
                    actions,
                    deleted_paths,
                    rel,
                    "recognized stale template file",
                    file_hash,
                    file_raw_hash,
                )
        else:
            legacy_target = legacy_target_for(rel)
            if legacy_target is None:
                if rel in paths_seen:
                    if (
                        rel in PROJECT_OWNED_OPT_OUT_DOCS
                        or rel in PRE_SHIPPED_KNOWLEDGE_FILES
                    ):
                        ignored_count += 1
                        continue
                    if force:
                        if rel in desired:
                            add_delete(
                                actions,
                                deleted_paths,
                                rel,
                                "forced replacement of customized template-owned file",
                                file_hash,
                                file_raw_hash,
                            )
                        else:
                            add_delete(
                                actions,
                                deleted_paths,
                                rel,
                                "forced deletion of customized stale template-owned file",
                                file_hash,
                                file_raw_hash,
                            )
                    else:
                        if rel in desired:
                            review_note = (
                                "template-owned path with project modifications; "
                                "template also ships current content here -- pass "
                                "--force to replace"
                            )
                        else:
                            review_note = (
                                "customized stale template-owned path; not changed -- "
                                "pass --force to delete"
                            )
                        actions.append(
                            Action(
                                "REVIEW",
                                rel,
                                review_note,
                            )
                        )
                else:
                    ignored_count += 1
                continue

            if legacy_target in reserved_targets:
                actions.append(
                    Action(
                        "CONFLICT",
                        rel,
                        f"multiple legacy files would move to {legacy_target}",
                        target=legacy_target,
                    )
                )
                continue

            if legacy_target in existing_paths and legacy_target not in deleted_paths:
                target_path = project / Path(legacy_target)
                if target_path.is_file() and normalized_hash(target_path.read_bytes()) == file_hash:
                    add_delete(
                        actions,
                        deleted_paths,
                        rel,
                        "legacy template location; identical content already exists at current path",
                        file_hash,
                        file_raw_hash,
                    )
                else:
                    actions.append(
                        Action(
                            "CONFLICT",
                            rel,
                            f"legacy template location wants {legacy_target}, but target already exists",
                            target=legacy_target,
                        )
                    )
                continue

            block = create_is_blocked(project, legacy_target, deleted_paths, existing_by_key)
            if block:
                actions.append(Action("CONFLICT", rel, block, target=legacy_target))
                continue

            reserved_targets.add(legacy_target)
            add_move(
                actions,
                deleted_paths,
                rel,
                legacy_target,
                file_content,
                f"legacy template location; move to {legacy_target}",
                file_hash,
                file_raw_hash,
            )

    for rel in sorted(desired):
        if rel in existing_paths and rel not in deleted_paths:
            continue
        if rel in reserved_targets:
            # A legacy MOVE is already going to land at this path; the user's
            # existing content takes precedence over the template default.
            continue

        block = create_is_blocked(project, rel, deleted_paths, existing_by_key)
        if block:
            actions.append(Action("CONFLICT", rel, block))
        else:
            actions.append(Action("CREATE", rel, "current template content", desired[rel]))

    for rel in cleanup_dirs_for(deleted_paths):
        if (project / Path(rel)).is_dir():
            actions.append(Action("CLEANUP", rel, "remove if empty"))

    return Plan(
        actions=actions,
        ok_count=ok_count,
        ignored_count=ignored_count,
        sightings_count=len(sightings),
        sighted_paths_count=len(paths_seen),
        desired_count=len(desired),
        cache_status=cache_status,
    )


def action_counts(actions: Iterable[Action]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for action in actions:
        counts[action.kind] = counts.get(action.kind, 0) + 1
    return counts


def _action_line(console: Console, action: Action, *, kind: str | None = None) -> str:
    display_kind = kind if kind is not None else action.kind
    path = console.path(action.path)
    if action.target:
        path = f"{path} -> {console.path(action.target)}"
    return f"  {console.action(display_kind)} {path}  ({action.note})"


def print_plan(
    plan: Plan,
    project: Path,
    template: Path,
    force: bool,
    console: Console | None = None,
) -> None:
    output = console if console is not None else Console(color="never")
    output.label("Project", str(project))
    output.label("Template", str(template))
    output.label("Mode", "force REVIEW handling enabled" if force else "conservative")
    output.write(
        f"Template: {plan.sightings_count} sightings across "
        f"{plan.sighted_paths_count} paths; {plan.desired_count} desired files"
    )
    output.label("Cache", plan.cache_status)
    output.write()

    counts = action_counts(plan.actions)
    summary_parts = [
        f"{output.action('OK')} {plan.ok_count}",
        f"{output.action('IGNORE')} {plan.ignored_count}",
        f"{output.action('CREATE')} {counts.get('CREATE', 0)}",
        f"{output.action('MOVE')} {counts.get('MOVE', 0)}",
        f"{output.action('DELETE')} {counts.get('DELETE', 0)}",
        f"{output.action('REVIEW')} {counts.get('REVIEW', 0)}",
        f"{output.action('WARN')} {counts.get('WARN', 0)}",
        f"{output.action('CONFLICT')} {counts.get('CONFLICT', 0)}",
    ]
    output.write(f"{output.style('Summary', 'label')}: " + "; ".join(summary_parts))
    output.write()

    printable = [a for a in plan.actions if a.kind != "CLEANUP"]
    if printable:
        output.heading("Plan:")
        for action in printable:
            output.write(_action_line(output, action))
    else:
        output.write("Plan: no file changes or warnings.")

    cleanup = [a for a in plan.actions if a.kind == "CLEANUP"]
    if cleanup:
        output.write()
        output.heading("Cleanup checks:")
        for action in cleanup:
            output.write(_action_line(output, action))

def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def temp_write_path(target: Path) -> Path:
    return target.with_name(f".{target.name}.{os.getpid()}.tmp")


def current_raw_hash(project: Path, rel: str) -> Optional[str]:
    target = project / Path(rel)
    if not target.is_file() or is_link_or_junction(target):
        return None
    return raw_hash(target.read_bytes())


def validate_source(action: Action, project: Path) -> Optional[str]:
    if action.expected_hash is None:
        return f"{action.kind} action for {action.path} has no expected ownership hash"
    expected_raw_hash = action.expected_raw_hash
    if expected_raw_hash is None:
        return f"{action.kind} action for {action.path} has no expected raw source hash"

    safety_issue = path_safety_issue(project, action.path, set())
    if safety_issue is not None:
        return safety_issue

    actual_hash = current_raw_hash(project, action.path)
    if actual_hash is None:
        return f"{action.path} is missing or is not a regular file"
    if actual_hash != expected_raw_hash:
        return f"{action.path} changed since planning"
    return None


def require_unchanged_source(action: Action, project: Path) -> None:
    source_error = validate_source(action, project)
    if source_error is not None:
        raise RuntimeError(f"Apply precondition failed:\n  {action.path}: {source_error}")


def validate_apply_plan(plan: Plan, project: Path) -> None:
    actions = [a for a in plan.actions if a.kind in {"CREATE", "DELETE", "MOVE"}]
    source_delete_paths = {a.path for a in actions if a.kind in {"DELETE", "MOVE"}}
    same_path_replacements = {a.path for a in actions if a.kind == "DELETE"}
    current_paths = {rel for rel, _path in iter_project_files(project)}
    existing_by_key = existing_path_keys(current_paths)
    errors: List[str] = []

    write_targets: Dict[str, List[str]] = {}
    for action in actions:
        if action.kind == "CREATE":
            write_targets.setdefault(action.path, []).append(f"CREATE {action.path}")
        elif action.kind == "MOVE" and action.target is not None:
            write_targets.setdefault(action.target, []).append(
                f"MOVE {action.path} -> {action.target}"
            )
    for target, sources in sorted(write_targets.items()):
        if len(sources) > 1:
            collisions = ", ".join(sources)
            errors.append(f"{target}: multiple actions write to the same path ({collisions})")

    for action in actions:
        if action.kind in {"DELETE", "MOVE"}:
            source_error = validate_source(action, project)
            if source_error is not None:
                errors.append(f"{action.path}: {source_error}")

        if action.kind == "CREATE":
            block = create_is_blocked(project, action.path, source_delete_paths, existing_by_key)
            if block and action.path not in same_path_replacements:
                errors.append(f"{action.path}: {block}")

        if action.kind == "MOVE":
            if action.target is None:
                errors.append(f"{action.path}: MOVE action has no target")
            else:
                block = create_is_blocked(project, action.target, source_delete_paths, existing_by_key)
                if block:
                    errors.append(f"{action.path} -> {action.target}: {block}")

    if errors:
        joined = "\n  ".join(errors)
        raise RuntimeError(f"Apply precondition failed:\n  {joined}")


def delete_file(project: Path, rel: str) -> None:
    target = project / Path(rel)
    if target.exists():
        target.unlink()


def create_new_file(project: Path, rel: str, content: bytes) -> None:
    target = project / Path(rel)
    ensure_parent(target)
    with target.open("xb") as handle:
        handle.write(content)


def replace_file(project: Path, rel: str, content: bytes) -> None:
    target = project / Path(rel)
    ensure_parent(target)
    tmp_path = temp_write_path(target)
    try:
        with tmp_path.open("xb") as handle:
            handle.write(content)
        tmp_path.replace(target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def cleanup_empty_dir(project: Path, rel: str) -> str:
    target = project / Path(rel)
    if not target.exists():
        return "already absent"
    if not target.is_dir():
        return "not a directory"
    if is_link_or_junction(target):
        return "symlink or junction"
    try:
        target.rmdir()
    except PermissionError:
        if any(target.iterdir()):
            return "not empty"
        try:
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            target.rmdir()
        except PermissionError:
            return "access denied"
        except OSError as exc:
            return exc.strerror or "remove failed"
    except OSError:
        return "not empty"
    return "removed"


def apply_plan(plan: Plan, project: Path, console: Console | None = None) -> None:
    output = console if console is not None else Console(color="never")
    validate_apply_plan(plan, project)

    replace_paths = {
        action.path
        for action in plan.actions
        if action.kind == "CREATE"
        and any(delete.path == action.path for delete in plan.actions if delete.kind == "DELETE")
    }
    deletes_by_path = {
        action.path: action for action in plan.actions if action.kind == "DELETE"
    }

    for action in plan.actions:
        if action.kind == "CREATE" and action.path in replace_paths:
            if action.content is None:
                raise RuntimeError(f"CREATE action missing content: {action.path}")
            require_unchanged_source(deletes_by_path[action.path], project)
            replace_file(project, action.path, action.content)
            output.write(f"  {output.action('REPLACE')} {output.path(action.path)}")

    for action in plan.actions:
        if action.kind == "MOVE":
            if action.content is None or action.target is None:
                raise RuntimeError(f"MOVE action missing content or target: {action.path}")
            require_unchanged_source(action, project)
            source_content = (project / Path(action.path)).read_bytes()
            if raw_hash(source_content) != action.expected_raw_hash:
                raise RuntimeError(
                    f"Apply precondition failed:\n  {action.path}: "
                    "changed immediately before move"
                )
            create_new_file(project, action.target, source_content)
            source_error = validate_source(action, project)
            if source_error is not None:
                delete_file(project, action.target)
                raise RuntimeError(
                    f"Apply precondition failed:\n  {action.path}: {source_error}"
                )
            delete_file(project, action.path)
            output.write(
                f"  {output.action('MOVE')} {output.path(action.path)} -> "
                f"{output.path(action.target)}"
            )

    for action in plan.actions:
        if action.kind == "CREATE" and action.path not in replace_paths:
            if action.content is None:
                raise RuntimeError(f"CREATE action missing content: {action.path}")
            create_new_file(project, action.path, action.content)
            output.write(f"  {output.action('CREATE')} {output.path(action.path)}")

    for action in plan.actions:
        if action.kind == "DELETE" and action.path not in replace_paths:
            require_unchanged_source(action, project)
            delete_file(project, action.path)
            output.write(f"  {output.action('DELETE')} {output.path(action.path)}")

    seen_cleanup: Set[str] = set()
    for action in plan.actions:
        if action.kind == "CLEANUP" and action.path not in seen_cleanup:
            seen_cleanup.add(action.path)
            result = cleanup_empty_dir(project, action.path)
            if result == "removed":
                output.write(f"  {output.action('CLEANUP')} {output.path(action.path)}")
            elif result not in {"already absent"}:
                output.write(
                    f"  {output.action('WARN')} {output.path(action.path)} "
                    f"(cleanup skipped: {result})"
                )


def has_template_default_banner(content: bytes) -> bool:
    text = normalize_newlines(content).decode("utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped.startswith(">") and TEMPLATE_DEFAULT_SENTINEL in stripped
    return False


def default_knowledge_files_after_migration(project: Path) -> List[str]:
    defaults = []
    for rel_path in BANNERED_BOOTSTRAP_KNOWLEDGE_FILES:
        path = project / Path(rel_path)
        if path.is_file() and has_template_default_banner(path.read_bytes()):
            defaults.append(rel_path)
    return defaults


def state_has_map_section(content: bytes) -> bool:
    text = normalize_newlines(content).decode("utf-8", errors="replace")
    for line in text.splitlines():
        if line.startswith("## ") and line[3:].strip().casefold().startswith(
            STATE_MAP_HEADING
        ):
            return True
    return False


def state_needs_entry_point_split(project: Path) -> bool:
    """True if a populated `STATE.md` predates the entry-point split.

    An unbootstrapped `STATE.md` is excluded: it has a bootstrap follow-up
    already, and the template default carries the current shape anyway.
    """
    path = project / Path(STATE_PATH)
    if not path.is_file():
        return False
    content = path.read_bytes()
    if has_template_default_banner(content):
        return False
    return not state_has_map_section(content)


def planned_default_knowledge_files(plan: Plan) -> List[str]:
    """Bannered knowledge files the plan would create, for dry-run previews."""
    planned = []
    for action in plan.actions:
        if action.kind != "CREATE":
            continue
        if action.path not in BANNERED_BOOTSTRAP_KNOWLEDGE_FILES:
            continue
        if action.content is not None and has_template_default_banner(action.content):
            planned.append(action.path)
    return planned


def knowledge_files_needing_bootstrap(project: Path, plan: Optional[Plan] = None) -> List[str]:
    """Return bannered knowledge files that still need project context.

    `INDEX.md` is intentionally left to the index-membership checker; it does
    not need project-context population just because the migration created it.

    Passing a plan adds the files the plan would create. That is what makes the
    advisory usable as a dry-run preview, before those files exist on disk.
    """
    files = set(default_knowledge_files_after_migration(project))
    if plan is not None:
        files.update(planned_default_knowledge_files(plan))
    return sorted(files)


def created_modular_rules_system(plan: Plan) -> bool:
    created = any(
        action.kind == "CREATE" and action.path == "_agent-rules/compose.py"
        for action in plan.actions
    )
    replaced = any(
        action.kind == "DELETE" and action.path == "_agent-rules/compose.py"
        for action in plan.actions
    )
    return created and not replaced


def affects_composed_agent_rules(path: str) -> bool:
    if path in {"_agent-rules/compose.py", "_agent-rules/TEMPLATE_REVISION"}:
        return True
    prefix = "_agent-rules/"
    if not path.startswith(prefix):
        return False
    name = path[len(prefix) :]
    if "/" in name or not name.lower().endswith(".md"):
        return False
    if name.lower().endswith(".example.md"):
        return False
    number, separator, _remainder = name.partition("-")
    return bool(separator and number.isdigit())


def refreshed_modular_rules(plan: Plan) -> bool:
    """True when an existing `_agent-rules/` setup had fragments refreshed.

    `AGENTS.md` and `CLAUDE.md` are generated, and a project carrying its own
    fragment has a composed `AGENTS.md` that matches no template sighting, so
    it stays REVIEW while the fragments underneath it are updated. Without a
    recompose the project keeps running the old rules.
    """
    if created_modular_rules_system(plan):
        return False
    return any(
        action.kind in {"CREATE", "DELETE"} and affects_composed_agent_rules(action.path)
        for action in plan.actions
    )


def agent_reference_sweep_prompt(
    knowledge_files_to_bootstrap: Sequence[str] = (),
    modular_rules_added: bool = False,
    state_needs_split: bool = False,
    modular_rules_refreshed: bool = False,
) -> str:
    bootstrap_files = list(knowledge_files_to_bootstrap)
    lines = ["Please do a post-migration consistency sweep for this Project Memory workspace."]

    if bootstrap_files:
        lines.extend(
            [
                "",
                "These pre-shipped knowledge files still need to be populated from project context:",
                "",
            ]
        )
        lines.extend(f"* `{path}`" for path in bootstrap_files)
        lines.extend(
            [
                "",
                "Populate each from the actual project context and remove any template default banner or placeholder content.",
            ]
        )
        if MATERIALS_OVERVIEW_PATH in bootstrap_files:
            lines.append(
                "In particular, make sure `OVERVIEW.md` uses the project discovery profile shape: Summary, Description, Keywords, and Can Answer. Do not leave it as generic template text or a file-by-file inventory of materials."
            )

    if state_needs_split:
        lines.append(
            """
Note: this template version splits the `_knowledge/STATE.md` entry point in two. `## Hot List` keeps the live priorities, bounded by attention at around five bullets, and a new `## Where To Look` section holds the routing pointers -- where to look in this corpus, grouped by area -- which are the bullets that legitimately grow with the project. This project's `STATE.md` predates that split.

Do not restructure it silently. Read the current hot list and judge whether it is actually carrying routing pointers. This prompt is the request and authorization to make that change when warranted: state the split you propose, then perform it in the same turn without stopping for another approval. Move the routing bullets into a new `## Where To Look` section without dropping content, leaving the live priorities in `## Hot List`. If the hot list is short and genuinely all live work, say so and change nothing: the map section is optional, and a project without one is not malformed."""
        )

    if modular_rules_refreshed:
        lines.append(
            """
Note: this migration refreshed the rule fragments in `_agent-rules/`, but `AGENTS.md` and `CLAUDE.md` are generated from those fragments and were not regenerated. Until they are, this project reads the old rules. Run `python _agent-rules/compose.py` and confirm the regenerated files pick up the fragment changes. If the composer refuses because `AGENTS.md` contains changes it did not write, do not pass `--force` blind: find those hand edits first, move anything worth keeping into a fragment, and only then recompose."""
        )

    if modular_rules_added:
        lines.append(
            """
Note: this migration introduced the modular agent-rules system. `AGENTS.md` and `CLAUDE.md` are now generated from `_agent-rules/*.md` fragments by `_agent-rules/compose.py`. If the user wants project- or team-specific agent rules, add or edit a fragment (a placeholder ships as `_agent-rules/70-project.example.md`) and run `python _agent-rules/compose.py`. Do not hand-edit `AGENTS.md` or `CLAUDE.md`; the composer refuses to overwrite changes it did not write unless `--force` is passed."""
        )

    lines.append(
        """
Verify `_knowledge/materials/OVERVIEW.md` as part of the sweep. It should describe the project from an external reader's and routing agent's perspective, not just the current shape of `materials/`, a template default, or an old snapshot. Update it only if the project-facing description, keywords, or question families have actually changed.

Then search the entire workspace, not only `_knowledge/`, for stale references to legacy template paths and update only references that clearly point to renamed project memory locations.

Apply these mappings where they preserve meaning:

* `_agents/STATE.md` -> `_knowledge/STATE.md`
* `_agents/IDENTITY.md` -> `_knowledge/IDENTITY.md`
* `_agents/VISION.md` -> `_knowledge/VISION.md`
* `_agents/working/` and `_working/` -> `_knowledge/materials/`
* `_agents/archive/` and `_archive/` -> `_knowledge/archive/`
* `_agents/attic/` and `_attic/` -> `_knowledge/archive/`

Also look for stale references to `_agents`, `_working`, `_archive`, `_attic`, old root `_template/` material, and root `attic/`. Do not invent a mapping for ambiguous matches. Flag anything that needs human judgment, especially root `attic/` because it is a common project-owned directory name.

Respect AGENTS.md knowledge-layer rules. For path-only mechanical rewrites, do not bump freshness markers unless the content meaning changed or the project explicitly wants touched-file dates. Preserve raw quoted source unless the quoted text is being used as live instructions or examples that should track the current layout.

Report:

* files changed;
* mappings applied;
* ambiguous matches left for review;
* whether any freshness markers were changed, and why."""
    )
    return "\n".join(lines)


def print_agent_reference_sweep_advisory(
    console: Console,
    knowledge_files_to_bootstrap: Sequence[str] = (),
    modular_rules_added: bool = False,
    state_needs_split: bool = False,
    modular_rules_refreshed: bool = False,
    heading: str = "Recommended follow-up:",
) -> None:
    console.write()
    console.heading(heading)

    actions: List[str] = []
    if knowledge_files_to_bootstrap:
        actions.append("populate the default knowledge files")
    if modular_rules_refreshed:
        actions.append("regenerate AGENTS.md from the refreshed rule fragments")
    if state_needs_split:
        actions.append("consider splitting the STATE.md entry point")
    if modular_rules_added:
        actions.append(
            "note that AGENTS.md is now generated from `_agent-rules/*.md`"
        )
    actions.append("sweep this workspace for stale path references")

    if len(actions) == 1:
        verb_phrase = actions[0]
    elif len(actions) == 2:
        verb_phrase = f"{actions[0]} and {actions[1]}"
    else:
        verb_phrase = ", ".join(actions[:-1]) + f", and {actions[-1]}"

    console.write(f"Ask an agent to {verb_phrase}.")
    console.write()
    console.write(f"Use this prompt: {PROMPT_BLOCK_MARKER}>")
    console.write()
    console.write(
        console.style(
            agent_reference_sweep_prompt(
                knowledge_files_to_bootstrap,
                modular_rules_added=modular_rules_added,
                state_needs_split=state_needs_split,
                modular_rules_refreshed=modular_rules_refreshed,
            ),
            "review",
        )
    )
    console.write()
    console.write(f"<{PROMPT_BLOCK_MARKER} end prompt")


def parse_args(
    argv: Sequence[str] | None = None,
    *,
    prog: str | None = None,
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Migrate template-owned Project Memory files.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python tools/migrate-template-shape.py --template ../project-memory\n"
            "  python tools/migrate-template-shape.py --template ../project-memory --project ../pilot\n"
            "  python tools/migrate-template-shape.py --template ../project-memory --project ../pilot --yes\n"
            "  python tools/migrate-template-shape.py --template ../project-memory --project ../pilot --force --yes\n"
        ),
    )
    parser.add_argument(
        "--template",
        required=True,
        help="local git checkout of the Project Memory template",
    )
    parser.add_argument(
        "--project",
        default=".",
        help="project to analyze or migrate (default: current directory)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the plan without applying changes (default behavior unless --yes is passed)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="apply planned CREATE/MOVE/DELETE/CLEANUP changes without prompting",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="allow REVIEW items to be replaced or deleted when applying",
    )
    debug = parser.add_argument_group("internal/debugging cache controls")
    debug.add_argument(
        "--no-cache",
        action="store_true",
        help=(
            "internal/debugging: rescan template git history instead of using "
            "the saved analysis cache"
        ),
    )
    debug.add_argument(
        "--cache-dir",
        help=(
            "internal/debugging: directory for the saved template history analysis "
            "(default: platform user cache with temp fallback; "
            "env PROJECT_MEMORY_MIGRATE_CACHE_DIR also works)"
        ),
    )
    parser.add_argument(
        "--color",
        choices=COLOR_CHOICES,
        default="auto",
        help="control colored output: auto, always, or never (default: auto)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, prog: str | None = None) -> int:
    args = parse_args(argv, prog=prog)
    console = Console(color=args.color)
    project = Path(args.project).resolve()
    template = Path(args.template).resolve()
    cache_dir = Path(args.cache_dir).expanduser() if args.cache_dir else default_cache_dir()
    allow_temp_fallback = args.cache_dir is None and not os.environ.get(
        "PROJECT_MEMORY_MIGRATE_CACHE_DIR"
    )

    try:
        if not project.is_dir():
            raise UsageError(f"project path is not a directory: {project}")
        require_template_repo(template)
        plan = build_plan(
            template,
            project,
            args.force,
            use_cache=not args.no_cache,
            cache_dir=cache_dir,
            allow_temp_fallback=allow_temp_fallback,
        )
    except UsageError as exc:
        console.error(str(exc))
        return 2

    print_plan(plan, project, template, args.force, console)

    counts = action_counts(plan.actions)
    if counts.get("CONFLICT", 0):
        console.write()
        console.error("No changes applied. Resolve CONFLICT items and rerun.")
        return 3

    actionable = [a for a in plan.actions if a.kind in {"DELETE", "MOVE", "CREATE", "CLEANUP"}]
    if not actionable:
        console.write()
        console.success("No applicable changes.")
        knowledge_files = knowledge_files_needing_bootstrap(project)
        needs_split = state_needs_entry_point_split(project)
        if knowledge_files or needs_split:
            print_agent_reference_sweep_advisory(
                console,
                knowledge_files,
                modular_rules_added=created_modular_rules_system(plan),
                state_needs_split=needs_split,
            )
        return 0

    if args.dry_run or not args.yes:
        console.write()
        console.info("No changes applied.")
        if not args.yes:
            console.info(
                f"Pass {console.command('--yes')} to apply planned "
                "CREATE/MOVE/DELETE/CLEANUP actions."
            )
        if counts.get("REVIEW", 0):
            console.info(
                f"Pass {console.command('--force --yes')} only if REVIEW items "
                "should be replaced or deleted."
            )
        # Previewed, not owed yet: a reader who never applies would otherwise
        # never learn that the file work exists.
        print_agent_reference_sweep_advisory(
            console,
            knowledge_files_needing_bootstrap(project, plan),
            modular_rules_added=created_modular_rules_system(plan),
            state_needs_split=state_needs_entry_point_split(project),
            modular_rules_refreshed=refreshed_modular_rules(plan),
            heading="Follow-up that would be recommended after applying:",
        )
        return 0

    console.write()
    console.heading("Applying planned CREATE/MOVE/DELETE actions...")
    apply_plan(plan, project, console)
    console.success("Done.")
    print_agent_reference_sweep_advisory(
        console,
        knowledge_files_needing_bootstrap(project),
        modular_rules_added=created_modular_rules_system(plan),
        state_needs_split=state_needs_entry_point_split(project),
        modular_rules_refreshed=refreshed_modular_rules(plan),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(prog="migrate-template-shape.py"))
