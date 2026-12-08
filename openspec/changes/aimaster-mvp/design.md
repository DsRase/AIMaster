# AIMaster MVP design

## Context

AIMaster is a downloadable package, not a hosted LLM. A tool-capable client opens one skill, launches local containers and supplies the creative reasoning. The persistent database, not the conversation, is authoritative. The primary baseline is the D&D 2024 revision, verified against the current licensed SRD at implementation time.

## Goals / Non-Goals

**Goals:** modular extensibility; campaign isolation; reliable resume; spoiler boundaries; reproducible rules and dice; understandable one-command entry path; bilingual skills and simple README.

**Non-goals:** shipping software in this planning change, host-language setup, hosting a model, full commercial rulebook text, a comprehensive bestiary, real-time multiplayer, remote/public endpoint, graphical UI, or claiming tool access in every text-only chat.

## Decisions

### Client and Docker boundary
Use MCP stdio as the reference transport for the initial local client adapter. A proposed launch command is `docker compose run --rm --no-deps -T mcp`, from the checkout, with protocol output on stdout and diagnostics on stderr. The implementation must verify Compose behavior and demonstrate one actual client connection. Use a named volume for `/data`; re-creating tool containers or starting a new AI chat must not lose state. No Docker socket in containers, no public port or remote credentials. Run non-root where practical, and isolate the component permitted to fetch network sources. Prefer disabling network for core state and dice. Local HTTP or other client adapters can later reuse the application layer; never give a text-only client fake tool support. Where a host needs approval to enable tools, the entry skill tells the user what to approve instead of claiming automatic installation.

### Modules and dependency direction
Use Python as a proposed implementation language and a small MCP adapter, with no commitment to a specific SDK version until verified. Structure:
```
src/aimaster/{domain,application,adapters/{sqlite,mcp,sources},bootstrap}
skills/{aimaster,campaign-setup,campaign-prepare,encounter-design,gameplay,rules-guide,campaign-save}/SKILL.md
RU/skills/<same IDs>/SKILL.md
rules/{manifest,data}/
tests/{unit,contract,integration,e2e}/
openspec/
```
Use small domain classes/value objects and composed services, avoided deep inheritance. Application services own use cases; repository/unit-of-work protocols isolate SQLite; adapters translate I/O, not domain rules. Common validation, errors, locale keys, reference records and authentication boundaries live in single modules. Central typed tool registration defines input, output, tool ID, capability permissions and error contract once. Add a tool through handler + registry + contract test; add a skill through a dispatcher mapping + focused instructions and locale parity test. Prefer direct code over speculative base classes.

### Data model and safe writes
Relational entities: `campaigns` (ID, settings, pinned rules version, phase); `participants` (one in MVP), `characters` and ownership; inventory/resource balances; `scenes`; public event summaries and private plan/encounter notes; `checkpoints`; campaign-scoped creature/item snapshots with provenance; append-only dice/important event records. Stable IDs are distinct from names. Use foreign keys and campaign-bound queries to stop cross-campaign reads; keep migrations versioned and tested with old files. Transactional commands update balances and associated event/checkpoint together when appropriate. Use revision checks and idempotency keys to reject stale/repeated changes and prevent a retried dice call from rolling twice. Production dice use application-approved random source; deterministic tests inject a fake source. Separate current inventory and state from compressed narrative; compaction never drops unresolved hooks or authoritative events.

### Candidate tool families and lifecycle
- `campaign.create/list/load`: allocate or select a stable ID and return bounded summaries, never load every campaign into the prompt.
- `campaign.save_preparation/mark_ready`: persist a versioned plan, assets and opening checkpoint; validate all required links and allow interrupted setup to resume without duplicate records.
- `scene.load/checkpoint`, `recap.read`: return compact view of current play and player-known history; the model renders recap prose.
- `character.create/read`, `inventory.adjust`, `resource.apply`: apply verified deltas and persist authoritative state. The model cannot submit its own roll or overwrite resource totals from memory.
- `dice.roll`, `mechanics.resolve`, `encounter.assess`: accept typed inputs; return roll faces/modifiers/total, official checks and constraints where computable. Subjective difficulty/scene adjudication stays with the AI, while outcome arithmetic, initiative, damage, HP/resource changes and supported rule checks are testable tool behavior.
- `rules.lookup`, `references.resolve`: retrieve local rules first and optional structured external assets keyed by edition and origin. An offline core mode starts alone; an explicitly enabled reference profile can reach its separate adapter over an internal Compose network without publishing host ports.
- Campaign phase: draft → preparing → ready → active ↔ paused → finished. Player-visible chat may summarize the loaded stage but does not perform transitions by narration. Use revisioned checkpoints to retain progress if reasoning or tool calls are interrupted.

### Skills and spoiler boundary
One welcome skill checks runtime, routes intent to the smallest applicable skill and passes IDs, not the entire campaign. Split setup/preferences, hidden preparation, encounter/homebrew design, gameplay, rules teaching, and saves/recaps. Keep stats, rules mechanics and dice in tools when deterministic; LLM plans, writes prose, improvises from current scene and explains tool decisions. Use separate player-safe projections and structured responses; private plan data never enters recap or ordinary output. In a user-owned single-player client, prompts and local files cannot guarantee secrecy against the user inspecting them directly; no claim of strong isolation from the machine owner. RU skills mirror English IDs and semantics; test drift on updates.

### Rules and controlled lookup
Licensed, versioned SRD shipped locally with attribution; campaign pins a rules version, changes require explicit migration or choice. No play-time web dependency for bundled rules. Tool-first lookup by type/name/edition for missing rules, creatures, abilities, items. Allowlisted public/authorized domains with timeouts, response size/type checks, source and license metadata; treat fetched content strictly as data; no arbitrary URLs passed to a downloader and no executable content. Campaign snapshots store the used data before play, not a global bestiary; exceptions during play are logged and cached. Distinguish official, community and homebrew entries; no silent cross-edition mixing. If content is not licensed for redistribution, do not bundle it; explain gaps or use permitted equivalents.

### Encounter rules and narrative guidance
Load or create stat blocks before play; compute threat/budget via a versioned mechanics policy, distinguishing official rules from heuristic advice, with party size/level in the contract even though MVP is solo. Homebrew requires a dedicated skill and an explicit balance check. Never silently reroll, retune an active creature, or invent a result. Impossible moves are explained at any difficulty; warn clearly on easy, hint via perceptible cues on normal, give no extra hints on hard. Branches may change the ending, but each campaign starts with a goal, twists and viable finish conditions.

## Risks / Trade-offs

- MCP client capabilities vary → supported client smoke test, focused adapter and clear fallback.
- SQLite lock contention and duplicate retries → short transactions, bounded busy handling/revision and idempotency tests before future multiplayer.
- Replay/recap spoilers → explicit projections and regression tests; not a security guarantee against local file inspection.
- Optional network lookup, imperfect source coverage → offline play with cached assets, graceful error with no invented canonical stats, dedicated licensing review.
- Overbuilding for multiplayer → extensible IDs/ownership and a future integration seam, no server or shared UI now.
- Context pressure → two-phase setup/play and structured, compact projections.

## Migration Plan

Fresh install creates the versioned schema on the named volume. Before a migration, create a recoverable export/backup, confirm migration compatibility and test restoration. Keep old data unchanged on failed migration. New campaigns pin the newly installed rules; existing campaigns keep their prior version unless deliberately migrated.

## Open Questions

Select the first reference MCP client and SDK after confirming actual automatic startup behavior. Confirm maintainable licensed source list and specific rules coverage. Finalize when a checkpoint is emitted, encounter balance assertions and compatibility scope. None of these require changing the agreed product UX.

## References

[OpenSpec specification writing](https://github.com/Fission-AI/OpenSpec/blob/main/docs/writing-specs.md), [MCP transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [Docker Compose run](https://docs.docker.com/reference/cli/docker/compose/run/), [Wizards SRD](https://www.dndbeyond.com/srd).
