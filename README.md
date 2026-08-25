# Project Memory -- Meta

If you are looking for the *CLI / MCP server* that lists, syncs, searches, and
reads project memories, that code lives in `project-memory-tools`. That
repository is publicly readable on the internal GitLab instance, but it is
still an early-adopter tool, not a stable broad-adoption promise. Its current
supported early internal tag is `v0.2.1`. Do not use `v0.2.0` for bootstrap;
it contains a machine-specific-path defect.

For now, start with the `project-memory` template and the usage pattern: open a
project in an agent tool and ask ordinary project questions. The MCP tooling is
a promising read-side extension; the template remains usable without it.

This repo is documentation and history for the `project-memory` template
itself: design rationale, decision log, migration notes, and related
maintainer context.

This is the meta repo for the **project-memory** template project.
It holds the design rationale, decision log, and migration history
for the template -- everything a
maintainer or curious adopter wants to know that does not belong
inside a fresh project derived from the template.

The template repo itself stays slim by design: a short `README.md`,
an `AGENTS.md`, the `_knowledge/` skeleton, and not much else. That
slim surface is the first thing a viewer sees, and it should match
the proposition. Everything explanatory lives here instead.

## Files

* `DESIGN.md` -- design rationale. Why the template is shaped the way
  it is, decisions that were considered and rejected, principles that
  guide future changes. Sections per topic, freshness-marked.
* `CHANGELOG.md` -- breaking changes to the template, dated, with
  migration notes for adopters of earlier versions.
* `tools/migrate-template-shape.py` -- standalone migration script
  for moving older Project Memory workspaces to the current template
  shape.
* `prompts/fresh-context-audit.md` -- optional host-conditional prompt
  for auditing a knowledge layer from a context that did not author it.
* `tests/` -- focused pytest coverage for the standalone migration
  script.
* `tools/requirements.txt` -- lightweight dependency list for local
  tool and test runs. This repo is intentionally not a Python
  package.

## Local setup

Create a repo-local virtual environment and install the lightweight
tool/test dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tools\requirements.txt
.\.venv\Scripts\python.exe -m pytest tests
```

Run the migration script directly:

```powershell
.\.venv\Scripts\python.exe tools\migrate-template-shape.py --template ..\project-memory --project <project>
```

## Why the split

The template's strongest signal is its minimal surface. A new viewer
landing on the template repo sees four or five top-level entries and
immediately understands the proposition. Hosting design rationale in
the same repo dilutes that signal even when the rationale lives in a
deletable subdirectory; the GitHub/GitLab tree view shows it. A
separate meta repo keeps the template's first impression clean while
preserving everything explanatory in a place a maintainer can find.

See `DESIGN.md` -> "Two-repo split" for the full reasoning,
including the alternatives that were considered.
