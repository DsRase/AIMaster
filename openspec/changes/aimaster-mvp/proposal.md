# AIMaster MVP proposal

## Why

AI-only D&D campaigns lose inventory, rules and scene context as chats grow. AIMaster should make an AI host portable across compatible clients, keep mechanics and durable state in tools, and leave creative work with the AI.

## What Changes

- One concise installation/dispatch skill and focused skills for setup, campaign preparation, encounters, play, persistence and teaching rules. English is canonical; a separate `RU/` mirror provides Russian materials.
- Docker Compose-packaged MCP tools, SQLite with a campaign-centric model, repeatable dice and audit records, local versioned D&D rules and a structured source lookup tool.
- A hidden one-time preparation phase that persists campaign goals, twists, ending conditions, encounters, adversaries, items and opening scene. A fresh game session loads that state and resumes without re-planning.
- MVP supports one playable character. Data and service interfaces leave room for multiple players/characters without implementing multiplayer UI, collaboration or public hosting.
- The only user-facing manual is the root README. OpenSpec is engineering documentation; do not generate or imply working game tooling in this planning change.

## Capabilities

### New Capabilities
- `agent-bootstrap`: English-first modular skills and Docker-only setup.
- `campaign-state`: durable campaign-scoped state, checkpoints and recaps.
- `campaign-preparation`: preferences, character choice and a complete secret campaign outline.
- `game-mechanics`: authoritative dice, inventory, encounter checks and DM guidance.
- `rules-reference`: local rules and controlled external lookup.

### Modified Capabilities

None. This is a new kit.

## Impact

New repository layout, MCP client compatibility boundary, Docker/SQLite lifecycle, versioned rule data and test suites. No host runtime other than Docker + Compose is required by the released kit. Implementation, publication and multiplayer are outside the current document-only delivery.
