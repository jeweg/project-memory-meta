# Project Memory -- Changelog

Breaking changes to the template, in reverse chronological order.

Each entry records: the date, a one-line headline, what is affected,
and what adopters of an earlier version need to do to migrate. The
template versions itself by date rather than by semver -- the surface
is small enough that semver buys little.

## 2026-09-04 -- Remove Hot List limits and internalize checker reporting

Template revision: `202609040001`.

What changed:

* `_knowledge/check.py` no longer counts Hot List bullets or lines. Both the
  eight-bullet/no-map and 30-line/post-map advisories were removed.
* The core rules and pristine `STATE.md` skeleton no longer prescribe a
  numeric Hot List size. Agents keep it scoped to live attention, route
  resolved items and durable detail while editing it, and leave it alone when
  every item remains live.
* Agents do not report routine checker execution or clean results. They repair
  safe in-scope findings internally and surface only concrete unresolved
  problems and required decisions, unless the user explicitly asks for
  validation.
* The one-time migration prompt still detects projects that predate the Hot
  List / Where To Look split, but no longer calls five bullets the target.

Why:

* Neither numeric threshold represented an empirically measured failure
  boundary. The post-split value was derived from assumed item formatting.
* The checker could not determine whether counted content was stale status,
  corpus navigation, durable detail, or genuinely live work.
* An advisory without an internal restoring action turns an implementation
  detail into a user-facing warning. It encourages merging, rewrapping, or
  moving live information to satisfy a proxy without improving the project.
* A user decision is warranted only when several genuinely live priorities
  require prioritization. The useful question is what to park, not how many
  lines to delete.

Migration for existing adopters:

* Refresh `_knowledge/check.py` and the core rule fragment, then recompose
  `AGENTS.md`.
* Do not trim a populated Hot List merely because an earlier checker reported
  its size. Route information when its meaning provides a reason.
* No project data format changes, and no populated `STATE.md` requires a
  mechanical rewrite.

## 2026-08-25 -- Make template identity explicit and tighten the entry point

What changed:

* `_agent-rules/TEMPLATE_REVISION` now owns the shared-template release
  identifier. `compose.py` emits that value verbatim instead of deriving it
  from composed rule content.
* Source/generated freshness remains a separate `compose.py --check` result.
  Local fragments and legitimate representation adaptations no longer change
  the release identifier.
* The generated header now directly says not to edit `AGENTS.md` and covers
  rule changes initiated by either the agent or the user.
* `STATE.md` freshness markers are defined as conservative lower bounds:
  section content may be newer than the marker, but not older. The rule against
  bumping untouched sections remains.
* The Hot List is explicitly not a summary of `STATE.md` or the project.
* Once `Where To Look` exists, `_knowledge/check.py` reports an advisory when
  the Hot List exceeds 30 non-blank lines. The earlier eight-bullet/no-map
  migration advisory remains unchanged.
* The migrator now distinguishes replacement of an existing modular-rule
  system from first installation, so its follow-up requests recomposition
  instead of incorrectly explaining the system as newly introduced.
* Apply-time source checks now compare raw bytes separately from the
  newline-normalized hashes used to recognize historical template ownership.
  Line-ending changes after planning therefore stop the migration.
* File-to-directory transitions are rejected before any write because the
  migrator does not yet provide transactional rollback for that shape.
* Recomposition advice now fires only when a composer input changed, not for
  metadata such as `_agent-rules/.gitignore`.
* Template-analysis cache schema 4 uses validated JSON instead of executable
  pickle payloads. Writes remain atomic.
* The `STATE.md` split follow-up now says that the prompt itself authorizes a
  warranted split and that the agent should perform it in the same turn.

Why:

* Composed-content hashes identified exact rule sets, not shared template
  releases. Project-specific fragments and intentional changes to shared prose
  made identical releases appear different.
* Measured freshness behavior showed markers remain honest lower bounds even
  when agents do not touch an already-correct same-day marker.
* The original Hot List advisory stops firing after migration, while migrated
  Hot Lists can still accumulate detail by merging bullets.
* The old generated header described tool behavior but never issued the agent a
  direct instruction.
* Ownership equivalence and safe mutation have different comparison needs:
  normalized content handles cross-platform history, while apply preconditions
  must detect every byte change.
* Migration cache paths can be overridden or fall back to shared temporary
  storage, so their format must be data-only even when a cache is poisoned.
* In the first real-agent fixture run, Claude identified the correct split in
  all three samples but stopped for another approval. The prior wording made
  "propose the split" ambiguous despite already being an explicit user prompt.

Migration for existing adopters:

* Run `migrate-template-shape.py`, then recompose `AGENTS.md` from source
  fragments. The migrator adds the explicit release file and refreshes
  template-owned scripts and core rules while preserving local fragments.
* Treat `Template-Revision: 202608250002` as the Increment 2 shared release.
  Do not compare it to the previous content-derived value as though both were
  hashes of the same thing.
* No populated `STATE.md` is rewritten mechanically. The new prose changes how
  agents interpret existing markers and Hot Lists; the checker advisory merely
  points out candidates for semantic consolidation.
* Existing schema-3 `.pickle` cache files are ignored and rebuilt as schema-4
  `.json` files automatically.

## 2026-08-11 -- Split the STATE.md entry point in two

What changed:

* `_knowledge/STATE.md` now opens with two sections instead of one.
  `## Hot List` keeps the live priorities. A new `## Where To Look`
  section holds routing pointers into the corpus, grouped by area.
* The rule text was restructured accordingly (`### STATE.md Hot List`
  became `### STATE.md Entry Point`), and Reading Order, the
  consolidation steps, and the audit checklist name both sections.
* The shipped `STATE.md` skeleton includes both sections, so new
  projects start with the shape.
* `_knowledge/check.py` gained one advisory: a `## Hot List` with more
  than eight top-level bullets and no `## Where To Look` section. It
  counts bullets and looks for a heading; it makes no judgment about
  content, and it stays silent on unbootstrapped files.
* Composed `AGENTS.md` now carries a mandatory `Template-Revision:`
  header line. The value is the first twelve hexadecimal digits of the
  Git blob object ID for the canonical composed rule payload, so it is
  deterministic before commit, advances when the portable rules change,
  and is unaffected by a project's local rule fragment.
* `_knowledge/check.py` validates and echoes that revision when
  `AGENTS.md` is present, making the rule vintage visible without
  reverse-engineering file hashes.

Why:

* The hot list was doing two jobs with different scaling laws. The
  priority queue is bounded by attention -- around five bullets is
  genuinely right. The routing table grows with the corpus, the way a
  table of contents does. Five is wrong for the second, and because the
  second had nowhere else to live, it accumulated in the hot list and
  every large project "violated" the rule. That is a specification bug,
  not a discipline failure.
* Growth is benign when the bullets are pointers, because a routing
  table earns its tokens by preventing reads, and malignant when they
  are accumulated status. Splitting the sections makes the difference
  visible; a bullet count alone cannot.
* Two independent readers had also read the hot list as a summary of
  `STATE.md`. Giving the routing role its own named section removes the
  ambiguity that invited that reading.

Migration for existing adopters:

* Nothing breaks. An existing `STATE.md` with a single `## Hot List`
  still parses, and the reader tooling is unchanged. The map section is
  optional, and a project without one is not malformed.
* If your hot list is short and genuinely all live work, do nothing.
* If it has grown to carry "where to look in this corpus" pointers,
  move those bullets into a new `## Where To Look` section and leave the
  live priorities in `## Hot List`. Do not drop content in the process.
* `migrate-template-shape.py` deliberately does not do this for you: it
  never rewrites a populated `STATE.md`. When it detects a `STATE.md`
  without the section, it prints a follow-up prompt you can hand to an
  agent, and that prompt explicitly allows the agent to conclude that no
  split is needed.
* Expect your agent to propose the split rather than perform it
  unannounced. Restructuring the file everyone reads first is not a
  silent bookkeeping edit.
* If you keep your own `_agent-rules/*.md` fragment, run
  `python _agent-rules/compose.py` after migrating. The migrator
  refreshes the core rule fragment, but your composed `AGENTS.md`
  matches no template content, so it is left for you to review and
  would otherwise keep serving the old rules. The migrator's follow-up
  advisory now says so; earlier runs did not.
* If you adopted the template by copying `AGENTS.md` alone, without
  `_agent-rules/` or `_knowledge/check.py`, you get neither the migrator
  nor the advisory. Re-copy `AGENTS.md` from the template to pick up the
  rule change and revision marker, and apply the split by hand if your
  hot list warrants it.

## 2026-05-12 -- Rename template to Project Memory

What changed:

* The sibling template repo and public name were renamed from
  `project-knowledge-base` / "Project Knowledge Base" to
  `project-memory` / "Project Memory".
* The meta repo is now `project-memory-meta`; docs and cross-links
  use the new name.

Why:

* "Project Memory" better describes the template's job: persistent
  project context that travels with the artifact, rather than a
  full knowledge-base product.

Migration for existing adopters:

* Update remote URLs, local clone paths, bookmarks, and links from
  `project-knowledge-base` to `project-memory`.
* If you mirrored or linked the meta repo, update
  `project-knowledge-base-meta` references to `project-memory-meta`.

## 2026-05-12 -- Remove the attic convention

What changed:

* `_knowledge/attic/` was removed from the template. The "parked work
  that may resume or be compared against later" tier collapses into
  `_knowledge/archive/`.
* AGENTS.md no longer describes attic as a separate channel, no
  longer instructs agents to skip it during searches, and no longer
  lists it as a destination in materials hygiene or proactive
  suggestions. The README's directory list lost its attic bullet.

Why:

* The two-tier discontinuation channel (archive = consumed and
  absorbed, attic = parked but might resume) never paid off in
  practice. Even the project that drove three weeks of intense
  knowledge churn never used attic for what it was for; in practice
  projects either delete or archive, never resurrect, so the tier
  did not earn its keep.
* The "agents do not read attic proactively" rule had to live in
  the agent's mental model just to avoid an action it would mostly
  not take anyway. Removing the rule shrinks AGENTS.md by a
  paragraph and removes a soft-skip behavior nobody was relying on.
* Projects that develop an actual need for a parked-work tier can
  reintroduce it as a project-local convention. Shipping it in the
  template was speculative and the speculation didn't pan out.

Migration for existing projects:

* If `_knowledge/attic/` contains files you want to keep around,
  the simplest path is to leave the directory in place. The
  template-level rules no longer mention it, but existing files
  do not stop being valid; agents will simply not be told about
  it. Add a one-paragraph note in your project's `AGENTS.md` (or
  in `_agents/` if you split that out) describing the local
  convention if you want consistent agent behavior toward it.
* Alternatively, move the contents into `_knowledge/archive/` and
  delete the directory. This matches the new template shape and
  removes the bookkeeping cost.

## 2026-05-12 -- Two-repo split, lean template README, ship default knowledge files

Three coupled changes landed together.

What changed:

* The template repo was split. The `project-memory` repo now
  holds only what gets copied into adopters' projects: `README.md`,
  `AGENTS.md`, `CLAUDE.md`, and the `_knowledge/` skeleton. Design
  rationale and decision history moved into this meta repo. The
  template's `_template-docs/` directory was removed; the demo
  animations it held were dropped.
* The template `README.md` was slimmed from ~490 lines to ~70 lines.
  It now covers what the template is, how to use it, what to
  observe, and what it enables. Design principles, the Karpathy
  comparison, and the "Tips" section moved to this meta repo's
  `DESIGN.md`.
* `_knowledge/STATE.md`, `_knowledge/materials/INDEX.md`, and
  `_knowledge/materials/OVERVIEW.md` now ship pre-created in the
  template, with default content guarded by a sentinel banner.
  AGENTS.md's bootstrap procedure shrank from "create files from
  inline skeletons" to "if a knowledge file still has the template
  default banner, treat as unbootstrapped, interview user, replace
  the default content, remove the banner."
* `OVERVIEW.md` was promoted from "earned" to always-present. Even a
  freshly-bootstrapped project now ships an OVERVIEW.md with a
  placeholder description, because external discovery agents arrive
  before accumulation and a placeholder is itself useful.
* The bootstrap section in `AGENTS.md` lost the inline `STATE.md`
  skeleton (it now lives in the actual file) and the
  `_template-docs/` deletion suggestion (the directory no longer
  exists in the template).
* The mandatory `YYYY-MM-DD-` prefix on materials filenames was
  dropped. The current rule is descriptive lowercase names with no
  required pattern; a date prefix is optional and only when the
  file is anchored to a specific event (a meeting transcript, a
  dated newsletter capture, a session handoff). Inline `(updated
  YYYY-MM-DD)` markers handle freshness for revised content.
* `_knowledge/check.py` was added: a small advisory Python script
  that verifies the rules `AGENTS.md` calls "not optional" and
  that are deterministically checkable. Two checks: bootstrap
  state of pre-shipped knowledge files (banner removed,
  placeholders filled) and `INDEX.md` membership of working files
  in `materials/`. Missing pre-shipped files are reported with a
  recovery hint pointing at `git checkout HEAD -- <path>`; the
  script does not modify any file. Run with
  `python3 _knowledge/check.py`. Exits 0 if clean, 1 if findings.
  This is the template's first ship-script. See `DESIGN.md` ->
  "Mechanical validation: `_knowledge/check.py`" for scope and
  rationale, including why self-healing restore was considered and
  rejected.

Why:

* The first-impression of the template repo was getting heavy, and
  the README was carrying too many jobs (marketing, instructions,
  rationale). Splitting the meta out preserves the "wow, is that
  slim?" first impression without losing the rationale.
* The previous "STATE.md does not exist" bootstrap trigger required
  file-existence checks and kept inline skeletons in `AGENTS.md`
  that drifted from the actual content adopters ended up with. A
  banner-detection trigger is uniform across pre-shipped files and
  keeps `AGENTS.md` shorter.
* The "filename is the freshness signal" claim was wrong for the
  files that benefit most from a name -- evolving entity-style and
  synthesis-style notes whose creation date stops being meaningful
  the first time the content is rewritten. Dropping the universal
  date prefix removes the misleading signal; opting in only when
  the date is honest preserves the value where it had it. See
  `DESIGN.md` -> "Materials filenames carry no required date
  prefix" for the full reasoning.
* The "this is not optional" rules in `AGENTS.md` (INDEX
  membership, banner removal) drift silently in practice. Saying
  "not optional" helps but does not catch the case where an agent
  simply forgets. A small advisory script that converts silent
  failures into visible findings is a high-leverage addition;
  posture is preserved by keeping the script advisory and
  scoped strictly to mechanically-checkable invariants.

Migration for existing adopters:

* Not strictly required. Existing projects whose `_knowledge/` was
  bootstrapped under the old `AGENTS.md` continue to work; the new
  banner-detection rule is an addition, not a contradiction.
* To gain `OVERVIEW.md` in an existing project: manually create
  `_knowledge/materials/OVERVIEW.md` alongside `INDEX.md`. See the
  template's actual `OVERVIEW.md` for the shape, or `DESIGN.md` for
  the rationale.
* If any custom material in an existing project referenced
  `_template-docs/` (image embeds, links), those references are now
  dead and should be removed.
* If you regenerate a project from the new template and intend to
  diff against your old setup, expect the `AGENTS.md` and the
  pre-shipped knowledge files to differ structurally; that is
  intentional, not noise.
* Existing `YYYY-MM-DD-` filenames in `_knowledge/materials/` are
  fine as-is. The rule change is forward-only; it asks new files
  to drop the prefix when the date is not meaningful, not for
  existing files to be renamed. Renaming selectively is a small
  cleanup if you want it (update the entry name in `INDEX.md` and
  any cross-references); doing nothing is also a valid choice.
* To gain `_knowledge/check.py` in an existing project: copy the
  script from the new template into `_knowledge/check.py`. Run
  `python3 _knowledge/check.py` to surface bootstrap or `INDEX.md`
  drift the project may have accumulated. Address the findings
  manually; the script does not modify files.
