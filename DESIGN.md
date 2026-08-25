# Project Memory -- Design

Why the template is shaped the way it is. Each section captures one
decision: what was chosen, what was considered, why. Where useful,
sections carry a freshness marker (`(updated YYYY-MM-DD)`) so adopters
can tell which decisions have been revisited recently.

This file is read by maintainers, contributors, and adopters who want
to understand the template's rationale. It is not read by agents
working inside projects derived from the template; those agents read
`AGENTS.md` in the template repo.

---

## Two-repo split (updated 2026-05-20)

The template ships in one repo (`project-memory`). This meta
information lives in another (`project-memory-meta`). The
repos are paired but independent: the template repo is what gets
copied into new projects; the meta repo travels with maintainers and
adopters who want the why.

Three architectures were considered:

* Single repo, repo-as-template (the original setup). README and
  design docs at the root, all template files at the root, post-clone
  cleanup deletes README plus any `_template-docs/` folder. This is
  GitHub's "Use this template" model. Pros: one-click adoption on
  GitHub. Cons: every line of design rationale is debt at copy time;
  the README ends up doing two jobs (marketing for browsers,
  instructions for users) and feels heavy in either role; ceiling on
  how much meta can live alongside the template before the root view
  starts to look elaborate.
* Single repo, template-as-subdir (cookiecutter / copier / vite /
  CRA / dotnet new style). Repo root holds docs and meta; a
  `template/` subdir holds the files to copy; usage is "copy
  `template/` contents." Pros: unlimited room for docs, no deletion
  debt. Cons: first impression on a repo browse is "this looks like
  an elaborate meta-project," not "this is a slim template" -- the
  visual weight at the root works against adoption.
* Two repos: lean template, separate meta (chosen). Pros: template
  repo visually matches its purpose (slim); meta repo has unlimited
  room for docs without leaking into adopters' projects; first
  impression on either repo matches its actual content. Cons: two
  repos to maintain, cross-link discipline required.

The two-repo split was chosen because the template's strongest signal
is its minimal surface. A new viewer should land on the template repo
and see four or five top-level entries -- a slim README, AGENTS.md,
`_knowledge/`, and the auxiliaries -- and immediately understand the
proposition. Hosting design rationale in the same repo dilutes that
signal even when the rationale lives in a deletable subdirectory; the
GitHub/GitLab tree view shows it. A separate repo keeps the signal
clean.

This split is also intentionally non-recursive. The meta repo is not
itself a Project Memory adopter workspace; it is the ground that
explains the template rather than another instance of the template.
Giving it its own `_knowledge/` layer would blur the roles and create
"turtles all the way down" confusion for both humans and agents.
`DESIGN.md` and `CHANGELOG.md` are the meta repo's durable design
memory.

The template repo still cannot be a perfectly pure artifact. In
practice it carries distribution scaffolding, at minimum its own
`.git/` directory and a README that controls the first user
impression. That is an unfortunate but acceptable consequence of
using ordinary Git hosting as the distribution mechanism. In layout,
structure, and responsibility terms, the target is a Pareto optimum:
the template repo stays as close as possible to "only files an adopter
reuses," while the meta repo holds everything that would make that
first surface feel heavier. That does not mean the agent rules are
finished; they remain part of the template artifact and can still be
tuned as adoption exposes confusing behavior.

GitHub's "Use this template" button was not optimized for; corporate
GitLab is the primary distribution path and lacks an equivalent
mechanism anyway. Adopters on GitHub clone, delete `.git/`, delete
the slim README, and start. That is two manual steps; no installer is
shipped.

---

## Artifact-forward root, meta in `_knowledge/` (updated 2026-05-12)

The repository root of an adopter's project is intended to look like
a normal project: a README, a build manifest if applicable, `src/`,
`tests/`, and so on. All meta -- the curated knowledge layer,
materials, optional helpers -- lives under `_knowledge/`.

The dominant failure mode of long-running AI-assisted projects is
stranded meta. Code gets versioned somewhere (GitLab, GitHub); meta
gets parked in a personal OneDrive folder or scattered notes
alongside a non-versioned clone; the two diverge the moment the code
becomes the authoritative checkout. A clone gives the next
contributor only the artifact, not the reasoning. An agent starting
in that clone has no project history to draw on. Whatever the
previous contributor (or previous agent session) understood, tried,
rejected, or pinned down -- gone, or at best searchable on the wrong
machine.

Putting meta inside `_knowledge/` keeps it in the same repo as the
code, so it travels with every clone, every machine, every new
contributor, every fresh agent session, without dominating the root
view that consumers and casual readers see. Nothing is stranded
outside the repo. Nothing has to be reconstructed from chat history.

Knowledge-heavy projects break the "artifact-forward root" symmetry
intentionally: when the project's deliverable is itself a knowledge
namespace (a wiki, a topic-specific knowledge base, a research
synthesis), the deliverable lives inside `_knowledge/materials/`.
That is the design point, not a violation. The artifact-forward root
principle still applies in spirit -- consumers landing on the repo
see a normal-looking project at the root -- it is just that the
"product" they are interested in lives one directory in.

---

## Forgiving minimal structure (updated 2026-05-12)

The template imposes the smallest amount of structure that delivers
value, and the structure it does impose is forgiving.

Required surface: a few curated-layer files (`STATE.md`, plus
`IDENTITY.md` and `VISION.md` when introduced), a `materials/`
directory, an `INDEX.md` keyword file, and an `OVERVIEW.md`
external-facing description. Everything else is convention.

Contents are plain markdown -- no YAML frontmatter, no required
fields, no schemas to validate. Freshness markers are inline
annotations (`(updated YYYY-MM-DD)`), not parseable metadata. Section
headings are descriptive prose, not enums. Keyword lists are
comma-separated text, not structured arrays.

This buys two things. First, low authoring overhead -- agents and
humans write markdown without thinking about format compliance.
Second, resilience to partial failure. If an agent crashes mid-edit,
a typo creeps in, or content lands somewhere a strict parser would
reject, the file remains readable. The next agent or human picks up
where the last one left off; the worst case is one section
incomplete, not the whole document unparseable.

When extending the template (a new convention, a new file, a new
role marker), this principle is the test: does the new structure
survive partial agent failure? If a malformed instance breaks the
file's usefulness, the structure is too tight. Prefer plain markdown
sections that tools can parse opportunistically over schemas that
tools must validate.

---

## Prose-first authoring: structure is domain-bought (updated 2026-06-13)

The template asks agents to author knowledge as prose, not as structured
records with required frontmatter, fixed keys, or a controlled vocabulary.
"Forgiving minimal structure" above frames this as resilience and low
authoring overhead. That is true but secondary. The deeper reason is that
prose is the correct representation for a project-type-agnostic container,
and any explicit schema would smuggle in domain assumptions the template
cannot make.

The argument, in two steps:

* The leverage of structured metadata comes entirely from its constraints.
  A frontmatter field helps a machine in proportion to what it rules out: a
  closed key set, a controlled value vocabulary, or a reference that joins
  against an enumerable external structure. Unconstrained structure --
  arbitrary keys, free-form values -- gives a consumer nothing the prose did
  not already give it. The power is in the restriction, not in the syntax.
* Constraints are domain-supplied. A project with a concrete domain supplies
  a bounded referent space to constrain against: source symbols and file
  paths in a codebase, tables and endpoints in a data estate, IDs in a
  tracker. A project-type-agnostic template supplies no domain, so it has no
  justified constraints, so its representation must be unconstrained -- and
  the unconstrained limit of "metadata" is natural language. As you
  generalize an explicit tagging scheme to fit any project, you strip away
  the constraints that gave it leverage; at the limit, what remains is open
  text. Natural language is the fixed point that fully general frontmatter
  converges to once you commit to staying open to all use cases.

So prose-first is not a minimalism preference or a token-budget dodge. For
an unconstrained domain it is the only representation that does not impose a
constraint with nothing behind it.

This yields a clean discriminator for when frontmatter does earn its place:
when a note anchors to an external structured system that something will
mechanically join against -- code symbols, a data catalog, an ID space, a
ticket tracker. There the frontmatter is not describing the note; it is an
irreducible, machine-checkable edge from the note into a structure that
exists elsewhere, which prose cannot reliably encode. The motivating case:
a project that layers natural-language documentation over an existing C++
codebase and anchors each note to concrete symbols, types, files, or
directories. Those anchors are exactly the bounded referent space the
generic template lacks, and frontmatter is the right home for them. When the
only consumer is an agent reading the prose, prose wins; when there is an
external structure to join against, frontmatter wins.

The consequence for the template: frontmatter is a sanctioned adopter and
domain extension, not a template feature. The template ships zero keys,
prescribes no vocabulary, and requires nothing. Its only posture is
permission -- when a project anchors notes to a concrete external structure,
frontmatter is the right place for those anchors, and the template neither
provides keys nor forbids them. A downstream project's own conventions (for
example a role taxonomy such as source / synthesis / entity, or a set of
code-anchor keys) are that adopter's domain vocabulary, layered in the
adopter's own AGENTS.md overlay; they are never lifted into the template.

This also explains the contrast with cataloging formats such as Google's
Open Knowledge Format (OKF), which requires a non-empty `type` on every
document. OKF can require it because its domain -- curated knowledge about a
data-and-systems estate -- is bounded enough that "kind of thing" carries
meaning, and many of its concepts join against an underlying asset via a
`resource` URI. The agnostic template's analogue of `type` is empty;
requiring it would be requiring a constraint with nothing behind it. The
template is also more general on a second axis: a catalog format models a
homogeneous collection of concepts-about-things, whereas project memory is a
working memory whose files are heterogeneous in function -- operational state
(STATE.md), worldview (IDENTITY.md), direction (VISION.md), and process
artifacts (handoffs, debugging notes, transcripts, rationale) alongside any
concept-like notes. "What `type` is STATE.md?" has no answer in catalog
terms; it is not a concept, it is the project's current pulse, and a catalog
format's only temporal gesture is an append-only log rather than a
rewrite-in-place present. Project memory can contain a catalog as a special
case; a catalog format cannot contain project memory's state and process
layers.

Compatibility with external markdown consumers (Obsidian, OKF, a future
full-text or semantic index) therefore belongs in the optional tooling layer
as projections generated from the existing prose conventions (heading ->
title, first paragraph -> description, inline freshness marker or git mtime
-> timestamp), not in the authoring contract. An evaluation on 2026-06-13
confirmed this placement. Obsidian's distinctive value over a plain corpus
is a human browse-and-explore GUI (graph, backlinks, lexical search), not
semantic search or RAG, and not any capability the tooling layer lacks; its
"no requirements on the markdown" property means it works on an existing
corpus at zero integration cost, so it warrants no template change either
way. OKF at that date was one day old, v0.1, with a single vendor consumer
(Google Cloud Knowledge Catalog) and no benefit for a git-based agent stack,
and its conformance is mechanically generable later at no first-mover cost.
Neither justified spending per-file authoring cost or changing the template.
The decision: keep authoring prose-first, treat frontmatter as a domain
extension gated by the join-against-external-structure test, and push any
external-format compatibility into generators over the conventions.

---

## Knowledge base implemented in agent rules (updated 2026-05-13)

Project Memory is a simple knowledge base, but its implementation is
unusual: almost all of the behavior lives in `AGENTS.md`, not in an
application, service, database, schema, or sync process.

This is a useful axis for comparing tools in the same space. At one
end are systems that enforce consistency with product code: forms,
typed records, embeddings pipelines, databases, background jobs, and
retrieval services. At the other end is Project Memory: plain files
plus always-on agent rules that tell each session how to read, update,
index, consolidate, audit, and repair the knowledge layer.

That choice fits the template because Project Memory intentionally
embraces looseness. A human can edit the files manually. An agent can
add a rough materials note. A section can be rewritten in prose rather
than migrated through a schema. The system tolerates these edits
because the agent rules define the maintenance behavior: keep the hot
list current, update `INDEX.md`, preserve cross-references, flag
contradictions, and repair obvious drift when encountered.

The result is not "no structure." It is structure enforced by agent
practice instead of by software boundaries. This gives the template an
unusual mix: very low authoring overhead, high tolerance for manual
intervention, and enough consistency for future agents to recover the
state of the project without extra infrastructure.

This also explains why `AGENTS.md` matters so much. It is not merely
assistant etiquette. It is the runtime contract for the knowledge base.
Rules that protect discoverability, authority, and self-healing belong
there even when they look procedural, because there is no separate
application layer that will enforce them later.

---

## Adopter owns root files (updated 2026-05-14)

Template-shipped scaffolding stays inside template-owned directories
(`_agent-rules/`, `_knowledge/`). Each carries its own `.gitignore`
for the byproducts of its own scripts. The repo root ships no
`.gitignore`.

The same patterns could be expressed at the root, but the root is
where the adopter adds project files. A template-owned `.gitignore`
there forces adopters to edit around template lines or run their own
gitignore alongside ours. Keeping cross-cutting files unowned at the
root is cheaper than coordinating ownership.

---

## Conservative migration (updated 2026-08-25)

Populated Project Memory workspaces contain user-owned knowledge and may also
contain project-specific rule fragments. Migration therefore defaults to
detect-and-tell rather than inferred semantic rewriting.

The migrator recognizes template ownership by path plus
newline-normalized content hash across template history. Normalization is
appropriate for ownership because Git and checkout settings can represent the
same historical text with different line endings. Mutation uses a stricter
precondition: every DELETE, MOVE, and replacement also records the raw source
hash and rechecks it immediately before acting. Ownership equivalence is not
permission to ignore a byte change after planning.

Customized template-owned paths become REVIEW unless the user explicitly
chooses `--force`; paths the template never owned are outside force's reach.
Populated knowledge is not semantically restructured. Generated agent files are
left for review when local fragments make them differ from historical template
output, and the follow-up asks for explicit recomposition.

The apply phase is not a general transaction engine. Unsupported
file-to-directory transitions are rejected before any write rather than
partially deleting the old shape. New migration shapes must either fit the
existing atomic per-file operations or add staging and rollback first.

Template-history analysis is cached only as validated JSON. Cache directories
may be overridden or fall back to temporary storage, so cache reads must never
execute serialized code. A schema change invalidates the filename and causes an
ordinary rebuild.

---

## Structure over procedure (updated 2026-05-12)

`AGENTS.md` tells the AI what the workspace looks like and what the
authority rules are, but not step-by-step how to perform every task.
Current LLMs handle judgment calls -- what to update, how to split a
topic, what granularity to use -- well enough that specifying
procedures for these things adds friction without improving results.

If a contributor is tempted to add detailed procedural instructions
to `AGENTS.md`, the test is whether the model already does the right
thing without them. Usually it does. The cases where it does not are
specific enough that they belong in skill files (`SKILL.md`), not in
the always-on rules.

The corollary: every paragraph added to `AGENTS.md` is paid for in
context tokens on every agent turn for every adopter. Procedural
material that pays its way must clear a high bar. Most does not.

---

## Bounded curated layer: STATE / IDENTITY / VISION (updated 2026-05-12)

The curated layer is bounded: STATE.md by default, with optional
IDENTITY.md and VISION.md as a fixed extension. Not a wiki. This
eliminates the hardest problems in multi-page systems: inter-page
consistency, update ambiguity (which pages need changing?), and
ontology drift (page categories that blur over time). The tradeoff
is a natural ceiling on volume. One project per workspace, three
documents max in the curated layer.

The cap at three is deliberate.

Two would be too few. Mixing operational state with architectural
worldview in one document creates a hot list that keeps growing past
its limits and eventually obscures what is actually hot. The lift
from STATE to IDENTITY when STATE's hot list drifts is the empirical
moment at which a second tier earns its existence.

Four or more starts to recreate wiki-style consistency problems.
Three is the smallest split where each tier has a distinct role
(operational / binding / aspirational) and each has a distinct update
cadence (continuous / rare / occasional). Adding a fourth would
require an equally clean role and cadence distinction, which has not
surfaced in practice.

IDENTITY.md and VISION.md are explicitly earned -- introduced
manually when the project shows the cues, not by default. Eager
IDENTITY.md gets filled with what someone THINKS the project is,
becomes hard to renegotiate, and ends up either ignored or actively
harmful. VISION.md similarly tends to fill with speculation when
premature. Their absent state is doing real work: it tells the agent
"you do not need to read this; it does not exist yet."

If a project genuinely outgrows the curated cap, the next step is
splitting into per-project workspaces, not adding a fourth tier. See
"If a project outgrows this template" below.

---

## Materials namespace and OVERVIEW.md (updated 2026-05-20)

`_knowledge/materials/` is the project's working knowledge namespace.
It holds three kinds of files:

* Working files. Agent-created working notes use descriptive
  lowercase names, with optional `YYYY-MM-DD-` prefixes for
  event-anchored notes like meeting minutes or handoffs. They hold
  exploration, chat dumps, in-progress notes, session summaries,
  handoffs, and -- for knowledge-heavy projects -- durable knowledge
  artifacts (sources, syntheses, entities) that form the project's
  deliverable content.
* Human-added context and source files. Users can place files
  directly in `materials/`, including documents, images, exports,
  binary files, and files whose names do not follow the agent-created
  working-note convention. These files are not malformed just because
  they are not lowercase markdown. Agents use what they can read,
  summarize or cross-reference what is useful, create indexed notes
  when discoverability matters, and ignore what is irrelevant or
  unsupported.
* Canonical artifacts (UPPERCASE) making the namespace discoverable:
  `INDEX.md` and `OVERVIEW.md`.

`INDEX.md` is internal-facing: a per-file keyword index that lets
agents inside the project find relevant material without reading
everything. `OVERVIEW.md` is external-facing: a project discovery
profile and compact landing README for the project as represented by
the materials. It should say what the project is, what it is making or
investigating, what it may be aiming to become, and when another agent
should query this project as a knowledge base. It is the announcement
that lets external agents and MCP servers discover the project exists
and decide whether to ask it about specific topics.

The first paragraph of OVERVIEW.md must not be a directory inventory.
Phrases like "this materials namespace captures..." are attractive to
agents because the file lives under `materials/`, but they are the
wrong reader model. `INDEX.md` is the per-file inventory. OVERVIEW.md
is the project's face. Its optional references to specific materials
should serve the reader's decision about whether to query the project,
not prove that each note has been cataloged. OVERVIEW.md is an
announcement, not a license to serve `materials/` wholesale -- whether
and how to expose any specific file is a separate decision the project
makes when it has decided what is safe to share, with whatever
filtering it then designs.

The shipped OVERVIEW.md shape is intentionally simple and tool-friendly:

* `Summary`: exactly one sentence for project lists, dashboards, and
  search results.
* `Description`: one to three short paragraphs for humans and agents
  that need to understand what the project is about. It is not a
  setup guide, daily status report, or README manual.
* `Keywords`: broad, alias-rich retrieval terms for recall.
* `Can Answer`: agent-facing question families that improve precision
  after keyword matching. This is the routing layer that tells an
  agent what kinds of problems are worth querying the project for.

`INDEX.md` deliberately indexes agent-created markdown working notes,
not every possible source artifact a human drops into `materials/`.
This is partly a usability choice -- forcing unrelated exports,
images, binary files, or non-conventional Markdown filenames into the
index would make the index noisy -- and partly a reflection of
observed agent behavior. Agents typically start with `STATE.md`, then
follow references or search the materials corpus directly when cold
context is needed. The index remains a useful convention and
mechanical check for maintained notes, but it is not the only
discovery path. When a human-added source file matters, the agent can
create or update an indexed working note that summarizes or points at
it.

OVERVIEW.md is derived from `materials/`, not from the curated layer
(STATE, IDENTITY, VISION). The curated layer is internal scaffolding
and is not externally exposed. This separation matters: an external
agent should learn what the project is about and what it can answer
without learning the project's internal worldview, operational state,
or ambitions.

Until 2026-05-12, OVERVIEW.md was treated as "earned" alongside
IDENTITY.md and VISION.md. That was wrong. OVERVIEW.md serves an
audience that arrives BEFORE accumulation -- a placeholder ("this
project is just starting, here is what it will cover") is itself
useful information for an external agent deciding whether to query
the project. As of 2026-05-12, it is always present, shipped
pre-created with a default banner, and filled by the agent on first
session.

The asymmetry stands: STATE / INDEX / OVERVIEW are always present
(shipped pre-created); IDENTITY / VISION are earned (introduced
manually when warranted).

The 2026-05-20 discovery-profile change is a narrow exception to the
migration tool's usual hash-and-ownership conservatism. Existing
OVERVIEW.md files generated under the previous contract often read as
materials inventories, and their hashes are project-specific, so the
tool cannot identify them by historical template hash alone. During
migration, `_knowledge/materials/OVERVIEW.md` is inspected for the
current H2 profile headings: Summary, Description, Keywords, and Can
Answer. If they are absent, the file is treated as stale
template-derived shape and refreshed to the current stub; the
follow-up prompt then asks an agent to populate it from actual project
context. This exception is intentionally limited to OVERVIEW.md
because downstream project-discovery tools depend on its structure.

The important adopter-facing point is that `materials/` is a shared
project knowledge namespace, not a private dump folder and not a
markdown-only database. A human can feed it directly; an agent can
maintain its discoverability and coherence afterward. The README
should explain this before users have to infer it from the indexing
rules.

---

## Single discontinuation channel: `_knowledge/archive/` only (updated 2026-05-12)

Earlier versions of the template described two discontinuation
channels for materials files:

* `_knowledge/archive/` -- materials whose insights have been fully
  absorbed into the curated layer, plus raw source material that
  backs the summaries. Agents read it only when they need original
  detail a summary does not cover.
* `_knowledge/attic/` -- discontinued work that "may resume or be
  compared against later". Paused designs, deprecated approaches.
  Agents were told not to read it proactively and not to surface
  its contents unless the user explicitly asked.

The attic tier was removed. Reasoning:

* The distinction between "consumed and absorbed" (archive) and
  "parked but might resume" (attic) is real but subtle, and never
  paid off in practice. The project that drove the heaviest
  use of this template's first months never resurrected anything
  from attic; in practice work either gets archived (insights
  promoted, raw source kept for reference) or deleted, never
  parked-and-revived.
* The "agents do NOT read attic proactively" rule had to live in
  every agent's mental model just to avoid an action it would
  mostly not take anyway. The cost (a paragraph in AGENTS.md and
  a soft-skip behavior every agent has to internalize) outweighed
  the benefit (a use case that never materialized).
* Shipping a tier as a template default is a strong endorsement
  that adopters should plan around it. Endorsing a tier whose
  utility we couldn't validate even in the test project was the
  wrong call.

A project that develops a real need for a parked-work tier later
can reintroduce it locally without template support. The template
no longer presumes the need.

The remaining channel, archive, keeps its dual role: absorbed
materials live there alongside raw source material that supports
the summaries. Agents access archive on demand, not proactively,
and the "agents do not move files into archive themselves" rule
remains -- moves are a user decision, surfaced by the agent
during consolidation.

---

## Materials filenames carry no required date prefix (updated 2026-05-12)

Earlier versions of `AGENTS.md` told agents to name every working
file `YYYY-MM-DD-short-description.md` and described the date prefix
as the materials freshness signal. That rule has been dropped. The
current rule asks for descriptive lowercase names with no required
pattern, and treats a date prefix as optional (useful only when the
file is anchored to a specific event whose date is genuinely
meaningful -- a meeting transcript, a dated newsletter capture, a
session handoff).

The reason is that the original "filename is the freshness signal"
claim was wrong for the kind of file that benefits most from a name
in the first place. For one-shot captures (raw sources, session
handoffs) the date is honest: the file is anchored to an event, the
content is fixed, and the date in the name and the event date agree
forever. For evolving documents (entity-style notes, synthesis
notes, design write-ups) the date in the name records when the file
was created, not when its content was last meaningful. A note named
`2026-01-04-tooling-overview.md` whose content was substantially
rewritten in May tells the reader "January" twice -- once in the
filename and once in any inline marker -- and the filename is wrong.
The longer such a file lives, the more misleading its name becomes.

Two alternatives were considered:

* Universal date prefix (the original rule). Pros: one rule, easy
  to enforce, every filename sorts chronologically by accident. Cons:
  see above -- the date is misleading for living documents, which
  are the highest-value files in many projects. Also encourages the
  habit of treating the filename as a freshness check, which fails
  silently.
* Role-specific date prefix (e.g. `source-*` and `handoff-*` are
  dated, `entity-*` and `synthesis-*` are not). Pros: each filename
  shape is honest about what it represents. Cons: presupposes a
  role-prefix convention. The earlier `AGENTS.md` mentioned role
  prefixes as one option; in practice they are project-specific
  (the AI tools knowledge base uses them; many projects do not).
  Baking role-specific naming into the template imposes a
  convention adopters may not want.

The chosen rule is the most permissive of the three: name files
descriptively, optionally prefix a date when the date is genuinely
meaningful, otherwise omit it. Inline `(updated YYYY-MM-DD)` markers
on the title handle freshness for revised content. Projects that
want stricter conventions (role prefixes, mandatory dates for some
file types, etc.) layer them on top in their own `AGENTS.md`
overlay; the template does not prescribe them.

Migration cost for existing adopters: zero. Already-dated filenames
keep working; nothing forces a rename. The change is in what the
template asks new files to look like, not in what existing files
must look like. A project that has accumulated `YYYY-MM-DD-`
filenames can keep them, rename selectively, or migrate wholesale
-- whichever fits.

---

## Knowledge persistence across sessions (updated 2026-05-20)

Agent chats are typically ephemeral. They hit context limits, get
abandoned, and -- depending on the tool -- may not even live with the
project files (some tools store chat history on the host machine, so
a project accessed from multiple machines effectively starts each
session from a blank slate). The materials layer
(`_knowledge/materials/`) is the mechanism for getting knowledge out
of a chat and into the project before that happens, so understanding
is never trapped inside a single session.

This shifts the operational default. When an agent is unsure whether
a finding belongs in the curated layer, the right move is to drop a
materials file -- the cost of a messy file that gets archived later
is much smaller than the cost of knowledge lost when the chat ends.
The keyword index (`_knowledge/materials/INDEX.md`) helps keep this
from burying future agents: agent-created working notes live behind a
few keywords, while human-added source artifacts become discoverable
through references, corpus search, or indexed summary notes when they
matter.

Materials do not need to pass any durability test. Session summaries,
debug notes, ideas that may not pan out, and handoffs for future
agents are all valid even if they will be obsolete in a week.
Anything worth not losing is worth a materials file.

The same principle applies before something has become a file. The
agent is the easiest intake surface for loose project context. A user
should not have to decide whether a detail belongs in STATE, a
material, an index entry, or nowhere; when in doubt, tell an agent on
the project. The agent routes the context, preserving durable parts
and letting ephemeral parts remain in chat.

---

## The AI is a maintainer, not a retriever (updated 2026-05-20)

The template positions the AI's role as continuously maintaining a
knowledge artifact, not just answering questions from context. This
is a deliberate framing that affects behavior: agents default to
updating STATE.md (or dropping a materials file when in doubt) rather
than producing standalone answers that evaporate when the chat ends.

The phrasing in `AGENTS.md` reflects this. "Your primary job in this
workspace is to keep knowledge from getting lost across short-lived
agent sessions" is the opening line for a reason: it sets the agent's
default mode to maintenance. Findings flow into files; files survive
sessions; the next agent inherits a working artifact rather than a
chat scrollback.

The README also needs to transfer confidence in this maintenance
model. Experienced users develop the practical habit of giving the
agent useful context and letting it keep the knowledge layer coherent;
new users may instead worry about whether they are allowed to add a
file, whether the agent will edit it, or whether every detail needs
manual filing. The user-facing docs should make the intended posture
explicit: let the agent maintain the layer, review important changes
with normal git habits, and ask for audit or consolidation when more
control is wanted. This should be framed as the normal path, not as a
warning-heavy list of exceptions.

---

## Ship defaults vs. bootstrap from skeleton (updated 2026-05-12)

Knowledge files (`STATE.md`, `materials/INDEX.md`,
`materials/OVERVIEW.md`) ship pre-created in the template repo, with
default content guarded by a "this is a template default" banner.
The agent detects the banner on first session, interviews the user,
and replaces the default content -- removing the banner as part of
the replacement.

Considered alternatives:

* Bootstrap from inline skeleton (the original setup). `AGENTS.md`
  contained the STATE.md skeleton as embedded prose; the agent
  created the file on first session if it did not exist. Pros:
  AGENTS.md is the single source of truth for the skeleton. Cons:
  the skeleton lived in two places (AGENTS.md and the actual file
  once bootstrapped), which drifted; AGENTS.md grew long; the
  "STATE.md does not exist" trigger required a file-existence check
  rather than a content check.
* `{{PROJECT_NAME}}` token markers. Use Mustache-style placeholders
  in the default content; agent's rule: replace any token. Pros:
  compact, machine-detectable. Cons: tokens are easy to overlook
  when an agent fills a section -- a single forgotten token is
  silent drift, and humans reading the file see "weird syntax" not
  "this is a placeholder."
* Sentinel banners (chosen). A banner block at the top of each
  pre-shipped file: `> NOTE: This is template default content...`
  Pros: salient instructional text, hard for the agent to overlook,
  also serves as documentation for any human reader; one rule covers
  every pre-shipped file. Cons: requires the agent to remember to
  remove the banner when filling.

Banners chosen for salience and uniformity. The rule in `AGENTS.md`
collapses to "if a knowledge file still carries its template default
banner, treat the workspace as unbootstrapped, interview the user,
replace the default content, and remove the banner." Inline skeletons
leave AGENTS.md and live in the actual files where they belong.

The asymmetry around which files ship pre-created vs. which remain
earned (STATE / INDEX / OVERVIEW pre-created; IDENTITY / VISION
earned) is documented under "Bounded curated layer" and "Materials
namespace and OVERVIEW.md" above.

---

## Mechanical validation: `_knowledge/check.py` (updated 2026-08-25)

`AGENTS.md` describes a small number of rules as "this is not
optional" -- the rules whose violation breaks future agents
silently rather than visibly. The two that matter most are
`INDEX.md` membership for working files and bootstrap state of the
pre-shipped knowledge files. The template ships a small advisory
Python script (`_knowledge/check.py`) that verifies those invariants and
bounded structural properties of STATE's entry point.

What it checks:

* Bootstrap state of `_knowledge/STATE.md` and
  `_knowledge/materials/OVERVIEW.md`. If the sentinel banner is
  still present, the file is flagged as unbootstrapped. If the
  banner is gone but `<...>` placeholder text or unfilled
  `YYYY-MM-DD` markers remain, the file is flagged as broken
  bootstrap. The placeholder regex requires whitespace inside the
  brackets so prose forms like `<name>` or `<thing>` (path patterns,
  generic identifiers) are not false-positive flagged.
* `INDEX.md` membership. Lists lowercase markdown working notes in
  `_knowledge/materials/`, parses `## filename.md` headings out of
  `INDEX.md`, diffs the sets. Human-added source artifacts are
  excluded from direct membership. Reports both directions: files
  present without an entry (missing) and entries pointing at files no
  longer present (stale).
* STATE entry-point shape. `Hot List` must precede `Where To Look` when both
  exist. A project without the map gets a migration advisory above eight Hot
  List bullets. Once the map exists, a separate advisory fires above 30
  non-blank Hot List lines; line count catches detail hidden inside merged
  bullets without pretending to judge meaning.

What it does not check. Anything that requires meaning is out of
scope by design: whether the hot list still reflects current
priorities, whether its content belongs there despite fitting the structural
limits, whether OVERVIEW.md still describes the project discovery
profile, whether freshness markers are honest, whether
materials files have the role they purport to. Those stay agent
responsibilities prompted by `AGENTS.md`'s audit guidance.

What it does not modify. Findings only. Exits 0 if clean, 1 if
findings, 2 on fundamental error. The user or agent fixes findings
deliberately. Missing files (the case where a pre-shipped knowledge
file has been deleted) are reported with a recovery hint pointing
at `git checkout HEAD -- <path>` or copying from the template
repo, but the script does not attempt the recovery itself; see
"Considered alternatives" below for why.

Semantic auditing remains an agent operation. Hosts with isolated agent
contexts can optionally use `prompts/fresh-context-audit.md` to reduce
self-ratification by the context that authored the corpus. The prompt is
documentation, not a core rule: sub-agent support is host-dependent, and a
fresh context's findings still require verification before edits.

A note on running the script in the template repo itself. The two
pre-shipped files (`STATE.md` and `materials/OVERVIEW.md`) ship
with sentinel banners declaring them template default content. The
script flags both as unbootstrapped. That is the correct outcome
for the pristine template, not a bug; the script is intended for
adopter projects after bootstrap. In the template repo it will
always be red.

A note on Python availability. `check.py` is the template's only
non-markdown asset, and Python is not a hard project dependency --
adopters might be working in repos where Python is not installed
or not on PATH. `AGENTS.md`'s validation section explicitly tells
agents to skip the script in that case rather than try to install
Python; the script automates rules that an agent can also verify
by manual inspection. Standardizing on the `python3` command in
the documented invocation (with a parenthetical fallback to
`python` for systems that alias it that way) avoids the trap of
the Python 2 / Python 3 split on older systems and the Microsoft
Store install stub on Windows machines without Python.

Considered alternatives:

* Add markdown link integrity checks. Useful generally -- every
  `[text](relative/path)` link should resolve. But "every link must
  resolve" is not a template-level invariant; it is a generic
  markdown-maintenance concern. Including it would expand the
  script past what `AGENTS.md` requires, and adopters who want it
  can layer a markdown linter on top. Out of scope.
* Self-heal on accidental deletion by embedding template defaults
  in the script and recreating missing files. Briefly implemented
  and then reverted: it traded a narrow recovery convenience (rare
  case where git history did not have the file) for a permanent
  duplication and sync rule (every pre-shipped knowledge file would
  exist in two places, the actual file and a string constant in
  `check.py`, which would have to be kept in sync by hand on every
  edit). Git already handles the common case (`git checkout HEAD --
  <path>`); the rare case is rare enough that the duplication cost
  is not worth paying. The script reports missing files with a
  recovery hint and leaves the recovery to git or to manual copy.
* Ship a pre-commit hook that runs the script and refuses commits
  with findings. Useful but adds a second mechanism (hook installer,
  `.githooks/pre-commit`, install/uninstall flow). The script
  alone is enough for an agent or human who chooses to run it; the
  hook is hardening that individual projects can adopt on top. The
  template stays minimal.
* Skip the script entirely. Strengthen `AGENTS.md`'s language about
  INDEX hygiene instead. Lower implementation cost, but the silent
  failure mode is exactly the case where stronger language does
  not help -- the agent that forgot the entry will not re-read the
  rule. Mechanical detection is the actual lever.

The chosen scope is the minimum that converts silent failures into
visible findings: two checks, no restoration, no link checking, no
hook. Around 165 lines of Python (most of it the docstring and the
regex/comment for the placeholder check), no dependencies beyond
stdlib. The template is now "six markdown files plus one script",
which preserves the slim first impression (the script is in
`_knowledge/`, not at the root) while removing the highest-cost
silent-failure modes from the project.

This is the template's first ship-script. Crossing that line was
not free -- it widens the surface from purely-markdown to "markdown
plus one Python file" and adds executable behavior with its own
maintenance cost. The justification is that the rules being checked
are ones I personally violated multiple times during the early
months of building this template's first real project; mechanical
detection is what shipped to fix the actual failure mode I
observed, not a hypothetical one.

---

## Tool compatibility (updated 2026-05-12)

`AGENTS.md` is the convergent standard for agent always-on rules and
is what this template treats as canonical. Tools that read it
natively work with no extra setup; tools that need a redirect get a
small import file.

* Cursor (3.2.1+): reads `AGENTS.md` natively from the project root.
  No extra setup. Older Cursor versions may need a `.cursor/rules/`
  rule pointing at `AGENTS.md`; the template does not ship one.
* Codex CLI (OpenAI): reads `AGENTS.md` natively, walking from the
  project root upward, plus a global `~/.codex/AGENTS.md` if present.
  No extra setup.
* Claude Code (Anthropic): reads `CLAUDE.md` natively. The template
  ships a `CLAUDE.md` containing one line, `@AGENTS.md`, which Claude
  Code interprets as "import the contents of AGENTS.md as part of my
  rules." `CLAUDE.md` and `AGENTS.md` stay synchronized
  automatically; only `AGENTS.md` is edited.
* Other tools: add the equivalent of "always read `AGENTS.md` first"
  in whatever mechanism the tool provides.

Cross-tool composition of rules from multiple files was tested
empirically on 2026-05-11 in an unrelated project. Findings:

* `@`-import semantics inside `AGENTS.md` (e.g. `@parts/extra.md` in
  `AGENTS.md`) are honored only by Claude Code. Cursor 3.x and Codex
  26.x treat the directive as literal text. Implication:
  multi-file always-on rule composition is a build-time concern
  (concatenate sources into a single `AGENTS.md`), not a runtime
  concern. The template ships a single `AGENTS.md` for this reason.
* Skill descriptions (the `description:` field in a `SKILL.md`
  YAML frontmatter) are treated as binding always-on guidance by
  Cursor, Codex CLI, and Claude Code on every turn -- not just as
  selection metadata. Implication: skills are a viable cross-tool
  surface for always-on rules that cannot live in a shared
  `AGENTS.md` (e.g. tool-specific or per-clone overrides). The
  template does not currently use this pattern, but contributors
  extending the template should know it exists.

The underlying tool-comparison data (test setup, marker canaries,
results per tool and model) is not published; this section captures
only the conclusions that inform the template.

---

## Karpathy LLM Wiki comparison (updated 2026-05-12)

Andrey Karpathy proposed (April 2026) an LLM-maintained wiki as a
persistent knowledge layer over raw source documents. His design and
this template share the same core conviction: stop reconstructing
understanding from scratch every session, and maintain a living
knowledge artifact instead.

Shared:

* Persistent synthesis as the central artifact, not ephemeral chat.
* Raw sources kept separate from curated knowledge.
* A schema file (`AGENTS.md`) that governs how the LLM maintains the
  knowledge layer.
* Rewrite-in-place rather than append-only updates.
* Freshness tracking on sections.
* Proactive maintenance -- the agent flags staleness, contradictions,
  and drift.
* Plain markdown, inspectable and editable, version-controlled.

Differences:

* Karpathy uses a multi-page wiki with cross-linked entity, concept,
  and synthesis pages. This template defaults to a single STATE.md,
  with optional IDENTITY.md and VISION.md as a fixed-size extension.
  This avoids inter-page consistency problems and ontology drift at
  the cost of a natural ceiling on volume.
* Karpathy defines ingest as a first-class automated operation (new
  source arrives, LLM updates 10-15 pages). This template's workflow
  is conversation-driven -- the human controls the pace. This trades
  systematic coverage for tighter editorial control, which matters
  when "sources" are live code analysis or live discussions rather
  than static documents.
* This template adds a materials layer (`_knowledge/materials/`) as
  a sanctioned messy staging area. Karpathy's design has no
  equivalent; material goes straight into the wiki.
* This template adds a Hot List for rapid re-orientation. Karpathy
  has no equivalent.
* This template adds an explicit audit workflow (check
  contradictions, staleness, dead references). Karpathy's "lint"
  concept is similar but broader -- it also covers orphan pages and
  missing cross-links, which are multi-page wiki concerns.

Deliberately not adopted from Karpathy:

* Formal page taxonomy (entity / concept / comparison pages). Current
  LLMs already handle document granularity well without being told
  what page types exist. Imposing a taxonomy adds friction without
  solving a real problem at this scale.
* `log.md` as a changelog. Version control already provides history.
  A separate log file is maintenance overhead for information rarely
  consulted.
* Immutable / mutable document type distinction. Content itself
  signals what should and should not be rewritten (a meeting
  transcript vs. a synthesis).
* Multi-page wiki structure as a default. Correct for large
  cross-domain knowledge bases, but trades the context-size problem
  for a harder context-selection problem (which of 500 pages need
  updating?). A bounded curated layer plus a flat materials namespace
  eliminates that ambiguity.
* Write-back from queries as an automatic workflow. Karpathy says
  valuable answers should become wiki pages. This template's agents
  are instructed to default to updating STATE.md with findings,
  which covers most of the same ground.

---

## Single-author by default (updated 2026-05-19)

The template was designed and tested for single-author workflows. One
contributor, one agent at a time, one branch touching the knowledge
layer. Multi-author use is plausible but unvalidated, and adopters
considering it should know where the design is expected to bend
before they hit the pain.

The root cause of the expected pain is a deliberate property of the
template, not an accident: agents are instructed to rewrite affected
sections rather than append (see "The AI is a maintainer, not a
retriever" above and the corresponding rule in `AGENTS.md`). That
keeps the curated layer reading as clean current state, with no
"update:" blocks or changelog cruft. The same rewrite-in-place
property is what makes parallel edits hard to merge. Two contributors
editing the same section produce overlapping prose rewrites that
text-level merge tools cannot resolve safely; the conflict is
semantic, not lexical.

The friction surface, ordered by expected severity:

* `STATE.md`. The worst case. The hot list is the hottest example --
  both contributors may have legitimate, contradictory reorderings
  of what matters most right now. Three-way merge will not help.
* `_knowledge/materials/INDEX.md`. The per-file `## <filename>`
  section structure gives standard merge tools something to work
  with, and parallel additions of new entries typically merge
  cleanly. The risk is when agents reorder sections, group them, or
  rewrite keyword lists on existing entries -- all behaviors the
  current rules allow. When that happens, the conflict shape is the
  same as STATE.md.
* Working files in `_knowledge/materials/`. Mostly safe. New files
  per session are the dominant authoring mode and merge trivially.
  Edits to an existing materials file collide the same way any text
  file does; nothing in the template makes this worse than vanilla
  markdown editing.
* `IDENTITY.md` and `VISION.md` (when introduced). Slow-changing by
  design. Concurrent edits are rare in practice; when they happen,
  the same semantic-conflict pattern applies as STATE.md but at
  lower frequency.
* `_agent-rules/` and the assembled `AGENTS.md` / `CLAUDE.md`.
  Template-shipped, rarely edited per project. Conflicts here
  operate on the same scale as any project's lint config or build
  manifest.

Mitigations available today, none validated empirically:

* Serialize STATE.md edits during heavy sessions. Coordinate so only
  one contributor touches the curated layer at a time. Cheap
  socially, expensive at team scale.
* Adopt per-section ownership conventions for STATE.md. Each
  contributor owns specific sections; cross-section edits go through
  the owner. Reduces collisions at the cost of slowing down what is
  supposed to be a low-ceremony layer.
* Split STATE.md into per-project files (the escape hatch already
  described in "If a project outgrows this template" below). When
  the multi-author problem is actually a multi-project problem in
  disguise -- two contributors working on unrelated parts of the
  same workspace -- the right answer is workspace-level splitting,
  not coordination within one STATE.md.
* Agent-mediated semantic merge. Speculative but interesting:
  instead of running git's text merge on STATE.md, run an agent
  over both branches with instructions to produce a semantically
  coherent merged version. Agents already rewrite STATE.md as part
  of normal use; resolving a conflict is structurally the same
  operation with two inputs instead of one. Unproven, but the
  property that makes the template hard to merge mechanically
  (rewrite-in-place rather than append-only) is the property that
  suggests the resolver should also work in prose rather than diff
  hunks.

The empirical test for any of this belongs in
`project-memory-benchmark`, the sibling repo that exists to stress-
test the template. The benchmark is the right home for "construct a
contrived two-branch scenario, run the merge, observe the damage"
experiments, including testing whether agent-mediated merge actually
works.

The current design stance is honest acknowledgment, not a
recommendation. The template prioritizes low authoring overhead and
rewrite-in-place maintenance, both of which trade against mechanical
mergeability. Single-author workflows are the validated path. Multi-
author workflows are plausible but should expect to design their own
coordination layer on top, at least until the benchmark produces
evidence either way.

---

## If a project outgrows this template (updated 2026-05-12)

The natural evolution path if a single STATE.md becomes unwieldy:

* First, introduce IDENTITY.md and VISION.md as described in the
  bounded curated layer section. This handles a deepening single
  project: architectural identity and long-term ambitions get their
  own homes, and STATE.md returns to operational state only.
* If the workspace genuinely contains multiple projects, split into
  per-project STATE-`<name>`.md files (or per-project subdirectories
  under `_knowledge/` with their own three-document knowledge layer).
  Add a top-level `_knowledge/STATE.md` that summarizes all projects
  (a few lines each). Agents read the top-level state first, then
  load the relevant project.

This gives bounded context per session without the multi-page
consistency problem. Beyond that, retrieval infrastructure (keyword
search, semantic search) over the curated knowledge layer becomes
necessary regardless of organizational pattern, and the template's
job is done.
