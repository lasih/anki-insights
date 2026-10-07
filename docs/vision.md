# Project vision

Status: design proposal. The [architecture](architecture.md) and [usage](usage.md)
documents describe the current implementation. This vision starts from the product
we want to build; the current Mandarin and Indonesian worlds are useful examples
and migration cases, not limits on the design.

Anki Insights should help people understand and maintain their existing collections
through understandable answers and reviewable changes. Users define **worlds**
around their content and goals: one language, any combination of languages, several
exercise types, or material unrelated to language learning.

The central design is a small local application with reusable analysis, configurable
operations, and dependable execution. Presets make common setups convenient.
Extensions add new behavior. Each responsibility has a clear owner, and features
can be removed without dismantling the rest of the product.

User-owned worlds, understandable results, replaceable capabilities, and dependable
execution are enduring goals. Ordinary maintenance should preserve content and
review history. The configuration syntax, identity and state mechanisms, module
layout, and release sequence below are working proposals; revise them when a
simpler design serves those goals.

## What a good product feels like

A user should obtain a useful result before learning the architecture:

1. Connect an existing collection or open a supported offline snapshot.
2. Select the content and a goal, such as checking notes or measuring vocabulary.
3. Map only the fields that goal needs, inspecting a sample of the interpretation.
4. Receive an explanation or preview, then save the setup as a reusable world.

An interactive CLI can provide this experience before a desktop interface exists.
Configuration remains editable and exportable. Internal IDs, adapter registration,
and ownership bookkeeping should be generated or resolved by the application;
advanced users can inspect them when necessary.

Reports must explain their meaning. Vocabulary found in notes, vocabulary present
in a reference list, and vocabulary successfully recalled are different measures.
A token-coverage duplicate is a coverage result, not proof that an exercise is
unnecessary. Diagnostics should identify the affected content, evidence, and a
concrete correction. Preview counts should expand into exact proposed changes.

Product success includes time to first useful result, configuration effort,
explainability, preserved review history, and predictable editing and removal.
Maintainability also matters: an ordinary change should touch a small, known area.

## Worlds belong entirely to users

A world is a named study or maintenance setup. It contains selected content and
configured workflows; a draft can exist before any workflow is enabled. A workflow
is an ordered sequence of configured operations. An operation is a supported
implementation such as vocabulary analysis or field synchronization. A preset
is a copyable starting configuration, not another engine.

| World | Valid arrangement |
| --- | --- |
| Mandarin only | Existing notes, optional pronunciation and vocabulary reports, no counterparts |
| Italian with Mandarin | One bilingual note type generating cards in both directions |
| Italian with Mandarin | Separate linked note types with selected fields mirrored |
| Mandarin, English, Indonesian | Configured authoritative content and translation exercises |
| Indonesian with English | Source notes and separately identified reverse exercises |
| Italian exercises | Several outputs in the same language for each source phrase |
| Mixed collection | Several schemas, mixed-language fields, audio, and read-only checks |
| Anatomy or history | User-defined content without language metadata or NLP |

A world imposes no universal language count, note type, field names, deck hierarchy,
or relationship topology. Source and target roles describe purpose, not language.
Language is optional field metadata; a processing strategy is required only when
an operation needs it. Mixed-language text remains representable even when a
particular processor cannot interpret it.

The distinction between representable setups and executable behavior is essential.
Configuration can compose supported operations. A genuinely new algorithm requires
an implementation through the extension contract. An open architecture should
accommodate that addition without pretending configuration can invent algorithms.

## A small conceptual model

Users initially encounter worlds, selected content, and actions. The implementation
needs only a few corresponding concepts:

| Concept | Responsibility |
| --- | --- |
| World | Named configuration, scope, and goals |
| Selection | Content queries and field mappings for the schemas an operation uses |
| Operation | Validated inputs, settings, results, and declared effects |
| Run | One execution, including its evidence and outcome |

Workflow names and stable step IDs organize operations. Field bindings and
relationship rules are settings of the operations that need them. They do not
require independent framework layers or a universal relationship graph.

Selection bindings may vary by note type. Existing HTML, media references, cloze
content, unmapped fields, and unfamiliar schemas should remain intact. Operations
validate their own input requirements and preserve content outside their write scope.

Selections can describe notes or cards. An operation declares whether it needs
note fields, card observations, or optional review data. A note field or tag change
can affect cards outside the selected study scope; previews must show that impact.
Anki already supports several cards from one note and cards from one note in
different decks. [Anki's note and card model](https://docs.ankiweb.net/manual/getting-started)

Prefer an existing multi-card note when it already expresses the user's exercise.
Create separate notes when their independent content or lifecycle requires them.
Template, schema, media, and scheduling changes need their own supported operations
and validation; they should never be hidden consequences of an ordinary field sync.

## Configuration serves the user

Use one versioned, validated configuration representation across the CLI and any
future interface. TOML is a working choice, not a product requirement. The UI can
create the same configuration that an advanced user edits directly.

Keep the ordinary configuration small. It declares selections, semantic field
names, chosen operations, and necessary settings. Advanced synchronization adds
matching, ownership, creation, ordering, and orphan policies only when required.
A language label must not silently select a tokenizer or pronunciation engine.

This illustrative sketch is a proposed format, not configuration accepted by the
current CLI. The generic word processor is a future option, not an Italian adapter.

```toml
version = 1
collection = "personal"

[worlds.travel]
name = "Italian with Mandarin"

[worlds.travel.selections.phrases]
deck = "Travel phrases"
note_type = "My bilingual phrases"
fields.prompt = { name = "Italian sentence", language = "it" }
fields.meaning = { name = "Chinese meaning", language = "zh" }

[[worlds.travel.workflows.coverage.steps]]
id = "words"
operation = "vocabulary"
input = "phrases.prompt"
tokenizer = "unicode_words"

[worlds.characters]
name = "Mandarin only"

[worlds.characters.selections.phrases]
deck = "Characters"
note_type = "My Mandarin notes"
fields.text = { name = "Expression", language = "zh" }

[[worlds.characters.workflows.coverage.steps]]
id = "words"
operation = "vocabulary"
input = "phrases.text"
tokenizer = "jieba"
```

Both worlds are useful without relationships or writes. Copying or exporting an
Italian field needs no Italian NLP adapter. An operation requesting an unavailable
processor should report the world, step, missing dependency, and available choices
before making changes. Generic tokenization is an explicit choice with its own
semantics; it must not masquerade as language-specific understanding.

Configuration keys supply stable world, selection, workflow, and step identities;
display names and deck paths remain editable. `personal` is an alias for a verified
collection binding, not proof of identity. References such as `phrases.prompt` are
validated input references, not executable expressions.

Display-name edits preserve identity. Changing an identity key requires an explicit
migration; copying or importing a world creates independent ownership identities.
A removed identity cannot be reused while its managed outputs, archived ownership,
or recovery reservations remain without a reviewed transfer. Editing a file must
not accidentally make new automation inherit an old workflow's notes.

Resolve settings once through a documented precedence order: defaults, workspace
configuration, then explicit command options. Record the effective configuration
and its revision in the run. Reject invalid settings with precise locations.
Overrides that change selections, write targets, or creation policies must pass
ownership checks against the registered catalog and durable owner registry using
the effective configuration; command options cannot bypass existing reservations.
Configuration selects named policies; Python implements algorithms. Start with
ordered workflows and explicit inputs. Add branching or graph scheduling only
when a concrete supported workflow needs it.

## Analysis and operations have separate surfaces

Pure analysis functions should work with ordinary supplied data and return useful
results directly. Finding missing words should not require a collection connection,
a workspace, or a mutation journal.

Operations adapt analysis into product behavior. A small registered description
exposes required inputs, validated settings, optional processors, result types,
and possible effects. CLI help, previews, and future interfaces use that same
description. The registry can begin as a dictionary of supported implementations.

An operation returns outputs, issues, and optional proposed changes. Read-only
operations need no artificial mutation plan. Operations receive immutable inputs
and declared prepared results; they receive no live mutation client. The runtime
alone applies supported changes through the collection connector.

Keep public analysis functions and the operation extension contract explicit and
versioned. Internal modules remain free to change. Extensions declare compatibility
and fail clearly when unsupported; they should not depend on private file paths
or bypass collection writes. Trusted local extensions are sufficient initially.
A marketplace or server execution of arbitrary submitted code is a separate decision.

Registered operations have unique identities, with namespaces for extensions;
duplicate registrations fail rather than silently replace behavior. Record resolved
implementation and settings-schema versions as well as processor versions. An
upgrade that changes behavior participates in the revision and impact checks,
even when the operation's configured name stays the same.

Some synchronization algorithms should remain cohesive operations. Split them into
reusable stages after another real use case demonstrates that those stages are
independent. A folder or class for every user world would make change expensive.

## Identity, relationships, and authority

A collection ID identifies a logical collection. Connector/device registration
binds an active Anki profile to it; reinstalling a connector preserves identity.
Independent clones receive distinct identities. Synchronized devices share an
identity only through explicit binding and writer coordination.

Restoring a backup or replacing a profile can make local managed state newer than
the collection. Reconcile that state and invalidate outstanding plans before
resuming writes. Detect schema or selection binding drift using the identity
information the connector exposes; renamed, removed, or recreated schemas must
receive visible rebinding when their identity or compatibility is uncertain.

An existing-note reference is its collection ID plus Anki note ID. A card reference
adds its own card ID. Those are local handles, not portable semantic identities.
World, workflow, and step IDs identify configuration and output ownership.
Run and snapshot IDs identify evidence. Avoid inventing additional global IDs
until a real relationship or creation operation requires them.

Relationships are optional and operation-specific. An operation can support zero,
one, optional, or multiple counterparts, and must state its cardinality rules.
Identical text is not sufficient evidence of shared exercise identity. Ambiguity
remains visible; the application never resolves it by choosing the first candidate.

Prefer a stable relationship or generated-output identity independent of text and
ordering. Numbering expresses order. Human business keys and legacy matching
rules can be supported deliberately. Changes to matching or normalization require
an impact preview because they can change pairings and create collisions.

An operation must define when an existing exercise remains the same exercise and
show replacements in its preview. Keeping a card ID preserves stored review
records; it does not establish that those records remain meaningful after changing
the exercise. Ordinary corrections should remain practical. Stable IDs or ownership
alone must not justify silently repurposing a studied note, resetting its schedule,
or transferring history to a different exercise.

Distinguish persistent derivation from an intentional one-off transformation.
Automatic derivations need a single resolved authority for each concrete field
or managed tag across all enabled workflows. Sequential transformations can touch
the same field when their order and overwrite policy are explicit. Ownership
transfer is a planned change, not an accidental result of which workflow ran last.

Human content stays authoritative unless the user assigns a supported operation
permission to replace it. Tag inheritance, target-tag preservation, note creation,
and orphan handling are independent policies. Note-level writes must account for
all uses of that note, including overlapping worlds and cards outside the selection.

Initially support one registered writable workspace/catalog per collection on a
device. All entrypoints share its configuration catalog, owner registry, recovery
state, and lock; another workspace can read that collection. Validate concrete
resource overlap across enabled automation, not just the workflow being run.
This is a defined local authority boundary, not a claim to control other programs
or independent devices.

## Planning and execution

A live run follows one shared execution path:

```text
read and prepare → compute → preview/save → revalidate → apply → verify
                       ↓
                 outputs and issues
```

The runtime publishes small versioned records: input evidence, operation results,
issues, optional mutation plans, and a run result. Inputs include only the note,
card, schema, and other data that the selected operations need. Results separate
execution status from quality status; a completed operation can leave corrections
for the user to make.

Selection membership is frozen for a run. Ordered operations can consume declared
outputs from earlier steps. Generic composition does not need a universal graph
engine; complex internal matching and recovery can remain within one operation.
If a step consumes proposed writes, its dependency must be explicit. Failed or
uncertain prerequisites block dependent writes. Proposed creations use logical
output references until verified receipts resolve their Anki IDs.
Subsequent checks account for this run's confirmed effects without adding unrelated
new content to the frozen selection. Uncertain effects do not advance expected state.

A saved plan contains the exact reviewed effects and their preconditions. Apply
uses that plan; it does not silently generate different changes. Stale plans require
a new preview. Preconditions cover relevant field values, schema, collection and
configuration bindings, selection membership, matching groups, and expected absence
of counterparts. Checking only notes seen earlier misses newly added counterparts.

Determinism means equivalent results for identical input evidence, effective
settings, operation implementation versions, processor versions, and prepared
outputs. IDs and timestamps identify runs without influencing their content
decisions. Initial local processors can
be deterministic. If remote or nondeterministic enrichment is introduced, a
preparation phase materializes its exact results and provenance; apply does not
call it again. A preview can save local artifacts, and any external processing
costs must be explicit when that operation is selected.

Use one local collection writer across our entrypoints, with a shared lock namespace
independent of report paths. Preserve fields and tags outside each operation's scope.
Revalidate before writes and verify the result afterwards. These checks detect
many conflicts but do not make a check-and-write sequence atomic with external
Anki edits. Initial mutation support should require an idle collection during apply;
stronger concurrent editing guarantees require a connector with atomic conditional
writes. Do not promise them through extra client-side checks.

## Recovery and managed state

Persist write intent before mutation, then acknowledged receipts and verification.
Uncertain writes are a separate state from confirmed failures. Creation recovery
needs uniquely owned evidence attached in the original create operation, such as
a supported marker or backend idempotency key. Reconcile by that evidence, not by
text. A run ID alone cannot identify the same generated exercise across reruns.
If evidence is absent or ambiguous, block the affected work rather than blindly
creating another note.

Long runs expose progress and cancellation at safe stage or batch boundaries.
Cancellation stops new work, preserves confirmed effects, and retains in-flight
uncertainty until reconciliation. It does not imply rollback or release pending
reservations. An interrupted run must not be reported as successful completion.

Keep generated-output identities, actual note references, responsible operations,
and last-written values in durable managed state while those objects remain.
Successful run history can be pruned without deleting this ownership record.
Unfinished intents reserve their affected resources until reconciled or explicitly
resolved, even if their workflow is disabled, renamed, or removed.

Recovery uses the frozen original configuration and evidence. It must remain
understandable without the current configuration file or the latest plugin version;
plans contain versioned runtime actions rather than executable planner callbacks.
Supported actions remain inspectable and recoverable after the producing extension
is removed. Missing validators or incompatible action versions block affected writes
until compatible support or an explicit migration is available. Resume verifies
the active collection, reconciles effects, and stops at unresolved conflicts. Automatic
compensation is not a transaction rollback and can overwrite later user edits;
restoration should be a conditional, reviewable plan when supported.

Recovery establishes what happened and which supported effects can safely resume
or be restored; it does not make every effect reversible. Preserve content and
review history during ordinary maintenance, and expose intentional destructive or
scheduling effects explicitly. Historical Hanzi matching, Sequence matching, or
command names can evolve through migration. Their exact implementation is not an
architectural requirement.

## Editing, removing, and exporting worlds

Configuration changes are revisions with an impact preview. Renaming a world or
deck preserves identity. Changing field mappings, matching rules, processors,
creation policies, or ownership can require recomputation or migration. Users
should see which notes, outputs, and pending operations are affected.

Disabling stops new automation. Removing a world archives its definition and
ownership manifest while leaving Anki content intact. Cleanup is a separate plan:
remove owned tags, remove derived artifacts, release ownership, or explicitly
remove generated notes. Check current values against last-written state and any
other uses before proposing cleanup. A reviewed or manually edited generated note
is not disposable merely because its source disappeared. Note deletion targets
exact references and needs its own ownership, freshness, and recovery rules.

Deleting an Anki note also deletes its cards. [Anki deletion behavior](https://docs.ankiweb.net/browsing.html)
Run snapshots and receipts are not a full collection backup or a promise to restore
deleted scheduling and review records. A destructive operation must disclose its
actual recovery support; restoring a collection backup can discard later changes. [Anki backup behavior](https://docs.ankiweb.net/backups.html)

Worlds should be portable as configurations without credentials, raw private data,
or local collection identifiers. Import binds selections and fields to the recipient's
collection, validates required processors, and produces a preview. The recipient
owns an independent revision; updating a preset must not silently rewrite their world.

## A tidy implementation

Use one repository and one coordinated local product release. Python is a sensible
working choice for the engine; framework, config format, and analytics tools should
remain implementation decisions that can be reconsidered.

A compact responsibility map is:

```text
anki-insights/
  pyproject.toml
  README.md
  src/anki_insights/
    cli.py
    config.py
    contracts.py
    anki.py                   collection connector
    text.py                   shared content extraction
    tokenizers.py             optional processors
    vocabulary.py             reusable analysis
    frequency.py
    deduplicate.py
    operations/               operation definitions and planning
    runtime/                  runs, writes, ownership, recovery
    analytics/                optional consumers and resources
  examples/worlds/
  tests/
  docs/
```

This map is not a list of empty folders to create. Start with cohesive modules;
split a responsibility when doing so improves understanding. Use functions and
small data structures before introducing interfaces or classes. Add an abstraction
when a second supported implementation demonstrates the boundary it represents.

Dependencies flow from interfaces to runtime, from runtime to operations and the
connector, and from operations to contracts and pure analysis. Analysis imports no
runtime, connector, or optional analytics. Operations cannot perform hidden writes.
Analytics consumes published outputs. Optional language dependencies load only for
operations that require them.

The workspace keeps user state separate from code:

```text
workspace/
  config.toml
  inputs/
  state/<collection>/        binding, ownership, active recovery
  runs/<collection>/<world>/<run>/
  generated/<collection>/<world>/
```

Generated outputs additionally identify workflow, step, selection, and field where
needed so analyses of the same content with different settings cannot collide.
Configuration and inputs are user-owned. Active/managed state has a durable
lifecycle. Runs have a retention policy. Derived outputs are rebuildable only while
the required inputs, processors, or materialized results remain available.
Uninstalling the package should leave user state intact; clearing it is separate.

Separate required managed/recovery evidence from optional full snapshots and run
history. Let users choose retention for private content, prepared results, reports,
and archives. A deletion preview identifies what will be removed and which results
will cease to be reproducible. Reconcile or explicitly abandon unresolved operations
before deleting their evidence; explain the affected recovery guarantees. Ordinary
cleanup must not erase active state merely to meet a retention limit.

## Analytics and multiple people

Choose one authoritative, versioned output format first, such as JSON records plus
CSV where users need tables. Identify shared snapshot/run provenance across derived
files. Separate database and filesystem writes do not form one transaction;
derived consumers must be able to detect incomplete publication and rebuild.

Publish records that preserve arbitrary mapped fields, optional relationships,
issues, and useful results. Add specialized read models for actual queries, with
duplicates retained as observable data. Do not design a universal warehouse for
all imaginable worlds before those consumers exist.

DuckDB and dbt are possible analytical consumers, not requirements of the workflow
engine. Operational validation belongs to the operation contract. Analytics can add
dataset integrity checks. Removing analytics must leave local inspection and sync
usable. Historical dashboards need an explicit retention or aggregation policy;
a latest-state snapshot alone cannot provide history.

Independent local installations already support multiple people. Each user chooses
their own worlds and stores their own data. A future desktop interface invokes the
same runtime. A future hosted dashboard receives selected published records through
a local connector; the server's localhost is not the user's Anki connection.

```mermaid
flowchart LR
    A[User's Anki] <--> C[Local connector and runtime]
    C --> O[Configured operations]
    O --> P[Results and optional change plan]
    P --> C
    C --> S[Versioned published records]
    S --> D[Local reports]
    S -. user-selected publication .-> H[Optional hosted dashboard]
```

Hosting introduces account authorization, private-data boundaries, export/deletion,
connector compatibility, and cross-device writer coordination. Those belong to
that deployment milestone. A hosted dashboard can remain read-only and does not
require moving collection writes to a server. Raw notes or media need not accompany
aggregate reports. Keep credentials outside shareable worlds and ordinary logs.

## Ship a small product, then prove the wider design

The first usable release should answer one concrete question: **which words from
my reference list occur in the notes I selected?** A user maps a text field, chooses
an available processor, optionally supplies a reference list, and receives an
inventory or a present/missing report with evidence and processing semantics.
The report makes no claim about recall or exercise redundancy.

This release needs a clean installation, a reusable world configuration, scoped
read-only input, and an understandable output. It should demonstrate a monolingual
world and a differently named bilingual note schema. It does not need a mutation
executor, generated counterparts, third-party extensions, or a dashboard to ship.
Pure analysis and the report are useful on their own.

Add later capability milestones in order:

1. Preview and apply a bounded field or managed-tag update, with ownership,
   freshness checks, interrupted-write recovery, and preserved review history.
2. Support one complete counterpart synchronization operation, including stable
   output identities and uncertain-creation recovery. Reuse it in another world
   through settings before extracting more abstractions.
3. Prove dependent operations and the corresponding revision, removal, and cleanup
   paths. Explicit note deletion ships only when its separate guarantees are tested.
4. Stabilize the operation extension surface through a documented custom operation;
   introduce historical analytics or another interface when a consumer needs them.

These are capability gates, not a requirement to implement the whole vision before
any release. Read-only worlds need only their own lifecycle rules. Apply the fuller
guarantees when the corresponding effects become supported.

Use the following examples to validate those milestones:

| Gate | Evidence the design must provide |
| --- | --- |
| Useful first result | An existing collection yields an understandable report with minimal mapping |
| Monolingual world | No counterpart, translation schema, or analytics dependency is required |
| Different bilingual world | Italian/Mandarin and unfamiliar fields work through supported settings and an explicit processor choice |
| Native Anki model | One note with multiple cards is represented without unnecessary copied notes; shared effects are visible |
| Flexible content | Multiple note types and mixed-language fields remain intact |
| Reusable synchronization | Another world uses an operation without a new world-specific package |
| Shared-content ownership | Overlapping read scopes work; incompatible automatic writers fail clearly |
| Dependable mutation | Preserve unaffected content/history, verify intended effects, reconcile interrupted writes, and disclose destructive limits |
| World lifecycle | Revisions, disablement, removal, export/import, and cleanup have understandable consequences |
| Replaceable features | Analysis works independently and sync runs with analytics dependencies absent |
| Supported extension | A documented custom operation uses public contracts and the same executor |
| Installable product | A clean installation works outside the checkout on declared supported platforms |

Keep regression cases for your Mandarin and Indonesian worlds as valuable examples.
Preserve existing user data and known relationships through a deliberate transition;
choose compatibility wrappers only where they serve actual users, with retirement
conditions. A parallel prototype can prove the new model before replacing live tools.

Measure runtime, memory, API calls, and configuration effort on representative
collections. Keep bounded I/O and stream outputs where appropriate. Incremental
execution needs algorithm-specific invalidation for matching, global coverage,
ordering, and deletions. Parallelism, scheduling, shared services, and richer
workflow graphs should follow demonstrated needs.

Use behavioral tests for these guarantees, not tests that mirror folder names or
implementation details. Prototype ambiguity and failure cases as well as the happy
path. Working examples validate the vision during development. Keep a boundary
when it makes a supported example simpler or safer; revise it when implementation
reveals that it adds complexity without serving the user.
